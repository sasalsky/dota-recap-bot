const $ = id => document.getElementById(id), tg = window.Telegram && window.Telegram.WebApp;
const recap = JSON.parse(document.body.dataset.recap);
let now = 1, timer, steps;
const at = v => !!(tg && tg.isVersionAtLeast(v)), src = n => `/i/${recap.token}/${n}.jpg`;
const memory = { get: () => { try { return localStorage.getItem('player') || ''; } catch { return ''; } }, set: v => { try { localStorage.setItem('player', v); } catch { /* без памяти тоже работает */ } } };

function post(path, data) {
  return fetch(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ init: tg ? tg.initData : '', ...data }) });
}
function open(id) {
  for (const s of ['home', 'wait', 'show']) $(s).hidden = s !== id;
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
function fail(text, join) { $('err').textContent = text; $('join').hidden = !join; $('msg').hidden = !text; }

// --- сборка ---
async function make() {
  const text = $('text').value.trim();
  if (!text) return;
  memory.set(text); fail(''); $('text').blur(); open('wait');
  const lines = ['Смотрю твои катки', 'Считаю победы и сливы', 'Ищу лучшую игру года', 'Придумываю тебе типаж', 'Рисую экраны']; let i = 0;
  $('step').textContent = lines[0];
  steps = setInterval(() => { $('step').textContent = lines[i = Math.min(i + 1, lines.length - 1)]; }, 2600);
  try {
    const r = await post('/make', { text, year: $('year').value });
    if (r.status === 403) { open('home'); return fail(`Открой приложение через бота @${recap.bot}. Если уже там, закрой и открой ещё раз.`); }
    if (!r.ok) throw new Error(r.status);
    const got = await r.json();
    if (got.error) { open('home'); return fail(got.join ? `Остался один шаг: подпишись на ${recap.channel}, там крутые никнеймы. Потом нажми «Готово».` : got.error, got.join); }
    recap.token = got.token; recap.count = got.count; start();
  } catch { open('home'); fail('Связь пропала. Попробуй ещё раз.'); } finally { clearInterval(steps); }
}

// --- просмотр ---
function start() {
  $('bar').replaceChildren(...Array.from({ length: recap.count }, () => document.createElement('i')));
  open('show'); show(1);
}
function show(n) {
  now = (n - 1 + recap.count) % recap.count + 1;
  $('screen').src = src(now); $('screen').alt = `Экран ${now} из ${recap.count}`;
  [...$('bar').children].forEach((b, i) => b.classList.toggle('on', i < now));
  new Image().src = src(now % recap.count + 1);
}
function story() {
  // На компьютере редактора историй нет
  if (!at('7.8') || !['ios', 'android', 'android_x'].includes(tg.platform)) return note('Истории выкладываются с телефона. Здесь можно отправить экран другу.');
  const more = { text: recap.call }, user = (tg.initDataUnsafe || {}).user || {};
  if (user.is_premium) more.widget_link = { url: `https://t.me/${recap.bot}`, name: 'Сделать свой рекап' };   // ссылки в историях только у Premium
  try { tg.shareToStory(location.origin + src(now), more); } catch { note('История не открылась. Обнови Telegram и попробуй ещё раз.'); }
}
async function friend() {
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
if (tg) {
  tg.ready(); tg.expand();
  if (at('7.7')) tg.disableVerticalSwipes();
  if (at('6.1')) tg.BackButton.onClick(() => open('home'));
}
$('text').value = memory.get();
$('year').append(...recap.years.map(y => new Option(y, y, false, y === recap.year)));
$('form').onsubmit = e => { e.preventDefault(); make(); };
$('done').onclick = make;
$('sub').onclick = () => { const url = `https://t.me/${recap.channel.slice(1)}`; if (tg) tg.openTelegramLink(url); else location.href = url; };
$('prev').onclick = () => show(now - 1); $('next').onclick = () => show(now + 1);
$('story').onclick = story; $('friend').onclick = friend;
addEventListener('keydown', e => { if ($('show').hidden) return; if (e.key === 'ArrowLeft') show(now - 1); if (e.key === 'ArrowRight') show(now + 1); });
let x = 0;
$('view').addEventListener('touchstart', e => { x = e.touches[0].clientX; }, { passive: true });
$('view').addEventListener('touchend', e => { const d = e.changedTouches[0].clientX - x; if (Math.abs(d) > 40) { e.preventDefault(); show(now + (d < 0 ? 1 : -1)); } });
if (recap.count) start(); else { open('home'); if (recap.asked) fail('Этот рекап уже удалён. Собери его ещё раз.'); }
