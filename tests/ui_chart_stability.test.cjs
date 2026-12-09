const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
function deferred() {
  let resolve, reject;
  const promise = new Promise((a, b) => { resolve = a; reject = b; });
  return { promise, resolve, reject };
}
const settle = () => new Promise(resolve => setImmediate(resolve));
function environment() {
  const nodes = new Map();
  function node(id) {
    if (!nodes.has(id)) {
      const classes = new Set();
      nodes.set(id, {
        id, innerText: '', innerHTML: '', className: '', dataset: {},
        clientWidth: 800, isConnected: true, style: {},
        setAttribute(name,value){this[name]=value;}, prepend(){}, appendChild(){},
        classList: {
          add: x => classes.add(x), remove: x => classes.delete(x),
          contains: x => classes.has(x),
          toggle(x, on) {
            const yes = on === undefined ? !classes.has(x) : on;
            if (yes) classes.add(x); else classes.delete(x);
            return yes;
          },
        },
      });
    }
    return nodes.get(id);
  }
  const ctx = vm.createContext({
    console, URLSearchParams, AbortController, setTimeout, clearTimeout,
    setInterval, clearInterval, Map, Set, Date, Promise,
    document: {
      getElementById: node, hidden: false,
      createElement: () => ({ innerText:'', innerHTML:'', className:'' }),
    },
    localStorage: { getItem: () => null, setItem() {} },
    addEventListener() {}, removeEventListener() {},
    requestAnimationFrame: fn => setTimeout(fn, 0),
    cancelAnimationFrame: clearTimeout,
    activeTab: 'signals',
  });
  ctx.window = ctx;
  function load(path) {
    vm.runInContext(fs.readFileSync(path, 'utf8'), ctx, { filename: path });
  }
  if (fs.existsSync('ui/view_runtime.js')) load('ui/view_runtime.js');
  return { ctx, node, load };
}
test('latest gate invalidates old ticket including repeated key', () => {
  const { ctx } = environment();
  const gate = ctx.ViewRuntime.latest();
  const a = gate.begin('A'), b = gate.begin('B');
  assert.equal(gate.current(a), false);
  assert.equal(gate.current(b), true);
  assert.equal(a.signal.aborted, true);
  gate.begin('B');
  assert.equal(gate.current(b), false);
  gate.invalidate();
});

function pageEnvironment() {
  const e = environment();
  e.load('ui/signals/signals_state.js');
  e.renders = [];
  e.ctx.SignalsSidebar = { render() {} };
  e.ctx.SignalsInspector = { renderAll() {}, renderMetricsCard() {} };
  e.ctx.SignalsChart = { renderDetail: d => e.renders.push(d.symbol), resize() {}, onWsPrice() {} };
  e.load('ui/signals/signals_page.js');
  return e;
}
test('detail ignores late empty previous selection', async () => {
  const e = pageEnvironment(), a = deferred(), b = deferred();
  e.ctx.SignalsState.apiJson = url => url.includes('/signal/1?') ? a.promise : b.promise;
  e.ctx.SignalsPage.selectSignal(1, 'GBPUSD');
  e.ctx.SignalsPage.selectSignal(2, 'EURUSD');
  b.resolve({ symbol: 'EURUSD', has_candles: true }); await settle();
  a.resolve({ symbol: 'GBPUSD', has_candles: false }); await settle();
  assert.equal(e.ctx.SignalsState.detail.symbol, 'EURUSD');
  assert.deepEqual(e.renders, ['EURUSD']);
});

test('detail ignores late error after newer successful selection', async () => {
  const e = pageEnvironment(), a = deferred();
  e.ctx.SignalsState.apiJson = url => url.includes('/signal/1?') ? a.promise : Promise.resolve({ symbol: 'EURUSD' });
  e.ctx.SignalsPage.selectSignal(1, 'GBPUSD');
  e.ctx.SignalsPage.selectSignal(2, 'EURUSD'); await settle();
  const before = e.node('sig-chart-notice').innerText;
  a.reject(new Error('old network failure')); await settle();
  assert.equal(e.node('sig-chart-notice').innerText, before);
  assert.equal(e.ctx.SignalsState.detail.symbol, 'EURUSD');
});

test('feed cannot autoselect after user changes selection', async () => {
  const e = pageEnvironment(), pending = deferred();
  e.ctx.SignalsState.apiJson = url => url.includes('/feed?') ? pending.promise : Promise.resolve({ symbol: 'EURUSD' });
  const loading = e.ctx.SignalsPage.loadFeed(true);
  e.ctx.SignalsPage.selectSignal(2, 'EURUSD'); await settle();
  pending.resolve({ open_orders: [], active_signals: [], radar_pairs: [{ symbol: 'XAUUSD' }] });
  await loading;
  assert.equal(e.ctx.SignalsState.selected.signalId, 2);
});

test('backtest cannot overwrite live tab after late trades response', async () => {
  const e = pageEnvironment(), delayed = deferred();
  const st = e.ctx.SignalsState;
  st.sidebarTab = 'backtest'; st.bt.runId = 41;
  st.apiJson = url => url.endsWith('/bt/runs')
    ? Promise.resolve({ runs: [] }) : delayed.promise;
  e.load('ui/signals/signals_bt_panel.js');
  const pending = e.ctx.SignalsBtPanel.loadRunTrades(true);
  await settle();
  st.sidebarTab = 'live';
  st.selected = { kind: 'live_radar', symbol: 'XAUUSD' };
  delayed.resolve({ trades: [{ run_id: 41, trade_id: 1, symbol: 'EURUSD', outcome: 'open' }] });
  await pending;
  assert.equal(st.selected.kind, 'live_radar');
  assert.equal(st.bt.feed, null);
});

test('backtest latest filter wins out of order', async () => {
  const e=pageEnvironment(), old=deferred(), fresh=deferred(), st=e.ctx.SignalsState;
  st.sidebarTab='backtest'; st.bt.runId=41;
  st.apiJson=url=>url.endsWith('/bt/runs') ? Promise.resolve({runs:[]})
    : url.includes('outcome=win') ? fresh.promise : old.promise;
  e.load('ui/signals/signals_bt_panel.js');
  const a=e.ctx.SignalsBtPanel.loadRunTrades(false); await settle();
  st.bt.outcome='win';
  const b=e.ctx.SignalsBtPanel.loadRunTrades(false); await settle();
  fresh.resolve({trades:[],marker:'win'}); await b;
  old.resolve({trades:[],marker:'all'}); await a;
  assert.equal(st.bt.feed.marker,'win');
});

