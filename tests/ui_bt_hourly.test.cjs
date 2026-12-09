const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

function node(id) {
  return { id, innerHTML: '', textContent: '', dataset: {}, value: '', checked: false };
}

function env({ fetchImpl, hours = [] } = {}) {
  const nodes = new Map();
  const ids = ['btlab-break-hour', 'btlab-break-session', 'btlab-break-weekday', 'btlab-hour-scan', 'btlab-hour-tz',
    'btlab-hour-msg', 'btlab-hours'];
  ids.forEach((id) => nodes.set(id, node(id)));
  const boxes = Array.from({ length: 24 }, (_, h) => ({ value: String(h), checked: hours.includes(h) }));
  const store = {};
  const calls = [];
  const ctx = {
    document: { getElementById: (id) => nodes.get(id) || null, querySelectorAll: (sel) => (sel === '.btlab-hour' ? boxes : []) },
    localStorage: { getItem: (k) => store[k] ?? null, setItem: (k, v) => { store[k] = v; } },
    fetch: (url, opts) => { calls.push(url); return fetchImpl(url, opts); },
    AbortController,
    console,
  };
  ctx.window = ctx;
  vm.createContext(ctx);
  vm.runInContext(fs.readFileSync('ui/bt_hourly.js', 'utf8'), ctx);
  return { ctx, nodes, calls, H: ctx.BtHourly };
}

function hoursReport(map) {
  const hours = {};
  for (let h = 0; h < 24; h++) {
    const k = String(h).padStart(2, '0');
    hours[k] = map[k] || { n: 0, expectancy_r: null };
  }
  return hours;
}

const RUN = {
  kind: 'run', run_id: 53, tz: 'utc',
  arms: { A: {
    hours: hoursReport({ '06': { n: 4, expectancy_r: -0.27, win_rate: 25, ci_lo: -1, ci_hi: 0.5, e_discovery: -0.3, n_discovery: 2, e_validation: -0.2, n_validation: 2 },
                         '09': { n: 16, expectancy_r: -0.27, win_rate: 25, ci_lo: -0.8, ci_hi: 0.2, e_discovery: -0.3, n_discovery: 8, e_validation: -0.2, n_validation: 8 } }),
    sessions: { 'Asya 00–06': { n: 31, expectancy_r: 0.53 }, 'Londra 06–11': { n: 44, expectancy_r: -0.276 } },
    weekdays: { Pzt: { n: 40, expectancy_r: 0.2 } },
    scan: { cells_tested: 144, cells_eligible: 87, min_n: 20, bh_significant_count: 0,
      blocks: [{ start: 6, end: 11, length: 5, n: 44, expectancy_r: -0.276, e_discovery: -0.286, e_validation: -0.264, p_neg: 0.1, bh_significant: false }] },
  } },
};

const ok = (body) => Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve(body) });

