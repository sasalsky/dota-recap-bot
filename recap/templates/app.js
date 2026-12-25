const $ = id => document.getElementById(id), tg = window.Telegram && window.Telegram.WebApp;
const recap = JSON.parse(document.body.dataset.recap);
let now = 1, timer, steps, making = false, dragged = false;
const at = v => !!(tg && tg.isVersionAtLeast(v)), src = n => `/i/${recap.token}/${n}.jpg`, view = n => `/i/${recap.token}/${n}.webp`;          // jpg для историй, webp легче, для просмотра
const memory = { get: () => { try { return localStorage.getItem('player') || ''; } catch { return ''; } }, set: v => { try { localStorage.setItem('player', v); } catch { /* без памяти тоже работает */ } } };

function post(path, data) {
  return fetch(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ init: tg ? tg.initData : '', ...data }) });
}
// Вибрация: tick при смене экрана, tap на кнопках, done и oops на результат
function buzz(kind) {
  const h = at('6.1') && tg.HapticFeedback;
  if (!h) return;
  if (kind === 'tick') h.selectionChanged();
  else if (kind === 'done') h.notificationOccurred('success');
  else if (kind === 'oops') h.notificationOccurred('error');
  else h.impactOccurred(kind);
}
// Высоту меряем сами. Свёрнутое приложение Telegram ужимает до полоски и после разворота не всегда сообщает новую высоту,
// поэтому совсем маленькие значения пропускаем и помним последнее нормальное.
function fit() { if (innerHeight >= 240) document.documentElement.style.setProperty('--h', `${innerHeight}px`); }
let asked = 0;                     // когда ушли подписываться
function back() {
  // вернулись в приложение
  if (document.hidden) return;
  fit(); for (const ms of [100, 400, 1200]) setTimeout(fit, ms);
  if (shown === 'show' && !move) { tiles.clear(); rest(); }          // пока приложение было свёрнуто, холсты могли очиститься
  if (asked && Date.now() - asked > 1500 && innerHeight >= 240) { asked = 0; if (shown === 'home' && !$('join').hidden) make(); }
}
const calm = matchMedia('(prefers-reduced-motion: reduce)');
let shown = '', touch = [innerWidth / 2, innerHeight / 2];
addEventListener('pointerdown', e => { touch = [e.clientX, e.clientY]; document.body.classList.remove('keys'); }, true);
addEventListener('keydown', e => { if (e.key === 'Tab') document.body.classList.add('keys'); dragged = false; });

const SCREENS = ['home', 'wait', 'show'], GROUND = { home: '#ff4a2b', wait: '#c9f53a', show: '#150b14' };
let curtain = 0;
function open(id) {
  if (id === shown) return;
  const first = !shown, [x, y] = id === 'show' && shown === 'wait' ? [innerWidth / 2, innerHeight / 2] : touch;
  const swap = () => { for (const s of SCREENS) $(s).hidden = s !== shown; };
  shown = id; remember(); cancelAnimationFrame(curtain); $('curtain').hidden = true;
  if (first || calm.matches) swap();
  else {
    // цветные круги закрывают старый экран, последний круг того же цвета, что и новый
    const c = $('curtain'), k = Math.min(1.5, devicePixelRatio || 1), far = Math.hypot(Math.max(x, innerWidth - x), Math.max(y, innerHeight - y)), g = c.getContext('2d');
    c.width = innerWidth * k; c.height = innerHeight * k; c.hidden = false;
    const rings = ['#ffb5de', id === 'wait' ? '#2c3cff' : '#c9f53a', GROUND[id]];
    let from = 0;
    const step = t => {
      from = from || t;
      const p = (t - from) / 620;
      rings.forEach((color, i) => { const r = Math.min(1, Math.max(0, p * 1.4 - i * .2)); g.fillStyle = color; g.beginPath(); g.arc(x * k, y * k, far * k * r * r * (3 - 2 * r), 0, 7); g.fill(); });
      if (p < 1) curtain = requestAnimationFrame(step); else { swap(); c.hidden = true; if (shown === 'show') rest(); }
    };
    curtain = requestAnimationFrame(step);
  }
  if (at('6.1')) {
    tg.setHeaderColor(GROUND[id]); tg.setBackgroundColor(GROUND[id]);
    if (id === 'show') tg.BackButton.show(); else tg.BackButton.hide();
  }
}
function note(text) {
  $('note').textContent = text; $('note').hidden = false;
  clearTimeout(timer); timer = setTimeout(() => { $('note').hidden = true; }, 5000);
}
function fail(text, join) {
  if (text) buzz(join ? 'medium' : 'oops');
  $('err').textContent = text; $('join').hidden = !join; $('msg').hidden = !text;
}