test('runs catalog shares inflight request and short cache', async () => {
  const e = pageEnvironment(), pending = deferred(); let calls = 0;
  e.ctx.SignalsState.apiJson = () => { calls += 1; return pending.promise; };
  e.load('ui/signals/signals_bt_panel.js');
  const a = e.ctx.SignalsBtPanel.ensureRunsLoaded();
  const b = e.ctx.SignalsBtPanel.ensureRunsLoaded();
  pending.resolve({ runs: [] }); await Promise.all([a, b]);
  await e.ctx.SignalsBtPanel.ensureRunsLoaded();
  assert.equal(calls, 1);
});


test('backtest old request stays invalid after live and backtest roundtrip', async()=>{
 const e=pageEnvironment(),p=deferred(),st=e.ctx.SignalsState;
 st.sidebarTab='backtest';st.bt.runId=41;st.feed={radar_pairs:[]};
 st.apiJson=url=>url.endsWith('/bt/runs')?Promise.resolve({runs:[]}):p.promise;
 e.load('ui/signals/signals_bt_panel.js');
 const a=e.ctx.SignalsBtPanel.loadRunTrades(true);await settle();
 e.ctx.SignalsPage.setSidebarTab('live');
 // No new load: simulate returning tab before a second network request is started.
 st.sidebarTab='backtest';
 p.resolve({trades:[{run_id:41,trade_id:2,symbol:'EURUSD',outcome:'open'}]});await a;
 assert.equal(st.bt.feed,null);
});

function loadCockpitFetch(e) {
  const html = fs.readFileSync('ui/index.html', 'utf8');
  const start = html.indexOf('    async function fetchLiveMarketData(');
  const end = html.indexOf('    function renderPositionsData(', start);
  assert.ok(start >= 0 && end > start);
  vm.runInContext(`let currentSymbol='EURUSD', currentTimeframe='H4';
    const marketViewGate=ViewRuntime.latest();
    let isChartInitialized=false, lastCandleCount=0, lastChartBar=null, lastPrice=null;
    let activePriceLines=[];
    function isTwoDecSymbol(){return false;}
    function normalizeSidebarSymbol(s){return s;}
    function sidebarDecimals(){return 5;}
    const livePrices={};
    const chart={timeScale:()=>({fitContent(){}})};
    const candleSeries={setData:d=>window.drawn.push(d),update(){},removePriceLine(){},createPriceLine(){}};
  `, e.ctx);
  vm.runInContext(html.slice(start, end), e.ctx);
}
test('cockpit rejects late same symbol old timeframe', async () => {
  const e = environment(), a = deferred(), b = deferred();
  e.ctx.drawn = [];
  e.ctx.fetch = url => url.includes('timeframe=H4') ? a.promise : b.promise;
  loadCockpitFetch(e);
  const p = vm.runInContext('fetchLiveMarketData(true)', e.ctx);
  const q = vm.runInContext("currentTimeframe='M15';fetchLiveMarketData(true)", e.ctx);
  const payload = step => ({ symbol: 'EURUSD', candles: [
    {time:step,open:1,high:2,low:1,close:1.5}], current_price:1.5,
    fvgs:[],obs:[],regime:'RANGE',guards:null });
  b.resolve({ json: async () => payload(900) }); await q;
  a.resolve({ json: async () => payload(14400) }); await p;
  assert.equal(e.ctx.drawn.length, 1);
  assert.equal(e.ctx.drawn[0][0].time % 3600, 900);
});



test('switching back to cockpit resizes chart without a subtab flag',()=>{
 const e=environment();const h=fs.readFileSync('ui/index.html','utf8');
 const a=h.indexOf('    function switchTab(tab) {'),b=h.indexOf('    function isTwoDecSymbol(',a);
 const widths=[];
 vm.runInContext(`let activeTab='operations';let chart={applyOptions(o){widths.push(o.width);}};function loadOperationsData(){}`+h.slice(a,b),Object.assign(e.ctx,{widths}));
 e.node('chart-container').clientWidth=760;
 vm.runInContext("switchTab('operations');switchTab('cockpit')",e.ctx);
 assert.deepEqual(JSON.stringify(widths),JSON.stringify([760]));
 e.node('chart-container').clientWidth=0;
 vm.runInContext("switchTab('cockpit')",e.ctx);
 assert.equal(widths.length,1);
});

test('settings shell opens strategy first and loads only the active page', () => {
  const e = environment(); let sys = 0, strat = 0, chart = 0;
  e.ctx.loadSettingsForForm = () => { sys++; }; e.ctx.loadStrategySettingsPage = () => { strat++; };
  e.ctx.loadChartDisplayConfig = () => { chart++; };
  const store = {}; e.ctx.localStorage = { getItem: k => store[k] ?? null, setItem: (k, v) => { store[k] = v; } };
  e.load('ui/settings/settings_shell.js');
  assert.equal(e.ctx.onSettingsTabActivated(), 'strategy'); assert.equal(strat, 1); assert.equal(sys, 0);
  assert.equal(e.node('settings-page-strategy').classList.contains('hidden'), false);
  assert.equal(e.node('settings-page-system').classList.contains('hidden'), true);
  assert.equal(e.ctx.switchSettingsPage('system'), 'system'); assert.equal(sys, 1); assert.equal(chart, 1); assert.equal(strat, 1);
  assert.equal(e.ctx.switchSettingsPage('admin'), 'admin'); assert.equal(sys, 1);
  assert.equal(e.node('settings-page-admin').classList.contains('hidden'), false);
  assert.equal(e.node('settings-page-system').classList.contains('hidden'), true);
  assert.match(e.node('settings-nav-admin').className, /bg-blue-600/);
  assert.doesNotMatch(e.node('settings-nav-strategy').className, /bg-blue-600/);
  assert.equal(e.ctx.switchSettingsPage('bogus'), 'strategy'); assert.equal(strat, 2);
  e.ctx.switchSettingsPage('user'); e.ctx.activeSettingsPage = undefined;
  assert.equal(e.ctx.onSettingsTabActivated(), 'user'); assert.equal(strat, 2);
});

