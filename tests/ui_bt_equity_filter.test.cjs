const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

function makeClassList(initial = []) {
  const set = new Set(initial);
  return {
    add: (...c) => c.forEach((x) => set.add(x)),
    remove: (...c) => c.forEach((x) => set.delete(x)),
    contains: (c) => set.has(c),
    toggle: (c, force) => (force === undefined ? (set.has(c) ? set.delete(c) : set.add(c)) : (force ? set.add(c) : set.delete(c))),
  };
}

function makeNode(id, tag = 'div') {
  return {
    id,
    tagName: tag.toUpperCase(),
    value: '',
    innerHTML: '',
    textContent: '',
    innerText: '',
    disabled: false,
    clientWidth: 800,
    isConnected: true,
    className: '',
    placeholder: '',
    style: {},
    options: [],
    classList: makeClassList(),
    listeners: {},
    addEventListener(ev, fn) {
      this.listeners[ev] = this.listeners[ev] || [];
      this.listeners[ev].push(fn);
    },
    querySelectorAll() { return []; },
  };
}

function createBtEnv(options = {}) {
  const nodes = new Map();
  const ids = [
    'btlab-equity', 'btlab-equity-symbol', 'btlab-equity-scope',
    'btlab-replay-chart', 'btlab-run-select', 'btlab-result-title',
    'btlab-verdict', 'btlab-reasons', 'btlab-cards', 'btlab-delta-bar',
    'btlab-wf', 'btlab-break-symbol', 'btlab-break-year', 'btlab-blocked',
    'btlab-trades-body', 'btlab-holdout-confirm', 'btlab-replay-info',
    'btlab-replay-ctx-btn', 'btlab-status', 'btlab-ledger-body',
  ];
  for (const id of ids) {
    nodes.set(id, makeNode(id, id === 'btlab-equity-symbol' || id === 'btlab-run-select' ? 'select' : 'div'));
  }

  const seriesCalls = [];
  const chartRemovals = [];
  let chartCreates = 0;

  const ctx = {
    console,
    Date,
    Math,
    JSON,
    Number,
    String,
    Boolean,
    Array,
    Object,
    Set,
    Map,
    Promise,
    Error,
    isNaN,
    isFinite,
    encodeURIComponent,
    setTimeout,
    clearTimeout,
    setInterval,
    clearInterval,
    requestAnimationFrame: (fn) => setTimeout(fn, 0),
    cancelAnimationFrame: (id) => clearTimeout(id),
    addEventListener() {},
    removeEventListener() {},
    AbortController: globalThis.AbortController,
    document: {
      getElementById: (id) => nodes.get(id) || null,
      querySelectorAll: () => [],
    },
    LightweightCharts: {
      createChart(el, opts) {
        chartCreates += 1;
        const chartObj = {
          _removed: false,
          applyOptions() {},
          remove() {
            this._removed = true;
            chartRemovals.push(chartObj);
          },
          addLineSeries(lineOpts) {
            const entry = { opts: lineOpts, data: null };
            seriesCalls.push(entry);
            return {
              setData(d) {
                entry.data = d;
              },
            };
          },
          timeScale() {
            return { fitContent() {} };
          },
        };
        return chartObj;
      },
    },
    fetch: options.fetch || (async () => ({ ok: true, json: async () => ({}) })),
  };
  ctx.window = ctx;
  ctx.globalThis = ctx;

  vm.createContext(ctx);
  vm.runInContext(fs.readFileSync('ui/view_runtime.js', 'utf8'), ctx, { filename: 'ui/view_runtime.js' });
  vm.runInContext(fs.readFileSync('ui/bt.js', 'utf8'), ctx, { filename: 'ui/bt.js' });

  return {
    ctx,
    node: (id) => nodes.get(id),
    seriesCalls,
    getChartCreates: () => chartCreates,
    getChartRemovals: () => chartRemovals.length,
    latestSeriesData: () => (seriesCalls.length ? JSON.parse(JSON.stringify(seriesCalls[seriesCalls.length - 1].data)) : null),
    lastDrawSeries(count = 1) {
      return JSON.parse(JSON.stringify(seriesCalls.slice(-count)));
    },
  };
}