// --- сборка ---
async function make() {
  const text = $('text').value.trim();
  if (!text || making) return;
  making = true; memory.set(text); fail(''); $('text').blur(); buzz('medium');
  const slow = setTimeout(() => open('wait'), 250);          // быстрый ответ показываем сразу, без экрана ожидания
  const lines = ['Смотрю твои катки', 'Считаю победы и сливы', 'Ищу лучшую игру года', 'Придумываю тебе типаж', 'Рисую экраны']; let i = 0;
  $('step').textContent = lines[0];
  steps = setInterval(() => {
    if (i === lines.length - 1) return;
    $('step').textContent = lines[++i]; $('step').classList.remove('new'); void $('step').offsetWidth; $('step').classList.add('new'); buzz('soft');
  }, 2600);
  try {
    const r = await post('/make', { text, year: $('year').value });
    if (r.status === 403) { clearTimeout(slow); open('home'); return fail(`Открой приложение через бота @${recap.bot}. Если уже там, закрой и открой ещё раз.`); }
    if (!r.ok) throw new Error(r.status);
    const got = await r.json();
    if (got.error) { clearTimeout(slow); open('home'); return fail(got.join ? `Остался один шаг: подпишись на ${recap.channel}, там крутые никнеймы. Потом нажми «Готово».` : got.error, got.join); }
    recap.token = got.token; recap.count = got.count;
    await Promise.race([load(1), new Promise(ok => setTimeout(ok, 4000))]);
    clearTimeout(slow); start(); buzz('done');
  } catch { clearTimeout(slow); open('home'); fail('Связь пропала. Попробуй ещё раз.'); } finally { making = false; clearTimeout(slow); clearInterval(steps); }
}

// --- просмотр ---
// Стоящий экран это обычная картинка. Движение целиком рисуется на холсте поверх неё: так телефону намного легче, чем двигать и вырезать слои страницы.
const photos = new Map(), tiles = new Map(), grounds = new Map();
const around = n => (n - 1 + recap.count) % recap.count + 1;
const clamp = v => Math.min(1, Math.max(0, v)), ease = v => v * v * (3 - 2 * v);
const INK = '#150b14', COLORS = { '#ff4a2b': [255, 74, 43], '#c9f53a': [201, 245, 58], '#ffb5de': [255, 181, 222], '#2c3cff': [44, 60, 255], '#fff3dc': [255, 243, 220] };
let move, queue = 0, detail = Math.min(2, devicePixelRatio || 1), box = { x: 0, y: 0, w: 1, h: 1 };