test('settings shell limits expert to the user page and loads account pages',()=>{
 const e=environment();let sys=0,usr=0,adm=0,st=0;
 e.ctx.loadSettingsForForm=()=>{sys++;};e.ctx.loadSettingsUserPage=()=>{usr++;};e.ctx.loadSettingsAdminPage=()=>{adm++;};
 e.ctx.loadStrategySettingsPage=()=>{st++;};
 e.ctx.localStorage={getItem:()=>'admin',setItem:()=>{}};
 e.load('ui/settings/settings_shell.js');
 e.ctx.SETTINGS_ALLOWED_PAGES=['user'];
 assert.equal(e.ctx.onSettingsTabActivated(),'user');
 assert.equal(e.ctx.switchSettingsPage('admin'),'user');
 assert.equal(e.ctx.switchSettingsPage('system'),'user');
 assert.equal(e.ctx.switchSettingsPage('strategy'),'user');assert.equal(st,0);
 assert.equal(sys,0);assert.equal(adm,0);assert.equal(usr,4);
 assert.equal(e.node('settings-page-admin').classList.contains('hidden'),true);
 e.ctx.SETTINGS_ALLOWED_PAGES=['strategy','system','user','admin'];
 assert.equal(e.ctx.switchSettingsPage('admin'),'admin');assert.equal(adm,1);
});

test('watchlist sidebar stays visible on every tab including settings',()=>{
 const e=environment();const h=fs.readFileSync('ui/index.html','utf8');
 const a=h.indexOf('    function switchTab(tab) {'),b=h.indexOf('    function isTwoDecSymbol(',a);
 vm.runInContext(`let activeTab='cockpit';let chart=null;function loadOperationsData(){}function loadSettingsForForm(){}function loadKnowledgeBase(){}`+h.slice(a,b),e.ctx);
 const side=e.node('sidebar-watchlist');
 for (const t of ['settings','knowledge','settings','operations','settings']) {
   vm.runInContext(`switchTab('${t}')`,e.ctx);assert.equal(side.classList.contains('hidden'),false,t);
 }
});

test('width observer skips zero and deduplicates positive widths', async () => {
  const e = environment(); let callback, disconnected = false;
  e.ctx.ResizeObserver = class {
    constructor(fn) { callback = fn; }
    observe() {} disconnect() { disconnected = true; }
  };
  const el = { clientWidth: 0, isConnected: true }, seen = [];
  const stop = e.ctx.ViewRuntime.observeWidth(el, w => seen.push(w));
  await new Promise(r => setTimeout(r, 10));
  el.clientWidth = 340; callback();
  await new Promise(r => setTimeout(r, 10));
  callback(); await new Promise(r => setTimeout(r, 10));
  el.clientWidth = 0; callback();
  await new Promise(r => setTimeout(r, 10));
  el.clientWidth = 340; callback();
  await new Promise(r => setTimeout(r, 10));
  stop(); assert.equal(disconnected, true);
  assert.deepEqual(seen, [340, 340]);
});

test('signals chart waits for visible width and follows container resize', async () => {
  const e = environment(); e.load('ui/signals/signals_state.js');
  let callback, creates = 0, applied = 0, data = [];
  e.ctx.ResizeObserver = class { constructor(fn) { callback = fn; } observe() {} disconnect() {} };
  e.node('sig-chart-container').clientWidth = 0;
  const series = { applyOptions() {},setData(d){data=d;},setMarkers(){},
    removePriceLine(){},detachPrimitive(){} };
  const fakeChart = { addCandlestickSeries: () => series,
    applyOptions(o){applied=o.width;},timeScale:()=>({fitContent(){}}) };
  e.ctx.LightweightCharts = { CrosshairMode:{Normal:0},
    createChart(el,o){creates++;applied=o.width;return fakeChart;} };
  e.ctx.SignalsOverlays = {};
  e.load('ui/signals/signals_chart.js');
  e.ctx.SignalsChart.renderDetail({symbol:'EURUSD',timeframe:'H1',has_candles:true,
    candles:[{time:3600,open:1,high:2,low:1,close:1.5}]});
  assert.equal(creates, 0);
  e.node('sig-chart-container').clientWidth=340; callback();
  await new Promise(r=>setTimeout(r,10));
  assert.equal(creates,1); assert.equal(applied,340); assert.equal(data.length,1);
  e.node('sig-chart-container').clientWidth=424; callback();
  await new Promise(r=>setTimeout(r,10));
  assert.equal(applied,424); assert.equal(creates,1);
});

test('sidebar selection keys match state and feed rows', () => {
  const e=environment(); e.load('ui/signals/signals_state.js');
  e.load('ui/signals/signals_sidebar.js');
  const key=e.ctx.SignalsSidebar.itemKey;
  assert.equal(key({kind:'history_signal',signalId:1621}),key({kind:'history_signal',signal_id:1621}));
  assert.equal(key({kind:'open_order',tradeId:117}),key({kind:'open_order',trade_id:117}));
});


test('cockpit hidden initialization waits and creates one chart',()=>{
 const e=environment();let creates=0;
 e.ctx.LightweightCharts={CrosshairMode:{Normal:0},createChart(){creates++;return {addCandlestickSeries(){return {};}};}};
 const h=fs.readFileSync('ui/index.html','utf8');
 const a=h.indexOf('    function initChart()'),b=h.indexOf('    function logEvent(',a);
 vm.runInContext(`let chart=null,candleSeries=null,currentSymbol='EURUSD';function isTwoDecSymbol(){return false;}`+h.slice(a,b),e.ctx);
 e.node('chart-container').clientWidth=0;
 vm.runInContext('initChart()',e.ctx);assert.equal(creates,0);
 e.node('chart-container').clientWidth=740;
 vm.runInContext('initChart();initChart()',e.ctx);assert.equal(creates,1);
});