function makeRunFixture(trades, overrides = {}) {
  return {
    id: 101,
    experiment: 'BASE',
    arm: 'A',
    spec: { symbols: ['EURUSD', 'XAUUSD'], start: '2025-01-01', end: '2025-02-01', cadence_min: 0 },
    git_commit: 'abcdef123456',
    metrics: {
      net: {
        n: 3,
        expectancy_r: 0.917,
        total_r: 2.75,
        win_rate: 66.7,
        max_dd_r: 0.5,
        by_symbol: {
          EURUSD: { n: 2, expectancy_r: 0.375 },
          XAUUSD: { n: 1, expectancy_r: 2.0 },
        },
        by_year: { '2025': { n: 3, expectancy_r: 0.917 } },
      },
      blocked_counts: {},
    },
    ...overrides,
  };
}

const STANDARD_TRADES = [
  { symbol: 'EURUSD', direction: 'BUY', status: 'CLOSED', entry_time: '2025-01-02T10:00:00Z', exit_time: '2025-01-02T11:00:00Z', r_net: 1.25 },
  { symbol: 'XAUUSD', direction: 'SELL', status: 'CLOSED', entry_time: '2025-01-02T10:15:00Z', exit_time: '2025-01-02T11:00:00Z', r_net: 2.0 },
  { symbol: 'EURUSD', direction: 'BUY', status: 'CLOSED', entry_time: '2025-01-03T10:00:00Z', exit_time: '2025-01-03T11:00:00Z', r_net: -0.5 },
  { symbol: 'EURUSD', direction: 'BUY', status: 'OPEN', entry_time: '2025-01-04T10:00:00Z', exit_time: '2025-01-04T11:00:00Z', r_net: 99.0 },
  { symbol: 'EURUSD', direction: 'SELL', status: 'CLOSED', entry_time: '2025-01-05T10:00:00Z', exit_time: '2025-01-05T11:00:00Z', r_net: null },
];

const STANDARD_EQUITY = [
  { time: '2025-01-02T11:00:00Z', r: 1.25 },
  { time: '2025-01-02T11:00:00Z', r: 3.25 },
  { time: '2025-01-03T11:00:00Z', r: 2.75 },
];

test('equity_filters_closed_trades_by_symbol', async () => {
  const run = makeRunFixture(STANDARD_TRADES);
  const env = createBtEnv({
    fetch: async (url) => {
      if (url.endsWith('/equity')) return { ok: true, json: async () => STANDARD_EQUITY };
      if (url.endsWith('/trades')) return { ok: true, json: async () => STANDARD_TRADES };
      return { ok: true, json: async () => run };
    },
  });

  await env.ctx.btLabShowRun(101);
  assert.equal(typeof env.ctx.btLabSetEquitySymbol, 'function');
  env.ctx.btLabSetEquitySymbol('EURUSD');

  const data = env.latestSeriesData();
  assert.deepEqual(data, [
    { time: Math.floor(Date.parse('2025-01-02T11:00:00Z') / 1000), value: 1.25 },
    { time: Math.floor(Date.parse('2025-01-03T11:00:00Z') / 1000), value: 0.75 },
  ]);
});

test('equity_sorts_without_mutating_source', async () => {
  const unsortedTrades = [
    { symbol: 'EURUSD', direction: 'BUY', status: 'CLOSED', entry_time: '2025-01-03T10:00:00Z', exit_time: '2025-01-03T11:00:00Z', r_net: -0.5 },
    { symbol: 'EURUSD', direction: 'BUY', status: 'CLOSED', entry_time: '2025-01-02T10:00:00Z', exit_time: '2025-01-02T11:00:00Z', r_net: 1.25 },
  ];
  const snapshotBefore = JSON.stringify(unsortedTrades);
  const run = makeRunFixture(unsortedTrades);
  const env = createBtEnv({
    fetch: async (url) => {
      if (url.endsWith('/equity')) return { ok: true, json: async () => [] };
      if (url.endsWith('/trades')) return { ok: true, json: async () => unsortedTrades };
      return { ok: true, json: async () => run };
    },
  });

  await env.ctx.btLabShowRun(101);
  env.ctx.btLabSetEquitySymbol('EURUSD');

  assert.equal(JSON.stringify(unsortedTrades), snapshotBefore);
  assert.deepEqual(env.latestSeriesData(), [
    { time: Math.floor(Date.parse('2025-01-02T11:00:00Z') / 1000), value: 1.25 },
    { time: Math.floor(Date.parse('2025-01-03T11:00:00Z') / 1000), value: 0.75 },
  ]);
});