function photo(n) {
  const url = view(n);
  if (!photos.has(url)) { const img = new Image(); img.decoding = 'async'; img.src = url; photos.set(url, img); }
  return photos.get(url);
}
async function load(n) {
  const img = photo(n);
  try { await img.decode(); return true; } catch { photos.delete(view(n)); return false; }
}
// Уменьшенные копии соседних экранов готовим заранее, пока ничего не движется
async function tile(n) {
  const key = view(n), had = tiles.get(key);
  if (box.w < 50 || (had && had.width === Math.round(box.w * detail))) return;
  if (!await load(n) || move || view(n) !== key) return;
  const img = photo(n), c = document.createElement('canvas');
  c.width = Math.round(box.w * detail); c.height = Math.round(box.h * detail);
  const pen = c.getContext('2d'); pen.imageSmoothingQuality = 'high'; pen.drawImage(img, 0, 0, c.width, c.height); tiles.set(key, c);
  if (!grounds.has(key)) {          // цвет фона, чтобы полосы перехода с ним не сливались
    const d = document.createElement('canvas'); d.width = d.height = 1;
    const g = d.getContext('2d', { willReadFrequently: true }); g.drawImage(img, 8, 8, 4, 4, 0, 0, 1, 1); grounds.set(key, [...g.getImageData(0, 0, 1, 1).data]);
  }
}
let turn = 0;
async function prepare() {
  const mine = ++turn, near = [now, around(now + 1), around(now - 1), around(now + 2)];
  for (const [key, c] of tiles) if (!near.some(n => view(n) === key)) { c.width = c.height = 0; tiles.delete(key); }
  for (const n of near) { if (mine !== turn || move) return; await tile(n); }
  for (let n = 1; n <= recap.count; n++) photo(n);          // остальные просто скачиваем
}
function measure() {
  const v = $('view').getBoundingClientRect(), w = Math.floor(Math.min(v.width, v.height * .5625)), h = Math.round(w / .5625), side = v.left;
  if (v.width < 50 || v.height < 100) return;
  // холст шире экрана рекапа: карточке нужно место, чтобы улететь. Всё в целых пикселях, иначе картинка дёрнется, когда холст уберём
  const left = Math.round((v.width - w) / 2), top = Math.round((v.height - h) / 2), tall = Math.ceil(v.height) + 20;
  box = { x: side + left, y: 10 + top, w, h, top: v.top + top };
  $('deck').style.cssText = `inset:auto;margin:0;left:${left}px;top:${top}px;width:${w}px;height:${h}px`;
  const c = $('play'), W = Math.round(innerWidth * detail), H = Math.round(tall * detail);
  c.style.cssText = `left:${-side}px;top:-10px;width:${innerWidth}px;height:${tall}px`;
  if (c.width !== W || c.height !== H) { c.width = W; c.height = H; }
}
function still() {
  const img = new Image();
  img.src = view(now); img.alt = `Экран ${now} из ${recap.count}`; img.id = 'screen'; img.draggable = false;
  img.style.opacity = move ? 0 : 1; $('deck').replaceChildren(img);
  [...$('bar').children].forEach((b, i) => b.classList.toggle('on', i < now));
  return img;
}
function start(from = 1) {
  if (move) { cancelAnimationFrame(move.frame); move = null; }
  queue = 0; $('play').hidden = true;
  $('bar').replaceChildren(...Array.from({ length: recap.count }, () => document.createElement('i')));
  now = Math.min(Math.max(1, from || 1), recap.count); still();
  $('show').classList.remove('in'); void $('show').offsetWidth; $('show').classList.add('in');
  open('show'); rest();
}
// Экран остановился: показываем кнопку канала, если она здесь есть, и готовим соседей
function rest() {
  $('channel').hidden = !(recap.channel && now === recap.count);
  remember(); setTimeout(() => { if (!move) { measure(); prepare(); } }, 60);
}

// --- переходы ---
// Следующий экран открывается фигурой, а перед ним той же фигурой пробегают цвета. t от 0 (закрыто) до 1 (открыто).
// w и h это размер экрана, x и y место касания, side: 1 вперёд, -1 назад (фигура зеркалится).
function poly(g, pts, m) { pts.forEach(([a, b], i) => { const x = m.side < 0 ? m.w - a : a; if (i) g.lineTo(x, b); else g.moveTo(x, b); }); g.closePath(); }
function rounded(g, x, y, w, h, r) {
  r = Math.max(0, Math.min(r, w / 2, h / 2));
  g.moveTo(x + r, y); g.arcTo(x + w, y, x + w, y + h, r); g.arcTo(x + w, y + h, x, y + h, r); g.arcTo(x, y + h, x, y, r); g.arcTo(x, y, x + w, y, r); g.closePath();
}
const reach = m => Math.hypot(Math.max(m.x, m.w - m.x), Math.max(m.y, m.h - m.y));
const shapes = {
  star(g, t, m) {
    const R = reach(m) / .55 * t, pts = [];
    for (let i = 0; i < 24; i++) { const a = i * Math.PI / 12 + t * 1.2 * m.side, r = i % 2 ? R * .56 : R; pts.push([m.x + r * Math.cos(a), m.y + r * Math.sin(a)]); }
    poly(g, pts, { ...m, side: 1 });
  },
  bars(g, t, m) {
    const late = [.32, .08, .5, 0, .4, .18], pts = [[0, m.h]];
    late.forEach((d, k) => { const y = m.h * (1 - ease(clamp(t * 1.5 - d))); pts.push([k * m.w / 6, y], [(k + 1) * m.w / 6, y]); });
    poly(g, [...pts, [m.w, m.h]], m);
  },
  rings(g, t, m) { g.arc(m.x, m.y, reach(m) * t, 0, 7); },
  slash(g, t, m) { const s = m.w * .55, e = (m.w + s) * (1 - t) - s; poly(g, [[e + s, 0], [m.w + s, 0], [m.w + s, m.h], [e, m.h]], m); },
  wave(g, t, m) {
    const pts = [], swell = m.h * .09 * Math.sin(Math.PI * t), base = m.h * (1 - t);
    for (let k = 0; k <= 24; k++) pts.push([k * m.w / 24, base + swell * Math.sin(k / 24 * Math.PI * 3 + t * 5)]);
    poly(g, [...pts, [m.w, m.h], [0, m.h]], m);
  },
  tunnel(g, t, m) { rounded(g, (1 - t) * m.w / 2, (1 - t) * m.h / 2, m.w * t, m.h * t, 60 * (1 - t) * Math.min(1, t * 6)); },
  stairs(g, t, m) {
    const pts = [[m.w, 0]];
    for (let k = 0; k < 7; k++) { const x = m.w * (1 - ease(clamp(t * 1.6 - k * .1))); pts.push([x, k * m.h / 7], [x, (k + 1) * m.h / 7]); }
    poly(g, [...pts, [m.w, m.h]], m);
  },
  split(g, t, m) {
    const tilt = m.h * .12 * (1 - t), gap = m.h * .62 * t, c = m.h / 2;
    poly(g, [[0, c - gap + tilt], [m.w, c - gap - tilt], [m.w, c + gap - tilt], [0, c + gap + tilt]], m);
  },
  blinds(g, t, m) {
    const s = m.w / 5;
    for (let k = 0; k < 5; k++) { const o = s * ease(clamp(t * 1.35 - k * .08)) + .6; if (o > .7) poly(g, [[(k + 1) * s, 0], [(k + 1) * s, m.h], [(k + 1) * s - o, m.h], [(k + 1) * s - o, 0]], m); }
  },
};
// Какой переход между какими экранами. deck это карточки, остальное фигуры
const ORDER = ['star', 'bars', 'slash', 'rings', 'deck', 'tunnel', 'wave', 'split', 'stairs', 'blinds'];