test('lab container resize updates existing chart width',async()=>{
 const e=environment(),observers=new Map();let width;
 e.ctx.ResizeObserver=class{constructor(fn){this.fn=fn;}observe(el){observers.set(el.id,this.fn);}disconnect(){}};
 e.node('btlab-equity').clientWidth=1126;
 e.node('btlab-trades-body').querySelectorAll=()=>[];
 const ch={applyOptions:o=>width=o.width,remove(){},addLineSeries:()=>({setData(){}}),timeScale:()=>({fitContent(){}})};
 e.ctx.LightweightCharts={createChart(el,o){width=o.width??el.clientWidth;return ch;}};
 const fixture={id:41,experiment:'E19',arm:'A',spec:{start:'2023',end:'2026',cadence_min:0},git_commit:'123456789',metrics:{net:{n:0}}};
 const view={kind:'run',selection:{available_symbols:['EURUSD'],selected_symbols:['EURUSD'],is_filtered:false,label:'Tümü'},source:{run_id:41},arms:{A:{run_id:41,summary:{net:{n:1,by_symbol:{},by_year:{}},blocked_counts:{}},equity:[{time:'2025-01-02T11:00:00Z',r:1}],trades:[]}},availability:{},warnings:[]};
 e.ctx.fetch=async url=>({ok:true,json:async()=>url.includes('/result-view')?view:fixture});
 e.load('ui/bt.js');await e.ctx.btLabShowRun(41);
 e.node('btlab-equity').clientWidth=340;
 if(observers.get('btlab-equity'))observers.get('btlab-equity')();
 await new Promise(r=>setTimeout(r,10));assert.equal(width,340);
});


test('current empty detail clears series with visible reason',()=>{
 const e=environment();e.load('ui/signals/signals_state.js');let data;
 const series={applyOptions(){},setData(d){data=d;},setMarkers(){},removePriceLine(){},detachPrimitive(){}};
 e.ctx.LightweightCharts={CrosshairMode:{Normal:0},createChart:()=>({addCandlestickSeries:()=>series,applyOptions(){},timeScale:()=>({fitContent(){}})})};
 e.ctx.SignalsOverlays={};e.load('ui/signals/signals_chart.js');
 e.ctx.SignalsChart.renderDetail({symbol:'GBPUSD',has_candles:false,candles:[],candle_notice:'No archive'});
 assert.equal(data.length,0);assert.equal(e.node('sig-chart-notice').innerText,'No archive');
 assert.equal(e.node('sig-chart-notice').classList.contains('hidden'),false);
});
test('latest repeated selection A B A ignores original A',async()=>{
 const e=pageEnvironment(),a=deferred(),b=deferred(),last=deferred();let count=0;
 e.ctx.SignalsState.apiJson=()=>[a,b,last][count++].promise;
 e.ctx.SignalsPage.selectSignal(1,'GBPUSD');e.ctx.SignalsPage.selectSignal(2,'EURUSD');e.ctx.SignalsPage.selectSignal(1,'GBPUSD');
 last.resolve({symbol:'LAST'});await settle();b.resolve({symbol:'B'});a.resolve({symbol:'OLD'});await settle();
 assert.equal(e.ctx.SignalsState.detail.symbol,'LAST');assert.deepEqual(e.renders,['LAST']);
});
test('catalog retries after failure and caches empty success',async()=>{
 const e=pageEnvironment();let n=0;e.ctx.SignalsState.apiJson=async()=>{if(++n===1)throw Error('offline');return {runs:[]};};
 e.load('ui/signals/signals_bt_panel.js');
 await assert.rejects(e.ctx.SignalsBtPanel.ensureRunsLoaded());
 await e.ctx.SignalsBtPanel.ensureRunsLoaded();await e.ctx.SignalsBtPanel.ensureRunsLoaded();assert.equal(n,2);
});
test('live activation does not fetch backtest catalog',async()=>{
 const e=pageEnvironment();let catalogs=0;e.ctx.SignalsBtPanel={ensureRunsLoaded(){catalogs++;return Promise.resolve();}};
 e.ctx.SignalsState.apiJson=async()=>({radar_pairs:[]});e.ctx.SignalsPage.onTabActivated();await settle();assert.equal(catalogs,0);
});


test('detail cache hit does not extend original freshness TTL',async()=>{
 const e=pageEnvironment(),st=e.ctx.SignalsState;
 const url='/api/v1/signals-view/signal/2?tf=H1',ts=Date.now()-1000;
 st.detailCache.set(url,{ts,data:{symbol:'EURUSD'}});
 st.apiJson=async()=>{throw Error('cache must avoid request');};
 e.ctx.SignalsPage.selectSignal(2,'EURUSD');await settle();
 assert.equal(st.detailCache.get(url).ts,ts);
});


test('pending selection does not accept previous detail live tick',async()=>{
 const e=pageEnvironment(),st=e.ctx.SignalsState;let ticks=0;
 st.selected={kind:'live_radar',symbol:'XAUUSD'};st.detail={symbol:'XAUUSD',is_live:true};
 e.ctx.SignalsChart.onWsPrice=()=>ticks++;
 st.apiJson=()=>new Promise(()=>{});
 e.ctx.SignalsPage.selectSignal(2,'EURUSD');
 e.ctx.SignalsPage.onWsTick('XAUUSD',3500,'2026-12-05');assert.equal(ticks,0);
});


test('tab invalidation clears abandoned detail loading state',async()=>{
 const e=pageEnvironment(),p=deferred();
 e.ctx.SignalsState.apiJson=()=>p.promise;
 e.ctx.SignalsPage.selectSignal(1,'GBPUSD');
 assert.equal(e.node('sig-chart-container')['aria-busy'],'true');
 e.ctx.SignalsBtPanel={invalidate(){},loadRunTrades:async()=>{}};
 e.ctx.SignalsPage.setSidebarTab('backtest');
 p.resolve({symbol:'GBPUSD'});await settle();
 assert.equal(e.node('sig-chart-container')['aria-busy'],'false');
 assert.equal(e.node('sig-chart-notice').classList.contains('hidden'),true);
});
test('background feed error cannot overwrite backtest list',async()=>{
 const e=pageEnvironment();e.ctx.SignalsState.sidebarTab='backtest';
 e.node('sig-list-container').innerHTML='BACKTEST';
 e.ctx.SignalsState.apiJson=async()=>{throw Error('offline');};
 await e.ctx.SignalsPage.loadFeed(false);
 assert.equal(e.node('sig-list-container').innerHTML,'BACKTEST');
});