test('equity_keeps_final_cumulative_at_same_second', async () => {
  const sameSecondTrades = [
    { symbol: 'EURUSD', direction: 'BUY', status: 'CLOSED', entry_time: '2025-01-02T10:00:00Z', exit_time: '2025-01-02T11:00:00.100Z', r_net: 1.25 },
    { symbol: 'EURUSD', direction: 'SELL', status: 'CLOSED', entry_time: '2025-01-02T10:05:00Z', exit_time: '2025-01-02T11:00:00.900Z', r_net: 2.0 },
    { symbol: 'EURUSD', direction: 'BUY', status: 'CLOSED', entry_time: '2025-01-03T10:00:00Z', exit_time: '2025-01-03T11:00:00.000Z', r_net: -0.5 },
  ];
  const sameSecondEquity = [
    { time: '2025-01-02T11:00:00.100Z', r: 1.25 },
    { time: '2025-01-02T11:00:00.900Z', r: 3.25 },
    { time: '2025-01-03T11:00:00.000Z', r: 2.75 },
  ];
  const run = makeRunFixture(sameSecondTrades);
  const env = createBtEnv({
    fetch: async (url) => {
      if (url.endsWith('/equity')) return { ok: true, json: async () => sameSecondEquity };
      if (url.endsWith('/trades')) return { ok: true, json: async () => sameSecondTrades };
      return { ok: true, json: async () => run };
    },
  });

  await env.ctx.btLabShowRun(101);
  // Tümü görünümünde aynı saniyedeki son toplam korunmalı
  assert.deepEqual(env.latestSeriesData(), [
    { time: Math.floor(Date.parse('2025-01-02T11:00:00Z') / 1000), value: 3.25 },
    { time: Math.floor(Date.parse('2025-01-03T11:00:00Z') / 1000), value: 2.75 },
  ]);

  // Tek parite görünümünde de aynı saniyedeki son toplam korunmalı
  env.ctx.btLabSetEquitySymbol('EURUSD');
  assert.deepEqual(env.latestSeriesData(), [
    { time: Math.floor(Date.parse('2025-01-02T11:00:00Z') / 1000), value: 3.25 },
    { time: Math.floor(Date.parse('2025-01-03T11:00:00Z') / 1000), value: 2.75 },
  ]);
});

