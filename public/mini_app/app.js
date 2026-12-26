/* ===== Yarashamiz Mini App — to'liq ilova ===== */
/* ===== Telegram SDK (yuklanmasa ham ilova ishlaydi) ===== */
const tg = (window.Telegram && window.Telegram.WebApp) || {
  initData: '', initDataUnsafe: {}, colorScheme: 'dark',
  ready() {}, expand() {}, close() {}, sendData() {},
  setHeaderColor() {}, setBackgroundColor() {},
  BackButton: { hide() {}, show() {} },
  HapticFeedback: { impactOccurred() {}, notificationOccurred() {} },
  openTelegramLink(u) { window.open(u, '_blank'); },
  openLink(u) { window.open(u, '_blank'); },
};
try { tg.ready(); tg.expand(); tg.BackButton.hide(); } catch (e) {}
try { tg.setHeaderColor('#2a0f3d'); tg.setBackgroundColor('#12061c'); } catch (e) {}

const $ = (id) => document.getElementById(id);
const P = new URLSearchParams(location.search);
const API_BASE = P.get('api') || location.origin;
const LETTER_ID = P.get('l') || '';
const CAPSULE_TOKEN = P.get('c') || '';
const fmtDate = (ts) => new Date(ts * 1000).toLocaleDateString(
  'uz', { day: '2-digit', month: '2-digit', year: 'numeric' });
const daysLeft = (ts) => Math.max(1, Math.ceil((ts * 1000 - Date.now()) / 86400000));
function mapErr(e) {
  return e === 'limit' ? 'Limit tugadi — premium oling 💎'
    : e === 'premium' ? 'Bu funksiya Premium uchun 💎'
      : e === 'no_pair' ? 'Avval juftingiz bilan yarashing ❤️'
        : e === 'already' ? 'Allaqachon ishlatilgan'
          : e === 'not_yours' ? 'Bu sizga tegishli emas'
            : e === 'text' ? 'Xat matnini yozing'
              : e === 'days' ? 'Sanani tanlang'
                : e === 'busy' ? 'Bir oz kutib, qayta urinib ko‘ring'
                  : 'Xatolik yuz berdi';
}

/* --- xat yuklamasi (havoladan) --- */
function decodePayload(d) {
  try { return JSON.parse(atob(d.replace(/-/g, '+').replace(/_/g, '/'))); }
  catch (e) { return null; }
}
const LETTER = decodePayload(P.get('d') || '');

let ME = null;

/* ================= API ================= */
async function api(action, extra) {
  try {
    /* timeout: sekin server bir bo'limni butun sahifani ushlab turmasin */
    const ac = (typeof AbortController !== 'undefined') ? new AbortController() : null;
    const to = ac ? setTimeout(() => ac.abort(), 12000) : null;
    const r = await fetch(API_BASE + '/api/app', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(Object.assign({ init: tg.initData, action }, extra || {})),
      signal: ac ? ac.signal : undefined,
    });
    if (to) clearTimeout(to);
    return await r.json();
  } catch (e) { return { ok: false, err: 'net' }; }
}

const h = (tag, cls, txt) => { const e = document.createElement(tag); if (cls) e.className = cls; if (txt != null) e.textContent = txt; return e; };
const haptic = (s) => { try { tg.HapticFeedback.impactOccurred(s || 'light'); } catch (e) {} };

let splashDone = false;
const SPLASH_START = Date.now();
const SPLASH_MIN = 1900;      // animatsiya ko'rinishi uchun minimal vaqt (ms)
function hideSplash() {
  if (splashDone) return;
  splashDone = true;
  const s = document.getElementById('splash');
  if (!s) return;
  const wait = Math.max(250, SPLASH_MIN - (Date.now() - SPLASH_START));
  setTimeout(() => {
    s.classList.add('hide');
    setTimeout(() => { if (s.parentNode) s.parentNode.removeChild(s); }, 700);
  }, wait);
}
setTimeout(hideSplash, 6000);   // zaxira: JS xato bo'lsa ham yopiladi

/* ================= XATOLAR ================= */
window.addEventListener('error', () => {
  try {
    const v = $('view');
    if (v && !v.querySelector('.card')) {
      v.innerHTML = '';
      const c = h('div', 'card');
      c.appendChild(h('h2', '', '⚠️ Xatolik'));
      c.appendChild(h('p', '', 'Ilovani qayta oching. Muammo davom etsa botga '
        + '/feedback yozing.'));
      const b = h('button', 'btn btn-main', '🔄 Qayta yuklash');
      b.onclick = () => location.reload();
      c.appendChild(b);
      v.appendChild(c);
    }
  } catch (e) { /* jim */ }
});

/* ================= AUTH / SOZLAMA ================= */
let BOT_NAME = null;
async function loadBot() {
  if (BOT_NAME !== null) return BOT_NAME;
  try {
    const r = await fetch(API_BASE + '/api/app');
    const j = await r.json();
    BOT_NAME = j.bot || '';
  } catch (e) { BOT_NAME = ''; }
  return BOT_NAME;
}

function authWhy(why) {
  switch (why) {
    case 'no_sdk': return 'Telegram skripti yuklanmadi. Internetni tekshiring yoki Telegramni yangilang, keyin qayta urinib ko‘ring.';
    case 'no_init': return 'Ilova Telegram’dan tashqarida ochilgan ko‘rinadi. Uni bot orqali qayta oching.';
    case 'no_token': return 'Serverda BOT_TOKEN sozlanmagan. Admin bilan bog‘laning.';
    case 'expired': return 'Sessiya eskirgan. Ilovani botdan qayta oching.';
    case 'bad_hash': return 'Telegram ma’lumotini tasdiqlab bo‘lmadi (token mos emas yoki eskirgan). Ilovani botdan qayta oching.';
    case 'no_hash': return 'Telegram ma’lumoti to‘liq kelmadi. Ilovani botdan qayta oching.';
    default: return 'Ma’lumotni tekshirib bo‘lmadi. Ilovani botdan qayta oching.';
  }
}

async function authCard(v, why) {
  v.innerHTML = '';
  const c = h('div', 'card');
  c.appendChild(h('h2', '', '🔐 Ilovani botdan oching'));
  c.appendChild(h('p', '', authWhy(why)));
  const name = await loadBot();
  if (name) c.appendChild(h('p', 'hint', 'Bu ilova @' + name + ' uchun sozlangan'));
  const b = h('button', 'btn btn-main', '🤖 Botni ochish');
  b.style.marginTop = '12px';
  b.onclick = () => {
    haptic();
    if (!name) { alert('Bot username sozlanmagan. Botga /start yozing.'); return; }
    const u = 'https://t.me/' + name;
    if (tg && tg.openTelegramLink) tg.openTelegramLink(u); else window.open(u);
  };
  if (name) c.appendChild(b);
  const r2 = h('button', 'btn btn-ghost', '🔄 Qayta urinish');
  r2.style.marginTop = '8px';
  r2.onclick = () => { haptic(); location.reload(); };
  c.appendChild(r2);
  v.appendChild(c);
  if (why) {
    const s = h('p', 'hint', 'sabab: ' + why);
    s.style.opacity = '.4';
    s.style.fontSize = '11px';
    v.appendChild(s);
  }
}

/* ================= TABLAR ================= */
function setTab(name) {
  document.querySelectorAll('.tabs button').forEach((b) => b.classList.toggle('on', b.dataset.tab === name));
  const v = $('view'); v.innerHTML = '';
  window.scrollTo(0, 0);
  ({ write: viewWrite, games: viewGames, me: viewMe, memory: viewMemory, garden: viewGarden }[name] || viewWrite)(v);
}
document.querySelectorAll('.tabs button').forEach((b) => (b.onclick = () => { haptic(); setTab(b.dataset.tab); }));

/* ================= 1. XAT ================= */
const THEME_NAMES = {
  classic: 'Klassik', love: 'Sevgi ❤️', sunset: 'Quyosh 🌅', mint: 'Yalpiz 🍃',
  marmar: 'Marmar 🤍',
  night: 'Tun 🌙', gold: 'Oltin ⭐', ocean: 'Okean 🌊', royal: 'Shohona 👑',
  aurora: "Shimol yog'dusi 🌌", blossom: 'Gulzor 🌸', velvet: 'Baxmal 🍷', sky: 'Osmon ☁️',
  neon: 'Neon ✨', paper: 'Qog‘oz 📜',
};

/* 3D konvert + ichidagi qog'oz (xat) */
function mountScene(v, L, opts) {
  opts = opts || {};
  const scene = h('div', 'scene theme-' + (L.theme || 'classic'));
  const heart = h('div', 'heart3d');
  heart.appendChild(h('div', 'h-half h-left'));
  heart.appendChild(h('div', 'h-half h-right'));
  heart.appendChild(h('div', 'h-glow'));
  scene.appendChild(heart);

  const env = h('div', 'envelope');
  env.appendChild(h('div', 'env-back'));
  const el = h('div', 'env-letter');
  const paper = h('div', 'pl-inner theme-' + (L.theme || 'classic'));
  paper.appendChild(h('p', 'pl-text', L.t || L.text || "(bo'sh xat)"));
  el.appendChild(paper);
  env.appendChild(el);
  env.appendChild(h('div', 'env-front'));
  env.appendChild(h('div', 'env-flap'));
  scene.appendChild(env);
  v.appendChild(scene);

  const hint = h('p', 'hint', opts.hint || '✨ Konvertni bosing');
  v.appendChild(hint);

  let done = false;
  const open = () => {
    if (done) return;
    done = true;
    haptic('medium');
    scene.classList.add('open');
    hint.textContent = opts.after || '';
    setTimeout(() => { haptic('light'); if (opts.onOpen) opts.onOpen(); }, 900);
  };
  env.onclick = open;
  scene.onclick = open;
  return scene;
}

/* --- xat ochilganda: to'liq ekranli "wow" sahna --- */
function playOpenSound() {
  try {
    const AC = window.AudioContext || window.webkitAudioContext;
    if (!AC) return;
    if (!window.__ac) window.__ac = new AC();
    const ctx = window.__ac;
    if (ctx.state === 'suspended') ctx.resume();
    const now = ctx.currentTime;
    const master = ctx.createGain();
    master.gain.setValueAtTime(0.0001, now);
    master.gain.exponentialRampToValueAtTime(0.12, now + 0.06);
    master.gain.exponentialRampToValueAtTime(0.0001, now + 1.5);
    master.connect(ctx.destination);
    [523.25, 659.25, 783.99, 1046.5].forEach((f, i) => {
      const o = ctx.createOscillator();
      const g = ctx.createGain();
      o.type = 'sine';
      o.frequency.value = f;
      const t = now + i * 0.07;
      g.gain.setValueAtTime(0.0001, t);
      g.gain.exponentialRampToValueAtTime(0.5, t + 0.03);
      g.gain.exponentialRampToValueAtTime(0.0001, t + 0.75);
      o.connect(g); g.connect(master);
      o.start(t); o.stop(t + 0.8);
    });
  } catch (e) { /* jim */ }
}

