// tests/ui_router.test.cjs — ui/router.js (hash tabanlı derin bağlantı) davranış testleri
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

const NOTE_ID = '3f2c1a9e-8b7d-4c6e-9f1a-2b3c4d5e6f70';
const settle = () => new Promise((r) => setImmediate(r));

function makeEnv({ hash = '', session = null } = {}) {
  const docListeners = {};
  const winListeners = {};
  const writes = [];
  const loc = { pathname: '/', search: '', hash, get href() { return `https://fvg.example${this.pathname}${this.search}${this.hash}`; } };
  const setUrl = (url) => {
    const i = url.indexOf('#');
    loc.hash = i >= 0 ? url.slice(i) : '';
    const pre = i >= 0 ? url.slice(0, i) : url;
    const q = pre.indexOf('?');
    loc.pathname = q >= 0 ? pre.slice(0, q) : pre;
    loc.search = q >= 0 && q < pre.length - 1 ? pre.slice(q) : '';
  };
  const ctx = {
    console, URLSearchParams, setTimeout, clearTimeout, Promise, queueMicrotask,
    location: loc,
    history: {
      pushState(_s, _t, url) { writes.push(['push', url]); setUrl(url); },
      replaceState(_s, _t, url) { writes.push(['replace', url]); setUrl(url); },
    },
    document: { readyState: 'loading', addEventListener(t, fn) { (docListeners[t] ||= []).push(fn); } },
    addEventListener(t, fn) { (winListeners[t] ||= []).push(fn); },
    navigator: {},
    calls: [],
  };
  ctx.window = ctx;
  if (session) ctx.SinyalciSession = session;
  vm.createContext(ctx);
  vm.runInContext(fs.readFileSync('ui/router.js', 'utf8'), ctx);
  return {
    ctx, loc, writes,
    async boot() { for (const fn of docListeners.DOMContentLoaded || []) await fn(); await settle(); },
    async nav(h) { loc.hash = h; for (const fn of winListeners.popstate || []) fn(); for (const fn of winListeners.hashchange || []) fn(); await settle(); },
  };
}

// Uygulama sekme değiştiricisini taklit eder (index.html switchTab → AppRouter.setTab)
function stubSwitchTab(env, { deny = [] } = {}) {
  env.ctx.switchTab = (tab) => {
    env.ctx.calls.push(`tab:${tab}`);
    if (deny.includes(tab)) return false;
    env.ctx.AppRouter.setTab(tab);
    return true;
  };
}

test('parse/build round-trip covers every route', () => {
  const { ctx } = makeEnv();
  const R = ctx.AppRouter;
  const hashes = [
    '#/kokpit', '#/kokpit/XAUUSD', '#/kokpit/XAUUSD/M15', '#/islemler',
    '#/sinyaller/canli', '#/sinyaller/canli/emir/123', '#/sinyaller/canli/sinyal/456',
    '#/sinyaller/canli/radar/NAS100', '#/sinyaller/gecmis', '#/sinyaller/gecmis/sinyal/456?tf=M15',
    '#/sinyaller/backtest', '#/sinyaller/backtest/kosu/52', '#/sinyaller/backtest/kosu/52/islem/1834',
    '#/strateji/ozet', '#/strateji/grafik', '#/ayarlar/strateji', '#/ayarlar/sistem', '#/ayarlar/kullanici',
    '#/ayarlar/admin', '#/bilgi', '#/backtest', '#/backtest/kosu/52', '#/backtest/deney/E19',
    '#/backtest/deney/P3A_WIDER_P2_F', '#/notlar', `#/notlar/${NOTE_ID}`,
  ];
  for (const h of hashes) assert.equal(R.build(R.parse(h)), h, h);
});

test('parse maps signals selections to the kinds SignalsPage uses', () => {
  const R = makeEnv().ctx.AppRouter;
  assert.deepEqual(JSON.parse(JSON.stringify(R.parse('#/sinyaller/canli/emir/7').signals)),
    { side: 'live', tf: 'H1', runId: null, sel: { kind: 'open_order', tradeId: 7 } });
  assert.equal(R.parse('#/sinyaller/canli/sinyal/8').signals.sel.kind, 'active_signal');
  assert.equal(R.parse('#/sinyaller/gecmis/sinyal/8').signals.sel.kind, 'history_signal');
  const bt = R.parse('#/sinyaller/backtest/kosu/52/islem/9').signals;
  assert.equal(bt.runId, 52);
  assert.deepEqual(JSON.parse(JSON.stringify(bt.sel)), { kind: 'bt_trade', runId: 52, tradeId: 9 });
});