function colors(a, b, from) {
  const near = (c, n) => { const g = grounds.get(view(n)); return g && Math.hypot(...c.map((v, i) => v - g[i])) < 70; };
  const all = Object.keys(COLORS), turned = [...all.slice(from % 5), ...all.slice(0, from % 5)];
  return turned.filter(k => !near(COLORS[k], a) && !near(COLORS[k], b)).slice(0, 3);
}
// Рисует экран n в текущем месте холста, zoom вокруг середины
function put(g, n, zoom) {
  const c = tiles.get(view(n)), img = c || photo(n), { w, h } = box, W = w * zoom, H = h * zoom;
  if (c || (img.complete && img.naturalWidth)) g.drawImage(img, (w - W) / 2, (h - H) / 2, W, H);
  else { const p = grounds.get(view(n)); g.fillStyle = p ? `rgb(${p.slice(0, 3)})` : '#33202f'; g.fillRect(0, 0, w, h); }
}
function begin(dir, spot) {
  const to = around(now + dir), edge = dir > 0 ? now : to, kind = ORDER[(edge - 1) % ORDER.length], c = $('play');
  measure();
  const m = { w: box.w, h: box.h, side: dir, x: spot ? clamp((spot[0] - box.x) / box.w) * box.w : box.w / 2, y: spot ? clamp((spot[1] - box.top) / box.h) * box.h : box.h * .55 };
  move = { dir, p: 0, v: 0, from: now, to, frame: 0, goal: null, kind, m, g: c.getContext('2d'), colors: colors(now, to, edge), times: [] };
  $('channel').hidden = true;
  if (!calm.matches) { paint(); c.hidden = false; $('screen').style.opacity = 0; }
}
function paint() {
  const { g, dir, p, from, to, kind, m } = move, { x, y, w, h } = box;
  g.setTransform(1, 0, 0, 1, 0, 0); g.clearRect(0, 0, g.canvas.width, g.canvas.height);
  g.setTransform(detail, 0, 0, detail, x * detail, y * detail);
  if (kind === 'deck') {
    // вперёд верхняя карточка улетает влево и открывает следующую, назад предыдущая возвращается сверху
    const out = dir > 0 ? p : 1 - p, fly = dir > 0 ? from : to, under = dir > 0 ? to : from, s = .88 + .12 * out;
    const face = (n, dim) => { g.beginPath(); rounded(g, 0, 0, w, h, 18); g.clip(); put(g, n, 1); if (dim > 0) { g.globalAlpha = dim; g.fillStyle = INK; g.fillRect(0, 0, w, h); g.globalAlpha = 1; } };
    g.save(); g.translate(w / 2, h * .9); g.scale(s, s); g.translate(-w / 2, -h * .9); face(under, .7 * clamp(1 - out)); g.restore();
    g.save(); g.translate(w / 2 - 1.25 * w * out, h * .9); g.rotate(-.17 * out); g.translate(-w / 2, -h * .9); face(fly, 0); g.restore();
    return;
  }
  const lag = .13, span = 1 - lag * move.colors.length, q = clamp(p * 1.04), at = k => clamp((q - lag * k) / span), t = at(move.colors.length);
  g.save(); g.beginPath(); rounded(g, 0, 0, w, h, 18); g.clip();
  put(g, from, 1 + .08 * clamp(p));
  move.colors.forEach((c, k) => { if (at(k) > 0) { g.beginPath(); shapes[kind](g, at(k), m); g.fillStyle = c; g.fill(); } });
  if (t > 0) { g.beginPath(); shapes[kind](g, t, m); g.clip(); put(g, to, 1.18 - .18 * ease(t)); }          // новый экран чуть отъезжает на место
  g.restore();
}
function end() {
  cancelAnimationFrame(move.frame);
  // если телефон не успевает, дальше рисуем чуть грубее
  const slow = move.times.sort((a, b) => a - b)[Math.floor(move.times.length * .7)];
  if (slow > 24 && detail > 1) { detail = Math.max(1, detail - .5); }
  move = null;
  if (queue) { const dir = Math.sign(queue); queue -= dir; begin(dir); return settle(1); }
  // холст убираем, только когда картинка под ним готова, иначе мигнёт
  const img = $('screen'), mine = now, done = () => { if (move || mine !== now) return; img.style.opacity = 1; requestAnimationFrame(() => requestAnimationFrame(() => { if (!move) { $('play').hidden = true; rest(); } })); };
  img.decode().then(done, done);
}
function settle(goal) {
  move.goal = goal;
  if (goal) { now = move.to; buzz('tick'); still(); }
  if (calm.matches) return end();
  const [pull, brake] = move.kind === 'deck' ? [230, 30] : [105, 20.5];
  let last = 0;
  const step = t => {
    if (last) {
      move.times.push(t - last);
      // пружина: чем быстрее махнули, тем быстрее откроется. Если уже нажали дальше, торопимся
      const hurry = queue ? 1.6 + .6 * Math.abs(queue) : 1;
      for (let dt = Math.min(.034, (t - last) / 1000) * Math.min(6, hurry); dt > 0; dt -= .004) { const h = Math.min(.004, dt); move.v += (pull * (goal - move.p) - brake * move.v) * h; move.p += move.v * h; }
      if (Math.abs(goal - move.p) < .004 && Math.abs(move.v) < .08) { move.p = goal; paint(); return end(); }
      paint();
    }
    last = t; move.frame = requestAnimationFrame(step);
  };
  move.frame = requestAnimationFrame(step);
}
const chosen = () => around(now + queue);          // если листают быстро, это экран, до которого уже донажимали
function finish() { queue = 0; if (move && move.goal !== null) end(); }
function go(dir, spot) {
  if (move) { if (move.goal !== null) queue = Math.max(-20, Math.min(20, queue + dir)); return; }
  begin(dir, spot); settle(1);
}