test('equity_ignores_invalid_values', async () => {
  const dirtyTrades = [
    { symbol: 'EURUSD', direction: 'BUY', status: 'OPEN', entry_time: '2025-01-01T10:00:00Z', exit_time: '2025-01-01T11:00:00Z', r_net: 5.0 },
    { symbol: 'EURUSD', direction: 'BUY', status: 'CLOSED', entry_time: '2025-01-01T10:00:00Z', exit_time: '2025-01-01T11:00:00Z', r_net: null },
    { symbol: 'EURUSD', direction: 'BUY', status: 'CLOSED', entry_time: '2025-01-01T10:00:00Z', exit_time: '2025-01-01T11:00:00Z', r_net: Number.NaN },
    { symbol: 'EURUSD', direction: 'BUY', status: 'CLOSED', entry_time: '2025-01-01T10:00:00Z', exit_time: '2025-01-01T11:00:00Z', r_net: Number.POSITIVE_INFINITY },
    { symbol: 'EURUSD', direction: 'BUY', status: 'CLOSED', entry_time: '2025-01-01T10:00:00Z', exit_time: '2025-01-01T11:00:00Z', r_net: 'invalid' },
    { symbol: 'EURUSD', direction: 'BUY', status: 'CLOSED', entry_time: '2025-01-01T10:00:00Z', exit_time: null, r_net: 3.0 },
    { symbol: 'EURUSD', direction: 'BUY', status: 'CLOSED', entry_time: '2025-01-01T10:00:00Z', exit_time: 'bad-date', r_net: 3.0 },
    { symbol: 'EURUSD', direction: 'BUY', status: 'CLOSED', entry_time: '2025-01-02T10:00:00Z', exit_time: '2025-01-02T11:00:00Z', r_net: 1.5 },
  ];
  const run = makeRunFixture(dirtyTrades);
  const env = createBtEnv({
    fetch: async (url) => {
      if (url.endsWith('/equity')) return { ok: true, json: async () => [{ time: 'bad', r: 1 }, { time: '2025-01-02T11:00:00Z', r: 1.5 }] };
      if (url.endsWith('/trades')) return { ok: true, json: async () => dirtyTrades };
      return { ok: true, json: async () => run };
    },
  });

  await env.ctx.btLabShowRun(101);
  env.ctx.btLabSetEquitySymbol('EURUSD');
  assert.deepEqual(env.latestSeriesData(), [
    { time: Math.floor(Date.parse('2025-01-02T11:00:00Z') / 1000), value: 1.5 },
  ]);
});

test('run_defaults_to_all', async () => {
  const run = makeRunFixture(STANDARD_TRADES);
  const env = createBtEnv({
    fetch: async (url) => {
      if (url.endsWith('/equity')) return { ok: true, json: async () => STANDARD_EQUITY };
      if (url.endsWith('/trades')) return { ok: true, json: async () => STANDARD_TRADES };
      return { ok: true, json: async () => run };
    },
  });

  await env.ctx.btLabShowRun(101);
  const sel = env.node('btlab-equity-symbol');
  const scope = env.node('btlab-equity-scope');
  assert.equal(sel.value, '');
  assert.match(scope.textContent, /Tümü/);
  assert.match(scope.textContent, /Kümülatif net R/i);
  assert.match(scope.textContent, /Özet kartlar/);
});

test('options_come_from_run_not_fixed_watchlist', async () => {
  const customTrades = [
    { symbol: 'USDCHF', direction: 'BUY', status: 'CLOSED', entry_time: '2025-01-02T10:00:00Z', exit_time: '2025-01-02T11:00:00Z', r_net: 1.1 },
  ];
  const run = makeRunFixture(customTrades, {
    spec: { symbols: ['USDCHF', 'NZDUSD'], start: '2025-01-01', end: '2025-02-01', cadence_min: 0 },
    metrics: {
      net: {
        n: 1,
        by_symbol: { USDCHF: { n: 1, expectancy_r: 1.1 }, AUDUSD: { n: 0, expectancy_r: 0 } },
        by_year: {},
      },
      blocked_counts: {},
    },
  });
  const env = createBtEnv({
    fetch: async (url) => {
      if (url.endsWith('/equity')) return { ok: true, json: async () => [{ time: '2025-01-02T11:00:00Z', r: 1.1 }] };
      if (url.endsWith('/trades')) return { ok: true, json: async () => customTrades };
      return { ok: true, json: async () => run };
    },
  });

  await env.ctx.btLabShowRun(101);
  const html = env.node('btlab-equity-symbol').innerHTML;
  assert.match(html, /value=""[^>]*>Tümü/);
  assert.match(html, /value="AUDUSD"/);
  assert.match(html, /value="NZDUSD"/);
  assert.match(html, /value="USDCHF"/);
  assert.doesNotMatch(html, /NAS100/);
  assert.doesNotMatch(html, /USDJPY/);
});