test('parse rejects malformed ids, symbols, codes and unknown tabs', () => {
  const R = makeEnv().ctx.AppRouter;
  assert.equal(R.parse(''), null);
  assert.equal(R.parse('#/bilinmeyen'), null);
  assert.equal(R.parse('#javascript:alert(1)'), null);
  assert.equal(R.parse('#/sinyaller/canli/emir/abc').signals.sel, null);
  assert.equal(R.parse('#/sinyaller/canli/emir/0123').signals.sel, null);
  assert.equal(R.parse('#/sinyaller/canli/emir/99999999999').signals.sel, null);
  assert.equal(R.parse('#/sinyaller/canli/radar/%3Cscript%3E').signals.sel, null);
  assert.equal(R.parse('#/sinyaller/gecmis/emir/5').signals.sel, null);
  assert.equal(R.parse('#/kokpit/%3Cimg%20onerror%3D1%3E').symbol, undefined);
  assert.equal(R.parse('#/kokpit/XAUUSD/D1').tf, undefined);
  assert.equal(R.parse('#/notlar/..%2F..%2Fetc').noteId, undefined);
  assert.equal(R.parse('#/backtest/deney/e19;drop').btlab, null);
  assert.equal(R.parse('#/sinyaller/gecmis?tf=W1').signals.tf, 'H1');
  assert.equal(R.parse('#/sinyaller/%E0%A4%A').tab, 'signals'); // bozuk yüzde kodlaması çökertmez
});

test('build omits default H1 and drops selections that do not belong to the side', () => {
  const R = makeEnv().ctx.AppRouter;
  assert.equal(R.build({ tab: 'signals', signals: { side: 'live', tf: 'H1', sel: null } }), '#/sinyaller/canli');
  assert.equal(R.build({ tab: 'signals', signals: { side: 'history', tf: 'M15', sel: { kind: 'open_order', tradeId: 3 } } }),
    '#/sinyaller/gecmis?tf=M15');
  assert.equal(R.build({ tab: 'signals', signals: { side: 'backtest', runId: 4, sel: { kind: 'history_signal', signalId: 1 } } }),
    '#/sinyaller/backtest/kosu/4');
  assert.equal(R.build({ tab: 'nope' }), '#/kokpit');
});