// ── Fiyat ekseni otomatik ölçeği: kayıt/parite değişiminde geri açılır ──────────
function signalsChartWithScale(e) {
  e.load('ui/signals/signals_state.js');
  const log = { autoScale: [], fits: 0, priceFormats: [] };
  const series = { applyOptions(o){ if (o.priceFormat) log.priceFormats.push(o.priceFormat.precision); },
    setData(){}, setMarkers(){}, removePriceLine(){}, detachPrimitive(){}, createPriceLine(){ return {}; } };
  const fakeChart = { addCandlestickSeries: () => series, applyOptions(){},
    priceScale: (id) => ({ applyOptions(o){ if ('autoScale' in o) log.autoScale.push([id, o.autoScale]); } }),
    timeScale: () => ({ fitContent(){ log.fits += 1; } }) };
  e.ctx.LightweightCharts = { CrosshairMode:{Normal:0}, createChart: () => fakeChart };
  e.ctx.SignalsOverlays = {};
  e.load('ui/signals/signals_chart.js');
  return log;
}
const btDetail = (tradeId, symbol, base) => ({ kind:'bt_trade', run_id:41, symbol, timeframe:'H1', has_candles:true,
  trade:{ id: tradeId }, candles:[{time:3600,open:base,high:base*1.01,low:base*0.99,close:base}] });

test('signals chart re-enables price autoscale when backtest trade changes', () => {
  const e = environment(); const log = signalsChartWithScale(e);
  e.ctx.SignalsChart.renderDetail(btDetail(425, 'XAUUSD', 4000));
  e.ctx.SignalsChart.renderDetail(btDetail(424, 'NAS100', 27900));
  e.ctx.SignalsChart.renderDetail(btDetail(423, 'USDJPY', 163));
  assert.deepEqual(log.autoScale, [['right', true], ['right', true], ['right', true]]);
});

test('signals chart re-enables price autoscale for same-symbol different trade', () => {
  const e = environment(); const log = signalsChartWithScale(e);
  e.ctx.SignalsChart.renderDetail(btDetail(347, 'USDJPY', 156));
  e.ctx.SignalsChart.renderDetail(btDetail(386, 'USDJPY', 158));
  assert.equal(log.autoScale.length, 2);
});

test('signals chart re-enables price autoscale on live radar symbol and timeframe change', () => {
  const e = environment(); const log = signalsChartWithScale(e);
  const radar = (symbol, timeframe) => ({ kind:'live_radar', symbol, timeframe, has_candles:true, is_live:true,
    candles:[{time:3600,open:1,high:2,low:1,close:1.5}] });
  e.ctx.SignalsChart.renderDetail(radar('XAUUSD', 'H1'));
  e.ctx.SignalsChart.renderDetail(radar('EURUSD', 'H1'));
  e.ctx.SignalsChart.renderDetail(radar('EURUSD', 'M15'));
  assert.equal(log.autoScale.length, 3);
});

test('signals chart keeps user zoom when only a layer is re-rendered', () => {
  const e = environment(); const log = signalsChartWithScale(e);
  const d = btDetail(425, 'XAUUSD', 4000);
  e.ctx.SignalsChart.renderDetail(d);
  const fitsAfterFirst = log.fits;
  e.ctx.SignalsChart.renderDetail(d);   // toggleLayer aynı detail nesnesiyle yeniden çizer
  e.ctx.SignalsChart.renderDetail({ ...d });   // aynı kayıt, yeni nesne (ör. context eklenmiş)
  assert.equal(log.autoScale.length, 1);
  assert.equal(log.fits, fitsAfterFirst);
});

function loadCockpitFetchWithScale(e) {
  const html = fs.readFileSync('ui/index.html', 'utf8');
  const start = html.indexOf('    async function fetchLiveMarketData(');
  const end = html.indexOf('    function renderPositionsData(', start);
  vm.runInContext(`let currentSymbol='XAUUSD', currentTimeframe='H1';
    const marketViewGate=ViewRuntime.latest();
    let isChartInitialized=false, lastCandleCount=0, lastChartBar=null, lastPrice=null;
    let activePriceLines=[];
    function isTwoDecSymbol(s){return /XAU|NAS|US30|USTEC/.test(s);}
    function normalizeSidebarSymbol(s){return s;}
    function sidebarDecimals(){return 5;}
    const livePrices={};
    window.scaleLog={autoScale:[],precision:[]};
    const chart={timeScale:()=>({fitContent(){}}),
      priceScale:id=>({applyOptions(o){if('autoScale' in o)scaleLog.autoScale.push([id,o.autoScale]);}})};
    const candleSeries={setData(){},update(){},removePriceLine(){},createPriceLine(){},
      applyOptions(o){if(o.priceFormat)scaleLog.precision.push(o.priceFormat.precision);}};
  `, e.ctx);
  vm.runInContext(html.slice(start, end), e.ctx);
}
test('cockpit full reset re-enables price autoscale and updates precision', async () => {
  const e = environment();
  const payload = sym => ({ json: async () => ({ symbol: sym, candles: [{time:3600,open:1,high:2,low:1,close:1.5}],
    current_price: 1.5, fvgs: [], obs: [], regime: 'RANGE', guards: null }) });
  e.ctx.fetch = url => Promise.resolve(payload(url.includes('EURUSD') ? 'EURUSD' : 'XAUUSD'));
  loadCockpitFetchWithScale(e);
  await vm.runInContext('fetchLiveMarketData(true)', e.ctx);
  await vm.runInContext("currentSymbol='EURUSD';fetchLiveMarketData(true)", e.ctx);
  await vm.runInContext('fetchLiveMarketData(false)', e.ctx);   // periyodik güncelleme: dokunma
  assert.equal(JSON.stringify(e.ctx.scaleLog.autoScale), JSON.stringify([['right', true], ['right', true]]));
  assert.equal(JSON.stringify(e.ctx.scaleLog.precision), JSON.stringify([2, 5]));
});

