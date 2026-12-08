const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

test('geometry settings save uses dedicated API and verifies readback, not wallet write', async () => {
  const els = {};
  for (const id of ['set-sl-mult', 'set-tp-r', 'set-geometry-msg']) els[id] = {value: '', textContent: ''};
  const calls = [];
  let cfg = {sl_distance_mult: 1, tp_r_multiple: 2};
  const ctx = {window: {}, document: {getElementById: id => els[id]}, console,
    fetch: async (url, options={}) => {
      calls.push([url, options.method || 'GET']);
      if (options.body) cfg = JSON.parse(options.body);
      return {ok: true, json: async () => ({config: cfg, risk_pct: 1, error: null})};
    }};
  vm.runInNewContext(fs.readFileSync('ui/settings/strategy_settings.js', 'utf8'), ctx);
  assert.equal(typeof ctx.window.loadTradeGeometry, 'function');
  await ctx.window.loadTradeGeometry();
  assert.equal(els['set-tp-r'].value, 2);
  els['set-tp-r'].value = '1.75';
  await ctx.window.saveTradeGeometry();
  assert.equal(cfg.tp_r_multiple, 1.75);
  assert.deepEqual(calls.map(c => c[1]), ['GET', 'PUT', 'GET']);
  assert.ok(calls.every(c => c[0] === '/api/v1/operations/trade-geometry'));
});

test('SL/TP form exists without duplicating wallet risk control', () => {
  const html = fs.readFileSync('ui/index.html', 'utf8');
  for (const id of ['set-sl-mult', 'set-tp-r', 'set-geometry-msg', 'btlab-r-sl', 'btlab-r-tp', 'btlab-r-risk'])
    assert.equal(html.split(`id="${id}"`).length - 1, 1, id);
  assert.equal(html.split('id="wallet-risk-pct"').length - 1, 1);
});
