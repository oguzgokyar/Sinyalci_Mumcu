/* Backtest Lab — saatlik analiz kartı ve E22 saat seçici (/api/v1/bt/.../hourly).
 * Veri her zaman UTC alınır; TSİ gösterimi istemcide +3 kaydırmadır (yeniden istek yok, motor UTC'dir).
 * Eski yanıt yenisini ezmez (nesil sayacı + AbortController). Ek arka plan döngüsü yoktur. */
(function (root) {
  const TSI = 3;
  const MIN_N = 10;
  const st = { tz: 'utc', gen: 0, ctrl: null, data: null, cache: new Map() };
  try { const s = root.localStorage && root.localStorage.getItem('sinyalci.btHourTz'); if (s === 'tsi' || s === 'utc') st.tz = s; } catch (e) { /* yok */ }

  const doc = () => root.document;
  const $ = (id) => (doc() ? doc().getElementById(id) : null);
  const esc = (s) => String(s ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const fmt = (x, d = 2) => (x === null || x === undefined || Number.isNaN(x)) ? '—' : (x >= 0 ? '+' : '') + Number(x).toFixed(d);
  const pad = (h) => String(((h % 24) + 24) % 24).padStart(2, '0');

  /** UTC saat anahtarlı tabloyu seçili dilime çevirir: [{label, utc, cell}] 0..23 sırasıyla. */
  function rotate(hours, tz) {
    const off = tz === 'tsi' ? TSI : 0;
    const out = [];
    for (let shown = 0; shown < 24; shown++) {
      const utc = pad(shown - off);
      out.push({ label: pad(shown), utc, cell: (hours || {})[utc] || null });
    }
    return out;
  }

  function color(e) {
    if (e === null || e === undefined) return 'transparent';
    const a = Math.min(Math.abs(e), 1) * 0.55 + 0.08;
    return e >= 0 ? `rgba(16,185,129,${a.toFixed(2)})` : `rgba(244,63,94,${a.toFixed(2)})`;
  }

  function cellTitle(c, label, utc, tz) {
    if (!c || !c.n) return `${label}${tz === 'tsi' ? ' TSİ (' + utc + ' UTC)' : ' UTC'} · işlem yok`;
    return `${label}${tz === 'tsi' ? ' TSİ (' + utc + ' UTC)' : ' UTC'} · n=${c.n} · kazanma %${c.win_rate}` +
      ` · E[R] ${fmt(c.expectancy_r)} [${fmt(c.ci_lo)}; ${fmt(c.ci_hi)}]` +
      ` · keşif ${fmt(c.e_discovery)} (n=${c.n_discovery}) / doğrulama ${fmt(c.e_validation)} (n=${c.n_validation})` +
      (c.vs_random !== null && c.vs_random !== undefined ? ` · rastgele yöne göre ${fmt(c.vs_random)}` : '');
  }

  /** Tek satır ısı tablosu (24 hücre). kind: 'arm' (hücre=rapor) | 'delta' (hücre={delta,n_a,n_b}). */
  function renderHourRow(title, hours, tz, kind = 'arm') {
    const cells = rotate(hours, tz).map(({ label, utc, cell }) => {
      if (kind === 'delta') {
        const d = cell ? cell.delta : null;
        const t = `${label} · Δ ${fmt(d)} (n A=${cell ? cell.n_a : 0}, n B=${cell ? cell.n_b : 0})`;
        return `<div class="bth-cell rounded px-0.5 py-1 text-center" style="background:${color(d)}" title="${esc(t)}">` +
          `<div class="text-gray-400">${label}</div><div class="font-num">${fmt(d, 2)}</div>` +
          `<div class="text-gray-500">${cell ? cell.n_a + '→' + cell.n_b : '0'}</div></div>`;
      }
      const n = cell ? cell.n : 0;
      const e = cell ? cell.expectancy_r : null;
      const faded = n < MIN_N ? ' opacity-40' : '';
      return `<div class="bth-cell rounded px-0.5 py-1 text-center${faded}" data-n="${n}" style="background:${color(e)}" title="${esc(cellTitle(cell, label, utc, tz))}">` +
        `<div class="text-gray-400">${label}</div><div class="font-num">${fmt(e, 2)}</div><div class="text-gray-500">n=${n}</div></div>`;
    }).join('');
    return `<div class="text-gray-400 mt-1 mb-0.5">${esc(title)}</div>` +
      `<div class="grid gap-0.5 text-[10px]" style="grid-template-columns:repeat(auto-fill,minmax(46px,1fr))">${cells}</div>`;
  }

  function groupTable(title, a, b) {
    const keys = Object.keys(a || {});
    const two = !!b;
    const row = (k) => {
      const x = (a || {})[k] || {}; const y = (b || {})[k] || {};
      return `<tr><td class="text-gray-300">${esc(k)}</td><td class="text-right">${x.n ?? 0}</td>` +
        `<td class="text-right">${fmt(x.expectancy_r)}</td><td class="text-right text-gray-500">${x.n ? '[' + fmt(x.ci_lo) + '; ' + fmt(x.ci_hi) + ']' : ''}</td>` +
        `<td class="text-right">${fmt(x.e_discovery)}</td><td class="text-right">${fmt(x.e_validation)}</td>` +
        (two ? `<td class="text-right">${y.n ?? 0}</td><td class="text-right">${fmt(y.expectancy_r)}</td>` : '') + '</tr>';
    };
    return `<div class="text-gray-400 mb-1">${esc(title)}</div><table class="w-full font-num"><tr class="text-gray-500"><td></td>` +
      `<td class="text-right">n${two ? ' A' : ''}</td><td class="text-right">E[R]${two ? ' A' : ''}</td><td class="text-right">%95 GA</td>` +
      `<td class="text-right">keşif</td><td class="text-right">doğ.</td>${two ? '<td class="text-right">n B</td><td class="text-right">E[R] B</td>' : ''}</tr>` +
      keys.map(row).join('') + '</table>';
  }

  function blockLabel(b, tz) {
    const u = `${pad(b.start)}–${pad(b.end)} UTC`;
    return tz === 'tsi' ? `${pad(b.start + TSI)}–${pad(b.end + TSI)} TSİ (${u})` : `${u} (${pad(b.start + TSI)}–${pad(b.end + TSI)} TSİ)`;
  }

  function renderScan(scan, tz) {
    if (!scan) return '';
    const head = `<div class="text-gray-400 mb-1">Zarar saati taraması (kontrol kolu, giriş saati)</div>` +
      `<div class="text-gray-500">Bakılan blok: ${scan.cells_tested} · ≥${scan.min_n} işlemli: ${scan.cells_eligible} · ` +
      `çoklu test (BH) sonrası anlamlı: ${scan.bh_significant_count}</div>`;
    const rows = (scan.blocks || []).slice(0, 8).map((b) =>
      `<li class="font-num">${esc(blockLabel(b, tz))} · n=${b.n} · E[R] ${fmt(b.expectancy_r)} · keşif ${fmt(b.e_discovery)} / doğ. ${fmt(b.e_validation)}` +
      ` · p ${Number(b.p_neg).toFixed(2)} · ${b.bh_significant ? '<span class="text-rose-300">BH ✓</span>' : 'BH ✗'}</li>`).join('');
    const list = rows ? `<ul class="mt-1 space-y-0.5">${rows}</ul>` : '<div class="mt-1 text-gray-500">İki yarıda da negatif blok yok.</div>';
    const warn = '<div class="mt-1 text-amber-300">Sonradan seçilen saat bir hipotezdir; ön kayıtlı E22 deneyi ve kilitli dönem ile doğrulanmadan canlıya alınmaz.</div>';
    return head + list + warn;
  }

  function renderTzButtons() {
    const el = $('btlab-hour-tz');
    if (!el) return;
    const btn = (tz, label) => `<button type="button" data-tz="${tz}" onclick="BtHourly.setTz('${tz}')" class="px-2 py-0.5 rounded border ` +
      (st.tz === tz ? 'border-blue-500 text-blue-300' : 'border-gray-700 text-gray-400') + `">${label}</button>`;
    el.innerHTML = btn('utc', 'UTC') + btn('tsi', 'TSİ');
  }

  function render() {
    renderTzButtons();
    const d = st.data;
    const hourEl = $('btlab-break-hour');
    if (!d || !hourEl) return;
    const A = d.arms && d.arms.A; const B = d.arms && d.arms.B;
    let html = renderHourRow(B ? 'A (kontrol) — giriş saati E[R]' : 'Giriş saati E[R] (n<10 soluk)', A && A.hours, st.tz);
    if (B) {
      html += renderHourRow('B (aday)', B.hours, st.tz);
      html += renderHourRow('Δ = B − A', d.delta, st.tz, 'delta');
    }
    hourEl.innerHTML = html;
    const s = $('btlab-break-session'); if (s) s.innerHTML = groupTable('Seans (UTC)', A && A.sessions, B && B.sessions);
    const w = $('btlab-break-weekday'); if (w) w.innerHTML = groupTable('Gün (UTC)', A && A.weekdays, B && B.weekdays);
    const sc = $('btlab-hour-scan'); if (sc) sc.innerHTML = renderScan(A && A.scan, st.tz);
  }

  function setTz(tz) {
    if (tz !== 'utc' && tz !== 'tsi') return;
    st.tz = tz;
    try { root.localStorage && root.localStorage.setItem('sinyalci.btHourTz', tz); } catch (e) { /* yok */ }
    render();
  }

  function buildUrl(kind, id, symbols) {
    const base = kind === 'experiment' ? `/api/v1/bt/experiments/${encodeURIComponent(id)}/hourly` : `/api/v1/bt/runs/${encodeURIComponent(id)}/hourly`;
    const qs = (symbols || []).map((s) => 'symbol=' + encodeURIComponent(s));
    return qs.length ? `${base}?${qs.join('&')}` : base;
  }

  function clear(msg) {
    st.data = null;
    for (const id of ['btlab-break-hour', 'btlab-break-session', 'btlab-break-weekday', 'btlab-hour-scan']) {
      const el = $(id); if (el) el.innerHTML = '';
    }
    const m = $('btlab-hour-msg'); if (m) m.textContent = msg || '';
  }

  /** kind: 'run' | 'experiment'; symbols: yalnız filtre varsa liste, yoksa null (Tümü). */
  async function load(kind, id, symbols) {
    const url = buildUrl(kind, id, symbols);
    const gen = ++st.gen;
    if (st.ctrl) st.ctrl.abort();
    st.ctrl = typeof AbortController !== 'undefined' ? new AbortController() : null;
    const m = $('btlab-hour-msg');
    if (st.cache.has(url)) { st.data = st.cache.get(url); if (m) m.textContent = ''; render(); return st.data; }
    if (m) m.textContent = 'Saatlik analiz yükleniyor…';
    try {
      const r = await root.fetch(url, st.ctrl ? { signal: st.ctrl.signal } : undefined);
      let body = null; try { body = await r.json(); } catch (e) { body = null; }
      if (gen !== st.gen) return null;                     // daha yeni bir istek var
      if (!r.ok) { clear(`Saatlik analiz yok: ${(body && body.detail) || 'HTTP ' + r.status}`); return null; }
      if (st.cache.size >= 16) st.cache.delete(st.cache.keys().next().value);
      st.cache.set(url, body);
      st.data = body;
      if (m) m.textContent = '';
      render();
      return body;
    } catch (e) {
      if (e && e.name === 'AbortError') return null;
      if (gen !== st.gen) return null;
      clear(`Saatlik analiz yüklenemedi: ${e && e.message ? e.message : 'hata'}`);
      return null;
    }
  }

  // ------------------------------------------------------------ E22 formu
  function renderHourPicker() {
    const el = $('btlab-hours');
    if (!el || el.dataset && el.dataset.ready) return;
    el.innerHTML = Array.from({ length: 24 }, (_, h) =>
      `<label class="flex items-center gap-1 font-num"><input type="checkbox" class="btlab-hour accent-rose-500" value="${h}" />` +
      `${pad(h)}<span class="text-gray-500">/${pad(h + TSI)}</span></label>`).join('');
    if (el.dataset) el.dataset.ready = '1';
  }

  function checkedHours() {
    const d = doc();
    if (!d) return [];
    return [...d.querySelectorAll('.btlab-hour')].filter((x) => x.checked).map((x) => Number(x.value))
      .filter((h) => Number.isInteger(h) && h >= 0 && h <= 23).sort((a, b) => a - b);
  }

  /** Sunucu kısmi zincir ayarını canlı zincirin üstüne birleştirir; burada yalnız fark gönderilir. */
  function buildE22Kv(hours) {
    const hs = [...new Set(hours)].sort((a, b) => a - b);
    return { chain_experiment_config: JSON.stringify({ block_hours_utc: hs }) };
  }

  const api = { load, setTz, render, rotate, renderHourRow, renderScan, buildUrl, buildE22Kv, checkedHours, renderHourPicker, clear, _state: st };
  root.BtHourly = api;
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
})(typeof window !== 'undefined' ? window : globalThis);
