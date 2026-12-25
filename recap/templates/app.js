const $ = id => document.getElementById(id), tg = window.Telegram && window.Telegram.WebApp;
const recap = JSON.parse(document.body.dataset.recap);
let now = 1, timer, steps, making = false, dragged = false;
const at = v => !!(tg && tg.isVersionAtLeast(v)), src = n => `/i/${recap.token}/${n}.jpg`;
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
  if (asked && Date.now() - asked > 1500 && innerHeight >= 240) { asked = 0; if (shown === 'home' && !$('join').hidden) make(); }
}
const calm = matchMedia('(prefers-reduced-motion: reduce)');
let shown = '', touch = [innerWidth / 2, innerHeight / 2];
addEventListener('pointerdown', e => { touch = [e.clientX, e.clientY]; document.body.classList.remove('keys'); }, true);
addEventListener('keydown', e => { if (e.key === 'Tab') document.body.classList.add('keys'); dragged = false; });

function open(id) {
  if (id === shown) return;
  // новый экран раскрывается кругом из места, где коснулись
  const next = $(id), first = !shown, [x, y] = id === 'show' && shown === 'wait' ? [innerWidth / 2, innerHeight / 2] : touch;
  const settle = () => { if (shown === id) for (const s of ['home', 'wait', 'show']) { $(s).hidden = s !== shown; $(s).style.zIndex = ''; } };
  shown = id; remember(); next.hidden = false;
  for (const s of ['home', 'wait', 'show']) $(s).style.zIndex = s === id ? 2 : 1;
  if (first || calm.matches) settle();
  else {
    const far = Math.hypot(Math.max(x, innerWidth - x), Math.max(y, innerHeight - y));
    const spread = (el, wait, done) => {
      el.animate({ clipPath: [`circle(0px at ${x}px ${y}px)`, `circle(${far}px at ${x}px ${y}px)`] }, { duration: 520, delay: wait, fill: 'backwards', easing: 'cubic-bezier(.65,0,.2,1)' }).onfinish = done;
    };
    // впереди бегут два цветных кольца
    ['#ffb5de', id === 'wait' ? '#2c3cff' : '#ff4a2b'].forEach((c, k) => {
      const ring = document.createElement('div');
      ring.style.cssText = `position:fixed;inset:0;z-index:1;background:${c}`; document.body.append(ring);
      spread(ring, k * 90, () => setTimeout(() => ring.remove(), 200));
    });
    spread(next, 180, settle);
  }
  if (at('6.1')) {
    const color = { home: '#ff4a2b', wait: '#c9f53a', show: '#150b14' }[id];
    tg.setHeaderColor(color); tg.setBackgroundColor(color);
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
const ready = new Map();
function load(n) {
  const url = src(n);
  if (!ready.has(url)) { const img = new Image(); img.src = url; ready.set(url, img.decode().then(() => ground(n, img)).catch(() => { ready.delete(url); })); }
  return ready.get(url);
}
const around = n => (n - 1 + recap.count) % recap.count + 1;
let top1, move;                    // верхняя карточка и текущее движение: {dir, p, v, other, frame, goal}

function start(from = 1) {
  if (move) { cancelAnimationFrame(move.frame); move = null; }
  $('bar').replaceChildren(...Array.from({ length: recap.count }, () => document.createElement('i')));
  now = Math.min(Math.max(1, from || 1), recap.count); top1 = card(now); $('deck').replaceChildren(top1); mark(top1);
  $('show').classList.remove('in'); void $('show').offsetWidth; $('show').classList.add('in');
  open('show');
  (async () => { const mine = recap.token; for (let n = 1; n <= recap.count && mine === recap.token; n++) await load(n); })();
}
function card(n) {
  const c = document.createElement('div'), img = new Image();
  c.className = 'card'; img.src = src(n); img.alt = `Экран ${n} из ${recap.count}`; img.draggable = false;
  c.append(img);
  return c;
}
function mark(c) {
  const old = $('screen');
  if (old) old.removeAttribute('id');
  c.firstChild.id = 'screen';
  [...$('bar').children].forEach((b, i) => b.classList.toggle('on', i < now));
}
// --- переходы ---
// Следующий экран открывается фигурой, а перед ним той же фигурой пробегают три цвета. t от 0 (закрыто) до 1 (открыто).
// w и h это размер экрана, x и y место касания, side: 1 вперёд, -1 назад (фигура зеркалится).
const clamp = v => Math.min(1, Math.max(0, v)), ease = v => v * v * (3 - 2 * v);
const poly = (pts, m) => `polygon(${pts.map(([a, b]) => `${(m.side < 0 ? m.w - a : a).toFixed(1)}px ${b.toFixed(1)}px`).join(',')})`;
const reach = m => Math.hypot(Math.max(m.x, m.w - m.x), Math.max(m.y, m.h - m.y));
const shapes = {
  star(t, m) {
    const R = reach(m) / .55 * t, pts = [];
    for (let i = 0; i < 24; i++) { const a = i * Math.PI / 12 + t * 1.4 * m.side, r = i % 2 ? R * .56 : R; pts.push([m.x + r * Math.cos(a), m.y + r * Math.sin(a)]); }
    return poly(pts, { ...m, side: 1 });
  },
  bars(t, m) {
    const late = [.32, .08, .5, 0, .4, .18], pts = [[0, m.h]];
    late.forEach((d, k) => { const y = m.h * (1 - ease(clamp(t * 1.5 - d))); pts.push([k * m.w / 6, y], [(k + 1) * m.w / 6, y]); });
    return poly([...pts, [m.w, m.h]], m);
  },
  rings: (t, m) => `circle(${(reach(m) * t).toFixed(1)}px at ${m.x.toFixed(1)}px ${m.y.toFixed(1)}px)`,
  slash(t, m) { const s = m.w * .55, e = (m.w + s) * (1 - t) - s; return poly([[e + s, 0], [m.w + s, 0], [m.w + s, m.h], [e, m.h]], m); },
  wave(t, m) {
    const pts = [], swell = m.h * .09 * Math.sin(Math.PI * t), base = m.h * (1 - t);
    for (let k = 0; k <= 24; k++) pts.push([k * m.w / 24, base + swell * Math.sin(k / 24 * Math.PI * 3 + t * 7)]);
    return poly([...pts, [m.w, m.h], [0, m.h]], m);
  },
  tunnel: (t, m) => `inset(${((1 - t) * m.h / 2).toFixed(1)}px ${((1 - t) * m.w / 2).toFixed(1)}px round ${(18 + 60 * (1 - t)).toFixed(1)}px)`,
  stairs(t, m) {
    const pts = [[m.w, 0]];
    for (let k = 0; k < 7; k++) { const x = m.w * (1 - ease(clamp(t * 1.6 - k * .1))); pts.push([x, k * m.h / 7], [x, (k + 1) * m.h / 7]); }
    return poly([...pts, [m.w, m.h]], m);
  },
  split(t, m) {
    const tilt = m.h * .12 * (1 - t), gap = (m.h / 2 + m.h * .12) * t, c = m.h / 2;
    return poly([[0, c - gap + tilt], [m.w, c - gap - tilt], [m.w, c + gap - tilt], [0, c + gap + tilt]], m);
  },
  blinds(t, m) {
    const pts = [], n = 5, s = m.w / n;
    for (let k = 0; k < n; k++) { const x = (k + 1) * s, o = s * ease(clamp(t * 1.35 - k * .08)) + (t >= 1 ? 1 : 0); pts.push([x, m.h], [x - o, m.h], [x - o, 0], [x, 0], [x, m.h]); }
    return poly(pts, m);
  },
};
// Какой переход между какими экранами. deck это карточки, остальное фигуры
const ORDER = ['star', 'bars', 'slash', 'rings', 'deck', 'tunnel', 'wave', 'split', 'stairs', 'blinds'];
const PAINT = { '#ff4a2b': [255, 74, 43], '#c9f53a': [201, 245, 58], '#ffb5de': [255, 181, 222], '#2c3cff': [44, 60, 255], '#fff3dc': [255, 243, 220] };
const grounds = new Map();
function ground(n, img) {          // цвет фона экрана, чтобы полоски перехода с ним не сливались
  try { const c = document.createElement('canvas'); c.width = c.height = 1; const g = c.getContext('2d'); g.drawImage(img, 8, 8, 4, 4, 0, 0, 1, 1); grounds.set(src(n), [...g.getImageData(0, 0, 1, 1).data]); } catch { /* тогда любые цвета */ }
}
function colors(a, b, from) {
  const near = (c, n) => { const g = grounds.get(src(n)); return g && Math.hypot(...c.map((v, i) => v - g[i])) < 70; };
  const all = Object.keys(PAINT), turned = [...all.slice(from % 5), ...all.slice(0, from % 5)];
  return turned.filter(k => !near(PAINT[k], a) && !near(PAINT[k], b)).slice(0, 3);
}

function begin(dir, spot) {
  const to = around(now + dir), other = card(to), edge = dir > 0 ? now : to, kind = ORDER[(edge - 1) % ORDER.length], box = $('deck');
  move = { dir, p: 0, v: 0, other, frame: 0, goal: null, kind, layers: [] };
  if (kind === 'deck') { if (dir > 0) box.prepend(other); else box.append(other); } else {
    const r = box.getBoundingClientRect();
    move.m = { w: r.width, h: r.height, side: dir, x: spot ? spot[0] - r.left : r.width / 2, y: spot ? spot[1] - r.top : r.height * .55 };
    move.layers = colors(now, to, edge).map(c => { const d = document.createElement('div'); d.className = 'card'; d.style.background = c; return d; });
    box.append(...move.layers, other);
  }
  paint();
}
function paint() {
  const { dir, p, other, kind, layers, m } = move;
  if (kind === 'deck') {
    // вперёд верхняя карточка улетает влево и открывает следующую, назад предыдущая возвращается сверху
    const fly = dir > 0 ? top1 : other, under = dir > 0 ? other : top1, out = dir > 0 ? p : 1 - p;
    fly.style.transform = `translate3d(${-118 * out}%,0,0) rotate(${-10 * out}deg)`;
    under.style.transform = `scale(${.88 + .12 * out})`;
    under.style.setProperty('--dim', String(.7 * Math.max(0, 1 - out)));
    return;
  }
  const lag = .13, all = [...layers, other], span = 1 - lag * (all.length - 1);
  all.forEach((c, k) => { c.style.clipPath = shapes[kind](clamp((p - lag * k) / span), m); });
  const t = clamp((p - lag * layers.length) / span);
  other.firstChild.style.transform = `scale(${1.22 - .22 * ease(t)})`;             // новый экран чуть отъезжает на место
  top1.firstChild.style.transform = `scale(${1 + .1 * clamp(p)})`;
}
function end() {
  cancelAnimationFrame(move.frame);
  const { goal, other, layers } = move, stay = goal ? other : top1, gone = goal ? top1 : other;
  gone.remove(); for (const c of layers) c.remove();
  stay.style.transform = stay.style.clipPath = stay.firstChild.style.transform = ''; stay.style.removeProperty('--dim');
  top1 = stay; move = null;
}
function settle(goal) {
  move.goal = goal;
  if (goal) { now = around(now + move.dir); buzz('tick'); mark(move.other); remember(); }
  if (calm.matches) return end();
  const [pull, brake] = move.kind === 'deck' ? [260, 30] : [90, 18.5];              // фигуры раскрываются медленнее, чтобы их было видно
  let last = performance.now();
  const step = t => {
    // пружина: чем быстрее махнули, тем быстрее откроется
    for (let dt = Math.min(.05, (t - last) / 1000); dt > 0; dt -= .004) { const h = Math.min(.004, dt); move.v += (pull * (goal - move.p) - brake * move.v) * h; move.p += move.v * h; }
    last = t;
    if (Math.abs(goal - move.p) < .003 && Math.abs(move.v) < .06) return end();
    paint(); move.frame = requestAnimationFrame(step);
  };
  move.frame = requestAnimationFrame(step);
}
function finish() { if (move && move.goal !== null) end(); }
function go(dir, spot) {
  finish();
  if (move) return;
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
  move.p = Math.min(1, Math.abs(dx) / $('deck').offsetWidth); paint();
});
function release(e) {
  if (!grab || !e.isPrimary) return;
  const { on, speed, t } = grab; grab = null;
  if (!on || !move) return;
  dragged = true;
  const push = e.timeStamp - t > 90 ? 0 : -speed * move.dir;                   // px в мс, вперёд по ходу движения
  move.v = push * 1000 / $('deck').offsetWidth;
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
  try { tg.shareToStory(location.origin + src(now), more); } catch { note('История не открылась. Обнови Telegram и попробуй ещё раз.'); }
}
async function friend() {
  buzz('medium');
  if (!tg) return note('Открой рекап через бота.');
  if (!at('8.0')) return tg.openTelegramLink(recap.link);
  $('friend').disabled = true;
  try {
    const r = await post('/share', { token: recap.token, n: now });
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
if (tg && tg.onEvent) { tg.onEvent('viewportChanged', back); tg.onEvent('activated', back); }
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
$('sub').onclick = () => { buzz('light'); asked = Date.now(); const url = `https://t.me/${recap.channel.slice(1)}`; if (tg) tg.openTelegramLink(url); else location.href = url; };
$('prev').onclick = () => tap(-1); $('next').onclick = () => tap(1);
$('story').onclick = story; $('friend').onclick = friend;
addEventListener('keydown', e => { if ($('show').hidden) return; if (e.key === 'ArrowLeft') go(-1); if (e.key === 'ArrowRight') go(1); });
if (recap.count) start(parseInt(new URLSearchParams(location.search).get('i'))); else { open('home'); if (recap.asked) fail('Этот рекап уже удалён. Собери его ещё раз.'); }