function startTilt(stage) {
  const apply = (x, y) => {
    stage.style.setProperty('--px', (x * 7).toFixed(2) + 'px');
    stage.style.setProperty('--py', (y * 7).toFixed(2) + 'px');
  };
  const onOrient = (e) => {
    const y = Math.max(-1, Math.min(1, (e.gamma || 0) / 35));
    const x = Math.max(-1, Math.min(1, ((e.beta || 45) - 45) / 45));
    apply(-y, -x);
  };
  const attach = () => {
    try { window.addEventListener('deviceorientation', onOrient, true); } catch (e) {}
  };
  try {
    if (window.DeviceOrientationEvent
      && typeof window.DeviceOrientationEvent.requestPermission === 'function') {
      window.DeviceOrientationEvent.requestPermission()
        .then((s) => { if (s === 'granted') attach(); })
        .catch(() => {});
    } else if (window.DeviceOrientationEvent) {
      attach();
    }
  } catch (e) { /* jim */ }
  stage.addEventListener('pointermove', (e) => {
    const r = stage.getBoundingClientRect();
    apply(((e.clientX - r.left) / Math.max(1, r.width) - 0.5) * 2,
      ((e.clientY - r.top) / Math.max(1, r.height) - 0.5) * 2);
  });
}

/* Ilova bo'limlari — 3D egilish o'chirildi: tugmalar qaltiramasligi uchun
   #view butunlay tekis turadi, animatsiya faqat fon/bezak qatlamida qoladi. */
function tiltView() {
  const v = $('view');
  if (!v) return;
  v.style.removeProperty('--tiltx');
  v.style.removeProperty('--tilty');
}

function buildParticles(theme) {
  const box = h('div', 'lparts');
  const n = 14;
  for (let i = 0; i < n; i++) {
    const p = h('i');
    p.style.left = (Math.random() * 100).toFixed(1) + '%';
    p.style.animationDelay = (Math.random() * 6).toFixed(2) + 's';
    p.style.animationDuration = (5 + Math.random() * 5).toFixed(2) + 's';
    p.style.width = p.style.height = (5 + Math.random() * 7).toFixed(0) + 'px';
    box.appendChild(p);
  }
  return box;
}

function buildStage(text, theme, actions, opts) {
  opts = opts || {};
  const stage = h('div', 'lstage theme-' + (theme || 'classic'));
  stage.appendChild(h('div', 'lglow'));
  stage.appendChild(buildParticles(theme));
  const paper = h('div', 'lpaper');
  const c = CARD_COLORS[theme] || CARD_COLORS.classic;
  const ink = CARD_INK[theme] || '#fff3f7';
  paper.style.background = 'linear-gradient(160deg,' + c[0] + ',' + c[1] + ')';
  paper.style.color = ink;
  const p = h('p', 'ltext');
  let idx = 0;
  String(text || '').split(/(\s+)/).forEach((w) => {
    if (!w.trim()) { p.appendChild(document.createTextNode(w)); return; }
    const s = h('span', 'lword', w);
    s.style.animationDelay = (0.055 * idx++) + 's';
    p.appendChild(s);
  });
  paper.appendChild(p);
  const fromName = opts.from ? ' — ' + opts.from : '';
  paper.appendChild(h('div', 'lfrom', 'Sizga yozilgan ❤️' + fromName));
  const stamp = h('div', 'lstamp');
  stamp.appendChild(h('b', '', '❤'));
  stamp.appendChild(h('span', '', 'OCHILDI'));
  stamp.appendChild(h('span', '', opts.date || ''));
  paper.appendChild(stamp);
  stage.appendChild(paper);
  if (actions) {
    actions.classList.add('lact');
    actions.style.display = 'flex';
    stage.appendChild(actions);
  }
  return stage;
}

function burst() {
  const box = h('div', 'burst');
  const colors = ['#ff7aa8', '#f7c98b', '#a06bff', '#ffffff', '#7be0a8'];
  for (let i = 0; i < 20; i++) {
    const s = h('i');
    s.style.background = colors[i % colors.length];
    s.style.setProperty('--dx', ((Math.random() - 0.5) * 300).toFixed(0) + 'px');
    s.style.setProperty('--dy', (-90 - Math.random() * 210).toFixed(0) + 'px');
    s.style.setProperty('--rot', ((Math.random() - 0.5) * 540).toFixed(0) + 'deg');
    s.style.animationDelay = (Math.random() * 0.16).toFixed(2) + 's';
    box.appendChild(s);
  }
  document.body.appendChild(box);
  setTimeout(() => { if (box.parentNode) box.parentNode.removeChild(box); }, 1700);
}

function showStage(v, text, theme, actions, opts) {
  const stage = buildStage(text, theme, actions, opts);
  v.appendChild(stage);
  requestAnimationFrame(() => requestAnimationFrame(() => stage.classList.add('show')));
  haptic('heavy');
  playOpenSound();
  startTilt(stage);
  burst();
  setTimeout(() => { try { confetti(); } catch (e) { /* jim */ } }, 260);
  return stage;
}

function viewWrite(v) {
  v.innerHTML = '';
  v.appendChild(h('div', 'splash', 'Yuklanmoqda…'));
  api('form').then((f) => {
    v.innerHTML = '';
    if (!f.ok) {
      if (f.err === 'auth') { authCard(v, f.why); return; }
      const c = h('div', 'card');
      c.appendChild(h('h2', '', '✍️ Xat yozish'));
      c.appendChild(h('p', '', 'Ilovani botdan oching'));
      v.appendChild(c); return;
    }
    buildForm(v, f);
  });
}

/** Telefondagi rasmni yuborish uchun siqadi (Vercel 4.5 MB chegarasiga sig'ishi uchun) */
function compressImage(file) {
  return new Promise((resolve, reject) => {
    const url = URL.createObjectURL(file);
    const img = new Image();
    img.onload = () => {
      const k = Math.min(1, 900 / Math.max(img.width || 900, img.height || 900));
      const c = document.createElement('canvas');
      c.width = Math.round((img.width || 900) * k);
      c.height = Math.round((img.height || 900) * k);
      c.getContext('2d').drawImage(img, 0, 0, c.width, c.height);
      URL.revokeObjectURL(url);
      resolve(c.toDataURL('image/jpeg', 0.72));
    };
    img.onerror = () => { URL.revokeObjectURL(url); reject(new Error('rasm')); };
    img.src = url;
  });
}

