const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

function deferred() {
  let resolve, reject;
  const promise = new Promise((a, b) => { resolve = a; reject = b; });
  return { promise, resolve, reject };
}
const settle = () => new Promise((r) => setImmediate(r));

function makeEnv() {
  const nodes = new Map();
  function node(id) {
    if (!nodes.has(id)) {
      const classes = new Set();
      nodes.set(id, {
        id, innerText: '', innerHTML: '', className: '', value: '', dataset: {},
        clientWidth: 800, isConnected: true, style: {},
        setAttribute(k, v) { this[k] = v; },
        classList: {
          add: (x) => classes.add(x),
          remove: (x) => classes.delete(x),
          contains: (x) => classes.has(x),
          toggle(x, on) {
            const yes = on === undefined ? !classes.has(x) : Boolean(on);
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
    setInterval, clearInterval, Map, Set, Date, Promise, Math, Number, String, Array, Object, JSON,
    document: {
      getElementById: node, hidden: false,
      createElement: () => ({ innerText: '', innerHTML: '', className: '' }),
    },
    localStorage: { getItem: () => null, setItem() {} },
    addEventListener() {}, removeEventListener() {},
    requestAnimationFrame: (fn) => setTimeout(fn, 0),
    cancelAnimationFrame: clearTimeout,
    activeTab: 'signals',
  });
  ctx.window = ctx;
  function load(path) {
    vm.runInContext(fs.readFileSync(path, 'utf8'), ctx, { filename: path });
  }
  load('ui/view_runtime.js');
  load('ui/signals/signals_state.js');
  load('ui/signals/signals_event_context.js');
  return { ctx, node, load };
}

test('H1 and H4 sub-bar interpolation positions 30m news band proportionally', () => {
  const { ctx } = makeEnv();
  const ec = ctx.SignalsEventContext;

  // H1 barlar: 13:00, 14:00 (aralarında 40 px)
  const t13 = 1709902800; // 2024-03-08T13:00:00Z
  const h1Candles = [
    { rawTime: t13 - 3600, time: t13 - 3600 + 10800 },
    { rawTime: t13, time: t13 + 10800 },
    { rawTime: t13 + 3600, time: t13 + 3600 + 10800 },
  ];
  const fakeChartH1 = {
    timeScale: () => ({
      timeToCoordinate: (t) => {
        if (t === t13 - 3600 + 10800) return 360;
        if (t === t13 + 10800) return 400;
        if (t === t13 + 3600 + 10800) return 440;
        return null;
      },
    }),
  };

  // NFP @ 13:30 UTC → [13:15, 13:45]: merkez 400, genişlik 20 px (yarım H1 barı)
  const xStart = ec.resolveUtcX(fakeChartH1, h1Candles, t13 + 900, 3600);
  const xEvent = ec.resolveUtcX(fakeChartH1, h1Candles, t13 + 1800, 3600);
  const xEnd = ec.resolveUtcX(fakeChartH1, h1Candles, t13 + 2700, 3600);
  assert.equal(xStart.x, 390);
  assert.equal(xEvent.x, 400);
  assert.equal(xEnd.x, 410);
  assert.equal(xEnd.x - xStart.x, 20);

  // H4 barlar: 12:00, 16:00 (aralarında 40 px) → 30 dk = 0.125 * 40 = 5 px (tam H4 muma genişlemez!)
  const t12 = 1709899200; // 2024-03-08T12:00:00Z
  const h4Candles = [
    { rawTime: t12, time: t12 + 10800 },
    { rawTime: t12 + 14400, time: t12 + 14400 + 10800 },
  ];
  const fakeChartH4 = {
    timeScale: () => ({
      timeToCoordinate: (t) => (t === t12 + 10800 ? 400 : (t === t12 + 14400 + 10800 ? 440 : null)),
    }),
  };
  const h4Start = ec.resolveUtcX(fakeChartH4, h4Candles, t13 + 900, 14400);   // 13:15 → frac 1.25/4 = 0.3125
  const h4End = ec.resolveUtcX(fakeChartH4, h4Candles, t13 + 2700, 14400);    // 13:45 → frac 1.75/4 = 0.4375
  assert.equal(h4End.x - h4Start.x, 5);
});

test('does not interpolate across weekend gap or fall back to viewport edge', () => {
  const { ctx } = makeEnv();
  const ec = ctx.SignalsEventContext;

  const fri21 = 1709931600; // Cuma 21:00 UTC
  const sun22 = fri21 + 49 * 3600; // Pazar 22:00 UTC (49 saat boşluk)
  const candles = [
    { rawTime: fri21, time: fri21 + 10800 },
    { rawTime: sun22, time: sun22 + 10800 },
  ];
  const fakeChart = {
    timeScale: () => ({
      timeToCoordinate: (t) => (t === fri21 + 10800 ? 300 : (t === sun22 + 10800 ? 340 : null)),
    }),
  };

  // Cumartesi öğlen UTC boşlukta → seam (320) döner, 0 veya 800 kenarına düşmez
  const satNoon = fri21 + 15 * 3600;
  const rGap = ec.resolveUtcX(fakeChart, candles, satNoon, 3600);
  assert.equal(rGap.inGap, true);
  assert.equal(rGap.x, 320);

  // Grafik penceresi dışındaki zaman null döner
  const wayBefore = ec.resolveUtcX(fakeChart, candles, fri21 - 7200, 3600);
  assert.equal(wayBefore, null);
});

test('primitives render behind candles with zOrder bottom and detach cleanly', () => {
  const { ctx } = makeEnv();
  const { TimeWindowPrimitive, GapDividerPrimitive } = ctx.SignalsEventContext;

  const p1 = new TimeWindowPrimitive({ startTs: 100, endTs: 120, color: '#ef4444' }, [], 3600);
  const p2 = new GapDividerPrimitive({ startTs: 100, endTs: 200, label: 'Hafta Sonu' }, [], 3600);
  assert.equal(p1.paneViews()[0].zOrder(), 'bottom');
  assert.equal(p2.paneViews()[0].zOrder(), 'bottom');

  p1.attached({ chart: { timeScale: () => ({ timeToCoordinate: () => null }) } });
  p1.detached();
  assert.equal(p1._ctxRef, null);
});

test('TSI display helper formats deterministic Istanbul offset without host DST drift', () => {
  const { ctx } = makeEnv();
  const ec = ctx.SignalsEventContext;
  // 2024-03-08 13:30:00Z → TSİ 16:30 (sabit UTC+3)
  const label = ec.fmtUtcAndTsi(1709904600);
  assert.ok(label.tsi.includes('16:30'), `beklenen TSİ 16:30, gelen: ${label.tsi}`);
  assert.ok(label.utc.includes('13:30'), `beklenen UTC 13:30, gelen: ${label.utc}`);
});

test('stale async context request is rejected after fast selection switch', async () => {
  const { ctx, load } = makeEnv();
  ctx.SignalsSidebar = { render() {} };
  ctx.SignalsInspector = { renderAll() {}, renderHeader() {}, renderMetricsCard() {} };
  const renders = [];
  ctx.SignalsChart = { renderDetail: (d) => renders.push(`${d.symbol}:${d.timeframe}`), resize() {}, onWsPrice() {} };
  load('ui/signals/signals_page.js');

  ctx.SignalsState.layers.news = true;
  const d1 = deferred(), d2 = deferred();
  ctx.SignalsState.apiJson = (url) => (url.includes('/trades/1?') ? d1.promise : d2.promise);

  ctx.SignalsPage.selectBtTrade(41, 1, 'EURUSD');
  ctx.SignalsPage.selectBtTrade(41, 2, 'NAS100');

  d2.resolve({ kind: 'bt_trade', symbol: 'NAS100', timeframe: 'H1', has_candles: true, candles: [], market_context: { events: [] } });
  await settle();
  d1.resolve({ kind: 'bt_trade', symbol: 'EURUSD', timeframe: 'H1', has_candles: true, candles: [], market_context: { events: [{ event_id: 'old' }] } });
  await settle();

  assert.equal(ctx.SignalsState.detail.symbol, 'NAS100');
  assert.deepEqual(renders, ['NAS100:H1']);
});

test('entry lot_size is rendered on BT cards, history cards and inspector detail', () => {
  const { ctx, node, load } = makeEnv();
  load('ui/signals/signals_bt_panel.js');
  load('ui/signals/signals_sidebar.js');
  load('ui/signals/signals_inspector.js');

  // 1. Backtest sol kartı
  ctx.SignalsState.sidebarTab = 'backtest';
  ctx.SignalsState.bt.feed = {
    run: { id: 41, experiment: 'E19', arm: 'A', metrics: { total_r: 10 }, cfg: {} },
    counts: { win: 1, loss: 0, open: 0 },
    filtered_total: 1,
    trades: [{
      run_id: 41, trade_id: 10, symbol: 'EURUSD', direction: 'BUY',
      outcome: 'win', exit_reason: 'TP1_HIT', pnl: 990, r_net: 1.98,
      lot_size: 0.54, entry_time: '2024-03-08T13:25:00Z', signal_uid: 'BT-10',
    }],
  };
  ctx.SignalsBtPanel.renderSidebarList();
  assert.ok(node('sig-list-container').innerHTML.includes('0.54 lot'));

  // 2. Geçmiş kapalı işlem kartı
  ctx.SignalsState.sidebarTab = 'history';
  ctx.SignalsState.feed = {
    counts: { live_total: 0, meaningful_history: 1 },
    open_orders: [], active_signals: [], radar_pairs: [],
    history_signals: [{
      kind: 'history_signal', signal_id: 7, symbol: 'XAUUSD', direction: 'SELL',
      status: 'EXECUTED', score: 85, strategy_core: 'sweep_reversal',
      created_at: '2026-12-01T10:00:00Z', signal_uid: 'SIG-7',
      trade: { id: 70, status: 'CLOSED', pnl: 300, r_multiple: 1.9, exit_reason: 'TP1_HIT', lot_size: 0.31 },
    }],
  };
  ctx.SignalsSidebar.render();
  assert.ok(node('sig-list-container').innerHTML.includes('0.31 lot'));

  // 3. Sağ detay/metrik paneli (kapalı işlem & dönem sonu açık backtest işlemi)
  ctx.SignalsInspector.renderMetricsCard({
    kind: 'bt_trade', symbol: 'XAUUSD', has_tp2: false,
    levels: { entry: 2650, sl: 2640, tp1: 2670, tp2: null },
    trade: { id: 70, status: 'CLOSED', exit_reason: 'TP1_HIT', exit_price: 2670, pnl: 300, r_multiple: 1.9, lot_size: 0.31 },
    diagnostics: { mfe_r: 2.0, mae_r: 0.2, fvg_retested: false },
  });
  assert.ok(node('sig-metrics-body').innerHTML.includes('0.31 lot'));

  // Null lot durumunda uydurma hesap yok, '--' gösterilir
  ctx.SignalsInspector.renderMetricsCard({
    kind: 'bt_trade', symbol: 'XAUUSD', has_tp2: false,
    levels: { entry: 2650, sl: 2640, tp1: 2670, tp2: null },
    trade: { id: 71, status: 'OPEN', lot_size: null },
    diagnostics: {},
  });
  assert.ok(node('sig-metrics-body').innerHTML.includes('Lot'));
  assert.ok(node('sig-metrics-body').innerHTML.includes('--'));
});

test('lab replay context rejects late response from previous trade selection', async () => {
  const { ctx, node, load } = makeEnv();
  const attachedPerTrade = [];
  ctx.LightweightCharts = {
    createChart: () => ({
      addLineSeries: () => ({ setData() {} }),
      addCandlestickSeries: () => ({
        setData() {},
        createPriceLine() {},
        setMarkers() {},
        attachPrimitive(p) { attachedPerTrade.push(p); },
        detachPrimitive() {},
      }),
      timeScale: () => ({ fitContent() {}, timeToCoordinate: () => 200 }),
      applyOptions() {},
      remove() {},
    }),
  };
  const bars1 = deferred(), bars2 = deferred(), ctx1 = deferred(), ctx2 = deferred();
  ctx.fetch = (url) => {
    if (url.includes('symbol=EURUSD')) return bars1.promise.then((d) => ({ ok: true, json: async () => d }));
    if (url.includes('symbol=NAS100')) return bars2.promise.then((d) => ({ ok: true, json: async () => d }));
    if (url.includes('/trades/1/context')) return ctx1.promise.then((d) => ({ ok: true, json: async () => d }));
    if (url.includes('/trades/2/context')) return ctx2.promise.then((d) => ({ ok: true, json: async () => d }));
    if (url.includes('/runs/41/result-view')) return Promise.resolve({ ok: true, json: async () => ({kind:'run',selection:{available_symbols:['EURUSD','NAS100'],selected_symbols:['EURUSD','NAS100'],is_filtered:false,label:'Tümü'},source:{run_id:41},arms:{A:{run_id:41,summary:{net:{n:0,by_symbol:{},by_year:{}},blocked_counts:{}},equity:[],trades:[]}},availability:{},warnings:[]}) });
    if (url.includes('/runs/41/trades')) return Promise.resolve({ ok: true, json: async () => [] });
    if (url.includes('/runs/41/equity')) return Promise.resolve({ ok: true, json: async () => [] });
    if (url.includes('/runs/41')) return Promise.resolve({ ok: true, json: async () => ({ id: 41, experiment: 'E19', arm: 'A', spec: { start: '2024-03-01', end: '2024-03-20', cadence_min: 0 }, git_commit: 'abc12345', metrics: { net: { by_symbol: {}, by_year: {} }, blocked_counts: {} } }) });
    return Promise.resolve({ ok: true, json: async () => ({}) });
  };
  node('btlab-trades-body').querySelectorAll = () => [];
  load('ui/bt.js');

  await ctx.btLabShowRun(41);
  ctx.btLabToggleReplayContext(true);

  const t1 = { id: 1, symbol: 'EURUSD', direction: 'BUY', entry_price: 1.09, stop_loss: 1.088, take_profit: 1.094, entry_time: '2024-03-08T13:25:00Z', exit_time: '2024-03-08T16:00:00Z', r_net: 2.0, lot_size: 0.5 };
  const t2 = { id: 2, symbol: 'NAS100', direction: 'SELL', entry_price: 18100, stop_loss: 18200, take_profit: 17900, entry_time: '2024-03-10T14:00:00Z', exit_time: '2024-03-10T18:00:00Z', r_net: -1.0, lot_size: 0.2 };

  const p1 = ctx.btLabReplayTrade(t1);
  const p2 = ctx.btLabReplayTrade(t2);

  bars2.resolve([{ time: 1710079200, open: 18100, high: 18150, low: 18050, close: 18080 }]);
  ctx2.resolve({ events: [{ event_id: 'nas-ev', title: 'NAS Event', currency: 'USD', impact: 'HIGH', event_ts: 1710079200, start_ts: 1710078300, end_ts: 1710080100 }], intervals: [] });
  await p2;

  bars1.resolve([{ time: 1709902800, open: 1.09, high: 1.095, low: 1.089, close: 1.094 }]);
  ctx1.resolve({ events: [{ event_id: 'old-eur', title: 'Old EUR', currency: 'USD', impact: 'HIGH', event_ts: 1709902800, start_ts: 1709901900, end_ts: 1709903700 }], intervals: [] });
  await p1;

  assert.ok(node('btlab-replay-info').innerHTML.includes('NAS100'));
  assert.ok(!node('btlab-replay-info').innerHTML.includes('EURUSD'));
  assert.equal(attachedPerTrade.length, 1);
  assert.ok(attachedPerTrade[0].items.some((x) => x.label && x.label.includes('NAS Event')));
});