test('renders 24 cells and n<10 faded', async () => {
  const { nodes, H } = env({ fetchImpl: () => ok(RUN) });
  await H.load('run', 53, null);
  const html = nodes.get('btlab-break-hour').innerHTML;
  assert.equal((html.match(/class="bth-cell/g) || []).length, 24);
  assert.match(html, /data-n="4" style/);
  assert.ok(/bth-cell[^"]*opacity-40" data-n="4"/.test(html), 'n=4 soluk olmalı');
  assert.ok(!/opacity-40" data-n="16"/.test(html), 'n=16 soluk olmamalı');
  assert.match(nodes.get('btlab-break-session').innerHTML, /Londra 06–11/);
  const scan = nodes.get('btlab-hour-scan').innerHTML;
  assert.match(scan, /Bakılan blok: 144/);
  assert.match(scan, /06–11 UTC \(09–14 TSİ\)/);
  assert.match(scan, /hipotezdir/);
});

test('tz toggle relabels without refetch', async () => {
  const { nodes, H, calls } = env({ fetchImpl: () => ok(RUN) });
  await H.load('run', 53, null);
  H.setTz('tsi');
  assert.equal(calls.length, 1);
  const html = nodes.get('btlab-break-hour').innerHTML;
  // 09 UTC (n=16) artık 12 TSİ etiketinde görünür
  assert.match(html, /title="12 TSİ \(09 UTC\) · n=16/);
  assert.match(nodes.get('btlab-hour-scan').innerHTML, /09–14 TSİ \(06–11 UTC\)/);
  assert.match(nodes.get('btlab-hour-tz').innerHTML, /data-tz="tsi"[^>]*border-blue-500/);
  H.setTz('utc');
  assert.match(nodes.get('btlab-break-hour').innerHTML, /title="09 UTC · n=16/);
});

test('rotate maps shown hour to utc key', () => {
  const { H } = env({ fetchImpl: () => ok(RUN) });
  const r = H.rotate({ '22': { n: 1 } }, 'tsi');
  assert.equal(r[1].label, '01');
  assert.equal(r[1].utc, '22');
  assert.equal(r[1].cell.n, 1);
});

test('stale symbol response ignored', async () => {
  let resolveSlow;
  const slow = new Promise((r) => { resolveSlow = r; });
  const NEW = JSON.parse(JSON.stringify(RUN));
  NEW.arms.A.scan.cells_tested = 999;
  const { nodes, H } = env({ fetchImpl: (url) => (url.includes('XAUUSD') ? slow : ok(NEW)) });
  const p1 = H.load('run', 53, ['XAUUSD']);
  await H.load('run', 53, ['GBPUSD']);
  resolveSlow({ ok: true, status: 200, json: () => Promise.resolve(RUN) });
  await p1;
  assert.match(nodes.get('btlab-hour-scan').innerHTML, /Bakılan blok: 999/);
});

test('experiment view shows A, B and delta rows', async () => {
  const EXP = { kind: 'experiment', arms: { A: RUN.arms.A, B: RUN.arms.A },
    delta: hoursReport({ '06': { n_a: 4, n_b: 0, delta: null }, '12': { n_a: 3, n_b: 3, delta: 0.1 } }) };
  const { nodes, H, calls } = env({ fetchImpl: () => ok(EXP) });
  await H.load('experiment', 'E22', ['XAUUSD', 'NAS100']);
  assert.equal(calls[0], '/api/v1/bt/experiments/E22/hourly?symbol=XAUUSD&symbol=NAS100');
  const html = nodes.get('btlab-break-hour').innerHTML;
  assert.match(html, /A \(kontrol\)/); assert.match(html, /B \(aday\)/); assert.match(html, /Δ = B − A/);
  assert.equal((html.match(/class="bth-cell/g) || []).length, 72);
});

test('error response clears card and shows message', async () => {
  const { nodes, H } = env({ fetchImpl: () => Promise.resolve({ ok: false, status: 409, json: () => Promise.resolve({ detail: 'sonuç yok' }) }) });
  await H.load('experiment', 'E22', null);
  assert.equal(nodes.get('btlab-break-hour').innerHTML, '');
  assert.match(nodes.get('btlab-hour-msg').textContent, /sonuç yok/);
});

test('E22 form builds partial chain kv from checked hours', () => {
  const { H } = env({ fetchImpl: () => ok(RUN), hours: [10, 6, 7, 8, 9] });
  const hrs = H.checkedHours();
  assert.deepEqual([...hrs], [6, 7, 8, 9, 10]);
  const kv = H.buildE22Kv(hrs);
  assert.deepEqual(JSON.parse(kv.chain_experiment_config), { block_hours_utc: [6, 7, 8, 9, 10] });
  assert.deepEqual(Object.keys(kv), ['chain_experiment_config']);
});

test('hour picker renders 24 boxes with TSİ hint once', () => {
  const { nodes, H } = env({ fetchImpl: () => ok(RUN) });
  H.renderHourPicker();
  const html = nodes.get('btlab-hours').innerHTML;
  assert.equal((html.match(/class="btlab-hour /g) || []).length, 24);
  assert.match(html, /value="6" \/>06<span class="text-gray-500">\/09<\/span>/);
  nodes.get('btlab-hours').innerHTML = 'x';
  H.renderHourPicker();
  assert.equal(nodes.get('btlab-hours').innerHTML, 'x');
});

test('bt.js wires hourly card and E22 submit', () => {
  const src = fs.readFileSync('ui/bt.js', 'utf8');
  const start = src.indexOf('  function commitResultView(');
  const end = src.indexOf('  async function btLabApplyResultFilter(', start);
  const body = src.slice(start, end);
  assert.match(body, /BtHourly\.load\(hk, hid, isFiltered \? selected : null\)/);
  assert.match(body, /rv\.kind === 'experiment' \? 'experiment' : 'run'/);
  assert.match(src, /code === 'E22'/);
  assert.match(src, /BtHourly\.buildE22Kv\(/);
  assert.match(src, /en az bir saat seçin/);
  assert.match(src.slice(src.indexOf('  function failResultLoad('), src.indexOf('  async function btLabShowRun(')), /BtHourly\.clear\(/);
});