function buildForm(v, f) {
  const S = { offers: [], theme: 'classic', custom: [], anon: false, stamp: '', seal: 'red' };

  /* --- matn --- */
  const c1 = h('div', 'card');
  c1.appendChild(h('h2', '', '✍️ Xat yozish'));
  c1.appendChild(h('p', '', f.isPrem ? '💎 Cheksiz xat'
    : ('Bugun qoldi: ' + f.left + ' / ' + f.limit)));
  const ta = document.createElement('textarea');
  ta.placeholder = "Uzr so'rang, samimiy bo'ling…";
  ta.maxLength = f.textMax;
  ta.style.cssText = 'width:100%;min-height:120px;margin-top:10px;border-radius:14px;border:1px solid rgba(255,255,255,.18);background:rgba(255,255,255,.08);color:#fff3f7;padding:12px;font:400 15px Nunito;resize:none';
  c1.appendChild(ta);
  const cnt = h('p', 'hint', '0 / ' + f.textMax);
  ta.oninput = () => { cnt.textContent = ta.value.length + ' / ' + f.textMax; };
  c1.appendChild(cnt);
  v.appendChild(c1);

  /* --- takliflar --- */
  const c2 = h('div', 'card');
  c2.appendChild(h('h2', '', '🎁 Uchrashuv taklifi'));
  c2.appendChild(h('p', '', "Bir nechtasini tanlang (yoki o'zingiznikini yozing)"));
  const grid = h('div', 'tgrid');
  c2.appendChild(grid);
  function renderOffers() {
    grid.innerHTML = '';
    f.offers.concat(S.offers.filter((o) => f.offers.indexOf(o) < 0)).forEach((o) => {
      const on = S.offers.indexOf(o) > -1;
      const b = h('button', 'tbtn' + (on ? ' on' : ''), o);
      b.onclick = () => {
        haptic();
        const i = S.offers.indexOf(o);
        if (i > -1) S.offers.splice(i, 1); else S.offers.push(o);
        renderOffers();
      };
      grid.appendChild(b);
    });
  }
  renderOffers();

  const ownRow = h('div');
  ownRow.style.cssText = 'display:flex;gap:8px;margin-top:10px';
  const inp = document.createElement('input');
  inp.placeholder = "O'z taklifingiz (40 belgi)";
  inp.maxLength = 40;
  inp.style.cssText = 'flex:1;min-height:44px;border-radius:12px;border:1px solid rgba(255,255,255,.18);background:rgba(255,255,255,.08);color:#fff3f7;padding:0 12px;font:400 14px Nunito';
  ownRow.appendChild(inp);
  const add = h('button', 'btn btn-ghost btn-sm', '+');
  add.style.minWidth = '54px';
  add.onclick = () => {
    haptic();
    const t = inp.value.trim();
    if (!t) return;
    if (!f.isPrem && S.custom.length >= 1) {
      return alert("Bepul versiyada 1 ta o'z taklifi. Premium — cheksiz 💎");
    }
    if (S.offers.indexOf(t) > -1) return;
    S.offers.push(t); S.custom.push(t);
    inp.value = '';
    renderOffers();
  };
  ownRow.appendChild(add);
  c2.appendChild(ownRow);
  v.appendChild(c2);

  /* --- dizayn: tanlangan fon darhol xat maydoniga va qog'ozga qo'llanadi --- */
  const LIGHT_THEMES = new Set(['marmar', 'paper', 'blossom', 'sky']);
  const INK_FOR = { marmar: '#243044', paper: '#4a3520',
                    blossom: '#5a2440', sky: '#20344a' };
  const c3 = h('div', 'card');
  c3.appendChild(h('h2', '', '🎨 Dizayn'));
  const preview = h('div', 'letter-preview');
  const previewPaper = h('div', 'pl-inner');
  const previewText = h('div', 'pl-text', 'Xatingiz shu fonda yoziladi 💌');
  previewPaper.appendChild(previewText);
  preview.appendChild(previewPaper);
  c3.appendChild(preview);
  const previewCap = h('span', 'letter-preview-cap', 'Tanlangan fon: Klassik');
  c3.appendChild(previewCap);

  const tgrid = h('div', 'tgrid');
  const syncTheme = () => tgrid.querySelectorAll('.tbtn').forEach(
    (x) => x.classList.toggle('on', x.dataset.theme === S.theme));
  const applyTheme = (k, label) => {
    S.theme = k;
    const light = LIGHT_THEMES.has(k);
    const ink = INK_FOR[k] || '#fff3f7';
    /* xat yozish maydoni ham tanlangan fonga moslashadi */
    c1.className = 'card theme-' + k;
    ta.style.color = ink;
    ta.style.background = light ? 'rgba(255,255,255,.62)' : 'rgba(255,255,255,.08)';
    ta.style.borderColor = light ? 'rgba(36,48,68,.22)' : 'rgba(255,255,255,.20)';
    cnt.style.color = light ? 'rgba(36,48,68,.68)' : '';
    /* qog'oz oldindan ko'rish */
    previewPaper.className = 'pl-inner theme-' + k;
    previewText.style.color = ink;
    previewCap.textContent = 'Tanlangan fon: ' + (label ||
      (f.themes.find((t) => t.id === k) || {}).name || k);
    syncTheme();
  };
  f.themes.forEach((t) => {
    const b = h('button', 'tbtn' + (t.id === S.theme ? ' on' : '') + (t.ok ? '' : ' lock'), t.name);
    b.onclick = () => {
      haptic();
      if (!t.ok) return alert('Bu dizayn Premium uchun 💎');
      applyTheme(t.id, t.name);
    };
    b.dataset.theme = t.id;
    tgrid.appendChild(b);
  });
  c3.appendChild(tgrid);

  /* --- bezak: kayfiyat presets, pechat, muhr rangi --- */
  const MOOD = {
    sorry: ['marmar', '🙏'], love: ['love', '🌹'],
    miss: ['sunset', '💌'], meet: ['mint', '⭐'],
  };
  const sgrid = h('div', 'tgrid');
  const syncStamp = () => sgrid.querySelectorAll('.tbtn').forEach(
    (x) => x.classList.toggle('on', x.dataset.stamp === S.stamp));
  const ggrid = h('div', 'tgrid');
  const syncSeal = () => ggrid.querySelectorAll('.tbtn').forEach(
    (x) => x.classList.toggle('on', x.dataset.seal === S.seal));

  c3.appendChild(h('p', 'hint', 'Tez kayfiyat:'));
  const mrow = h('div', 'tgrid');
  [['sorry', 'Uzr 🙏'], ['love', 'Sevgi 🌹'],
   ['miss', "Sog'inch 💌"], ['meet', 'Uchrashuv ⭐']].forEach(([k, label]) => {
    const b = h('button', 'tbtn', label);
    b.onclick = () => {
      haptic();
      const tk = MOOD[k][0];
      S.stamp = MOOD[k][1];
      applyTheme(tk, label); syncStamp();
    };
    mrow.appendChild(b);
  });
  c3.appendChild(mrow);

  c3.appendChild(h('p', 'hint', 'Pechat (xat oxirida):'));
  ['💌', '🌹', '💋', '🧸', '🙏', '⭐'].forEach((e) => {
    const b = h('button', 'tbtn', e);
    b.dataset.stamp = e;
    b.onclick = () => { haptic(); S.stamp = S.stamp === e ? '' : e; syncStamp(); };
    sgrid.appendChild(b);
  });
  c3.appendChild(sgrid);

  c3.appendChild(h('p', 'hint', 'Muhr rangi:'));
  [['red', 'Qizil'], ['gold', 'Oltin'], ['pink', 'Pushti'], ['blue', 'Moviy']]
    .forEach(([id, name]) => {
      const b = h('button', 'tbtn', name);
      b.dataset.seal = id;
      b.onclick = () => { haptic(); S.seal = id; syncSeal(); };
      ggrid.appendChild(b);
    });
  c3.appendChild(ggrid);
  syncSeal();
  applyTheme(S.theme);

  v.appendChild(c3);

  /* --- 📖 Bizning xotira: voqea + birga tushgan rasmlar --- */
  S.memory = ''; S.photos = [];
  const mc = h('div', 'card');
  mc.appendChild(h('h2', '', '📖 Bizning xotira'));
  mc.appendChild(h('p', 'hint',
    'Birinchi tanishgan kuningiz yoki yuzingizga tabassum keltiradigan voqea. '
    + 'Juftingiz kurash o\'yinidan o\'tib, sandiqdan ko\'radi 💞'));
  const mta = document.createElement('textarea');
  mta.placeholder = 'Eng qiziqarli voqeamiz…';
  mta.maxLength = 600;
  mta.style.cssText = 'width:100%;min-height:84px;margin-top:10px;border-radius:14px;'
    + 'border:1px solid rgba(255,255,255,.18);background:rgba(255,255,255,.08);'
    + 'color:#fff3f7;padding:12px;font:400 14px Nunito;resize:none';
  mta.oninput = () => { S.memory = mta.value.trim(); };
  mc.appendChild(mta);

  const phRow = h('div');
  phRow.style.cssText = 'display:flex;flex-wrap:wrap;gap:8px;margin-top:10px';
  mc.appendChild(phRow);
  const renderPhotos = () => {
    phRow.innerHTML = '';
    S.photos.forEach((p, i) => {
      const wrap = h('div');
      wrap.style.cssText = 'position:relative;width:68px;height:68px';
      const im = document.createElement('img');
      im.src = p.preview; im.alt = 'xotira';
      im.style.cssText = 'width:68px;height:68px;object-fit:cover;border-radius:12px;border:1px solid rgba(255,255,255,.2)';
      const del = h('button', '', '×');
      del.style.cssText = 'position:absolute;top:-6px;right:-6px;width:22px;height:22px;border:0;'
        + 'border-radius:99px;background:#ff4d8d;color:#fff;font:800 14px Nunito;cursor:pointer';
      del.onclick = () => { S.photos.splice(i, 1); renderPhotos(); };
      wrap.appendChild(im); wrap.appendChild(del); phRow.appendChild(wrap);
    });
    if (S.photos.length < 5) {
      const add = h('button', 'btn btn-ghost btn-sm', '📷 Rasm');
      add.style.cssText = 'min-width:78px;min-height:68px;font-size:12px';
      add.onclick = () => file.click();
      phRow.appendChild(add);
    }
  };
  const file = document.createElement('input');
  file.type = 'file'; file.accept = 'image/*'; file.multiple = true;
  file.style.display = 'none';
  file.onchange = async () => {
    const list = Array.from(file.files || []).slice(0, 5 - S.photos.length);
    file.value = '';
    for (const f of list) {
      try {
        showToast('Rasm yuklanmoqda…');
        const b64 = await compressImage(f);
        const r = await api('upload_photo', { b64 });
        if (r.ok && r.file_id) {
          S.photos.push({ file_id: r.file_id, preview: b64 });
          renderPhotos();
          showToast('Rasm saqlandi ✅');
        } else {
          showToast(r.err === 'too_big' ? 'Rasm juda katta' : 'Rasm yuklanmadi', true);
        }
      } catch (e) { showToast('Rasmni o\'qib bo\'lmadi', true); }
    }
  };
  mc.appendChild(file);
  renderPhotos();
  v.appendChild(mc);

  /* --- premium: 🕶 yashirin xat + 🎬 video xat --- */
  let mediaInput = null, mediaTitleInput = null;
  if (f.isPrem) {
    const pc = h('div', 'card');
    pc.appendChild(h('h2', '', '🕶 Yashirin xat'));
    pc.appendChild(h('p', 'hint',
      'Yuboruvchining ismi ko‘rinmaydi — juftingiz "kim?" deb topadi.'));
    const sw = h('button', 'btn btn-ghost', '🕶 Yashirin: yo‘q');
    sw.style.marginTop = '10px';
    sw.onclick = () => {
      haptic();
      S.anon = !S.anon;
      sw.textContent = '🕶 Yashirin: ' + (S.anon ? 'ha' : 'yo‘q');
      sw.classList.toggle('btn-on', S.anon);
    };
    pc.appendChild(sw);
    v.appendChild(pc);

    const vc = h('div', 'card');
    vc.appendChild(h('h2', '', '🎬 Video xat'));
    vc.appendChild(h('p', 'hint',
      'Instagram / YouTube / Telegram havolasi — xat ichida ochiladi.'));
    const inputCss = 'width:100%;min-height:44px;margin-top:10px;border-radius:12px;'
      + 'border:1px solid rgba(255,255,255,.18);background:rgba(255,255,255,.08);'
      + 'color:#fff3f7;padding:0 12px;font:400 14px Nunito';
    mediaInput = document.createElement('input');
    mediaInput.placeholder = 'Video havolasi (ixtiyoriy)';
    mediaInput.maxLength = 300;
    mediaInput.style.cssText = inputCss;
    vc.appendChild(mediaInput);
    mediaTitleInput = document.createElement('input');
    mediaTitleInput.placeholder = 'Sarlavha (masalan: «Ko‘r»)';
    mediaTitleInput.maxLength = 60;
    mediaTitleInput.style.cssText = inputCss.replace('margin-top:10px', 'margin-top:8px');
    vc.appendChild(mediaTitleInput);
    v.appendChild(vc);
  }

  /* --- yaratish --- */
  const mk = h('button', 'btn btn-main', '💌 Havola yaratish');
  mk.style.marginTop = '4px';
  v.appendChild(mk);
  const out = h('div'); out.style.display = 'none';
  v.appendChild(out);

  mk.onclick = async () => {
    const text = ta.value.trim();
    if (!text) return alert('Xat matnini yozing');
    if (!S.offers.length) return alert('Kamida bitta taklif tanlang');
    haptic('medium');
    mk.disabled = true;
    mk.textContent = 'Yaratilmoqda…';
    const r = await api('newletter', {
      text, offers: S.offers, theme: S.theme, anon: S.anon,
      stamp: S.stamp, seal: S.seal,
      memory: S.memory, photos: S.photos.map((p) => p.file_id),
      media: mediaInput ? mediaInput.value.trim() : '',
      mediaTitle: mediaTitleInput ? mediaTitleInput.value.trim() : '',
    });
    mk.disabled = false;
    mk.textContent = '💌 Havola yaratish';
    if (!r.ok) {
      return alert(r.err === 'limit' ? 'Bugungi limit tugadi (' + f.limit + ')'
        : r.err === 'premium' ? 'Bu dizayn Premium uchun 💎'
        : r.err === 'offers' ? 'Kamida bitta taklif tanlang'
        : 'Xatolik yuz berdi');
    }
    confetti();
    ta.value = ''; cnt.textContent = '0 / ' + f.textMax;
    S.offers = []; S.custom = []; renderOffers();
    S.memory = ''; S.photos = []; mta.value = ''; renderPhotos();
    out.style.display = 'flex';
    out.style.flexDirection = 'column';
    out.style.gap = '10px';
    out.innerHTML = '';
    const card = letterCard(r.id, text, S.offers.length ? S.offers : [], S.theme, S.stamp);
    out.appendChild(card);
    const linkBox = h('div', 'card');
    linkBox.appendChild(h('h2', '', '🔗 Havola tayyor'));
    const lk = h('p', '', r.link);
    lk.style.cssText = 'word-break:break-all;font-size:12.5px;opacity:.85';
    linkBox.appendChild(lk);
    const copy = h('button', 'btn btn-ghost', '📋 Nusxalash');
    copy.style.marginTop = '10px';
    copy.onclick = () => { navigator.clipboard.writeText(r.link); alert('Nusxalandi ✅'); };
    linkBox.appendChild(copy);
    const sh = h('button', 'btn btn-main', '📤 Telegramda yuborish');
    sh.onclick = () => {
      const u = 'https://t.me/share/url?url=' + encodeURIComponent(r.link) + '&text=' + encodeURIComponent('Senga xat bor 💌');
      if (tg && tg.openTelegramLink) tg.openTelegramLink(u); else window.open(u);
    };
    linkBox.appendChild(sh);
    out.appendChild(linkBox);
    out.scrollIntoView({ behavior: 'smooth' });
  };
}

function letterCard(id, text, offers, theme, stamp) {
  const c = h('div', 'card theme-' + (theme || 'classic'));
  c.appendChild(h('h2', '', '👁 Sizning xatingiz'));
  c.appendChild(h('p', 'letter-text', text));
  if (offers && offers.length) {
    const off = h('div', 'offers');
    offers.forEach((o) => off.appendChild(h('span', '', '💝 ' + o)));
    c.appendChild(off);
  }
  if (stamp) c.appendChild(h('div', 'stamp-badge', stamp));
  return c;
}

/* --- xatni rasm (PNG) qilib saqlash --- */
const CARD_COLORS = {
  classic: ['#2a0f3d', '#12061c'], love: ['#5a1030', '#2a0716'],
  sunset: ['#5a2a10', '#1f0d06'], mint: ['#0f3d2e', '#06140f'],
  marmar: ['#f6f9ff', '#c9d7ef'],
  night: ['#101a3d', '#060814'], gold: ['#4a3a10', '#171105'],
  ocean: ['#0a2a4a', '#04101c'], royal: ['#3a1050', '#140620'],
  aurora: ['#103a3a', '#061414'], blossom: ['#4a1030', '#1a0612'],
  velvet: ['#3a0a1a', '#14040a'], sky: ['#1a2a4a', '#080d18'],
  neon: ['#150a33', '#05030f'], paper: ['#fbf5e8', '#e6d6b6'],
};
// och fonli dizaynlarda matn rangi
const CARD_INK = { marmar: '#243044', paper: '#4a3520' };