// ── R3 Kurulum odağı: görünür zaman aralığı kurulum başı−3 … çıkış+3 bar (≥24 bar) ──
const F_T0 = 1700002800; // saat başı (UTC)
const fIso = (i) => new Date((F_T0 + i * 3600) * 1000).toISOString();
const fCandles = (n = 100) => Array.from({ length: n }, (_, i) => ({
  time: F_T0 + i * 3600, open: 1, high: 1.01, low: 0.99, close: 1,
}));
function focusDetail({ swept, sweep, fvg, entry, exit, kind = 'bt_trade', id = 425, noStructure = false } = {}) {
  return {
    kind, run_id: 41, symbol: 'XAUUSD', timeframe: 'H1', has_candles: true,
    candles: fCandles(),
    levels: { entry: 1, sl: 0.99, tp1: 1.02 },
    signal: { id: null, signal_uid: 'BT-' + id, direction: 'BUY', created_at: fIso(entry) },
    trade: { id, entry_time: fIso(entry), exit_time: exit == null ? null : fIso(exit) },
    structure: noStructure ? null : {
      strategy_core: 'sweep_reversal', direction: 'BUY',
      swept_swing_time: fIso(swept), sweep_time: fIso(sweep),
      choch_ref_time: fIso(sweep), choch_time: fIso(sweep + 1), fvg_start_time: fIso(fvg),
    },
  };
}
function focusChart(e) {
  e.load('ui/signals/signals_state.js');
  const log = { ranges: [], fits: 0, autoScale: 0 };
  const series = { applyOptions(){}, setData(){}, setMarkers(){}, removePriceLine(){},
    detachPrimitive(){}, attachPrimitive(){}, createPriceLine(){ return {}; } };
  const fakeChart = { addCandlestickSeries: () => series, applyOptions(){},
    priceScale: () => ({ applyOptions(o){ if (o.autoScale) log.autoScale += 1; } }),
    timeScale: () => ({ fitContent(){ log.fits += 1; },
      setVisibleLogicalRange(r){ log.ranges.push(JSON.stringify(r)); } }) };
  e.ctx.LightweightCharts = { CrosshairMode:{Normal:0}, createChart: () => fakeChart };
  class P { constructor(o){ this.o = o; } }
  e.ctx.SignalsOverlays = { ZoneRectPrimitive: P, SegmentLinePrimitive: P };
  e.load('ui/signals/signals_chart.js');
  return log;
}
const rng = (from, to) => JSON.stringify({ from, to });

test('focus range spans setup start minus 3 to exit plus 3 bars', () => {
  const e = environment(); focusChart(e);
  const d = focusDetail({ swept: 35, sweep: 40, fvg: 42, entry: 45, exit: 60 });
  assert.equal(JSON.stringify(e.ctx.SignalsChart.focusRange(d, d.candles)), rng(32, 63));
});

test('focus range extends to minimum 24 bars for short trades', () => {
  const e = environment(); focusChart(e);
  const d = focusDetail({ swept: 50, sweep: 51, fvg: 51, entry: 52, exit: 54 });
  assert.equal(JSON.stringify(e.ctx.SignalsChart.focusRange(d, d.candles)), rng(34, 57));
});

test('focus range for open trade ends at last candle plus right margin', () => {
  const e = environment(); focusChart(e);
  const d = focusDetail({ swept: 85, sweep: 86, fvg: 87, entry: 90, exit: null, kind: 'open_order' });
  assert.equal(JSON.stringify(e.ctx.SignalsChart.focusRange(d, d.candles)), rng(78, 101));
});

test('missing structure times fall back to entry time', () => {
  const e = environment(); focusChart(e);
  const d = focusDetail({ entry: 45, exit: 60, noStructure: true });
  assert.equal(JSON.stringify(e.ctx.SignalsChart.focusRange(d, d.candles)), rng(40, 63));
});

test('live radar has no focus range and uses fitContent', () => {
  const e = environment(); const log = focusChart(e);
  const d = { kind: 'live_radar', symbol: 'XAUUSD', timeframe: 'H1', has_candles: true, is_live: true,
    candles: fCandles(), levels: {}, signal: null, trade: null, structure: null };
  assert.equal(e.ctx.SignalsChart.focusRange(d, d.candles), null);
  e.ctx.SignalsChart.renderDetail(d);
  assert.equal(log.ranges.length, 0); assert.equal(log.fits, 1); assert.equal(log.autoScale, 1);
});

test('render applies focus only on record change, same record keeps zoom', () => {
  const e = environment(); const log = focusChart(e);
  const a = focusDetail({ swept: 35, sweep: 40, fvg: 42, entry: 45, exit: 60, id: 425 });
  e.ctx.SignalsChart.renderDetail(a);
  e.ctx.SignalsChart.renderDetail(a);            // katman aç/kapa
  e.ctx.SignalsChart.renderDetail({ ...a });     // aynı kayıt, yeni nesne
  assert.deepEqual([...log.ranges], [rng(32, 63)]);
  e.ctx.SignalsChart.renderDetail(focusDetail({ swept: 10, sweep: 12, fvg: 13, entry: 15, exit: 30, id: 424 }));
  assert.deepEqual([...log.ranges], [rng(32, 63), rng(7, 33)]);
  assert.equal(log.fits, 0);
});

test('focus toggle off restores full window, on re-focuses', () => {
  const e = environment(); const log = focusChart(e);
  const d = focusDetail({ swept: 35, sweep: 40, fvg: 42, entry: 45, exit: 60 });
  e.ctx.SignalsChart.renderDetail(d);
  e.ctx.SignalsState.layers.focus = false;
  assert.equal(e.ctx.SignalsChart.focusRange(d, d.candles), null);
  e.ctx.SignalsChart.refocus();
  assert.equal(log.fits, 1);
  e.ctx.SignalsState.layers.focus = true;
  e.ctx.SignalsChart.refocus();
  assert.deepEqual([...log.ranges], [rng(32, 63), rng(32, 63)]);
});

test('focus layer defaults on and its chip hides for records without levels', () => {
  const e = environment(); e.load('ui/signals/signals_state.js');
  assert.equal(e.ctx.SignalsState.layers.focus, true);
  e.load('ui/signals/signals_inspector.js');
  const chip = e.node('sig-layer-focus');
  e.ctx.SignalsInspector.renderHeader({ kind: 'live_radar', symbol: 'XAUUSD', timeframe: 'H1', signal: null, levels: {} });
  assert.equal(chip.classList.contains('hidden'), true);
  e.ctx.SignalsInspector.renderHeader({ kind: 'bt_trade', symbol: 'XAUUSD', timeframe: 'H1', has_tp2: false,
    run_meta: {}, trade: { id: 1 }, signal: { direction: 'BUY' }, levels: { entry: 1, sl: 0.99, tp1: 1.02 } });
  assert.equal(chip.classList.contains('hidden'), false);
});