test('router never writes hash content into HTML', () => {
  const src = fs.readFileSync('ui/router.js', 'utf8');
  assert.doesNotMatch(src, /innerHTML|outerHTML|insertAdjacentHTML|document\.write|eval\(/);
});

test('empty hash boots to canonical cockpit address without a history entry', async () => {
  const env = makeEnv();
  stubSwitchTab(env);
  await env.boot();
  assert.deepEqual(env.writes, [['replace', '/#/kokpit']]);
});

test('writes before boot are held so the deep link is not overwritten', async () => {
  const env = makeEnv({ hash: '#/islemler' });
  stubSwitchTab(env);
  env.ctx.AppRouter.setTab('notes');           // ör. session.js uzmanı başka sekmeye atar
  await settle();
  assert.equal(env.writes.length, 0);
  assert.equal(env.loc.hash, '#/islemler');
  await env.boot();
  assert.ok(env.ctx.calls.includes('tab:operations'));
  assert.equal(env.loc.hash, '#/islemler');
  assert.ok(env.writes.every(([m]) => m === 'replace'));
});

test('boot waits for the session before switching tab', async () => {
  let release;
  const session = { me: null, ready: new Promise((r) => { release = r; }) };
  const env = makeEnv({ hash: '#/bilgi', session });
  stubSwitchTab(env);
  const booting = env.boot();
  await settle();
  assert.equal(env.ctx.calls.length, 0);
  release();
  await booting;
  await settle();
  assert.deepEqual(env.ctx.calls, ['tab:knowledge']);
});

test('denied tab link falls back and rewrites address to the visible tab', async () => {
  const env = makeEnv({ hash: '#/backtest/kosu/5' });
  stubSwitchTab(env, { deny: ['btlab'] });
  await env.boot();
  assert.equal(env.loc.hash, '#/kokpit');
  assert.equal(env.ctx.AppRouter.takePendingBt(), null);
});

test('tab change pushes once and same-tick selection is merged into that entry', async () => {
  const env = makeEnv();
  stubSwitchTab(env);
  await env.boot();
  env.writes.length = 0;
  env.ctx.switchTab('signals');
  env.ctx.AppRouter.update({ signals: { side: 'live', tf: 'H1', sel: { kind: 'open_order', tradeId: 5 } } });
  await settle();
  assert.deepEqual(env.writes, [['push', '/#/sinyaller/canli/emir/5']]);
  env.ctx.AppRouter.update({ signals: { side: 'live', tf: 'H1', sel: { kind: 'open_order', tradeId: 6 } } });
  await settle();
  assert.deepEqual(env.writes[1], ['replace', '/#/sinyaller/canli/emir/6']);
  env.ctx.AppRouter.update({ signals: { side: 'live', tf: 'H1', sel: { kind: 'open_order', tradeId: 6 } } });
  await settle();
  assert.equal(env.writes.length, 2, 'aynı adres tekrar yazılmaz');
});

test('signals deep link restores selection BEFORE the tab activates', async () => {
  const env = makeEnv({ hash: '#/sinyaller/gecmis/sinyal/42?tf=M15' });
  stubSwitchTab(env);
  env.ctx.SignalsPage = {
    restoreSelection(route, opts) {
      env.ctx.calls.push(`restore:${route.side}:${route.sel.kind}:${route.sel.signalId ?? route.sel.tradeId}:${route.tf}:${Boolean(opts && opts.activate)}`);
      env.ctx.AppRouter.update({ signals: route });
    },
  };
  await env.boot();
  assert.deepEqual(env.ctx.calls, ['restore:history:history_signal:42:M15:false', 'tab:signals']);
  assert.equal(env.loc.hash, '#/sinyaller/gecmis/sinyal/42?tf=M15');
  // Sinyaller zaten açıkken Geri/İleri: sekme yeniden açılmaz, seçim yerinde yüklenir
  env.ctx.calls.length = 0;
  await env.nav('#/sinyaller/canli/emir/9');
  assert.deepEqual(env.ctx.calls, ['restore:live:open_order:9:H1:true']);
});

test('back/forward applies tab; cancelled leave (notes draft) restores previous address', async () => {
  const env = makeEnv({ hash: '#/notlar' });
  stubSwitchTab(env, { deny: ['operations'] });
  env.ctx.NotesPage = { selectNote() {} };
  await env.boot();
  assert.equal(env.loc.hash, '#/notlar');
  await env.nav('#/islemler');
  assert.equal(env.loc.hash, '#/notlar');
  assert.equal(env.writes.at(-1)[0], 'replace');
});

test('cockpit: initial symbol/tf come from the link only when the symbol is watched', async () => {
  let env = makeEnv({ hash: '#/kokpit/XAUUSD/M15' });
  let out = env.ctx.AppRouter.initialCockpit(['EURUSD', 'XAUUSD'], 'EURUSD', 'H1');
  assert.deepEqual({ ...out }, { symbol: 'XAUUSD', tf: 'M15' });
  env = makeEnv({ hash: '#/kokpit/BTCUSD/H4' });
  out = env.ctx.AppRouter.initialCockpit(['EURUSD', 'XAUUSD'], 'EURUSD', 'H1');
  assert.deepEqual({ ...out }, { symbol: 'EURUSD', tf: 'H4' });
  env = makeEnv({ hash: '#/islemler' });
  out = env.ctx.AppRouter.initialCockpit(['EURUSD'], 'EURUSD', 'H1');
  assert.deepEqual({ ...out }, { symbol: 'EURUSD', tf: 'H1' });
});

test('cockpit back/forward switches symbol and tf only for watched symbols', async () => {
  const env = makeEnv({ hash: '#/kokpit/EURUSD/H1' });
  stubSwitchTab(env);
  env.ctx.selectSymbol = (s) => { env.ctx.calls.push(`sym:${s}`); env.ctx.AppRouter.update({ symbol: s }); };
  env.ctx.selectTimeframe = (t) => { env.ctx.calls.push(`tf:${t}`); env.ctx.AppRouter.update({ tf: t }); };
  env.ctx.AppRouter.initialCockpit(['EURUSD', 'XAUUSD'], 'EURUSD', 'H1');
  await env.boot();
  assert.deepEqual(env.ctx.calls, []);
  await env.nav('#/kokpit/XAUUSD/M15');
  assert.deepEqual(env.ctx.calls, ['sym:XAUUSD', 'tf:M15']);
  env.ctx.calls.length = 0;
  await env.nav('#/kokpit/GBPJPY/M15');
  assert.deepEqual(env.ctx.calls, []);
  assert.equal(env.loc.hash, '#/kokpit/XAUUSD/M15');
});

test('settings page from link is set before the tab loads; strategy subtab applied after', async () => {
  let env = makeEnv({ hash: '#/ayarlar/sistem' });
  env.ctx.switchTab = (t) => { env.ctx.calls.push(`tab:${t}:${env.ctx.activeSettingsPage}`); env.ctx.AppRouter.setTab(t); return true; };
  await env.boot();
  assert.deepEqual(env.ctx.calls, ['tab:settings:system']);

  env = makeEnv({ hash: '#/strateji/grafik' });
  stubSwitchTab(env);
  env.ctx.switchStrategySubtab = (s) => { env.ctx.calls.push(`sub:${s}`); env.ctx.AppRouter.update({ sub: s }); };
  await env.boot();
  assert.deepEqual(env.ctx.calls, ['tab:strategy', 'sub:guide']);
  assert.equal(env.loc.hash, '#/strateji/grafik');
  env.ctx.calls.length = 0;
  await env.nav('#/strateji');
  assert.deepEqual(env.ctx.calls, ['sub:summary']);
});

test('backtest lab: link is handed to loadBtLab once; when open, shown directly', async () => {
  const env = makeEnv({ hash: '#/backtest/deney/E19' });
  stubSwitchTab(env);
  env.ctx.btLabShowRun = (id) => { env.ctx.calls.push(`run:${id}`); env.ctx.AppRouter.update({ btlab: { kind: 'run', id } }); };
  env.ctx.btLabShowExperiment = (c) => { env.ctx.calls.push(`exp:${c}`); };
  await env.boot();
  assert.deepEqual(env.ctx.calls, ['tab:btlab']);
  assert.deepEqual({ ...env.ctx.AppRouter.takePendingBt() }, { kind: 'exp', code: 'E19' });
  assert.equal(env.ctx.AppRouter.takePendingBt(), null);
  env.ctx.calls.length = 0;
  await env.nav('#/backtest/kosu/52');
  assert.deepEqual(env.ctx.calls, ['run:52']);
  await env.nav('#/backtest/kosu/52');
  assert.deepEqual(env.ctx.calls, ['run:52'], 'aynı koşu yeniden yüklenmez');
});

test('notes link opens the tab then selects that note', async () => {
  const env = makeEnv({ hash: `#/notlar/${NOTE_ID.toUpperCase()}` });
  stubSwitchTab(env);
  env.ctx.NotesPage = { selectNote(id) { env.ctx.calls.push(`note:${id}`); env.ctx.AppRouter.update({ noteId: id }); } };
  await env.boot();
  assert.deepEqual(env.ctx.calls, ['tab:notes', `note:${NOTE_ID}`]);
  assert.equal(env.loc.hash, `#/notlar/${NOTE_ID}`);
});

test('copyLink flushes the pending address and copies the full URL', async () => {
  const env = makeEnv();
  stubSwitchTab(env);
  await env.boot();
  const copied = [];
  env.ctx.navigator.clipboard = { writeText: async (t) => { copied.push(t); } };
  env.ctx.AppRouter.update({ symbol: 'XAUUSD' });          // mikro görev beklemeden kopyala
  const btn = { textContent: '🔗 Link' };
  assert.equal(await env.ctx.AppRouter.copyLink(btn), true);
  assert.deepEqual(copied, ['https://fvg.example/#/kokpit/XAUUSD']);
  assert.match(btn.textContent, /Kopyalandı/);
});

test('login keeps only a safe in-app hash when returning after sign-in', async () => {
  const src = fs.readFileSync('ui/auth/login.js', 'utf8');
  async function run(hash) {
    const replaced = [];
    const els = {};
    const el = (id) => (els[id] ||= { id, value: id === 'login-username' ? 'admin' : 'pw', style: {}, textContent: '',
      disabled: false, addEventListener(t, fn) { this[`on${t}`] = fn; } });
    const ctx = {
      console, JSON, Promise,
      document: { getElementById: el },
      location: { hash },
      fetch: async () => ({ ok: true, json: async () => ({}) }),
    };
    ctx.window = ctx;
    ctx.window.location.replace = (u) => replaced.push(u);
    vm.createContext(ctx);
    vm.runInContext(src, ctx);
    await els['login-form'].onsubmit({ preventDefault() {} });
    return replaced[0];
  }
  assert.equal(await run('#/sinyaller/canli/emir/12'), '/#/sinyaller/canli/emir/12');
  assert.equal(await run('#/sinyaller/gecmis/sinyal/4?tf=M15'), '/#/sinyaller/gecmis/sinyal/4?tf=M15');
  assert.equal(await run(''), '/');
  assert.equal(await run('#javascript:alert(1)'), '/');
  assert.equal(await run('#/x"><img src=x onerror=1>'), '/');
});

// ------------------------------------------------------------------ Sinyaller sayfası ↔ adres
function signalsEnv({ activeTab = 'signals' } = {}) {
  const nodes = new Map();
  const node = (nid) => {
    if (!nodes.has(nid)) {
      const classes = new Set();
      nodes.set(nid, { id: nid, innerText: '', innerHTML: '', className: '', style: {}, dataset: {},
        setAttribute(k, v) { this[k] = v; },
        classList: { add: (x) => classes.add(x), remove: (x) => classes.delete(x), contains: (x) => classes.has(x),
          toggle(x, on) { const y = on === undefined ? !classes.has(x) : on; if (y) classes.add(x); else classes.delete(x); return y; } } });
    }
    return nodes.get(nid);
  };
  const urls = [];
  const updates = [];
  const ctx = vm.createContext({
    console, URLSearchParams, AbortController, setTimeout, clearTimeout, Map, Set, Date, Promise,
    document: { getElementById: node }, localStorage: { getItem: () => null, setItem() {} },
    activeTab,
    AppRouter: { update: (p) => updates.push(JSON.parse(JSON.stringify(p))) },
  });
  ctx.window = ctx;
  const load = (p) => vm.runInContext(fs.readFileSync(p, 'utf8'), ctx, { filename: p });
  load('ui/view_runtime.js');
  load('ui/signals/signals_state.js');
  ctx.SignalsState.apiJson = async (url) => {
    urls.push(url);
    if (url.includes('/feed?')) return { counts: {}, open_orders: [{ trade_id: 1, signal_id: 2, symbol: 'EURUSD' }], active_signals: [], radar_pairs: [], history_signals: [] };
    if (url.includes('/bt/runs/') && url.includes('/trades?')) return { trades: [{ run_id: 52, trade_id: 77, symbol: 'XAUUSD' }], summary: {}, total: 1 };
    if (url.endsWith('/bt/runs')) return { runs: [{ id: 52, metrics: {} }, { id: 9, metrics: {} }] };
    return { symbol: 'EURUSD', kind: 'x' };
  };
  ctx.SignalsSidebar = { render() {} };
  ctx.SignalsInspector = { renderAll() {}, renderMetricsCard() {}, renderHeader() {} };
  ctx.SignalsChart = { renderDetail() {}, resize() {}, onWsPrice() {}, refocus() {} };
  load('ui/signals/signals_bt_panel.js');
  load('ui/signals/signals_page.js');
  return { ctx, urls, updates, last: () => updates.filter((u) => u.signals).at(-1)?.signals };
}

test('signals: every selection change reports side/tf/run/selection to the router', async () => {
  const e = signalsEnv();
  e.ctx.SignalsPage.selectOpenOrder(5, 6, 'EURUSD');
  assert.deepEqual(e.last().sel, { kind: 'open_order', tradeId: 5, signalId: 6, symbol: 'EURUSD' });
  assert.equal(e.last().side, 'live');
  e.ctx.SignalsPage.setTimeframe('M15');
  assert.equal(e.last().tf, 'M15');
  e.ctx.SignalsPage.selectRadar('XAUUSD');
  assert.equal(e.last().sel.kind, 'live_radar');
  e.ctx.SignalsPage.selectBtTrade(52, 77, 'XAUUSD');
  assert.deepEqual(e.last().sel, { kind: 'bt_trade', runId: 52, tradeId: 77, symbol: 'XAUUSD' });
  e.ctx.SignalsPage.setSidebarTab('history');
  assert.equal(e.last().side, 'history');
  await settle();
});

test('signals: restore before activation loads exactly the linked record (no default pick)', async () => {
  const e = signalsEnv();
  e.ctx.SignalsPage.restoreSelection({ side: 'live', tf: 'M15', runId: null, sel: { kind: 'open_order', tradeId: 123 } }, { activate: false });
  assert.equal(e.urls.length, 0, 'sekme açılmadan istek yok');
  e.ctx.SignalsPage.onTabActivated();                 // switchTab('signals') yolu
  await settle(); await settle();
  assert.ok(e.urls.includes('/api/v1/signals-view/trade/123?tf=M15'));
  assert.equal(e.ctx.SignalsState.selected.tradeId, 123, 'feed ilk emri seçip linki ezmez');
});

test('signals: restore while open (back/forward) switches side and loads in place', async () => {
  const e = signalsEnv();
  e.ctx.SignalsPage.restoreSelection({ side: 'backtest', tf: 'H1', runId: 9, sel: { kind: 'bt_trade', runId: 9, tradeId: 4 } }, { activate: true });
  await settle(); await settle();
  assert.equal(e.ctx.SignalsState.sidebarTab, 'backtest');
  assert.equal(e.ctx.SignalsState.bt.runId, 9);
  assert.ok(e.urls.some((u) => u.startsWith('/api/v1/signals-view/bt/runs/9/trades/4?tf=H1')));
  assert.ok(e.urls.some((u) => u.startsWith('/api/v1/signals-view/bt/runs/9/trades?')));
  assert.equal(e.ctx.SignalsState.selected.tradeId, 4);
});

test('signals: backtest run link without trade picks that run\'s first trade', async () => {
  const e = signalsEnv();
  e.ctx.SignalsPage.restoreSelection({ side: 'backtest', tf: 'H1', runId: 52, sel: null }, { activate: true });
  for (let i = 0; i < 10; i++) await settle();
  assert.equal(e.ctx.SignalsState.bt.runId, 52);
  assert.deepEqual({ ...e.ctx.SignalsState.selected }, { kind: 'bt_trade', runId: 52, tradeId: 77, symbol: 'XAUUSD' });
});

test('signals: changing the backtest run updates the address', async () => {
  const e = signalsEnv();
  e.ctx.SignalsState.sidebarTab = 'backtest';
  e.ctx.SignalsBtPanel.setRun(9);
  assert.equal(e.last().runId, 9);
  await settle();
});

test('signals: inspector header offers a copy-link button for every record kind', () => {
  const src = fs.readFileSync('ui/signals/signals_inspector.js', 'utf8');
  assert.match(src, /AppRouter\.copyLink\(this\)/);
});

test('signals: a dead link (404) shows the load error and keeps the page usable', async () => {
  const e = signalsEnv();
  const base = e.ctx.SignalsState.apiJson;
  e.ctx.SignalsState.apiJson = async (url) => {
    if (url.includes('/signal/999')) throw new Error('HTTP 404');
    return base(url);
  };
  e.ctx.SignalsPage.restoreSelection({ side: 'history', tf: 'H1', runId: null, sel: { kind: 'history_signal', signalId: 999 } }, { activate: true });
  await settle(); await settle();
  const notice = e.ctx.document.getElementById('sig-chart-notice');
  assert.match(notice.innerText, /Detay yüklenemedi: HTTP 404/);
  e.ctx.SignalsPage.setSidebarTab('live');            // kullanıcı devam edebilir
  await settle(); await settle();
  assert.equal(e.ctx.SignalsState.selected.kind, 'open_order');
});

// ------------------------------------------------------------------ alt sayfalar ↔ adres
function lightEnv(updates) {
  const nodes = new Map();
  const node = (nid) => {
    if (!nodes.has(nid)) {
      const classes = new Set();
      nodes.set(nid, { id: nid, className: '', innerHTML: '', setAttribute() {},
        classList: { toggle(x, on) { if (on) classes.add(x); else classes.delete(x); }, add: (x) => classes.add(x), remove: (x) => classes.delete(x), contains: (x) => classes.has(x) } });
    }
    return nodes.get(nid);
  };
  const ctx = vm.createContext({ console, document: { getElementById: node }, localStorage: { getItem: () => null, setItem() {} },
    AppRouter: { update: (p) => updates.push(JSON.parse(JSON.stringify(p))) } });
  ctx.window = ctx;
  ctx.localStorage = ctx.localStorage;
  return { ctx, load: (p) => vm.runInContext(fs.readFileSync(p, 'utf8'), ctx, { filename: p }) };
}

test('settings sub-page and strategy subtab changes are reported to the address', () => {
  const updates = [];
  const e = lightEnv(updates);
  e.load('ui/settings/settings_shell.js');
  e.ctx.switchSettingsPage('system', { skipLoad: true });
  assert.deepEqual(updates.at(-1), { settingsPage: 'system' });
  e.ctx.SETTINGS_ALLOWED_PAGES = ['user'];                 // uzman: izinsiz sayfa → 'user'
  e.ctx.switchSettingsPage('admin', { skipLoad: true });
  assert.deepEqual(updates.at(-1), { settingsPage: 'user' });
  e.load('ui/strategy_guide.js');
  e.ctx.renderStrategyGuide = () => {};            // SVG çizimi bu testin konusu değil
  e.ctx.switchStrategySubtab('summary');
  assert.deepEqual(updates.at(-1), { sub: 'summary' });
  const src = fs.readFileSync('ui/strategy_guide.js', 'utf8');
  const a = src.indexOf('    window.activeStrategySubtab = target;');
  assert.ok(a > 0 && src.indexOf('window.AppRouter.update({ sub: target })', a) - a < 120);
});

test('notes: selecting a note updates the address; link selects it instead of the first note', () => {
  const src = fs.readFileSync('ui/notes/notes_page.js', 'utf8');
  assert.match(src, /AppRouter\.update\(\{ noteId: id \}\)/);
  assert.match(src, /AppRouter\.update\(\{ noteId: null \}\)/);
  const a = src.indexOf('  async function selectNote(id) {');
  const body = src.slice(a, src.indexOf('\n  }\n', a));
  assert.ok(body.indexOf('st.selectedId = id;') < body.indexOf('AppRouter.update({ noteId: id })'));
});

// ------------------------------------------------------------------ link ile erişim (?t=)
test('share token: ?t= is added/removed in the address while the #/ route is kept', async () => {
  const env = makeEnv({ hash: '#/sinyaller/gecmis/sinyal/4' });
  stubSwitchTab(env);
  env.ctx.SignalsPage = { restoreSelection(route) { env.ctx.AppRouter.update({ signals: route }); } };
  await env.boot();
  env.ctx.AppRouter.setShareToken('Ab3kP9xQ');
  assert.equal(env.loc.search, '?t=Ab3kP9xQ');
  assert.equal(env.loc.hash, '#/sinyaller/gecmis/sinyal/4');
  assert.equal(env.loc.href, 'https://fvg.example/?t=Ab3kP9xQ#/sinyaller/gecmis/sinyal/4');
  env.ctx.switchTab('operations');
  await settle();
  assert.equal(env.loc.href, 'https://fvg.example/?t=Ab3kP9xQ#/islemler', 'sayfa değişince anahtar kalır');
  env.ctx.AppRouter.setShareToken(null);
  assert.equal(env.loc.search, '');
  assert.equal(env.loc.href, 'https://fvg.example/#/islemler');
  env.ctx.AppRouter.setShareToken('bad token!');          // biçimsiz anahtar adrese yazılmaz
  assert.equal(env.loc.search, '');
});

test('share token: other query params are preserved', async () => {
  const env = makeEnv({ hash: '#/islemler' });
  env.loc.search = '?x=1';
  stubSwitchTab(env);
  await env.boot();
  env.ctx.AppRouter.setShareToken('Ab3kP9xQ');
  assert.equal(env.loc.search, '?x=1&t=Ab3kP9xQ');
  env.ctx.AppRouter.setShareToken(null);
  assert.equal(env.loc.search, '?x=1');
});

test('signals: restoring a backtest link highlights the Backtest side tab before activation', () => {
  const e = signalsEnv();
  const renders = [];
  e.ctx.SignalsSidebar = { render() { renders.push(e.ctx.SignalsState.sidebarTab); } };
  e.ctx.SignalsPage.restoreSelection({ side: 'backtest', tf: 'H1', runId: 53, sel: { kind: 'bt_trade', runId: 53, tradeId: 205 } }, { activate: false });
  assert.deepEqual(renders, ['backtest']);
});