function wrapLines(ctx, text, maxW) {
  const words = [];
  String(text || '').split(/\s+/).forEach((w) => {
    let chunk = '';
    for (const ch of w) {
      if (chunk && ctx.measureText(chunk + ch).width > maxW) {
        words.push(chunk); chunk = ch;
      } else chunk += ch;
    }
    if (chunk) words.push(chunk);
  });
  const lines = [];
  let line = '';
  words.forEach((w) => {
    const t = line ? line + ' ' + w : w;
    if (ctx.measureText(t).width > maxW && line) { lines.push(line); line = w; }
    else line = t;
  });
  if (line) lines.push(line);
  return lines;
}

function saveCard(v, text, theme) {
  const W = 720, H = 960;
  const cv = document.createElement('canvas');
  cv.width = W; cv.height = H;
  const ctx = cv.getContext('2d');
  if (!ctx) return;
  const c = CARD_COLORS[theme] || CARD_COLORS.classic;
  const ink = CARD_INK[theme] || '#fff3f7';
  const g = ctx.createLinearGradient(0, 0, W, H);
  g.addColorStop(0, c[0]); g.addColorStop(1, c[1]);
  ctx.fillStyle = g; ctx.fillRect(0, 0, W, H);
  ctx.strokeStyle = theme === 'marmar' ? 'rgba(36,48,68,.18)' : 'rgba(255,255,255,.22)';
  ctx.lineWidth = 2;
  ctx.strokeRect(30, 30, W - 60, H - 60);
  ctx.textAlign = 'center';
  ctx.fillStyle = ink;
  ctx.font = '700 36px Nunito, sans-serif';
  ctx.fillText('💌 Yarashamiz', W / 2, 120);
  ctx.font = '400 30px Nunito, sans-serif';
  const all = wrapLines(ctx, text, W - 150);
  const lines = all.slice(0, 14);
  if (all.length > 14) {
    lines[13] = lines[13].replace(/\s+\S*$/, '') + '…';
  }
  let y = 250;
  lines.forEach((ln) => { ctx.fillText(ln, W / 2, y); y += 46; });
  ctx.font = '400 22px Nunito, sans-serif';
  ctx.fillStyle = theme === 'marmar' ? 'rgba(36,48,68,.6)' : 'rgba(255,243,247,.65)';
  ctx.fillText('t.me — Yarashamiz ❤️', W / 2, H - 70);

  let url;
  try {
    url = cv.toDataURL('image/png');
  } catch (e) {
    alert('Rasm yaratilmadi, qayta urinib ko‘ring');
    return;
  }

  const card = h('div', 'card');
  card.appendChild(h('h2', '', '🖼 Rasm tayyor'));
  const img = h('img');
  img.src = url;
  img.style.cssText = 'width:100%;border-radius:14px;margin-top:8px';
  card.appendChild(img);
  card.appendChild(h('p', 'hint', 'Rasmni uzoq bosib «Saqlash»ni tanlang'));
  const a = h('a', 'btn btn-ghost', '⬇️ Yuklab olish');
  a.href = img.src; a.download = 'yarashamiz-xat.png';
  a.style.cssText = 'display:block;text-align:center;text-decoration:none;margin-top:10px';
  card.appendChild(a);
  v.appendChild(card);
  card.scrollIntoView({ behavior: 'smooth' });
}

/* --- havola orqali kelgan xat (oluvchi) --- */
function letterOpen(v) {
  const menu = h('div');
  // `hidden` atributi inline display bilan bekor bo'lardi — shuning uchun
  // konvert ochilmaguncha display:none
  menu.style.cssText = 'display:none;flex-direction:column;gap:9px;margin-top:10px';

  let sel = (LETTER.o || [])[0] || '';
  if (LETTER.o && LETTER.o.length > 1) {
    const opt = h('div', 'opt');
    LETTER.o.forEach((o, i) => {
      const b = h('button', i === 0 ? 'sel' : '', o);
      b.onclick = () => { haptic(); opt.querySelectorAll('button').forEach((x) => x.classList.remove('sel')); b.classList.add('sel'); sel = o; };
      opt.appendChild(b);
    });
    menu.appendChild(opt);
  }
  const yes = h('button', 'btn btn-main', '❤️ Yarashamiz');
  yes.onclick = () => { haptic('heavy'); confetti(); yes.textContent = '❤️ Yarashamiz!'; setTimeout(() => sendAnswer('yes', sel), 900); };
  menu.appendChild(yes);
  const later = h('button', 'btn btn-ghost', '⏳ Keyinroq');
  later.onclick = () => sendAnswer('later', sel);
  menu.appendChild(later);
  const stop = h('button', 'btn btn-ghost', '🚫 Boshqa xat olmayman');
  stop.style.color = '#ff9a9a';
  stop.onclick = () => { if (confirm('Bu odam sizga boshqa xat yozmasinmi?')) sendAnswer('stop', sel); };
  menu.appendChild(stop);

  /* --- javob yozish --- */
  const replyBtn = h('button', 'btn btn-ghost', '✍️ Javob yozish');
  replyBtn.onclick = () => {
    haptic();
    menu.style.display = 'none';           // xat oynasi yo'qolmasin
    const box = h('div');
    box.style.cssText = 'display:flex;flex-direction:column;gap:9px;margin-top:10px';
    const ta = document.createElement('textarea');
    ta.placeholder = 'Javobingizni yozing (300 belgigacha)...';
    ta.maxLength = 300;
    ta.style.cssText = 'width:100%;min-height:100px;border-radius:14px;border:1px solid rgba(255,255,255,.18);background:rgba(255,255,255,.08);color:#fff3f7;padding:12px;font:400 15px Nunito;resize:none';
    box.appendChild(ta);
    const send = h('button', 'btn btn-main', 'Yuborish');
    send.onclick = () => {
      const t = ta.value.trim();
      if (!t) return;
      haptic('medium');
      sendReply(t);
    };
    box.appendChild(send);
    const back = h('button', 'btn btn-ghost', 'Orqaga');
    back.onclick = () => { haptic(); box.remove(); menu.style.display = 'flex'; };
    box.appendChild(back);
    (menu.parentNode || v).appendChild(box);
    ta.focus();
  };
  menu.appendChild(replyBtn);

  const saveBtn = h('button', 'btn btn-ghost', '🖼 Rasm qilib saqlash');
  saveBtn.onclick = () => { haptic(); saveCard(menu.parentNode || v, LETTER.t, LETTER.theme); };
  menu.appendChild(saveBtn);

  const rep = h('button', 'btn btn-ghost', '⚠️ Shikoyat qilish');
  rep.style.color = '#ffb36b';
  rep.onclick = () => {
    if (confirm('Shikoyat qilinsinmi? Yuboruvchidan boshqa xat kelmaydi va admin xabardor bo‘ladi.')) {
      haptic('heavy');
      sendAnswer('report', sel);
    }
  };
  menu.appendChild(rep);

  mountScene(v, { t: LETTER.t, theme: LETTER.theme }, {
    after: 'Sizni o\'ylayotgan odam bor ❤️',
    onOpen: () => {
      showStage(v, LETTER.t, LETTER.theme, menu, {
        from: LETTER.n || '',
        date: fmtDate(Date.now() / 1000),
      });
    },
  });
}

function sendAnswer(a, o) {
  if (!LETTER_ID) return tg.close();
  tg.sendData(JSON.stringify({ a, l: LETTER_ID, o: o || '' }));
  tg.close();
}

function sendReply(txt) {
  if (!LETTER_ID) return tg.close();
  tg.sendData(JSON.stringify({ a: 'reply', l: LETTER_ID, t: txt }));
  tg.close();
}

/* ================= VAQT KAPSULASI (ochish) ================= */
async function viewCapsuleOpen(v, token) {
  v.innerHTML = '';
  v.appendChild(h('div', 'splash', 'Yuklanmoqda…'));
  const r = await api('capsule_open', { t: token });
  v.innerHTML = '';
  if (!r.ok) {
    if (r.err === 'auth') { authCard(v, r.why); return; }
    const c = h('div', 'card');
    c.appendChild(h('h2', '', '⏳ Vaqt kapsulasi'));
    c.appendChild(h('p', '', r.err === 'not_yours'
      ? 'Bu kapsula boshqa odamga tegishli.'
      : 'Kapsula topilmadi yoki havola eskirgan.'));
    v.appendChild(c);
    return;
  }
  if (r.locked) {
    const c = h('div', 'card');
    c.appendChild(h('h2', '', '🔒 Hali vaqti kelmagan'));
    c.appendChild(h('p', '', 'Bu xat ' + fmtDate(r.openAt) + ' da ochiladi.'));
    const g = h('div', 'stat-grid');
    g.style.marginTop = '12px';
    const s = h('div', 'stat');
    s.appendChild(h('b', '', daysLeft(r.openAt)));
    s.appendChild(h('small', '', 'kun qoldi'));
    g.appendChild(s);
    const s2 = h('div', 'stat');
    s2.appendChild(h('b', '', fmtDate(r.openAt)));
    s2.appendChild(h('small', '', 'ochilish sanasi'));
    g.appendChild(s2);
    c.appendChild(g);
    c.appendChild(h('p', 'hint', 'Sabr qiling — bu xat ataylab qulflangan ❤️'));
    v.appendChild(c);
    return;
  }
  const actions = h('div');
  const closeBtn = h('button', 'btn btn-ghost', 'Yopish');
  closeBtn.onclick = () => {
    haptic();
    const st = document.querySelector('.lstage');
    if (st) {
      st.classList.remove('show');
      setTimeout(() => { if (st.parentNode) st.parentNode.removeChild(st); }, 650);
    }
  };
  actions.appendChild(closeBtn);
  mountScene(v, { t: r.text, theme: r.theme }, {
    hint: '✨ Konvertni bosing',
    after: 'Sizga yozilgan xat ❤️',
    onOpen: () => {
      showStage(v, r.text, r.theme, actions, {
        from: r.fromName || '',
        date: fmtDate(Date.now() / 1000),
      });
    },
  });
}