test('page toggleLayer focus refocuses without full re-render', async () => {
  const e = pageEnvironment(); let refocus = 0;
  e.ctx.SignalsChart.refocus = () => { refocus += 1; };
  e.ctx.SignalsInspector.renderHeader = () => {};
  e.ctx.SignalsState.apiJson = async () => ({ symbol: 'XAUUSD', kind: 'bt_trade' });
  e.ctx.SignalsPage.selectBtTrade(41, 425, 'XAUUSD'); await settle();
  const before = e.renders.length;
  e.ctx.SignalsPage.toggleLayer('focus');
  assert.equal(refocus, 1);
  assert.equal(e.renders.length, before);
});

test('level autoscale caps marker margins so wide focused bars do not squeeze the band', () => {
  const e = environment(); e.load('ui/signals/signals_state.js');
  let provider;
  const series = { applyOptions(){}, setData(){}, setMarkers(){}, removePriceLine(){},
    detachPrimitive(){}, attachPrimitive(){}, createPriceLine(){ return {}; } };
  const fakeChart = { addCandlestickSeries: (o) => { provider = o.autoscaleInfoProvider; return series; },
    applyOptions(){}, priceScale: () => ({ applyOptions(){} }),
    timeScale: () => ({ fitContent(){}, setVisibleLogicalRange(){} }) };
  e.ctx.LightweightCharts = { CrosshairMode:{Normal:0}, createChart: () => fakeChart };
  class P { constructor(o){ this.o = o; } }
  e.ctx.SignalsOverlays = { ZoneRectPrimitive: P, SegmentLinePrimitive: P };
  e.load('ui/signals/signals_chart.js');
  e.ctx.SignalsChart.renderDetail(focusDetail({ swept: 35, sweep: 40, fvg: 42, entry: 45, exit: 60 }));
  const out = provider(() => ({ priceRange: { minValue: 0.995, maxValue: 1.005 }, margins: { above: 48, below: 48 } }));
  assert.equal(out.margins.above, 20); assert.equal(out.margins.below, 20);
  assert.ok(out.priceRange.minValue < 0.99 && out.priceRange.maxValue > 1.02);
  const small = provider(() => ({ priceRange: { minValue: 0.995, maxValue: 1.005 }, margins: { above: 12, below: 9 } }));
  assert.equal(small.margins.above, 12); assert.equal(small.margins.below, 9);
});

function userPageEnv(role, security) {
  const e = environment();
  const root = e.node('settings-user-root'); root.querySelectorAll = () => [];
  e.ctx.SinyalciSession = { me: { username: 'u1', display_name: 'U1', role, pages: ['cockpit'], page_catalog: [], auth_enabled: true }, logout() {} };
  e.ctx.fetch = async () => ({ ok: true, status: 200, json: async () => security });
  e.load('ui/settings/account_pages.js');
  return { e, root };
}
const SEC = { sessions: [{ id: 's1', current: true, ip: '1.2.3.4', last_seen: '2026-12-07T06:00:00Z' }],
  logins: [{ ts: '2026-12-07T06:00:00Z', success: 1, ip: '1.2.3.4' }] };

test('expert user page hides active sessions, login history, allowed pages, and role', async () => {
  const { e, root } = userPageEnv('expert', { ...SEC, show_logins: false });
  await e.ctx.loadSettingsUserPage();
  assert.match(root.innerHTML, /Profil/);
  assert.match(root.innerHTML, /Şifre değiştir/);
  assert.doesNotMatch(root.innerHTML, /Aktif oturumlarım/);
  assert.doesNotMatch(root.innerHTML, /Giriş geçmişim/);
  assert.doesNotMatch(root.innerHTML, /Görebildiği/);
  assert.doesNotMatch(root.innerHTML, />Rol</);
  assert.doesNotMatch(root.innerHTML, /Uzman \(yalnız görüntüleme\)/);
});

test('admin user page keeps login history and role, omits allowed pages', async () => {
  const { e, root } = userPageEnv('admin', { ...SEC, show_logins: true });
  await e.ctx.loadSettingsUserPage();
  assert.match(root.innerHTML, /Aktif oturumlarım/);
  assert.match(root.innerHTML, /Giriş geçmişim/);
  assert.match(root.innerHTML, />Rol</);
  assert.doesNotMatch(root.innerHTML, /Görebildiği/);
});

test('strategy settings page runs each chain loader once, fills news minutes, core card escapes', async () => {
  const e = environment(); const calls = []; const tabs = [];
  for (const f of ['loadWatchlistCheckboxes', 'loadSignalLifecycleSettings', 'loadMarketCalendar', 'loadStrategyPipeline'])
    e.ctx[f] = () => calls.push(f);
  e.ctx.fetch = async () => ({ ok: true, status: 200, json: async () => ({ shields: { news_blackout_before_min: 60, news_blackout_after_min: 20 } }) });
  e.load('ui/settings/strategy_settings.js');
  e.ctx.loadStrategySettingsPage(); await settle();
  assert.equal(JSON.stringify(calls), JSON.stringify(['loadWatchlistCheckboxes', 'loadSignalLifecycleSettings', 'loadMarketCalendar', 'loadStrategyPipeline']));
  assert.equal(String(e.node('set-news-before').value), '60');
  assert.equal(String(e.node('set-news-after').value), '20');
  e.ctx.renderStrategyCoreCard({ params: { strategy_core: 'sweep_reversal', r_min_atr: 1, r_max_atr: 4.5, sl_mode: 'structural',
    entry_mode: 'confirm', lot_mode: 'risk_pct', tp_r: 2, closed_only: true } });
  const html = e.node('strat-core-card').innerHTML;
  assert.match(html, /Sweep\+CHoCH/); assert.match(html, /1–4\.5 ATR/); assert.match(html, /TP 2R/);
  e.ctx.renderStrategyCoreCard({ params: { strategy_core: '<img src=x>' } });
  assert.doesNotMatch(e.node('strat-core-card').innerHTML, /<img/);
  e.ctx.switchTab = t => tabs.push(`${t}:${e.ctx.activeSettingsPage}`);
  e.ctx.goToStrategySettings();
  assert.equal(JSON.stringify(tabs), JSON.stringify(['settings:strategy']));
});