let grab = null;
const tap = dir => { if (!dragged) go(dir, touch); };        // конец перетаскивания нажатием не считаем
$('view').addEventListener('pointerdown', e => { dragged = false; if (e.isPrimary && e.button === 0) grab = { x: e.clientX, at: e.clientX, t: e.timeStamp, speed: 0, on: false }; });
$('view').addEventListener('pointermove', e => {
  if (!grab || !e.isPrimary) return;
  if (!e.buttons) return release(e);
  const dx = e.clientX - grab.x, dt = e.timeStamp - grab.t;
  if (!grab.on) {
    if (Math.abs(dx) < 8) return;
    finish(); grab.on = true; $('view').setPointerCapture(e.pointerId);        // после этого касание уже не считается нажатием
  }
  if (dt > 0) { grab.speed = .6 * (e.clientX - grab.at) / dt + .4 * grab.speed; grab.at = e.clientX; grab.t = e.timeStamp; }
  const dir = dx < 0 ? 1 : -1;
  if (move && move.dir !== dir) { move.goal = 0; end(); }
  if (!move) begin(dir);
  move.p = Math.min(1, Math.abs(dx) / box.w); if (!calm.matches) paint();
});
function release(e) {
  if (!grab || !e.isPrimary) return;
  const { on, speed, t } = grab; grab = null;
  if (!on || !move) return;
  dragged = true;
  const push = e.timeStamp - t > 90 ? 0 : -speed * move.dir;                   // px в мс, вперёд по ходу движения
  move.v = push * 1000 / box.w;
  settle(e.type !== 'pointercancel' && (push > .35 || (move.p > .3 && push > -.2)) ? 1 : 0);
}
$('view').addEventListener('pointerup', release);
$('view').addEventListener('pointercancel', release);