/* ================= 2. O'YINLAR ================= */
let GAMES_CACHE = null;
async function viewGames(v) {
  v.appendChild(h('div', 'splash', 'Yuklanmoqda…'));
  const r = await api('games');
  v.innerHTML = '';
  if (!r.ok) {
    if (r.err === 'auth') { authCard(v, r.why); return; }
    v.appendChild(h('p', 'hint', "Xatolik: " + (r.err || '?') + "\nIlovani botdan oching")); return;
  }
  if (!r.pair) {
    const c = h('div', 'card');
    c.appendChild(h('h2', '', '🎮 O\'yinlar'));
    c.appendChild(h('p', '', "O'yinlar juftingiz bilan yarashgandan keyin ochiladi."));
    v.appendChild(c); return;
  }
  GAMES_CACHE = r.games || [];
  const head = h('div', 'card');
  head.appendChild(h('h2', '', '🎮 Bugungi o\'yinlar'));
  head.appendChild(h('p', '', 'Ball faqat ikkalangiz ham o\'ynasangiz beriladi.'));
  v.appendChild(head);
  (r.games || []).forEach((g) => {
    const el = h('div', 'game' + (g.locked ? ' locked' : ''));
    const left = h('div');
    left.appendChild(h('b', '', g.name + (g.prem ? ' 💎' : '')));
    left.appendChild(h('small', '', g.mode === 'guess' ? "O'zingiz + juftingizni toping"
      : g.mode === 'mission' ? 'Kichik vazifa' : g.mode === 'talk' ? 'Erkin javob'
      : g.opt ? g.opt.join(' / ')
      : (g.qs && Array.isArray(g.qs[0]) && g.qs[0].length > 3
        ? '3 ta variant' : 'Savol-javob')));
    el.appendChild(left);
    const right = h('div'); right.style.textAlign = 'right';
    const b1 = h('span', 'badge' + (g.done ? ' ok' : ''), g.done ? '✅ siz' : '⏳ siz');
    const b2 = h('span', 'badge' + (g.him ? ' ok' : ''), g.him ? '✅ juft' : '⏳ juft');
    b2.style.marginLeft = '6px';
    right.appendChild(b1); right.appendChild(b2);
    el.appendChild(right);
    el.onclick = () => {
      haptic();
      if (g.locked) return alert('Bu o\'yin Premium uchun 💎');
      if (g.done) return alert('Bugun o\'ynadingiz ✅');
      playGame(v, g);
    };
    v.appendChild(el);
  });
}

function playGame(v, g) {
  v.innerHTML = '';
  const bar = h('div', 'qbar'); const fill = h('b'); fill.style.width = '0%'; bar.appendChild(fill);
  v.appendChild(bar);
  const q = h('div', 'qtext'); v.appendChild(q);
  const box = h('div', 'qopt'); v.appendChild(box);

  if (g.mode === 'mission') {
    q.textContent = g.qs[0];
    const b = h('button', 'btn btn-main', '✅ Bajardim');
    b.onclick = () => submit(g, {});
    v.appendChild(b); return;
  }
  if (g.mode === 'talk') {
    q.textContent = g.qs[0];
    const ta = document.createElement('textarea');
    ta.placeholder = 'Javobingizni yozing…';
    ta.style.cssText = 'width:100%;min-height:110px;border-radius:14px;border:1px solid rgba(255,255,255,.18);background:rgba(255,255,255,.08);color:#fff3f7;padding:12px;font:400 15px Nunito;resize:none';
    ta.maxLength = 250; v.appendChild(ta);
    const b = h('button', 'btn btn-main', 'Yuborish'); b.style.marginTop = '10px';
    b.onclick = () => { if (!ta.value.trim()) return; submit(g, [ta.value.trim()]); };
    v.appendChild(b); return;
  }

  /* guess (ab) yoki match (wh, qz) */
  const ans = [];
  let step = 0, own = null;
  const total = g.n * (g.mode === 'guess' ? 2 : 1);
  function render() {
    fill.style.width = Math.round((step / total) * 100) + '%';
    box.innerHTML = '';
    const idx = Math.floor(step / (g.mode === 'guess' ? 2 : 1));
    const qq = g.qs[idx];
    const isPair = Array.isArray(qq);
    q.textContent = (idx + 1) + '/' + g.n + '. '
      + (g.mode === 'guess' ? qq[0] : (isPair ? qq[0] : qq));
    const opts = g.mode === 'guess' ? [qq[1], qq[2]]
      : (isPair ? qq.slice(1) : g.opt);   // 2 yoki 3 ta variant (tl, hot)
    opts.forEach((o, i) => {
      const b = h('button', '', o);
      b.onclick = () => {
        haptic();
        if (g.mode === 'guess') {
          if (own === null) { own = i; render(); }
          else { ans.push([own, i]); own = null; step++; next(); }
        } else { ans.push(i); step++; next(); }
      };
      box.appendChild(b);
    });
    if (g.mode === 'guess' && own !== null) q.textContent += ' → juftingiz? ';
  }
  function next() { if (step >= total) submit(g, ans); else render(); }
  render();
}

async function submit(g, data) {
  const v = $('view');
  v.innerHTML = ''; v.appendChild(h('div', 'splash', 'Yuborilmoqda…'));
  const r = await api('answer', { g: g.id, data });
  v.innerHTML = '';
  const c = h('div', 'card');
  if (!r.ok) {
    if (r.err === 'auth') { authCard(v, r.why); return; }
    c.appendChild(h('h2', '', 'Xatolik'));
    c.appendChild(h('p', '', r.err === 'already' ? "Bugun o'ynadingiz ✅"
      : r.err === 'premium' ? 'Bu o\'yin Premium uchun 💎' : 'Qayta urinib ko\'ring'));
  } else if (r.waiting) {
    c.appendChild(h('h2', '', '✅ Qabul qilindi'));
    c.appendChild(h('p', '', 'Juftingiz ham o\'ynagach ball qo\'shiladi.'));
  } else {
    confetti();
    c.appendChild(h('h2', '', '🎯 Natija'));
    c.appendChild(h('p', '', 'Ikkalangiz ham o\'ynadingiz!'));
    const g2 = h('div', 'stat-grid');
    const a = h('div', 'stat'); a.appendChild(h('b', '', '+' + (r.result ? r.result.pts : 0))); a.appendChild(h('small', '', 'ball'));
    g2.appendChild(a);
    const b = h('div', 'stat'); b.appendChild(h('b', '', (r.result ? r.result.streak : 0))); b.appendChild(h('small', '', 'kun ketma-ket'));
    g2.appendChild(b);
    c.appendChild(g2);
  }
  const back = h('button', 'btn btn-ghost', 'Orqaga'); back.style.marginTop = '14px';
  back.onclick = () => setTab('games');
  v.appendChild(c); v.appendChild(back);
}

/* ================= BIZNING HIKOYA (premium slaydlar) ================= */
const STORY_W = 1080;
const STORY_H = 1350;

function storyCanvas(theme) {
  const cv = document.createElement('canvas');
  cv.width = STORY_W; cv.height = STORY_H;
  const ctx = cv.getContext('2d');
  const c = CARD_COLORS[theme] || CARD_COLORS.classic;
  const g = ctx.createLinearGradient(0, 0, STORY_W, STORY_H);
  g.addColorStop(0, c[0]); g.addColorStop(1, c[1]);
  ctx.fillStyle = g; ctx.fillRect(0, 0, STORY_W, STORY_H);
  const rg = ctx.createRadialGradient(STORY_W / 2, 180, 40, STORY_W / 2, 180, 900);
  rg.addColorStop(0, 'rgba(255,122,168,.32)'); rg.addColorStop(1, 'rgba(0,0,0,0)');
  ctx.fillStyle = rg; ctx.fillRect(0, 0, STORY_W, STORY_H);
  ctx.strokeStyle = 'rgba(255,255,255,.22)'; ctx.lineWidth = 3;
  ctx.strokeRect(36, 36, STORY_W - 72, STORY_H - 72);
  return { cv, ctx };
}

function storyCenter(ctx, text, y, font, fill, maxW, lh) {
  ctx.font = font;
  ctx.fillStyle = fill;
  ctx.textAlign = 'center';
  const lines = wrapLines(ctx, text, maxW || STORY_W - 180);
  let yy = y;
  lines.forEach((ln) => { ctx.fillText(ln, STORY_W / 2, yy); yy += (lh || 70); });
  return yy;
}

function storyStat(ctx, x, y, w, h, value, label) {
  ctx.fillStyle = 'rgba(255,255,255,.07)';
  ctx.strokeStyle = 'rgba(255,255,255,.18)';
  ctx.lineWidth = 2;
  const r = 28;
  ctx.beginPath();
  ctx.moveTo(x + r, y);
  ctx.arcTo(x + w, y, x + w, y + h, r);
  ctx.arcTo(x + w, y + h, x, y + h, r);
  ctx.arcTo(x, y + h, x, y, r);
  ctx.arcTo(x, y, x + w, y, r);
  ctx.closePath();
  ctx.fill(); ctx.stroke();
  ctx.textAlign = 'center';
  ctx.fillStyle = '#f7c98b';
  ctx.font = '800 72px Nunito, sans-serif';
  ctx.fillText(String(value), x + w / 2, y + 92);
  ctx.fillStyle = 'rgba(255,255,255,.72)';
  ctx.font = '600 26px Nunito, sans-serif';
  ctx.fillText(label, x + w / 2, y + 138);
}

function drawStorySlide(s, idx) {
  const { cv, ctx } = storyCanvas(s.topTheme);
  ctx.textAlign = 'center';
  if (idx === 0) {
    ctx.font = '120px Nunito, sans-serif';
    ctx.fillText('💌', STORY_W / 2, 380);
    const tg = ctx.createLinearGradient(STORY_W * 0.2, 0, STORY_W * 0.8, 0);
    tg.addColorStop(0, '#ffffff'); tg.addColorStop(.55, '#f7c98b'); tg.addColorStop(1, '#ff7aa8');
    ctx.fillStyle = tg;
    ctx.font = '700 96px Caveat, cursive';
    ctx.fillText('Bizning hikoya', STORY_W / 2, 540);
    ctx.fillStyle = '#fff6fa';
    ctx.font = '700 46px Nunito, sans-serif';
    ctx.fillText(s.user + ' & ' + s.partner, STORY_W / 2, 660);
    ctx.fillStyle = '#f7c98b';
    ctx.font = '700 40px Nunito, sans-serif';
    ctx.fillText(s.days + ' kun birgamiz', STORY_W / 2, 730);
    ctx.fillStyle = 'rgba(255,255,255,.55)';
    ctx.font = '600 26px Nunito, sans-serif';
    ctx.fillText('Yarashamiz ❤️', STORY_W / 2, STORY_H - 120);
  } else if (idx === 1) {
    ctx.fillStyle = '#fff6fa';
    ctx.font = '700 64px Caveat, cursive';
    ctx.fillText('Raqamlarda biz', STORY_W / 2, 220);
    const w = 430, h = 210, gap = 40;
    const x1 = (STORY_W - (w * 2 + gap)) / 2;
    storyStat(ctx, x1, 330, w, h, s.letters, 'xat');
    storyStat(ctx, x1 + w + gap, 330, w, h, s.pts, 'ball');
    storyStat(ctx, x1, 330 + h + gap, w, h, s.streak, 'kun seriya');
    storyStat(ctx, x1 + w + gap, 330 + h + gap, w, h, s.coupons, 'bilet');
    ctx.fillStyle = 'rgba(255,255,255,.7)';
    ctx.font = '600 30px Nunito, sans-serif';
    ctx.fillText('Kapsulalar: ' + s.capsules + ' · Ovozli: ' + s.voices,
      STORY_W / 2, STORY_H - 250);
    ctx.fillStyle = 'rgba(255,255,255,.45)';
    ctx.font = '600 24px Nunito, sans-serif';
    ctx.fillText('Yarashamiz ❤️', STORY_W / 2, STORY_H - 120);
  } else if (idx === 2) {
    ctx.fillStyle = '#fff6fa';
    ctx.font = '700 64px Caveat, cursive';
    ctx.fillText('Sizning so‘zlaringiz', STORY_W / 2, 220);
    const quotes = (s.quotes || []).slice(0, 2);
    if (!quotes.length) {
      storyCenter(ctx, 'Hali xat yozilmagan — birinchisini yozing!', 520,
        '600 40px Nunito, sans-serif', 'rgba(255,255,255,.75)', STORY_W - 220, 60);
    }
    let y = 380;
    quotes.forEach((q) => {
      storyCenter(ctx, '«' + q.t + '»', y, '600 44px Caveat, cursive',
        '#fff6fa', STORY_W - 220, 62);
      ctx.fillStyle = 'rgba(247,201,139,.8)';
      ctx.font = '600 24px Nunito, sans-serif';
      ctx.fillText(q.mine ? '— siz' : '— juftingiz', STORY_W / 2, y + 40);
      y += 300;
    });
    ctx.fillStyle = 'rgba(255,255,255,.45)';
    ctx.font = '600 24px Nunito, sans-serif';
    ctx.fillText('Yarashamiz ❤️', STORY_W / 2, STORY_H - 120);
  } else {
    ctx.font = '120px Nunito, sans-serif';
    ctx.fillText('❤️', STORY_W / 2, 480);
    ctx.fillStyle = '#fff6fa';
    ctx.font = '700 76px Caveat, cursive';
    ctx.fillText('Davom etamiz', STORY_W / 2, 640);
    ctx.fillStyle = '#f7c98b';
    ctx.font = '700 34px Nunito, sans-serif';
    ctx.fillText(s.days + ' kun · ' + s.pts + ' ball · ' + s.streak + ' kun seriya',
      STORY_W / 2, 720);
    ctx.fillStyle = 'rgba(255,255,255,.55)';
    ctx.font = '600 26px Nunito, sans-serif';
    ctx.fillText('Yarashamiz bot · ' + new Date().toLocaleDateString('uz'),
      STORY_W / 2, STORY_H - 140);
  }
  return cv.toDataURL('image/png');
}