test('selection_updates_chart_without_fetch', async () => {
  let fetchCount = 0;
  const run = makeRunFixture(STANDARD_TRADES);
  const env = createBtEnv({
    fetch: async (url) => {
      fetchCount += 1;
      if (url.endsWith('/equity')) return { ok: true, json: async () => STANDARD_EQUITY };
      if (url.endsWith('/trades')) return { ok: true, json: async () => STANDARD_TRADES };
      return { ok: true, json: async () => run };
    },
  });

  await env.ctx.btLabShowRun(101);
  fetchCount = 0;
  const createsBefore = env.getChartCreates();

  env.ctx.btLabSetEquitySymbol('EURUSD');
  assert.equal(fetchCount, 0);
  assert.equal(env.getChartCreates(), createsBefore + 1);
  assert.match(env.node('btlab-equity-scope').textContent, /EURUSD/);

  env.ctx.btLabSetEquitySymbol('');
  assert.equal(fetchCount, 0);
  assert.equal(env.getChartCreates(), createsBefore + 2);
  assert.match(env.node('btlab-equity-scope').textContent, /Tümü/);
});

test('summary_and_replay_stay_unchanged', async () => {
  const run = makeRunFixture(STANDARD_TRADES, {
    spec: { symbols: ['EURUSD', 'XAUUSD', 'NZDUSD'], start: '2025-01-01', end: '2025-02-01', cadence_min: 0 },
  });
  const env = createBtEnv({
    fetch: async (url) => {
      if (url.endsWith('/equity')) return { ok: true, json: async () => STANDARD_EQUITY };
      if (url.endsWith('/trades')) return { ok: true, json: async () => STANDARD_TRADES };
      return { ok: true, json: async () => run };
    },
  });

  await env.ctx.btLabShowRun(101);
  const snap = {
    cards: env.node('btlab-cards').innerHTML,
    delta: env.node('btlab-delta-bar').innerHTML,
    wf: env.node('btlab-wf').innerHTML,
    breakSym: env.node('btlab-break-symbol').innerHTML,
    breakYr: env.node('btlab-break-year').innerHTML,
    blocked: env.node('btlab-blocked').innerHTML,
    trades: env.node('btlab-trades-body').innerHTML,
    verdict: env.node('btlab-verdict').textContent,
  };

  env.ctx.btLabSetEquitySymbol('EURUSD');
  env.ctx.btLabSetEquitySymbol('NZDUSD');
  env.ctx.btLabSetEquitySymbol('');

  assert.equal(env.node('btlab-cards').innerHTML, snap.cards);
  assert.equal(env.node('btlab-delta-bar').innerHTML, snap.delta);
  assert.equal(env.node('btlab-wf').innerHTML, snap.wf);
  assert.equal(env.node('btlab-break-symbol').innerHTML, snap.breakSym);
  assert.equal(env.node('btlab-break-year').innerHTML, snap.breakYr);
  assert.equal(env.node('btlab-blocked').innerHTML, snap.blocked);
  assert.equal(env.node('btlab-trades-body').innerHTML, snap.trades);
  assert.equal(env.node('btlab-verdict').textContent, snap.verdict);
});

test('empty_symbol_clears_previous_line', async () => {
  const run = makeRunFixture(STANDARD_TRADES, {
    spec: { symbols: ['EURUSD', 'XAUUSD', 'NZDUSD'], start: '2025-01-01', end: '2025-02-01', cadence_min: 0 },
  });
  const env = createBtEnv({
    fetch: async (url) => {
      if (url.endsWith('/equity')) return { ok: true, json: async () => STANDARD_EQUITY };
      if (url.endsWith('/trades')) return { ok: true, json: async () => STANDARD_TRADES };
      return { ok: true, json: async () => run };
    },
  });

  await env.ctx.btLabShowRun(101);
  const seriesCountBefore = env.seriesCalls.length;
  const removalsBefore = env.getChartRemovals();

  env.ctx.btLabSetEquitySymbol('NZDUSD');
  assert.equal(env.getChartRemovals(), removalsBefore + 1);
  assert.equal(env.seriesCalls.length, seriesCountBefore);
  assert.match(env.node('btlab-equity-scope').textContent, /Bu paritede kapanan işlem bulunamadı/);
});

function deferred() {
  let resolve, reject;
  const promise = new Promise((res, rej) => { resolve = res; reject = rej; });
  return { promise, resolve, reject };
}