test('news blackout save sends full settings payload with only shields changed and validates range', async () => {
  const e = environment(); const sent = [];
  e.ctx.alert = () => {};
  e.ctx.fetch = async (url, opts) => {
    if (opts && opts.method === 'PUT') { const b = JSON.parse(opts.body); sent.push(b); return { ok: true, status: 200, json: async () => ({ settings: b }) }; }
    return { ok: true, status: 200, json: async () => ({ broker: { broker_type: 'PAPER' }, notifications: { telegram_chat_id: '42' },
      shields: { news_blackout_before_min: 45, news_blackout_after_min: 15 } }) };
  };
  e.load('ui/settings/strategy_settings.js');
  e.node('set-news-before').value = '60'; e.node('set-news-after').value = '20';
  await e.ctx.saveNewsBlackout();
  assert.equal(sent.length, 1);
  assert.equal(sent[0].broker.broker_type, 'PAPER');
  assert.equal(sent[0].notifications.telegram_chat_id, '42');
  assert.equal(sent[0].shields.news_blackout_before_min, 60);
  assert.equal(sent[0].shields.news_blackout_after_min, 20);
  e.node('set-news-before').value = '5';           // ShieldsConfig: before 15–120 → gönderilmez
  await e.ctx.saveNewsBlackout();
  assert.equal(sent.length, 1);
});

test('strategy tab only refreshes the pipeline (chain settings moved to Ayarlar)', () => {
  const e = environment(); const h = fs.readFileSync('ui/index.html', 'utf8');
  const a = h.indexOf('    function switchTab(tab) {'), b = h.indexOf('    function isTwoDecSymbol(', a);
  const calls = [];
  const stubs = ['loadStrategyPipeline', 'loadMarketCalendar', 'loadWatchlistCheckboxes', 'loadSignalLifecycleSettings', 'loadChartDisplayConfig']
    .map(f => `function ${f}(){calls.push('${f}');}`).join('');
  vm.runInContext(`let activeTab='cockpit';let chart=null;` + stubs + h.slice(a, b), Object.assign(e.ctx, { calls }));
  vm.runInContext("switchTab('strategy')", e.ctx);
  assert.equal(JSON.stringify(calls), JSON.stringify(['loadStrategyPipeline']));
});

test('share card: inactive shows page checkboxes + enable; active shows token, left time, copy + close', async () => {
  const e = environment();
  const root = e.node('settings-admin-root');
  const calls = [];
  const share = { active: false, pages: ['cockpit', 'signals'], page_catalog: [{ key: 'cockpit', label: 'Canlı Kokpit' },
    { key: 'signals', label: 'Sinyaller' }, { key: 'notes', label: 'Notlar', sensitive: true }] };
  e.ctx.SinyalciSession = { me: { role: 'admin', auth_enabled: true } };
  e.ctx.fetch = async (url, o) => {
    calls.push(`${(o && o.method) || 'GET'} ${url}`);
    if (url.startsWith('/api/v1/admin/users')) return { ok: true, status: 200, json: async () => ({ users: [], page_catalog: [] }) };
    if (url.startsWith('/api/v1/admin/logins')) return { ok: true, status: 200, json: async () => ({ logins: [] }) };
    if (url === '/api/v1/admin/share') return { ok: true, status: 200, json: async () => share };
    return { ok: true, status: 200, json: async () => ({}) };
  };
  e.ctx.document.querySelectorAll = () => [];
  root.querySelectorAll = () => [];
  e.load('ui/settings/account_pages.js');
  await e.ctx.loadSettingsAdminPage();
  assert.match(root.innerHTML, /Link ile erişim/);
  assert.match(root.innerHTML, /Etkinleştir \(24 saat\)/);
  assert.match(root.innerHTML, /data-page-of="share" value="cockpit" checked/);
  assert.doesNotMatch(root.innerHTML, /data-page-of="share" value="notes" checked/);
  Object.assign(share, { active: true, token: 'Ab3kP9xQ', expires_in_sec: 23 * 3600 + 41 * 60, pages: ['cockpit'] });
  await e.ctx.loadSettingsAdminPage();
  assert.match(root.innerHTML, /AÇIK/);
  assert.match(root.innerHTML, /Ab3kP9xQ/);
  assert.match(root.innerHTML, /23 sa 41 dk/);
  assert.match(root.innerHTML, /Bu sayfanın linkini kopyala/);
  assert.match(root.innerHTML, /id="share-disable"/);
  share.token = '<img src=x>';
  await e.ctx.loadSettingsAdminPage();
  assert.doesNotMatch(root.innerHTML, /<img src=x>/);
});

test('session: admin with active share gets ?t= in address; shared visitor sees read-only chip, no settings', async () => {
  for (const [me, want] of [
    [{ role: 'admin', auth_enabled: true, share: { token: 'Ab3kP9xQ' } }, 'Ab3kP9xQ'],
    [{ role: 'admin', auth_enabled: true, share: null }, null],
  ]) {
    const e = environment();
    const got = [];
    e.ctx.AppRouter = { setShareToken: (t) => got.push(t) };
    e.ctx.fetch = async () => ({ ok: true, status: 200, json: async () => me });
    e.ctx.document.head = { appendChild() {} };
    e.ctx.document.body = { classList: { toggle() {} } };
    e.ctx.document.createElement = () => ({ style: {}, set innerHTML(v) { this._h = v; }, get innerHTML() { return this._h; } });
    e.load('ui/auth/session.js');
    await e.ctx.SinyalciSession.ready;
    assert.deepEqual(got, [want]);
  }
  const e = environment();
  let chipHtml = '';
  const conn = e.node('connection-status');
  conn.parentNode = { appendChild: (c) => { chipHtml = c.innerHTML; } };
  e.ctx.fetch = async () => ({ ok: true, status: 200, json: async () => ({ role: 'expert', shared: true, auth_enabled: true, pages: ['cockpit'] }) });
  e.ctx.document.head = { appendChild() {} };
  e.ctx.document.body = { classList: { toggle() {} } };
  e.ctx.document.createElement = () => ({ style: {}, set innerHTML(v) { this._h = v; }, get innerHTML() { return this._h; } });
  const baseGet = e.ctx.document.getElementById;
  e.ctx.document.getElementById = (id) => (id === 'session-chip' ? null : baseGet(id));
  e.load('ui/auth/session.js');
  await e.ctx.SinyalciSession.ready;
  assert.match(chipHtml, /Paylaşılan görünüm · salt okunur/);
  assert.doesNotMatch(chipHtml, /Çıkış/);
  assert.equal(e.node('nav-settings').style.display, 'none');
  assert.equal(e.ctx.SinyalciSession.canSeeTab('settings'), false);
});