async function storySection(v) {
  const card = h('div', 'card');
  card.appendChild(h('h2', '', '📖 Bizning hikoya'));
  if (!ME || !ME.prem) {
    card.appendChild(h('p', '', 'Juftligingiz tarixini chiroyli 4 ta slaydda saqlang.'));
    card.appendChild(h('p', 'hint', 'Premium funksiya 💎 — botdagi «💎 Premium».'));
    v.appendChild(card);
    return;
  }
  if (!ME.pair) {
    card.appendChild(h('p', 'hint', 'Hikoya uchun avval juftingiz bilan yarashing.'));
    v.appendChild(card);
    return;
  }
  card.appendChild(h('p', 'hint', '4 ta slayd: tanishuv, raqamlar, so‘zlar, davom.'));
  const btn = h('button', 'btn btn-main', '✨ Hikoyani yaratish');
  btn.style.marginTop = '10px';
  const out = h('div');
  out.style.display = 'none';
  btn.onclick = async () => {
    btn.disabled = true;
    btn.textContent = 'Yaratilmoqda…';
    const r = await api('story');
    btn.disabled = false;
    btn.textContent = '✨ Hikoyani yaratish';
    if (!r.ok) return alert(mapErr(r.err));
    try { await document.fonts.ready; } catch (e) { /* jim */ }
    try {
      out.style.display = 'block';
      out.innerHTML = '';
      out.appendChild(h('h2', '', '🖼 Tayyor!'));
      for (let i = 0; i < 4; i++) {
        const url = drawStorySlide(r, i);
        const img = h('img', 'story-img');
        img.src = url;
        out.appendChild(img);
        const a = h('a', 'btn btn-ghost', '⬇️ ' + (i + 1) + '-slaydni saqlash');
        a.href = url;
        a.download = 'yarashamiz-hikoya-' + (i + 1) + '.png';
        a.style.cssText = 'display:block;text-align:center;text-decoration:none;margin:8px 0 14px';
        out.appendChild(a);
      }
      out.appendChild(h('p', 'hint', 'Rasmni uzoq bosib «Saqlash»ni tanlang'));
      out.scrollIntoView({ behavior: 'smooth' });
      haptic('medium');
      confetti();
    } catch (e) {           /* rasm chizishda xato — bo'limni buzmaymiz */
      console.warn('hikoya:', e);
      out.style.display = 'block';
      out.innerHTML = '';
      out.appendChild(h('p', 'hint', 'Rasmni yaratib bo‘lmadi. Qayta urinib ko‘ring.'));
    }
  };
  card.appendChild(btn);
  card.appendChild(out);
  v.appendChild(card);
}

/* ================= 3. HISOBIM ================= */
const MOOD = { 1: '😢', 2: '😕', 3: '😐', 4: '🙂', 5: '😍' };

function moodSection(v) {
  const mine = (ME && ME.mood) || 0;
  const card = h('div', 'card');
  card.appendChild(h('h2', '', '💚 Kayfiyat barometri'));
  card.appendChild(h('p', '', mine
    ? 'Bugungi kayfiyatingiz: ' + (MOOD[mine] || '')
    : 'Bugun o‘zingizni qanday his qilyapsiz?'));
  const row = h('div', 'chips');
  Object.keys(MOOD).forEach((k) => {
    const b = h('button', 'chip' + (String(mine) === k ? ' on' : ''), MOOD[k]);
    b.style.fontSize = '21px';
    b.style.minWidth = '54px';
    b.onclick = async () => {
      haptic();
      const r = await api('mood', { m: Number(k) });
      if (!r.ok) return alert(mapErr(r.err));
      if (ME) { ME.mood = r.mood; ME.partnerMood = r.partnerMood; }
      setTab('me');
    };
    row.appendChild(b);
  });
  card.appendChild(row);
  if (ME && ME.partnerMood) {
    card.appendChild(h('p', 'hint', 'Juftingiz bugun: ' + (MOOD[ME.partnerMood] || '')));
  } else if (ME && ME.pair) {
    card.appendChild(h('p', 'hint', 'Juftingiz hali kayfiyatini belgilamadi.'));
  }
  v.appendChild(card);
}

async function couponsSection(v) {
  const r = await api('coupons');
  if (!r.ok) {
    if (r.err === 'auth') { await authCard(v, r.why); }
    return;
  }
  const c = h('div', 'card');
  c.appendChild(h('h2', '', '🎟️ Sevgi biletlari'));
  if (!r.pair) {
    c.appendChild(h('p', '', 'Bilet yuborish uchun avval juftingiz bilan yarashing ❤️'));
    v.appendChild(c);
    return;
  }
  const active = (r.coupons || []).filter((x) => !x.mine && x.status === 'active');
  if (active.length) {
    active.forEach((x) => {
      const row = h('div', 'coupon');
      const left = h('div');
      left.appendChild(h('b', '', x.title));
      left.appendChild(h('small', '', fmtDate(x.ts)));
      row.appendChild(left);
      const b = h('button', 'btn btn-main', 'Ishlatish');
      b.onclick = async () => {
        if (!confirm('«' + x.title + '» ishlatilsinmi?')) return;
        b.disabled = true;
        const rr = await api('coupon_use', { id: x.id });
        if (!rr.ok) { b.disabled = false; return alert(mapErr(rr.err)); }
        haptic('heavy');
        confetti();
        setTab('me');
      };
      row.appendChild(b);
      c.appendChild(row);
    });
  } else {
    c.appendChild(h('p', 'hint', 'Hozircha faol bilet yo‘q.'));
  }
  c.appendChild(h('p', 'hint', r.prem
    ? 'Premium: cheksiz bilet yuborish'
    : 'Bepul: kuniga ' + r.freePerDay + ' ta · qoldi ' + (r.left == null ? 0 : r.left)));
  const sel = document.createElement('select');
  sel.className = 'sel';
  r.titles = r.titles || [];
  r.titles.forEach((t) => {
    const o = document.createElement('option');
    o.value = t;
    o.textContent = t;
    sel.appendChild(o);
  });
  c.appendChild(sel);
  const sb = h('button', 'btn btn-ghost', '🎁 Bilet yuborish');
  sb.style.marginTop = '8px';
  sb.onclick = async () => {
    sb.disabled = true;
    const rr = await api('coupon_new', { title: sel.value });
    sb.disabled = false;
    if (!rr.ok) return alert(mapErr(rr.err));
    haptic();
    alert('Bilet yuborildi 🎟️');
    setTab('me');
  };
  c.appendChild(sb);

  const used = (r.coupons || []).filter((x) => x.status === 'used').slice(0, 4);
  if (used.length) {
    c.appendChild(h('p', 'hint', 'Oxirgi ishlatilganlar:'));
    used.forEach((x) => {
      const row = h('div', 'coupon');
      const left = h('div');
      left.appendChild(h('b', '', x.title));
      left.appendChild(h('small', '', (x.mine ? 'siz yubordingiz' : 'siz ishlatdingiz')
        + ' · ' + fmtDate(x.usedTs || x.ts)));
      row.appendChild(left);
      c.appendChild(row);
    });
  }

  /* qisqa ma'lumot: bilet nima va qanday ishlaydi (bo'lim pastida) */
  const info = h('div', 'coupon-info');
  info.appendChild(h('b', '', 'Bu nima?'));
  info.appendChild(h('p', '',
    'Bilet — juftingizga beradigan va’dangiz. U «Ishlatish» bosgach, keyin '
    + 'shu narsani so‘rash huquqiga ega bo‘ladi (masalan, kinoni u tanlaydi).'));
  info.appendChild(h('p', 'hint',
    'Bepul: kuniga 1 ta · Premium: cheksiz. Bilet bir marta ishlaydi va faqat '
    + 'qabul qiluvchi ishlata oladi.'));
  c.appendChild(info);

  v.appendChild(c);
}

/* 📊 Haftalik juftlik hisoboti (premium) */
async function reportSection(v) {
  const r = await api('report');
  if (!r.ok) return;
  const s = r.report || {};
  const c = h('div', 'card');
  c.appendChild(h('h2', '', '📊 Haftalik hisobot'));
  const g = h('div', 'stat-grid');
  const cell = (v2, lb) => {
    const d = h('div', 'stat');
    d.appendChild(h('b', '', v2));
    d.appendChild(h('small', '', lb));
    return d;
  };
  g.appendChild(cell('💌 ' + (s.letters || 0), 'xat'));
  g.appendChild(cell('🎮 ' + (s.gamesTotal || 0), 'o‘yin'));
  g.appendChild(cell('⭐ ' + (s.pts || 0), 'juftlik bali'));
  g.appendChild(cell('🔥 ' + (s.streak || 0), 'kun seriya'));
  c.appendChild(g);

  const names = s.gameNames || {};
  const ids = Object.keys(s.games || {});
  if (ids.length) {
    const max = Math.max.apply(null, ids.map((k) => s.games[k])) || 1;
    const bars = h('div');
    bars.style.cssText = 'display:flex;flex-direction:column;gap:7px;margin-top:14px';
    ids.slice(0, 6).forEach((k) => {
      const row = h('div');
      row.style.cssText = 'display:flex;align-items:center;gap:9px;font-size:12px';
      const nm = h('span', '', names[k] || k);
      nm.style.cssText = 'flex:0 0 118px;opacity:.82;overflow:hidden;'
        + 'text-overflow:ellipsis;white-space:nowrap';
      const tr = h('div');
      tr.style.cssText = 'flex:1;height:8px;border-radius:99px;'
        + 'background:rgba(255,255,255,.1);overflow:hidden';
      const fl = h('i');
      fl.style.cssText = 'display:block;height:100%;border-radius:99px;'
        + 'background:linear-gradient(90deg,var(--pink),var(--gold));width:'
        + Math.round((s.games[k] / max) * 100) + '%';
      tr.appendChild(fl);
      row.appendChild(nm);
      row.appendChild(tr);
      bars.appendChild(row);
    });
    c.appendChild(bars);
  }
  v.appendChild(c);
}

