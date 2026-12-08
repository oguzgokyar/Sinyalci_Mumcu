const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

test('test info renderer escapes stored text and reflects applied scope', () => {
  const node = { innerHTML: '', textContent: '' };
  const source = fs.readFileSync('ui/bt.js', 'utf8');
  const start = source.indexOf('  function renderTestInfo(rv)');
  const end = source.indexOf('  function commitResultView(', start);
  const ctx = vm.createContext({ $: () => node, esc: s => String(s ?? '').replace(/[&<>\"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','\"':'&quot;'}[c])) });
  vm.runInContext(source.slice(start, end), ctx);
  ctx.rv = { selection: { label: 'XAUUSD + EURUSD', is_filtered: true }, test_info: {
    mode: 'run', purpose: { text: '<img src=x onerror=alert(1)>', source: 'Kayıtlı açıklama' },
    arms: [], shared_conditions: [], warnings: [], provenance: 'Frozen' } };
  vm.runInContext('renderTestInfo(rv)', ctx);
  assert.ok(node.innerHTML.includes('&lt;img'));
  assert.ok(!node.innerHTML.includes('<img'));
  assert.ok(node.innerHTML.includes('XAUUSD + EURUSD'));
  assert.ok(node.innerHTML.includes('yeni test değildir'));
});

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
    querySelectorAll(sel) {
      if (sel === 'tr[data-i]' && typeof this.innerHTML === 'string') {
        const matches = [...this.innerHTML.matchAll(/data-i="(\d+)"/g)];
        return matches.map((m) => {
          const row = makeNode(`row-${m[1]}`, 'tr');
          row.dataset = { i: m[1] };
          return row;
        });
      }
      return [];
    },
  };
}

function createBtEnv(options = {}) {
  const nodes = new Map();
  const ids = [
    'btlab-equity', 'btlab-result-symbols', 'btlab-result-all',
    'btlab-result-clear', 'btlab-result-apply', 'btlab-result-filter-msg',
    'btlab-result-scope', 'btlab-result-warnings',
    'btlab-replay-chart', 'btlab-replay-arms', 'btlab-replay-arm-a', 'btlab-replay-arm-b',
    'btlab-run-select', 'btlab-result-title',
    'btlab-verdict', 'btlab-reasons', 'btlab-cards', 'btlab-delta-bar',
    'btlab-wf', 'btlab-break-symbol', 'btlab-break-year', 'btlab-blocked',
    'btlab-trades-body', 'btlab-holdout-confirm', 'btlab-replay-info',
    'btlab-replay-ctx-btn', 'btlab-status', 'btlab-ledger-body',
  ];
  for (const id of ids) {
    nodes.set(id, makeNode(id, id === 'btlab-run-select' ? 'select' : 'div'));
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
    URLSearchParams,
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
          addCandlestickSeries() {
            return {
              setData() {},
              createPriceLine() {},
              setMarkers() {},
              attachPrimitive() {},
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

function makeRunResultView({
  runId = 101,
  experiment = 'BASE',
  arm = 'A',
  available = ['EURUSD', 'XAUUSD', 'GBPUSD'],
  selected = null,
  summary = null,
  equity = null,
  trades = null,
  warnings = [],
  blockedCoverage = 'complete',
} = {}) {
  const sel = selected || available;
  const isFiltered = sel.length < available.length;
  const defaultSummary = {
    net: {
      n: 3,
      win_rate: 66.7,
      expectancy_r: 0.917,
      ci_lo: 0.1,
      ci_hi: 1.7,
      total_r: 2.75,
      profit_factor: 5.5,
      max_dd_r: 0.5,
      by_symbol: {
        EURUSD: { n: 2, expectancy_r: 0.375 },
        XAUUSD: { n: 1, expectancy_r: 2.0 },
      },
      by_year: { '2025': { n: 3, expectancy_r: 0.917 } },
    },
    gross: { expectancy_r: 1.05 },
    vs_random: { delta: 0.85, ci_lo: 0.2, ci_hi: 1.5, random_expectancy: 0.06, basis: 'net' },
    cost_sensitivity: { '1.0': 0.92, '1.5': 0.85, '2.0': 0.78 },
    accounting: isFiltered ? null : { ok: true, sum_trade_pnl: 275.0 },
    blocked_counts: { NEWS: 1 },
    selected_pnl_usd: 275.0,
  };
  const s = summary || defaultSummary;
  const eq = equity || [
    { time: '2025-01-02T11:00:00Z', r: 1.25 },
    { time: '2025-01-03T11:00:00Z', r: 2.75 },
  ];
  const tr = trades || [
    { id: 1, run_id: runId, arm, symbol: 'EURUSD', direction: 'BUY', status: 'CLOSED', entry_time: '2025-01-02T10:00:00Z', exit_time: '2025-01-02T11:00:00Z', r_net: 1.25, entry_price: 1.1, stop_loss: 1.09, take_profit: 1.12 },
    { id: 2, run_id: runId, arm, symbol: 'XAUUSD', direction: 'SELL', status: 'CLOSED', entry_time: '2025-01-02T10:15:00Z', exit_time: '2025-01-02T11:00:00Z', r_net: 2.0, entry_price: 2650, stop_loss: 2660, take_profit: 2630 },
  ];
  return {
    kind: 'run',
    version: 1,
    selection: {
      mode: isFiltered ? 'filtered' : 'all',
      is_filtered: isFiltered,
      requested_symbols: isFiltered ? sel : [],
      selected_symbols: sel,
      available_symbols: available,
      label: isFiltered ? sel.join(' + ') : 'Tümü',
    },
    source: {
      run_id: runId,
      experiment,
      arm,
      period: 'run',
      start: '2025-01-01',
      end: '2025-02-01',
      run_a_id: null,
      run_b_id: null,
      run_ids: [runId],
      created_at: '2025-02-01T00:00:00Z',
      spec_hash: 'h1',
    },
    arms: {
      A: {
        run_id: runId,
        arm,
        cost_mult: 1.0,
        summary: s,
        equity: eq,
        trades: tr,
        blocked_total: 1,
        blocked_unattributed: 0,
      },
    },
    comparison: null,
    formal_verdict: null,
    availability: {
      has_trades_a: tr.length > 0,
      has_trades_b: null,
      has_vs_random_a: s.vs_random != null,
      has_vs_random_b: null,
      has_comparison: false,
      accounting_is_global: !isFiltered,
      blocked_symbol_coverage: blockedCoverage,
    },
    warnings,
  };
}

test('run_defaults_to_all', async () => {
  const rv = makeRunResultView();
  const env = createBtEnv({
    fetch: async (url) => {
      if (url === '/api/v1/bt/runs/101/result-view') return { ok: true, json: async () => rv };
      if (url === '/api/v1/bt/runs/101') return { ok: true, json: async () => ({ id: 101, spec: { cadence_min: 0 }, git_commit: 'abcdef123456' }) };
      return { ok: false, status: 404, json: async () => ({ detail: 'not found' }) };
    },
  });

  await env.ctx.btLabShowRun(101);
  const symHtml = env.node('btlab-result-symbols').innerHTML;
  assert.match(symHtml, /value="EURUSD"[^>]*checked/);
  assert.match(symHtml, /value="XAUUSD"[^>]*checked/);
  assert.match(symHtml, /value="GBPUSD"[^>]*checked/);
  assert.match(env.node('btlab-result-scope').textContent, /Tümü/);
  assert.equal(env.node('btlab-result-apply').disabled, false);
});

test('options_come_from_result_view_not_fixed_watchlist', async () => {
  const rv = makeRunResultView({ available: ['AUDUSD', 'NZDUSD', 'USDCHF'] });
  const env = createBtEnv({
    fetch: async (url) => {
      if (url.includes('/result-view')) return { ok: true, json: async () => rv };
      return { ok: true, json: async () => ({ id: 101, spec: { cadence_min: 0 }, git_commit: 'abcdef12' }) };
    },
  });

  await env.ctx.btLabShowRun(101);
  const html = env.node('btlab-result-symbols').innerHTML;
  assert.match(html, /value="AUDUSD"/);
  assert.match(html, /value="NZDUSD"/);
  assert.match(html, /value="USDCHF"/);
  assert.doesNotMatch(html, /NAS100/);
  assert.doesNotMatch(html, /USDJPY/);
});

test('draft_checkbox_and_clear_do_not_fetch_until_apply', async () => {
  let fetchCount = 0;
  const rv = makeRunResultView();
  const env = createBtEnv({
    fetch: async (url) => {
      fetchCount += 1;
      if (url.includes('/result-view')) return { ok: true, json: async () => rv };
      return { ok: true, json: async () => ({ id: 101, spec: { cadence_min: 0 }, git_commit: 'abcdef12' }) };
    },
  });

  await env.ctx.btLabShowRun(101);
  const cardsBefore = env.node('btlab-cards').innerHTML;
  const scopeBefore = env.node('btlab-result-scope').textContent;
  fetchCount = 0;

  env.ctx.btLabToggleResultSymbol('GBPUSD', false);
  assert.equal(fetchCount, 0);
  assert.equal(env.node('btlab-result-apply').disabled, false);

  env.ctx.btLabClearSymbols();
  assert.equal(fetchCount, 0);
  assert.equal(env.node('btlab-result-apply').disabled, true);
  assert.match(env.node('btlab-result-filter-msg').textContent, /En az bir parite seçin/);
  assert.equal(env.node('btlab-cards').innerHTML, cardsBefore);
  assert.equal(env.node('btlab-result-scope').textContent, scopeBefore);
});

test('apply_updates_all_result_sections_atomically', async () => {
  const rvAll = makeRunResultView();
  const rvFiltered = makeRunResultView({
    selected: ['XAUUSD', 'EURUSD'],
    summary: {
      net: {
        n: 2,
        win_rate: 100.0,
        expectancy_r: 1.5,
        ci_lo: 1.0,
        ci_hi: 2.0,
        total_r: 3.0,
        profit_factor: 9.9,
        max_dd_r: 0.0,
        by_symbol: { XAUUSD: { n: 1, expectancy_r: 2.0 }, EURUSD: { n: 1, expectancy_r: 1.0 } },
        by_year: { '2025': { n: 2, expectancy_r: 1.5 } },
      },
      gross: { expectancy_r: 1.6 },
      vs_random: null,
      cost_sensitivity: { '1.0': 1.5, '1.5': 1.4, '2.0': 1.3 },
      accounting: null,
      blocked_counts: { SESSION: 2 },
      selected_pnl_usd: 300.0,
    },
    equity: [{ time: '2025-01-02T11:00:00Z', r: 3.0 }],
    trades: [{ id: 2, run_id: 101, arm: 'A', symbol: 'XAUUSD', direction: 'SELL', status: 'CLOSED', entry_time: '2025-01-02T10:15:00Z', exit_time: '2025-01-02T11:00:00Z', r_net: 2.0 }],
    warnings: ['Kayıtlı koşunun seçili parite alt kümesi'],
  });

  const fetchedUrls = [];
  const env = createBtEnv({
    fetch: async (url) => {
      fetchedUrls.push(url);
      if (url.includes('/result-view?')) return { ok: true, json: async () => rvFiltered };
      if (url.endsWith('/result-view')) return { ok: true, json: async () => rvAll };
      return { ok: true, json: async () => ({ id: 101, spec: { cadence_min: 0 }, git_commit: 'abcdef12' }) };
    },
  });

  await env.ctx.btLabShowRun(101);
  assert.match(env.node('btlab-cards').innerHTML, /Muhasebe \(V3\)/);

  env.ctx.btLabToggleResultSymbol('GBPUSD', false);
  await env.ctx.btLabApplyResultFilter();

  assert.ok(fetchedUrls.some((u) => u.includes('/api/v1/bt/runs/101/result-view?symbol=EURUSD&symbol=XAUUSD')));
  assert.match(env.node('btlab-result-scope').textContent, /XAUUSD \+ EURUSD/);
  assert.match(env.node('btlab-cards').innerHTML, /\+1\.500/);
  assert.doesNotMatch(env.node('btlab-cards').innerHTML, /Muhasebe \(V3\)/);
  assert.match(env.node('btlab-cards').innerHTML, /Seçili işlem PnL/);
  assert.match(env.node('btlab-blocked').innerHTML, /SESSION/);
  assert.doesNotMatch(env.node('btlab-blocked').innerHTML, /NEWS/);
  assert.match(env.node('btlab-trades-body').innerHTML, /XAUUSD/);
  assert.doesNotMatch(env.node('btlab-trades-body').innerHTML, /EURUSD/);
  assert.deepEqual(env.latestSeriesData(), [{ time: Math.floor(Date.parse('2025-01-02T11:00:00Z') / 1000), value: 3.0 }]);
});

test('filtered_accounting_and_null_safe_values', async () => {
  const rvEmpty = makeRunResultView({
    selected: ['GBPUSD'],
    summary: {
      net: {
        n: 0,
        win_rate: null,
        expectancy_r: null,
        ci_lo: null,
        ci_hi: null,
        total_r: 0,
        profit_factor: null,
        max_dd_r: null,
        by_symbol: {},
        by_year: {},
      },
      gross: null,
      vs_random: null,
      cost_sensitivity: null,
      accounting: null,
      blocked_counts: {},
      selected_pnl_usd: 0,
    },
    equity: [],
    trades: [],
  });
  const env = createBtEnv({
    fetch: async (url) => {
      if (url.includes('/result-view')) return { ok: true, json: async () => rvEmpty };
      return { ok: true, json: async () => ({ id: 101, spec: { cadence_min: 0 }, git_commit: 'abcdef12' }) };
    },
  });

  await env.ctx.btLabShowRun(101);
  const cardsHtml = env.node('btlab-cards').innerHTML;
  assert.doesNotMatch(cardsHtml, /NaN|undefined|null/);
  assert.doesNotMatch(cardsHtml, /Muhasebe \(V3\)/);
  assert.match(cardsHtml, /Seçili işlem PnL/);
  assert.match(cardsHtml, /—/);
});

function deferred() {
  let resolve, reject;
  const promise = new Promise((res, rej) => { resolve = res; reject = rej; });
  return { promise, resolve, reject };
}

function makeExperimentResultView({
  code = 'E01',
  runAId = 11,
  runBId = 12,
  available = ['EURUSD', 'XAUUSD', 'GBPUSD'],
  selected = null,
  tradesA = null,
  tradesB = null,
  equityA = null,
  equityB = null,
  comparison = null,
  formalVerdict = null,
  warnings = [],
} = {}) {
  const sel = selected || available;
  const isFiltered = sel.length < available.length;
  const trA = tradesA || [
    { id: 101, run_id: runAId, arm: 'A', symbol: 'EURUSD', direction: 'BUY', status: 'CLOSED', entry_time: '2025-01-02T10:00:00Z', exit_time: '2025-01-02T11:00:00Z', r_net: 1.0, entry_price: 1.1, stop_loss: 1.09, take_profit: 1.12 },
    { id: 102, run_id: runAId, arm: 'A', symbol: 'XAUUSD', direction: 'BUY', status: 'CLOSED', entry_time: '2025-01-03T10:00:00Z', exit_time: '2025-01-03T11:00:00Z', r_net: 2.0, entry_price: 2650, stop_loss: 2640, take_profit: 2670 },
  ];
  const trB = tradesB || [
    { id: 201, run_id: runBId, arm: 'B', symbol: 'EURUSD', direction: 'BUY', status: 'CLOSED', entry_time: '2025-01-02T10:00:00Z', exit_time: '2025-01-02T11:00:00Z', r_net: 1.5, entry_price: 1.1, stop_loss: 1.09, take_profit: 1.12 },
    { id: 202, run_id: runBId, arm: 'B', symbol: 'XAUUSD', direction: 'SELL', status: 'CLOSED', entry_time: '2025-01-04T10:00:00Z', exit_time: '2025-01-04T11:00:00Z', r_net: 0.5, entry_price: 2660, stop_loss: 2670, take_profit: 2640 },
  ];
  const eqA = equityA || [{ time: '2025-01-02T11:00:00Z', r: 1.0 }, { time: '2025-01-03T11:00:00Z', r: 3.0 }];
  const eqB = equityB || [{ time: '2025-01-02T11:00:00Z', r: 1.5 }, { time: '2025-01-04T11:00:00Z', r: 2.0 }];
  return {
    kind: 'experiment',
    version: 1,
    selection: {
      mode: isFiltered ? 'filtered' : 'all',
      is_filtered: isFiltered,
      requested_symbols: isFiltered ? sel : [],
      selected_symbols: sel,
      available_symbols: available,
      label: isFiltered ? sel.join(' + ') : 'Tümü',
    },
    source: {
      run_id: null,
      experiment: code,
      arm: null,
      period: 'oos',
      start: '2025-01-01',
      end: '2025-02-01',
      run_a_id: runAId,
      run_b_id: runBId,
      run_ids: [runAId, runBId],
      created_at: '2025-02-01T00:00:00Z',
      spec_hash: 'ha:hb',
    },
    arms: {
      A: {
        run_id: runAId,
        arm: 'A',
        cost_mult: 1.0,
        summary: {
          net: { n: trA.length, win_rate: 100, expectancy_r: 1.5, ci_lo: 0.5, ci_hi: 2.5, total_r: 3.0, profit_factor: 5.0, max_dd_r: 0.0, by_symbol: {}, by_year: {} },
          accounting: isFiltered ? null : { ok: true, sum_trade_pnl: 300 },
          blocked_counts: {},
          selected_pnl_usd: 300,
        },
        equity: eqA,
        trades: trA,
        blocked_total: 0,
        blocked_unattributed: 0,
      },
      B: {
        run_id: runBId,
        arm: 'B',
        cost_mult: 1.0,
        summary: {
          net: { n: trB.length, win_rate: 100, expectancy_r: 1.0, ci_lo: 0.2, ci_hi: 1.8, total_r: 2.0, profit_factor: 4.0, max_dd_r: 0.0, by_symbol: {}, by_year: {} },
          accounting: isFiltered ? null : { ok: true, sum_trade_pnl: 200 },
          blocked_counts: {},
          selected_pnl_usd: 200,
        },
        equity: eqB,
        trades: trB,
        blocked_total: 0,
        blocked_unattributed: 0,
      },
    },
    comparison: comparison || {
      kind: 'performance',
      status: 'ok',
      is_exploratory: isFiltered,
      label: isFiltered ? 'Keşif amaçlı alt küme değerlendirmesi' : 'Özgün deney karşılaştırması',
      delta: { delta: 0.4, ci_lo: 0.1, ci_hi: 0.7, days: 30, n_a: trA.length, n_b: trB.length },
      walkforward: [{ from: '2025-01-01', to: '2025-02-01', delta: 0.4, n_a: trA.length, n_b: trB.length }],
      wf_positive_frac: 1.0,
      verdict: { verdict: isFiltered ? 'belirsiz' : 'kabul', reasons: [isFiltered ? 'Alt küme farkı' : 'Δ > 0'] },
    },
    formal_verdict: formalVerdict || {
      experiment: code,
      status: 'kabul',
      verdict: 'kabul',
      reasons: ['Δ > 0'],
      trials: 1,
      trials_total: 1,
      holdout_used: false,
      period: 'oos',
    },
    availability: {
      has_trades_a: trA.length > 0,
      has_trades_b: trB.length > 0,
      has_vs_random_a: false,
      has_vs_random_b: false,
      has_comparison: true,
      accounting_is_global: !isFiltered,
      blocked_symbol_coverage: 'complete',
    },
    warnings,
  };
}

test('ab_experiment_applies_same_symbols_and_shows_exploratory_label', async () => {
  const rvAll = makeExperimentResultView();
  const rvFiltered = makeExperimentResultView({
    selected: ['EURUSD', 'XAUUSD'],
    equityA: [{ time: '2025-01-02T11:00:00Z', r: 1.0 }],
    equityB: [{ time: '2025-01-02T11:00:00Z', r: 1.5 }],
  });

  const env = createBtEnv({
    fetch: async (url) => {
      if (url === '/api/v1/bt/experiments/E01/result-view?symbol=EURUSD&symbol=XAUUSD') return { ok: true, json: async () => rvFiltered };
      if (url === '/api/v1/bt/experiments/E01/result-view') return { ok: true, json: async () => rvAll };
      if (url === '/api/v1/bt/experiments/E01') return { ok: true, json: async () => ({ experiment: 'E01', title: 'Kapanmış mum testi' }) };
      return { ok: false, status: 404, json: async () => ({ detail: 'not found' }) };
    },
  });

  await env.ctx.btLabShowExperiment('E01');
  assert.equal(env.node('btlab-verdict').textContent, 'Kabul önerisi');

  env.ctx.btLabToggleResultSymbol('GBPUSD', false);
  await env.ctx.btLabApplyResultFilter();

  const drawn = env.lastDrawSeries(2);
  assert.equal(drawn.length, 2);
  assert.equal(drawn[0].opts.color, '#60a5fa');
  assert.equal(drawn[1].opts.color, '#34d399');
  assert.match(drawn[0].opts.title, /A.*EURUSD \+ XAUUSD/);
  assert.match(drawn[1].opts.title, /B.*EURUSD \+ XAUUSD/);
  assert.match(env.node('btlab-verdict').textContent, /Keşif:/);
  assert.match(env.node('btlab-reasons').textContent, /Keşif amaçlı alt küme değerlendirmesi/);
  assert.match(env.node('btlab-reasons').textContent, /Özgün resmi deney kararı: kabul/);
});

test('ab_handles_insufficient_data_and_missing_arm_trades', async () => {
  const rv = makeExperimentResultView({
    selected: ['XAUUSD'],
    tradesB: [],
    equityB: [],
    comparison: {
      kind: 'performance',
      status: 'insufficient_data',
      is_exploratory: true,
      label: 'Keşif amaçlı alt küme değerlendirmesi',
      delta: null,
      walkforward: [],
      wf_positive_frac: null,
      verdict: { verdict: 'yetersiz_veri', reasons: ['Karşılaştırma için en az bir kolda kapalı işlem yok'] },
    },
    warnings: ['Seçili paritelerde en az bir kolda kapalı işlem olmadığı için A/B karşılaştırması üretilemedi.'],
  });
  const env = createBtEnv({
    fetch: async (url) => {
      if (url.includes('/result-view')) return { ok: true, json: async () => rv };
      return { ok: true, json: async () => ({ experiment: 'E01', title: 'Test' }) };
    },
  });

  await env.ctx.btLabShowExperiment('E01');
  assert.match(env.node('btlab-verdict').textContent, /Keşif: Yetersiz veri/);
  assert.match(env.node('btlab-delta-bar').innerHTML, /yetersiz veri/);
  assert.doesNotMatch(env.node('btlab-result-warnings').classList.contains('hidden') ? 'hidden' : 'shown', /hidden/);
  assert.match(env.node('btlab-result-warnings').innerHTML, /kapalı işlem olmadığı/);
  assert.equal(env.lastDrawSeries(1)[0].opts.color, '#60a5fa');
});

test('filter_cache_hits_on_reselection_and_all_equivalence', async () => {
  let rvFetchCount = 0;
  const rvAll = makeRunResultView({ available: ['EURUSD', 'XAUUSD'] });
  const rvEur = makeRunResultView({ available: ['EURUSD', 'XAUUSD'], selected: ['EURUSD'] });
  const rvXau = makeRunResultView({ available: ['EURUSD', 'XAUUSD'], selected: ['XAUUSD'] });

  const env = createBtEnv({
    fetch: async (url) => {
      if (url.includes('/result-view')) {
        rvFetchCount += 1;
        if (url.includes('symbol=EURUSD')) return { ok: true, json: async () => rvEur };
        if (url.includes('symbol=XAUUSD')) return { ok: true, json: async () => rvXau };
        return { ok: true, json: async () => rvAll };
      }
      return { ok: true, json: async () => ({ id: 101, spec: { cadence_min: 0 }, git_commit: 'abc' }) };
    },
  });

  await env.ctx.btLabShowRun(101);
  assert.equal(rvFetchCount, 1);

  env.ctx.btLabToggleResultSymbol('XAUUSD', false);
  await env.ctx.btLabApplyResultFilter();
  assert.equal(rvFetchCount, 2);

  env.ctx.btLabSelectAllSymbols();
  await env.ctx.btLabApplyResultFilter();
  assert.equal(rvFetchCount, 2); // All hits __ALL__ cache!

  env.ctx.btLabToggleResultSymbol('XAUUSD', false);
  await env.ctx.btLabApplyResultFilter();
  assert.equal(rvFetchCount, 2); // EURUSD hits cache!

  env.ctx.btLabClearSymbols();
  env.ctx.btLabToggleResultSymbol('XAUUSD', true);
  await env.ctx.btLabApplyResultFilter();
  assert.equal(rvFetchCount, 3); // XAUUSD fetched once
});

test('new_result_resets_to_all', async () => {
  const rvRun = makeRunResultView();
  const rvRunEur = makeRunResultView({ selected: ['EURUSD'] });
  const rvExp = makeExperimentResultView();
  const env = createBtEnv({
    fetch: async (url) => {
      if (url.includes('/runs/101/result-view?symbol=EURUSD')) return { ok: true, json: async () => rvRunEur };
      if (url.includes('/runs/101/result-view')) return { ok: true, json: async () => rvRun };
      if (url.includes('/experiments/E01/result-view')) return { ok: true, json: async () => rvExp };
      return { ok: true, json: async () => ({ id: 101, spec: { cadence_min: 0 }, git_commit: 'abc' }) };
    },
  });

  await env.ctx.btLabShowRun(101);
  env.ctx.btLabClearSymbols();
  env.ctx.btLabToggleResultSymbol('EURUSD', true);
  await env.ctx.btLabApplyResultFilter();
  assert.match(env.node('btlab-result-scope').textContent, /EURUSD/);

  await env.ctx.btLabShowExperiment('E01');
  assert.match(env.node('btlab-result-scope').textContent, /Tümü/);
  assert.match(env.node('btlab-result-symbols').innerHTML, /value="GBPUSD"[^>]*checked/);
});

test('late_run_and_experiment_and_filter_gates', async () => {
  const slowRun = deferred();
  const slowExp = deferred();
  const rvRun = makeRunResultView();
  const rvExp = makeExperimentResultView();

  const env = createBtEnv({
    fetch: async (url) => {
      if (url === '/api/v1/bt/runs/101/result-view') return slowRun.promise;
      if (url === '/api/v1/bt/experiments/E01/result-view') return { ok: true, json: async () => rvExp };
      return { ok: true, json: async () => ({ id: 101, spec: { cadence_min: 0 }, git_commit: 'abc' }) };
    },
  });

  const pRun = env.ctx.btLabShowRun(101);
  const pExp = env.ctx.btLabShowExperiment('E01');
  await pExp;
  const titleAfterExp = env.node('btlab-result-title').textContent;
  slowRun.resolve({ ok: true, json: async () => rvRun });
  await pRun;
  assert.equal(env.node('btlab-result-title').textContent, titleAfterExp);

  // Reverse: slow exp cannot overwrite run
  const env2 = createBtEnv({
    fetch: async (url) => {
      if (url === '/api/v1/bt/experiments/E01/result-view') return slowExp.promise;
      if (url === '/api/v1/bt/runs/101/result-view') return { ok: true, json: async () => rvRun };
      return { ok: true, json: async () => ({ id: 101, spec: { cadence_min: 0 }, git_commit: 'abc' }) };
    },
  });
  const pExp2 = env2.ctx.btLabShowExperiment('E01');
  const pRun2 = env2.ctx.btLabShowRun(101);
  await pRun2;
  const titleAfterRun = env2.node('btlab-result-title').textContent;
  slowExp.resolve({ ok: true, json: async () => rvExp });
  await pExp2;
  assert.equal(env2.node('btlab-result-title').textContent, titleAfterRun);

  // Out-of-order filter A -> B -> A
  const slowEur = deferred();
  const rvEur = makeRunResultView({ selected: ['EURUSD'] });
  const rvXau = makeRunResultView({ selected: ['XAUUSD'] });
  const env3 = createBtEnv({
    fetch: async (url) => {
      if (url.includes('symbol=EURUSD')) return slowEur.promise;
      if (url.includes('symbol=XAUUSD')) return { ok: true, json: async () => rvXau };
      if (url.endsWith('/result-view')) return { ok: true, json: async () => rvRun };
      return { ok: true, json: async () => ({ id: 101, spec: { cadence_min: 0 }, git_commit: 'abc' }) };
    },
  });
  await env3.ctx.btLabShowRun(101);
  env3.ctx.btLabClearSymbols();
  env3.ctx.btLabToggleResultSymbol('EURUSD', true);
  const pF1 = env3.ctx.btLabApplyResultFilter();

  env3.ctx.btLabClearSymbols();
  env3.ctx.btLabToggleResultSymbol('XAUUSD', true);
  await env3.ctx.btLabApplyResultFilter();
  assert.match(env3.node('btlab-result-scope').textContent, /XAUUSD/);

  slowEur.resolve({ ok: true, json: async () => rvEur });
  await pF1;
  assert.match(env3.node('btlab-result-scope').textContent, /XAUUSD/);
});

test('filter_error_keeps_old_applied_scope_and_data', async () => {
  const rvAll = makeRunResultView();
  const env = createBtEnv({
    fetch: async (url) => {
      if (url.includes('/result-view?')) return { ok: false, status: 422, json: async () => ({ detail: 'Bilinmeyen parite' }) };
      if (url.endsWith('/result-view')) return { ok: true, json: async () => rvAll };
      return { ok: true, json: async () => ({ id: 101, spec: { cadence_min: 0 }, git_commit: 'abc' }) };
    },
  });

  await env.ctx.btLabShowRun(101);
  const cardsBefore = env.node('btlab-cards').innerHTML;
  const scopeBefore = env.node('btlab-result-scope').textContent;

  env.ctx.btLabToggleResultSymbol('GBPUSD', false);
  await env.ctx.btLabApplyResultFilter();

  assert.equal(env.node('btlab-cards').innerHTML, cardsBefore);
  assert.equal(env.node('btlab-result-scope').textContent, scopeBefore);
  assert.match(env.node('btlab-result-filter-msg').textContent, /Bilinmeyen parite/);
});

test('failed_initial_load_does_not_mislabel_or_fallback', async () => {
  const rvAll = makeRunResultView();
  const fetched = [];
  const env = createBtEnv({
    fetch: async (url) => {
      fetched.push(url);
      if (url.includes('/runs/999/result-view')) return { ok: false, status: 500, json: async () => ({ detail: 'Sunucu hatası' }) };
      if (url.includes('/runs/101/result-view')) return { ok: true, json: async () => rvAll };
      return { ok: true, json: async () => ({ id: 101, spec: { cadence_min: 0 }, git_commit: 'abc' }) };
    },
  });

  await env.ctx.btLabShowRun(101);
  const removalsBefore = env.getChartRemovals();
  await env.ctx.btLabShowRun(999);

  assert.equal(env.getChartRemovals(), removalsBefore + 1);
  assert.equal(env.node('btlab-result-apply').disabled, true);
  assert.match(env.node('btlab-result-scope').textContent, /Sunucu hatası|yüklenemedi/i);
  assert.equal(fetched.some((u) => u.endsWith('/equity') || u.endsWith('/trades')), false);
});

test('replay_ab_arm_controls_and_row_run_id', async () => {
  const rv = makeExperimentResultView({
    runAId: 11,
    runBId: 12,
    tradesA: [{ id: 101, run_id: 11, arm: 'A', symbol: 'EURUSD', direction: 'BUY', status: 'CLOSED', entry_time: '2025-01-02T10:00:00Z', exit_time: '2025-01-02T11:00:00Z', r_net: 1.0, entry_price: 1.1, stop_loss: 1.09, take_profit: 1.12 }],
    tradesB: [{ id: 202, run_id: 12, arm: 'B', symbol: 'XAUUSD', direction: 'SELL', status: 'CLOSED', entry_time: '2025-01-04T10:00:00Z', exit_time: '2025-01-04T11:00:00Z', r_net: 0.5, entry_price: 2660, stop_loss: 2670, take_profit: 2640 }],
  });
  const queried = [];
  const env = createBtEnv({
    fetch: async (url) => {
      queried.push(url);
      if (url.includes('/result-view')) return { ok: true, json: async () => rv };
      if (url.includes('/bars')) return { ok: true, json: async () => [] };
      if (url.includes('/context')) return { ok: true, json: async () => ({ events: [], intervals: [] }) };
      return { ok: true, json: async () => ({ experiment: 'E01', title: 'Test' }) };
    },
  });

  await env.ctx.btLabShowExperiment('E01');
  assert.equal(env.node('btlab-replay-arms').classList.contains('hidden'), false);
  env.ctx.btLabToggleReplayContext(true);

  assert.match(env.node('btlab-trades-body').innerHTML, /EURUSD/);
  assert.doesNotMatch(env.node('btlab-trades-body').innerHTML, /XAUUSD/);

  env.ctx.btLabSetReplayArm('B');
  assert.match(env.node('btlab-trades-body').innerHTML, /XAUUSD/);
  assert.match(env.node('btlab-trades-body').innerHTML, /A'de yok/);

  // Click B trade -> must query run 12, not run 11!
  await env.ctx.btLabReplayTrade(rv.arms.B.trades[0]);
  assert.ok(queried.some((u) => u.includes('/bt/runs/12/trades/202/context')));
  assert.equal(queried.some((u) => u.includes('/bt/runs/11/trades/202/context')), false);
});

test('replay_applies_400_limit_after_server_filter', async () => {
  const manyTrades = Array.from({ length: 450 }, (_, idx) => ({
    id: idx + 1,
    run_id: 101,
    arm: 'A',
    symbol: 'EURUSD',
    direction: 'BUY',
    status: 'CLOSED',
    entry_time: `2025-01-02T${String(idx % 24).padStart(2, '0')}:00:00Z`,
    exit_time: `2025-01-02T${String(idx % 24).padStart(2, '0')}:30:00Z`,
    r_net: 0.5,
  }));
  const rv = makeRunResultView({ selected: ['EURUSD'], trades: manyTrades });
  const env = createBtEnv({
    fetch: async (url) => {
      if (url.includes('/result-view')) return { ok: true, json: async () => rv };
      return { ok: true, json: async () => ({ id: 101, spec: { cadence_min: 0 }, git_commit: 'abc' }) };
    },
  });

  await env.ctx.btLabShowRun(101);
  const rowCount = (env.node('btlab-trades-body').innerHTML.match(/data-i="/g) || []).length;
  assert.equal(rowCount, 400);
});

test('filter_change_clears_excluded_replay_and_cancels_pending_context', async () => {
  const pendingBars = deferred();
  const pendingCtx = deferred();
  const rvAll = makeRunResultView();
  const rvEur = makeRunResultView({
    selected: ['EURUSD'],
    trades: [{ id: 1, run_id: 101, arm: 'A', symbol: 'EURUSD', direction: 'BUY', status: 'CLOSED', entry_time: '2025-01-02T10:00:00Z', exit_time: '2025-01-02T11:00:00Z', r_net: 1.25 }],
  });

  const env = createBtEnv({
    fetch: async (url) => {
      if (url.includes('/result-view?symbol=EURUSD')) return { ok: true, json: async () => rvEur };
      if (url.includes('/result-view')) return { ok: true, json: async () => rvAll };
      if (url.includes('/bars')) return pendingBars.promise;
      if (url.includes('/context')) return pendingCtx.promise;
      return { ok: true, json: async () => ({ id: 101, spec: { cadence_min: 0 }, git_commit: 'abc' }) };
    },
  });

  await env.ctx.btLabShowRun(101);
  env.ctx.btLabToggleReplayContext(true);

  const xauTrade = rvAll.arms.A.trades[1]; // XAUUSD
  const pReplay = env.ctx.btLabReplayTrade(xauTrade);

  // While XAUUSD replay is in-flight, filter to EURUSD only
  env.ctx.btLabClearSymbols();
  env.ctx.btLabToggleResultSymbol('EURUSD', true);
  await env.ctx.btLabApplyResultFilter();

  // Late response for XAUUSD arrives
  pendingBars.resolve({ ok: true, json: async () => [{ time: 1735812000, open: 2650, high: 2660, low: 2640, close: 2655 }] });
  pendingCtx.resolve({ ok: true, json: async () => ({ events: [], intervals: [] }) });
  await pReplay;

  assert.doesNotMatch(env.node('btlab-replay-info').innerHTML, /XAUUSD/);

  // Toggling replay context afterward must NOT resurrect excluded XAUUSD trade
  await env.ctx.btLabToggleReplayContext(false);
  assert.doesNotMatch(env.node('btlab-replay-info').innerHTML, /XAUUSD/);
});

// ------------------------------------------------------------------ derin bağlantı (ui/router.js)
test('router: shown run/experiment is reported to the address', async () => {
  const rv = makeRunResultView();
  const env = createBtEnv({
    fetch: async (url) => {
      if (url === '/api/v1/bt/runs/101/result-view') return { ok: true, json: async () => rv };
      if (url === '/api/v1/bt/runs/101') return { ok: true, json: async () => ({ id: 101, spec: { cadence_min: 0 } }) };
      if (url === '/api/v1/bt/experiments/E01/result-view') return { ok: true, json: async () => makeExperimentResultView() };
      if (url === '/api/v1/bt/experiments/E01') return { ok: true, json: async () => ({ experiment: 'E01' }) };
      return { ok: false, status: 404, json: async () => ({}) };
    },
  });
  const updates = [];
  env.ctx.AppRouter = { update: (p) => updates.push(JSON.parse(JSON.stringify(p))), takePendingBt: () => null };
  await env.ctx.btLabShowRun(101);
  assert.deepEqual(updates.at(-1), { btlab: { kind: 'run', id: 101 } });
  await env.ctx.btLabShowExperiment('E01');
  assert.deepEqual(updates.at(-1), { btlab: { kind: 'exp', code: 'E01' } });
});

test('router: loadBtLab opens the linked run/experiment instead of the newest run', async () => {
  // loadBtLab'ın tamamı ~15 kart çiziyor; yalnız açılış seçimi bloğunu gerçek kaynaktan dilimleyip çalıştır
  const src = fs.readFileSync('ui/bt.js', 'utf8');
  const a = src.indexOf('    if (!st.shown) {');
  const b = src.indexOf('\n  }\n', a);
  assert.ok(a > 0 && b > a, 'loadBtLab açılış seçimi bulunamadı');
  const block = src.slice(a, b);
  const run = (pending, runs = [{ id: 500 }]) => {
    const calls = [];
    const ctx = vm.createContext({
      st: { shown: null, runs },
      window: { AppRouter: pending === undefined ? undefined : { takePendingBt: () => pending } },
      btLabShowRun: (id) => calls.push(`run:${id}`),
      btLabShowExperiment: (c) => calls.push(`exp:${c}`),
    });
    vm.runInContext(block, ctx);
    return calls;
  };
  assert.deepEqual(run({ kind: 'exp', code: 'E01' }), ['exp:E01']);
  assert.deepEqual(run({ kind: 'run', id: 42 }), ['run:42']);
  assert.deepEqual(run(null), ['run:500']);
  assert.deepEqual(run(undefined), ['run:500'], 'router yoksa eski davranış');
  assert.deepEqual(run(null, []), []);
});