function makeExperimentFixture(trA, trB, overrides = {}) {
  return {
    experiment: 'E01',
    title: 'Kapanmış mum testi',
    status: 'kabul',
    specs: {
      A: { symbols: ['EURUSD', 'XAUUSD', 'NZDUSD'] },
      B: { symbols: ['EURUSD', 'XAUUSD', 'NZDUSD'] },
    },
    result: {
      oos_result: {
        run_a: 11,
        run_b: 12,
        trials: 1,
        verdict: { verdict: 'kabul', reasons: ['Δ > 0'] },
        delta: { delta: 0.5, ci_lo: 0.1, ci_hi: 0.9, days: 30, n_a: trA.length, n_b: trB.length },
        walkforward: [],
        wf_positive_frac: 1,
        summary_a: { net: { n: trA.length, expectancy_r: 0.5, total_r: 1.0, win_rate: 50, max_dd_r: 0.5, by_symbol: {}, by_year: {} }, blocked_counts: {} },
        summary_b: { net: { n: trB.length, expectancy_r: 1.0, total_r: 2.0, win_rate: 100, max_dd_r: 0.0, by_symbol: {}, by_year: {} }, blocked_counts: {} },
      },
    },
    ...overrides,
  };
}

test('ab_loads_missing_specs_despite_nonempty_summary_runs', async () => {
  const ex = makeExperimentFixture([], [], { specs: { A: null, B: null }, runs: [{ id: 11 }, { id: 12 }] });
  const fetched = [];
  const env = createBtEnv({ fetch: async (url) => {
    fetched.push(url);
    const data = url.includes('/experiments/') ? ex
      : /\/runs\/(11|12)$/.test(url) ? { spec: { symbols: [url.endsWith('11') ? 'AUDUSD' : 'NZDUSD'] } } : [];
    return { ok: true, json: async () => data };
  } });
  await env.ctx.btLabShowExperiment('E01');
  assert.match(env.node('btlab-equity-symbol').innerHTML, /AUDUSD/);
  assert.match(env.node('btlab-equity-symbol').innerHTML, /NZDUSD/);
  const count = fetched.length;
  env.ctx.btLabSetEquitySymbol('NZDUSD');
  assert.equal(fetched.length, count);
});

test('ab_applies_same_symbol_to_both_arms', async () => {
  const trA = [
    { symbol: 'EURUSD', direction: 'BUY', status: 'CLOSED', entry_time: '2025-01-02T10:00:00Z', exit_time: '2025-01-02T11:00:00Z', r_net: 1.0 },
    { symbol: 'XAUUSD', direction: 'BUY', status: 'CLOSED', entry_time: '2025-01-03T10:00:00Z', exit_time: '2025-01-03T11:00:00Z', r_net: 2.0 },
  ];
  const trB = [
    { symbol: 'EURUSD', direction: 'BUY', status: 'CLOSED', entry_time: '2025-01-02T10:00:00Z', exit_time: '2025-01-02T11:00:00Z', r_net: 1.5 },
    { symbol: 'EURUSD', direction: 'SELL', status: 'CLOSED', entry_time: '2025-01-04T10:00:00Z', exit_time: '2025-01-04T11:00:00Z', r_net: 0.5 },
  ];
  const eqA = [{ time: '2025-01-02T11:00:00Z', r: 1.0 }, { time: '2025-01-03T11:00:00Z', r: 3.0 }];
  const eqB = [{ time: '2025-01-02T11:00:00Z', r: 1.5 }, { time: '2025-01-04T11:00:00Z', r: 2.0 }];
  const ex = makeExperimentFixture(trA, trB);

  const env = createBtEnv({
    fetch: async (url) => {
      if (url === '/api/v1/bt/experiments/E01') return { ok: true, json: async () => ex };
      if (url === '/api/v1/bt/runs/11/equity') return { ok: true, json: async () => eqA };
      if (url === '/api/v1/bt/runs/12/equity') return { ok: true, json: async () => eqB };
      if (url === '/api/v1/bt/runs/11/trades') return { ok: true, json: async () => trA };
      if (url === '/api/v1/bt/runs/12/trades') return { ok: true, json: async () => trB };
      if (url === '/api/v1/bt/runs/12/blocked') return { ok: true, json: async () => [] };
      return { ok: false, status: 404, json: async () => ({ detail: 'not found' }) };
    },
  });

  await env.ctx.btLabShowExperiment('E01');
  env.ctx.btLabSetEquitySymbol('EURUSD');

  const drawn = env.lastDrawSeries(2);
  assert.equal(drawn.length, 2);
  assert.equal(drawn[0].opts.color, '#60a5fa');
  assert.equal(drawn[1].opts.color, '#34d399');
  assert.match(drawn[0].opts.title, /A.*EURUSD/);
  assert.match(drawn[1].opts.title, /B.*EURUSD/);
  assert.deepEqual(drawn[0].data, [
    { time: Math.floor(Date.parse('2025-01-02T11:00:00Z') / 1000), value: 1.0 },
  ]);
  assert.deepEqual(drawn[1].data, [
    { time: Math.floor(Date.parse('2025-01-02T11:00:00Z') / 1000), value: 1.5 },
    { time: Math.floor(Date.parse('2025-01-04T11:00:00Z') / 1000), value: 2.0 },
  ]);
});