async function viewMe(v) {
  if (!ME) {
    v.appendChild(h('div', 'splash', 'Yuklanmoqda…'));
    const r = await api('me');
    if (!r.ok) {
      v.innerHTML = '';
      if (r.err === 'auth') { authCard(v, r.why); return; }
      v.appendChild(h('p', 'hint', 'Ilovani botdan oching')); return;
    }
    ME = r;
  }
  v.innerHTML = '';
  if (ME.pts != null) $('pill').textContent = ME.pts + ' ball';

  const hi = h('div', 'card');
  hi.appendChild(h('h2', '', 'Salom, ' + (ME.user.name || "Do'st")));
  hi.appendChild(h('p', '', ME.pair ? 'Juftingiz bilan ulangansiz ❤️' : 'Hali juft ulanmagansiz'));
  v.appendChild(hi);

  const gr = h('div', 'stat-grid');
  const s = (val, lab) => { const d = h('div', 'stat'); d.appendChild(h('b', '', val)); d.appendChild(h('small', '', lab)); return d; };
  gr.appendChild(s(ME.streak || 0, 'kun ketma-ket'));
  gr.appendChild(s(ME.pts || 0, 'juftlik bali'));
  gr.appendChild(s(ME.days || 0, 'birga kunlar'));
  gr.appendChild(s(ME.letters || 0, 'xatlar'));
  v.appendChild(gr);

  moodSection(v);

  const pr = h('div', 'card');
  pr.appendChild(h('h2', '', '💎 Premium'));
  if (ME.prem) pr.appendChild(h('p', '', 'Faol — ' + ME.premDays + ' kun qoldi'));
  else {
    pr.appendChild(h('p', '', 'Cheksiz xat · AI yordamchi · 10 shablon · ovozli xat · AI maslahat'));
    const pz = h('div', 'price');
    const PR = ME.prices || { month: 50, year: 500, gift: 80 };
    const pm = h('div'); pm.appendChild(h('b', '', PR.month + ' ⭐')); pm.appendChild(h('small', '', '1 oy'));
    const py = h('div'); py.appendChild(h('b', '', PR.year + ' ⭐')); py.appendChild(h('small', '', '1 yil + 2 oy'));
    const pg = h('div'); pg.appendChild(h('b', '', PR.gift + ' ⭐')); pg.appendChild(h('small', '', 'sovg\'a'));
    pz.appendChild(pm); pz.appendChild(py); pz.appendChild(pg);
    pr.appendChild(pz);

    const bp = h('button', 'btn btn-main', '💎 Premium olish');
    bp.style.marginTop = '10px';
    bp.onclick = async () => {
      haptic();
      bp.disabled = true;
      bp.textContent = 'Invoys yaratilmoqda…';
      const r = await api('invoice');
      bp.disabled = false;
      bp.textContent = '💎 Premium olish';
      if (!r.ok) {
        return alert(r.err === 'no_token'
          ? 'To‘lov tizimi hozircha sozlanmagan.'
          : 'Invoys yaratib bo‘lmadi, keyinroq urinib ko‘ring.');
      }
      try {
        if (tg && tg.openInvoice) {
          tg.openInvoice(r.link, (res) => {
            try {
              api('me').then((m) => {
                if (m.ok) { ME = m; setTab('me'); }
              });
            } catch (e) { /* jim */ }
          });
        } else {
          alert('Shu Ilova versiyasi invoysni qo‘llab-quvvatlamaydi. '
            + 'Botdagi «💎 Premium» orqali oling.');
        }
      } catch (e) {
        alert('Xatolik yuz berdi.');
      }
    };
    pr.appendChild(bp);
    pr.appendChild(h('p', 'hint', 'To‘lov Telegram Stars (XTR) bilan amalga oshiradi. '
      + 'Premium: cheksiz xat, AI yordamchi, barcha shablonlar va o’yinlar.'));
  }
  v.appendChild(pr);

  /* --- 🏛 Muzey (xotira arxivi, faqat siz) --- */
  const mu = h('div', 'card');
  mu.appendChild(h('h2', '', '🏛 Xotira muzeyi'));
  mu.appendChild(h('p', '', 'Birga o\'tgan xotiralar, rasmlar va xatlar shu yerda saqlanadi. Faqat siz ko\'ra olasiz, hech kimga yuborilmaydi.'));
  const openMu = h('button', 'btn btn-main', '🏛 Muzeykir');
  openMu.style.marginTop = '8px';
  openMu.onclick = async () => {
    haptic();
    const base = location.pathname.slice(0, location.pathname.lastIndexOf('/') + 1);
    location.href = base + 'museum.html';
  };
  mu.appendChild(openMu);
  v.appendChild(mu);

  /* --- taklif / eslatmalar --- */
  const rf = h('div', 'card');
  rf.appendChild(h('h2', '', '🎁 Do‘stlarni taklif qilish'));
  rf.appendChild(h('p', '', 'Har bir taklif: +10 ball · 3 ta — 7 kun premium, 10 ta — 30 kun'));
  rf.appendChild(h('p', 'hint',
    'Bosganlar: ' + (ME.refs || 0) + ' · Birinchi xat yozganlar: ' + (ME.refsOk || 0)));
  if (ME.invite) {
    const lk = h('p', 'hint', ME.invite);
    lk.style.cssText = 'word-break:break-all;font-size:12px';
    rf.appendChild(lk);
    const cp = h('button', 'btn btn-ghost', '📋 Havolani nusxalash');
    cp.onclick = () => { navigator.clipboard.writeText(ME.invite); alert('Nusxalandi ✅'); };
    rf.appendChild(cp);
    const sh = h('button', 'btn btn-main', '📤 Do‘stga yuborish');
    sh.style.marginTop = '8px';
    sh.onclick = () => {
      const u = 'https://t.me/share/url?url=' + encodeURIComponent(ME.invite)
        + '&text=' + encodeURIComponent('Senga bir xat bor 💌');
      if (tg && tg.openTelegramLink) tg.openTelegramLink(u); else window.open(u);
    };
    rf.appendChild(sh);
  } else {
    rf.appendChild(h('p', 'hint',
      'Havola hozircha mavjud emas (BOT_USERNAME sozlanmagan). Botda /invite dan foydalaning.'));
  }
  const rm = h('button', 'btn btn-ghost',
    ME.remind ? '🔕 Eslatmalarni o‘chirish' : '🔔 Eslatmalarni yoqish');
  rm.style.marginTop = '8px';
  rm.onclick = async () => {
    haptic();
    const r = await api('remind', { on: !ME.remind });
    if (r && r.ok) {
      ME.remind = r.remind;
      rm.textContent = ME.remind ? '🔕 Eslatmalarni o‘chirish' : '🔔 Eslatmalarni yoqish';
    }
  };
  rf.appendChild(rm);
  v.appendChild(rf);

  /* Har bir bo'lim mustaqil: bittasi xato bersa qolganlari ishlayveradi
     (avval bitta await xato butun "Hisobim" + "Bizning hikoya" ni tushirar edi) */
  const one = async (fn) => { try { await fn(v); } catch (e) { console.warn('bo‘lim:', e); } };
  await one(couponsSection);
  if (ME.prem) await one(reportSection);
  await one(storySection);

  const tip = h('div', 'card');
  tip.appendChild(h('h2', '', '💡 Bugungi savol'));
  tip.appendChild(h('p', '', ME.mission || '—'));
  const ansBtn = h('button', 'btn btn-main', '✍️ Javob berish');
  ansBtn.style.marginTop = '12px';
  ansBtn.onclick = async () => {
    haptic();
    const r = await api('games');
    if (!r.ok || !r.pair) return alert('Avval juftingiz bilan yarashing ❤️');
    const kq = (r.games || []).find((x) => x.id === 'kq');
    if (!kq) return alert("O'yin topilmadi");
    if (kq.done) return alert('Bugun javob bergansiz ✅');
    document.querySelectorAll('.tabs button').forEach((b) => b.classList.toggle('on', b.dataset.tab === 'games'));
    playGame($('view'), kq);
  };
  tip.appendChild(ansBtn);
  v.appendChild(tip);
}

/* ================= 4. XOTIRALAR ================= */
async function capsulesSection(v) {
  const r = await api('capsules');
  if (!r.ok) {
    if (r.err === 'auth') { await authCard(v, r.why); }
    return;
  }
  const days = r.days || [];
  const themes = r.themes || [];
  const caps = r.capsules || [];
  const c = h('div', 'card');
  c.appendChild(h('h2', '', '⏳ Vaqt kapsulasi'));
  if (!r.prem) {
    c.appendChild(h('p', '', 'Kelajakdagi sanaga xat qulflang — vaqti kelganda '
      + 'o‘zi ochiladi va xabarnoma keladi.'));
    c.appendChild(h('p', 'hint', 'Premium funksiya 💎 — botdagi «💎 Premium» '
      + 'tugmasidan oling.'));
    v.appendChild(c);
    return;
  }
  c.appendChild(h('p', 'hint', 'Kuniga ' + r.limit + ' ta · qoldi: '
    + (r.left == null ? '—' : r.left)));
  const ta = document.createElement('textarea');
  ta.maxLength = r.maxText;
  ta.placeholder = 'Kelajakdagi xat (' + r.maxText + ' belgi)...';
  ta.style.cssText = 'width:100%;min-height:110px;margin-top:10px;border-radius:14px;'
    + 'border:1px solid rgba(255,255,255,.18);background:rgba(255,255,255,.08);'
    + 'color:#fff3f7;padding:12px;font:400 15px Nunito;resize:none';
  c.appendChild(ta);

  const chips = h('div', 'chips');
  let selDays = (days[0] && days[0].days) || 30;
  days.forEach((d) => {
    const b = h('button', 'chip' + (d.days === selDays ? ' on' : ''), d.label);
    b.onclick = () => {
      haptic();
      selDays = d.days;
      chips.querySelectorAll('.chip').forEach((x) => x.classList.remove('on'));
      b.classList.add('on');
    };
    chips.appendChild(b);
  });
  c.appendChild(chips);

  const sel = document.createElement('select');
  sel.className = 'sel';
  themes.filter((t) => t.ok || r.prem).forEach((t) => {
    const o = document.createElement('option');
    o.value = t.id;
    o.textContent = t.name + (t.prem ? ' 💎' : '');
    sel.appendChild(o);
  });
  c.appendChild(sel);

  const btn = h('button', 'btn btn-main', '🔒 Qulflash');
  btn.style.marginTop = '10px';
  const out = h('div');
  out.style.display = 'none';
  btn.onclick = async () => {
    const text = ta.value.trim();
    if (!text) return alert('Xat matnini yozing');
    btn.disabled = true;
    btn.textContent = 'Qulflanmoqda…';
    const rr = await api('capsule_new', { text, days: selDays, theme: sel.value });
    btn.disabled = false;
    btn.textContent = '🔒 Qulflash';
    if (!rr.ok) return alert(mapErr(rr.err));
    confetti();
    out.style.display = 'block';
    out.innerHTML = '';
    out.appendChild(h('h2', '', '✅ Kapsula qulflandi'));
    out.appendChild(h('p', 'hint', 'Ochilish sanasi: ' + fmtDate(rr.openAt)));
    if (rr.link) {
      out.appendChild(h('div', 'linkbox', rr.link));
      const cp = h('button', 'btn btn-ghost', '📋 Nusxalash');
      cp.style.marginTop = '8px';
      cp.onclick = () => { navigator.clipboard.writeText(rr.link); alert('Nusxalandi ✅'); };
      out.appendChild(cp);
      const sh = h('button', 'btn btn-main', '📤 Yuborish');
      sh.style.marginTop = '8px';
      sh.onclick = () => {
        const u = 'https://t.me/share/url?url=' + encodeURIComponent(rr.link)
          + '&text=' + encodeURIComponent('Senga vaqt kapsulasi ⏳');
        if (tg && tg.openTelegramLink) tg.openTelegramLink(u); else window.open(u);
      };
      out.appendChild(sh);
    } else {
      out.appendChild(h('p', 'hint', 'Havola uchun BOT_USERNAME sozlanmagan.'));
    }
    ta.value = '';
    v.appendChild(out);
    out.scrollIntoView({ behavior: 'smooth' });
  };
  c.appendChild(btn);
  v.appendChild(c);

  if (caps.length) {
    const l = h('div', 'card');
    l.appendChild(h('h2', '', '📜 Mening kapsulalarim'));
    caps.forEach((x) => {
      const row = h('div', 'coupon');
      const left = h('div');
      left.appendChild(h('b', '', x.opened ? '✅ Ochildi'
        : (x.due ? '⏰ Vaqti keldi' : '🔒 Qulflangan')));
      left.appendChild(h('small', '', fmtDate(x.openAt)
        + (x.preview ? ' · «' + x.preview.slice(0, 26) + '…»' : '')));
      row.appendChild(left);
      if (x.link) {
        const b = h('button', 'btn btn-ghost', '📋');
        b.onclick = () => { navigator.clipboard.writeText(x.link); alert('Nusxalandi ✅'); };
        row.appendChild(b);
      }
      l.appendChild(row);
    });
    v.appendChild(l);
  }
}