function story() {
  buzz('medium');
  // На компьютере редактора историй нет
  if (!at('7.8') || !['ios', 'android', 'android_x'].includes(tg.platform)) return note('Истории выкладываются с телефона. Здесь можно отправить экран другу.');
  const more = { text: recap.call }, user = (tg.initDataUnsafe || {}).user || {};
  if (user.is_premium) more.widget_link = { url: `https://t.me/${recap.bot}`, name: 'Сделать свой рекап' };   // ссылки в историях только у Premium
  try { tg.shareToStory(location.origin + src(chosen()), more); } catch { note('История не открылась. Обнови Telegram и попробуй ещё раз.'); }
}
function channel() { const url = `https://t.me/${recap.channel.slice(1)}`; if (tg) tg.openTelegramLink(url); else location.href = url; }
let plain = false;                                                             // картинка не ушла: следующее нажатие отправит ссылку
function unsent(e) {
  if (!e || e.error === 'USER_DECLINED') return;                               // человек сам закрыл окно
  plain = true; note('Telegram не отправил картинку. Нажми «Отправить другу» ещё раз, уйдёт ссылка на бота.');
  post('/share', { token: recap.token, n: chosen(), error: e.error, platform: tg.platform }).catch(() => {});
}
async function friend() {
  buzz('medium');
  if (!tg) return note('Открой рекап через бота.');
  if (!at('8.0') || plain) { plain = false; return tg.openTelegramLink(recap.link); }
  $('friend').disabled = true;
  try {
    const r = await post('/share', { token: recap.token, n: chosen() });
    if (!r.ok) throw new Error(r.status);
    tg.shareMessage((await r.json()).id);
  } catch { tg.openTelegramLink(recap.link); } finally { $('friend').disabled = false; }
}

// --- запуск ---
// Адрес помнит рекап и экран: если телефон выгрузит свёрнутое приложение, оно откроется на том же месте
function remember() {
  try { history.replaceState(null, '', shown === 'show' ? `/app?c=${recap.token}&i=${now}${location.hash}` : `/app${location.hash}`); } catch { /* не страшно */ }
}
fit();
addEventListener('resize', back); addEventListener('focus', back); addEventListener('pageshow', back); document.addEventListener('visibilitychange', back);
if (tg && tg.onEvent) { tg.onEvent('viewportChanged', back); tg.onEvent('activated', back); tg.onEvent('shareMessageFailed', unsent); }
if (tg) {
  tg.ready(); tg.expand();
  if (at('7.7')) tg.disableVerticalSwipes();
  if (at('6.1')) tg.BackButton.onClick(() => { buzz('light'); open('home'); });
}
$('text').value = memory.get();
$('year').append(...recap.years.map(y => new Option(y, y, false, y === recap.year)));
$('form').onsubmit = e => { e.preventDefault(); make(); };
$('done').onclick = make;
$('year').onchange = () => buzz('tick');
$('sub').onclick = () => { buzz('light'); asked = Date.now(); channel(); };
$('channel').onclick = () => { if (!dragged) { buzz('light'); channel(); } };
$('channel').textContent = recap.channel; $('channel').style.setProperty('--fs', String(Math.min(48, Math.floor(520 / Math.max(1, recap.channel.length)))));
$('prev').onclick = () => tap(-1); $('next').onclick = () => tap(1);
$('story').onclick = story; $('friend').onclick = friend;
addEventListener('keydown', e => { if ($('show').hidden) return; if (e.key === 'ArrowLeft') go(-1); if (e.key === 'ArrowRight') go(1); });
if (recap.count) start(parseInt(new URLSearchParams(location.search).get('i'))); else { open('home'); if (recap.asked) fail('Этот рекап уже удалён. Собери его ещё раз.'); }