test('ab_handles_missing_arm_trades', async () => {
  const trA = [
    { symbol: 'XAUUSD', direction: 'BUY', status: 'CLOSED', entry_time: '2025-01-02T10:00:00Z', exit_time: '2025-01-02T11:00:00Z', r_net: 2.0 },
  ];
  const trB = [
    { symbol: 'EURUSD', direction: 'BUY', status: 'CLOSED', entry_time: '2025-01-02T10:00:00Z', exit_time: '2025-01-02T11:00:00Z', r_net: 1.5 },
  ];
  const ex = makeExperimentFixture(trA, trB);
  const env = createBtEnv({
    fetch: async (url) => {
      if (url === '/api/v1/bt/experiments/E01') return { ok: true, json: async () => ex };
      if (url === '/api/v1/bt/runs/11/equity') return { ok: true, json: async () => [{ time: '2025-01-02T11:00:00Z', r: 2.0 }] };
      if (url === '/api/v1/bt/runs/12/equity') return { ok: true, json: async () => [{ time: '2025-01-02T11:00:00Z', r: 1.5 }] };
      if (url === '/api/v1/bt/runs/11/trades') return { ok: true, json: async () => trA };
      if (url === '/api/v1/bt/runs/12/trades') return { ok: true, json: async () => trB };
      if (url === '/api/v1/bt/runs/12/blocked') return { ok: true, json: async () => [] };
      return { ok: false, status: 404, json: async () => ({}) };
    },
  });

  await env.ctx.btLabShowExperiment('E01');
  const countBefore = env.seriesCalls.length;
  env.ctx.btLabSetEquitySymbol('XAUUSD');

  assert.equal(env.seriesCalls.length, countBefore + 1);
  assert.equal(env.lastDrawSeries(1)[0].opts.color, '#60a5fa');
  assert.match(env.node('btlab-equity-scope').textContent, /B: kapanan işlem yok/);

  const countBeforeEmpty = env.seriesCalls.length;
  env.ctx.btLabSetEquitySymbol('NZDUSD');
  assert.equal(env.seriesCalls.length, countBeforeEmpty);
  assert.match(env.node('btlab-equity-scope').textContent, /Bu paritede kapanan işlem bulunamadı/);
});

test('new_result_resets_to_all', async () => {
  const run = makeRunFixture(STANDARD_TRADES);
  const ex = makeExperimentFixture(STANDARD_TRADES, STANDARD_TRADES);
  const env = createBtEnv({
    fetch: async (url) => {
      if (url === '/api/v1/bt/experiments/E01') return { ok: true, json: async () => ex };
      if (url.endsWith('/equity')) return { ok: true, json: async () => STANDARD_EQUITY };
      if (url.endsWith('/trades')) return { ok: true, json: async () => STANDARD_TRADES };
      if (url.endsWith('/blocked')) return { ok: true, json: async () => [] };
      return { ok: true, json: async () => run };
    },
  });

  await env.ctx.btLabShowRun(101);
  env.ctx.btLabSetEquitySymbol('EURUSD');
  assert.equal(env.node('btlab-equity-symbol').value, 'EURUSD');

  await env.ctx.btLabShowExperiment('E01');
  assert.equal(env.node('btlab-equity-symbol').value, '');
  assert.match(env.node('btlab-equity-scope').textContent, /Tümü/);
});