async function viewMemory(v) {
  v.appendChild(h('div', 'splash', 'Yuklanmoqda…'));
  const r = await api('library');
  v.innerHTML = '';
  if (!r.ok) {
    if (r.err === 'auth') { authCard(v, r.why); return; }
    v.appendChild(h('p', 'hint', 'Ilovani botdan oching')); return;
  }
  await capsulesSection(v);
  if (!(r.letters || []).length) {
    const c = h('div', 'card');
    c.appendChild(h('h2', '', '📖 Xotiralar'));
    c.appendChild(h('p', '', "Hali xat yo'q. Birinchi xatni yozing!"));
    v.appendChild(c); return;
  }
  (r.letters || []).forEach((x) => {
    const d = h('div', 'mem');
    d.appendChild(h('div', 't', '«' + x.text.slice(0, 120) + (x.text.length > 120 ? '…' : '') + '»'));
    const dt = new Date(x.ts * 1000).toLocaleDateString('uz');
    d.appendChild(h('div', 'm', (x.mine ? 'siz →' : '→ siz') + ' · ' + dt + ' · ' + (THEME_NAMES[x.theme] || 'Klassik')));
    const ab = h('button', 'btn btn-ghost btn-sm', '✨ Animatsiya bilan ochish');
    ab.style.marginTop = '8px';
    ab.style.width = '100%';
    ab.onclick = () => openLetterAnim(x);
    d.appendChild(ab);
    v.appendChild(d);
  });
  const _shown = (r.letters || []).length;
  if ((r.total || 0) > _shown) {
    const c = h('div', 'card');
    c.appendChild(h('h2', '', '🔒 Yashirilgan xotiralar'));
    c.appendChild(h('p', 'hint', (r.total || 0) + ' ta xat yozilgan, hozir '
      + _shown + ' tasi ko‘rsatilmoqda. Premium bilan barchasi ochiqadi 💎'));
    v.appendChild(c);
  }
}

/* Xatni animatsion sahifada ochish (konvert → atirgul → ism) */
function openLetterAnim(x) {
  haptic();
  const q = new URLSearchParams({
    name: (ME && ME.partner) || '',
    text: x.text || '',
    theme: x.theme || 'classic',
    l: String(x.id),
  });
  window.location.href = 'letter.html?' + q.toString();
}

/* ================= 5. BOG'IM ================= */
const STAGES = [
  { min: 0, icon: '🌱', name: "Urug'" }, { min: 20, icon: '🌿', name: 'Nihol' },
  { min: 50, icon: '🌳', name: 'Yosh daraxt' }, { min: 100, icon: '🌸', name: 'Gullagan daraxt' },
  { min: 200, icon: '🍎', name: 'Mevali daraxt' }, { min: 350, icon: '✨', name: "Afsonaviy bog'" },
];
async function viewGarden(v) {
  if (!ME) {
    v.appendChild(h('div', 'splash', 'Yuklanmoqda…'));
    const r = await api('me');
    if (r.err === 'auth') { authCard(v, r.why); return; }
    if (r.ok) ME = r;
    else {                     /* tarmoq/ server xatosi — bo‘limni yo‘qotmaymiz */
      v.innerHTML = '';
      const c = h('div', 'card');
      c.appendChild(h('h2', '', "🌱 Bog'im"));
      c.appendChild(h('p', 'hint', 'Ma’lumotni yuklab bo‘lmadi. Internetni tekshiring.'));
      const b = h('button', 'btn btn-ghost', '🔄 Qayta urinish');
      b.onclick = () => setTab('garden');
      c.appendChild(b);
      v.appendChild(c);
      return;
    }
  }
  v.innerHTML = '';
  const pts = (ME && ME.pts) || 0;
  let i = 0; STAGES.forEach((s, k) => { if (pts >= s.min) i = k; });
  const cur = STAGES[i], nx = STAGES[i + 1];

  v.appendChild(h('div', 'gplant', cur.icon));
  const t = h('div', 'card');
  t.appendChild(h('h2', '', cur.name));
  t.appendChild(h('p', '', nx ? (nx.min - pts) + ' ball qolgach ' + nx.icon + ' ' + nx.name + " bo'ladi" : 'Eng yuqori bosqichga yetdingiz!'));
  const bar = h('div', 'qbar'); const f = h('b');
  f.style.width = (nx ? Math.round(((pts - cur.min) / (nx.min - cur.min)) * 100) : 100) + '%';
  bar.appendChild(f); bar.style.marginTop = '12px'; t.appendChild(bar);
  v.appendChild(t);

  const grid = h('div', 'ggrid');
  const st = (ME && ME.streak) || 0;
  for (let d = 0; d < 28; d++) grid.appendChild(h('div', 'gday' + (d >= 28 - st ? ' on' : ''), d >= 28 - st ? '🌸' : '·'));
  const g = h('div', 'card'); g.appendChild(h('h2', '', 'Gulzorimiz')); g.appendChild(grid);
  g.appendChild(h('p', 'hint', 'Har kuni botga kirib o\'ynang — gul o\'sadi'));
  v.appendChild(g);
}

/* ================= konfetti ================= */
function confetti() {
  const cv = $('confetti'); const ctx = cv.getContext && cv.getContext('2d');
  if (!ctx) return;
  const dpr = window.devicePixelRatio || 1;
  cv.width = innerWidth * dpr; cv.height = innerHeight * dpr; ctx.scale(dpr, dpr);
  const cols = ['#E91E63', '#9C27B0', '#FFD700', '#fff', '#4CAF50', '#ff7aa8'];
  const ps = Array.from({ length: 110 }, () => ({
    x: innerWidth / 2 + (Math.random() - .5) * 160, y: innerHeight / 3,
    vx: (Math.random() - .5) * 10, vy: Math.random() * -12 - 3,
    s: Math.random() * 8 + 4, c: cols[(Math.random() * cols.length) | 0],
    r: Math.random() * Math.PI, vr: (Math.random() - .5) * .3, sp: Math.random() * .07,
  }));
  (function frame() {
    ctx.clearRect(0, 0, innerWidth, innerHeight);
    let alive = false;
    for (const p of ps) {
      p.x += p.vx; p.y += p.vy; p.vy += .27; p.vx *= .995; p.r += p.vr;
      const w = p.s * Math.abs(Math.cos(p.sp += .06));
      ctx.save(); ctx.translate(p.x, p.y); ctx.rotate(p.r); ctx.fillStyle = p.c;
      ctx.fillRect(-w / 2, -p.s / 2, w, p.s); ctx.restore();
      if (p.y < innerHeight + 60) alive = true;
    }
    if (alive) requestAnimationFrame(frame); else ctx.clearRect(0, 0, innerWidth, innerHeight);
  })();
}

/* fon yuraklari */
(function hearts() {
  const box = document.querySelector('.hearts');
  for (let i = 0; i < 12; i++) {
    const s = h('span', '', ['❤️', '💗', '💜'][(Math.random() * 3) | 0]);
    s.style.left = Math.random() * 100 + 'vw';
    s.style.fontSize = (12 + Math.random() * 22) + 'px';
    s.style.animationDuration = (9 + Math.random() * 10) + 's';
    s.style.animationDelay = (-Math.random() * 12) + 's';
    box.appendChild(s);
  }
})();

/* ================= TIZIM RANGLARI (Telegram themeParams) ================= */
/* Telegram'ning foydalanuvchi tanlagan accent/Chrome ranglarini CSS
   o'zgaruvchilariga yuklaydi. Matn rangi (text_color) atayin almashtirilmaydi —
   ilova qorong'i dizaynda, Telegram light rejimi matnni o'qib bo'lmaydigan
   qilib qoldirardi. */
function applyThemeParams() {
  const tp = (tg && tg.themeParams) || null;
  if (!tp) return false;
  const s = document.documentElement.style;
  if (tp.button_color) s.setProperty('--tg-btn', tp.button_color);
  if (tp.button_text_color) s.setProperty('--tg-btn-text', tp.button_text_color);
  if (tp.link_color) s.setProperty('--tg-link', tp.link_color);
  if (tp.hint_color) s.setProperty('--tg-hint', tp.hint_color);
  if (tp.secondary_bg_color) s.setProperty('--tg-secondary-bg', tp.secondary_bg_color);
  // Telegram interfeysi (header, status bar) ilovaning rejasiga moslashadi
  try {
    if (tg.setBackgroundColor && tp.bg_color) tg.setBackgroundColor(tp.bg_color);
    if (tg.setHeaderColor) tg.setHeaderColor(tp.header_bg_color || tp.secondary_bg_color || '');
  } catch (e) { /* jim */ }
  // Meta-ni yangilaymiz (brauzer paneli rangi)
  try {
    const mc = document.querySelector('meta[name=theme-color]');
    if (mc && tp.bg_color) mc.setAttribute('content', tp.bg_color);
  } catch (e) { /* jim */ }
  return true;
}

/* ================= START ================= */
(async function start() {
  try {
    applyThemeParams();
    tiltView();
    if (CAPSULE_TOKEN) {
      const nav = document.querySelector('.tabs');
      if (nav) nav.style.display = 'none';
      viewCapsuleOpen($('view'), CAPSULE_TOKEN);
      return;
    }
    if (LETTER) {
      const nav = document.querySelector('.tabs');
      if (nav) nav.style.display = 'none';
      letterOpen($('view'));
      return;
    }
    if (!tg.initData) {
      const nav = document.querySelector('.tabs');
      if (nav) nav.style.display = 'none';
      const hasSdk = !!(window.Telegram && window.Telegram.WebApp);
      authCard($('view'), hasSdk ? 'no_init' : 'no_sdk');
      return;
    }
    const r = await api('me');
    if (!r.ok && r.err === 'auth') {
      const nav = document.querySelector('.tabs');
      if (nav) nav.style.display = 'none';
      authCard($('view'), r.why);
      return;
    }
    if (r.ok) { ME = r; $('pill').textContent = (r.pts || 0) + ' ball'; }
    setTab('write');
  } finally {
    hideSplash();
  }
})();