test('late_run_cannot_overwrite_experiment', async () => {
  const slowRun = deferred();
  const run = makeRunFixture(STANDARD_TRADES);
  const ex = makeExperimentFixture(STANDARD_TRADES, STANDARD_TRADES);
  const env = createBtEnv({
    fetch: async (url) => {
      if (url === '/api/v1/bt/runs/101') return slowRun.promise;
      if (url === '/api/v1/bt/experiments/E01') return { ok: true, json: async () => ex };
      if (url.endsWith('/equity')) return { ok: true, json: async () => STANDARD_EQUITY };
      if (url.endsWith('/trades')) return { ok: true, json: async () => STANDARD_TRADES };
      if (url.endsWith('/blocked')) return { ok: true, json: async () => [] };
      return { ok: true, json: async () => run };
    },
  });

  const pRun = env.ctx.btLabShowRun(101);
  const pExp = env.ctx.btLabShowExperiment('E01');
  await pExp;
  env.ctx.btLabSetEquitySymbol('EURUSD');
  const titleAfterExp = env.node('btlab-result-title').textContent;

  slowRun.resolve({ ok: true, json: async () => run });
  await pRun;

  assert.equal(env.node('btlab-result-title').textContent, titleAfterExp);
  assert.equal(env.node('btlab-equity-symbol').value, 'EURUSD');
});

test('late_experiment_cannot_overwrite_run', async () => {
  const slowExp = deferred();
  const run = makeRunFixture(STANDARD_TRADES);
  const ex = makeExperimentFixture(STANDARD_TRADES, STANDARD_TRADES);
  const env = createBtEnv({
    fetch: async (url) => {
      if (url === '/api/v1/bt/experiments/E01') return slowExp.promise;
      if (url.endsWith('/equity')) return { ok: true, json: async () => STANDARD_EQUITY };
      if (url.endsWith('/trades')) return { ok: true, json: async () => STANDARD_TRADES };
      if (url.endsWith('/blocked')) return { ok: true, json: async () => [] };
      return { ok: true, json: async () => run };
    },
  });

  const pExp = env.ctx.btLabShowExperiment('E01');
  const pRun = env.ctx.btLabShowRun(101);
  await pRun;
  const titleAfterRun = env.node('btlab-result-title').textContent;

  slowExp.resolve({ ok: true, json: async () => ex });
  await pExp;

  assert.equal(env.node('btlab-result-title').textContent, titleAfterRun);
  assert.match(titleAfterRun, /koşu #101/);
});

test('failed_load_does_not_mislabel_previous_chart', async () => {
  const run = makeRunFixture(STANDARD_TRADES);
  const env = createBtEnv({
    fetch: async (url) => {
      if (url.includes('/runs/999')) return { ok: false, status: 500, json: async () => ({ detail: 'Sunucu hatası' }) };
      if (url.endsWith('/equity')) return { ok: true, json: async () => STANDARD_EQUITY };
      if (url.endsWith('/trades')) return { ok: true, json: async () => STANDARD_TRADES };
      return { ok: true, json: async () => run };
    },
  });

  await env.ctx.btLabShowRun(101);
  const removalsBefore = env.getChartRemovals();
  const seriesBefore = env.seriesCalls.length;

  await env.ctx.btLabShowRun(999);
  assert.equal(env.getChartRemovals(), removalsBefore + 1);
  assert.equal(env.seriesCalls.length, seriesBefore);
  assert.equal(env.node('btlab-equity-symbol').value, '');
  assert.equal(env.node('btlab-equity-symbol').disabled, true);
  assert.match(env.node('btlab-equity-scope').textContent, /yüklenemedi|Sunucu hatası/i);
});
