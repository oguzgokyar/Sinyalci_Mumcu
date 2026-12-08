/* Backtest Lab (BT7) — /api/v1/bt uçlarını kullanır. Ağır hesap sunucuda ayrı süreçte koşar. */
(function () {
  const HOLDOUT = '2026-08';           // K3: 2026-08 → bugün kilitli (sunucu da reddeder)
  const SYMS = ['XAUUSD', 'EURUSD', 'GBPUSD', 'USDJPY', 'NAS100'];
  const st = { catalog: [], experiments: [], runs: [], status: null, currentJob: null, pollTimer: null,
               eqChart: null, rpChart: null, rpPrimitives: [], shown: null, equityView: null,
               replayShowContext: false, lastReplayTrade: null };
  const replayGate = typeof ViewRuntime !== 'undefined' && ViewRuntime.latest ? ViewRuntime.latest() : {
    begin: () => ({ signal: undefined }), current: () => true, invalidate: () => {},
  };
  const resultGate = typeof ViewRuntime !== 'undefined' && ViewRuntime.latest ? ViewRuntime.latest() : {
    begin: () => ({ signal: undefined }), current: () => true, invalidate: () => {},
  };

  const $ = (id) => document.getElementById(id);
  const equityElement = $('btlab-equity');
  const replayElement = $('btlab-replay-chart');
  if (equityElement) ViewRuntime.observeWidth(equityElement, width => {
    if (st.eqChart) st.eqChart.applyOptions({ width });
  });
  if (replayElement) ViewRuntime.observeWidth(replayElement, width => {
    if (st.rpChart) st.rpChart.applyOptions({ width });
  });

  const esc = (s) => String(s ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const fmt = (x, d = 3) => (x === null || x === undefined || Number.isNaN(x)) ? '—' : (x >= 0 ? '+' : '') + Number(x).toFixed(d);
  const tsi = (iso) => iso ? new Date(new Date(iso).getTime() + 3 * 3600e3).toISOString().slice(5, 16).replace('T', ' ') : '—';

  async function api(path, opts) {
    const r = await fetch(path, opts);
    let body = null;
    try { body = await r.json(); } catch (e) { body = null; }
    if (!r.ok) throw new Error((body && body.detail) || `HTTP ${r.status}`);
    return body;
  }
  const post = (path, data, method = 'POST') => api(path, { method, headers: { 'Content-Type': 'application/json' },
                                                           body: JSON.stringify(data || {}) });

  // ------------------------------------------------------------------ yükleme
  async function loadBtLab() {
    const [status, catalog, exps, runs, live, flags] = await Promise.allSettled([
      api('/api/v1/bt/status'), api('/api/v1/bt/catalog'), api('/api/v1/bt/experiments'),
      api('/api/v1/bt/runs'), api('/api/v1/bt/live-monitor'), api('/api/v1/bt/live-flags')]);
    if (status.status === 'fulfilled') { st.status = status.value; renderStatus(status.value); }
    if (catalog.status === 'fulfilled') { st.catalog = catalog.value.candidates; renderForm(); }
    if (exps.status === 'fulfilled') st.experiments = exps.value;
    if (runs.status === 'fulfilled') { st.runs = runs.value; renderRunSelect(); }
    renderLedger();
    if (live.status === 'fulfilled') renderLive(live.value);
    if (flags.status === 'fulfilled') renderFlags(flags.value);
    const running = (st.status && st.status.jobs || []).find((j) => ['queued', 'running'].includes(j.status));
    if (running) btLabOnProgress(running);
    if (!st.shown && st.runs.length) btLabShowRun(st.runs[0].id);
  }

  // ------------------------------------------------------------------ 1. durum şeridi
  function months() {
    const out = []; const now = new Date();
    for (let y = 2023, m = 1; y < now.getUTCFullYear() || (y === now.getUTCFullYear() && m <= now.getUTCMonth() + 1);) {
      out.push(`${y}-${String(m).padStart(2, '0')}`); m++; if (m > 12) { m = 1; y++; }
    }
    return out;
  }

  async function btLabBaseRun() {
    const mode = $('btlab-base-mode').value;
    const label = mode === 'fast' ? 'hızlı (~15 dk)' : '5 dakikalık (6+ saat)';
    if (!confirm(`Temel koşu ${label} başlatılsın mı? Sunucu canlı motorla paylaşılır; koşu düşük öncelikte çalışır.`)) return;
    const msg = $('btlab-base-msg');
    try {
      const job = await post('/api/v1/bt/base-run', { mode });
      $('btlab-base-btn').disabled = true;
      msg.textContent = `Başladı: ${job.job_id}. İlerleme aşağıdaki çubukta; bitince sonuç kartı açılır.`;
      btLabOnProgress(job);
      clearInterval(st.pollTimer);
      st.pollTimer = setInterval(async () => {
        try { btLabOnProgress(await api(`/api/v1/bt/jobs/${job.job_id}`)); } catch (e) { clearInterval(st.pollTimer); }
      }, 6000);
    } catch (e) { msg.textContent = `Başlatılamadı: ${e.message}`; }
  }

  function renderStatus(s) {
    const bm = $('btlab-base-msg');
    if (bm && (s.external_runs || []).length) {
      bm.textContent = `Terminalden başlatılmış bir koşu çalışıyor — bitene kadar yeni koşu başlatılamaz: ${s.external_runs[0].slice(-70)}`;
      $('btlab-base-btn').disabled = true;
    }
    const cov = s.coverage || {}; const ms = months();
    let html = '<table class="border-separate" style="border-spacing:1px"><tr><td></td>' +
      ms.map((m) => `<td class="text-gray-500 ${m.endsWith('-01') ? '' : 'opacity-0'}" style="width:12px">${m.slice(2, 4)}</td>`).join('') + '</tr>';
    for (const sym of SYMS) {
      const c = cov[sym] || {};
      html += `<tr><td class="pr-2 text-gray-300">${sym}</td>` + ms.map((m) => {
        const hd = (c.HDBID && c.HDBID.done || []).includes(m);
        const dk = (c.BID && c.BID.done || []).includes(m);
        const part = (c.BID && c.BID.days && c.BID.days[m]) || 0;
        const cls = dk ? 'bg-blue-500' : hd ? 'bg-emerald-600' : part ? 'bg-amber-500' : 'bg-gray-800';
        const lock = m >= HOLDOUT ? 'outline outline-1 outline-amber-700' : '';
        const tip = `${sym} ${m}: ${dk ? 'Dukascopy (tam)' : hd ? 'HistData' : part ? `Dukascopy ${part} gün` : 'veri yok'}${m >= HOLDOUT ? ' · kilitli' : ''}`;
        return `<td title="${tip}" class="${cls} ${lock} rounded-sm" style="width:12px;height:12px"></td>`;
      }).join('') + '</tr>';
    }
    html += '</table><div class="mt-1 text-gray-500">■ <span class="text-emerald-500">HistData</span> · <span class="text-blue-400">Dukascopy tam</span> · <span class="text-amber-400">kısmi</span> · çerçeveli = kilitli dönem</div>';
    $('btlab-coverage').innerHTML = html;

    $('btlab-validation').innerHTML = (s.validation || []).map((v) => {
      const ok = /geçti|test paketi|GEÇTİ/.test(v.state); const bad = /KALDI|sapma/.test(v.state);
      const cls = bad ? 'border-rose-800 text-rose-300 bg-rose-950/40' : ok ? 'border-emerald-800 text-emerald-300 bg-emerald-950/30' : 'border-gray-700 text-gray-400';
      return `<div class="border ${cls} rounded px-2 py-1" title="${esc(v.ref)}"><b>${v.code}</b> ${esc(v.title)}<div class="text-[10px] opacity-80">${esc(v.state)}</div></div>`;
    }).join('');

    const jc = s.journal_check; const f = s.fetch;
    $('btlab-status-badges').innerHTML = [
      jc ? `<span class="px-2 py-0.5 rounded border ${jc.ok ? 'border-emerald-800 text-emerald-300' : 'border-rose-800 text-rose-300'}">Gece parite ${jc.ok ? '✓' : '✗'} ${esc(jc.day)} · ${jc.candidates} aday · ${jc.mismatches} sapma</span>`
         : '<span class="px-2 py-0.5 rounded border border-gray-700 text-gray-400">Gece parite: henüz yok</span>',
      s.reconcile ? `<span class="px-2 py-0.5 rounded border border-gray-700 text-gray-300">V4: ${esc(s.reconcile.result)}</span>` : '',
    ].join('');
    $('btlab-fetch').textContent = f ? `Dukascopy indirici: kalan ${f.remaining}/${f.total} gün · ${f.days_per_hour} gün/saat · ` +
      `${f.eta_hours ? 'tahmini ' + f.eta_hours + ' saat' : 'tahmin yok'}${f.last_error ? ' · son hata: ' + f.last_error : ''}` : '';
    $('btlab-holdout-log').innerHTML = (s.holdout.log || []).length
      ? 'Açılışlar: ' + s.holdout.log.map((h) => `${esc(h.experiment)} (${tsi(h.unlocked_at)})`).join(', ')
      : 'Kilitli dönem henüz hiç açılmadı.';
  }

  // ------------------------------------------------------------------ 2. karar defteri
  function renderLedger() {
    const byCode = Object.fromEntries(st.experiments.map((e) => [e.experiment, e]));
    const rows = st.catalog.map((c) => {
      const e = byCode[c.code]; const r = e && e.result && e.result.oos_result; const d = r && r.delta;
      const status = e ? e.status : '—';
      const color = /geçersiz/.test(status) ? 'text-gray-500 line-through' : /kabul/.test(status) ? 'text-emerald-300' : /red/.test(status) ? 'text-rose-300' : /çalışıyor/.test(status) ? 'text-blue-300' : /belirsiz/.test(status) ? 'text-amber-300' : 'text-gray-500';
      const hold = e && e.result && e.result.holdout_used ? '🔓' : '';
      return `<tr class="border-b border-gray-900 hover:bg-dark-800 ${e ? 'cursor-pointer' : ''}" ${e ? `onclick="btLabShowExperiment('${c.code}')"` : ''}>
        <td class="py-1 pr-2 font-num text-gray-300">${c.code}</td><td class="pr-2">${esc(c.title)}</td>
        <td class="pr-2 text-gray-400">${c.kind}</td><td class="pr-2 ${color}">${esc(status)}</td>
        <td class="pr-2 text-right font-num">${d ? fmt(d.delta) : '—'}</td>
        <td class="pr-2 text-right font-num text-gray-400">${d ? `[${fmt(d.ci_lo, 2)}; ${fmt(d.ci_hi, 2)}]` : '—'}</td>
        <td class="text-center">${hold}</td><td class="text-right text-gray-500 font-num">${e ? tsi(e.updated_at).slice(0, 5) : ''}</td></tr>`;
    });
    $('btlab-ledger-body').innerHTML = rows.join('') || '<tr><td colspan="8" class="text-gray-500 py-3 text-center">Katalog boş</td></tr>';
  }

  // ------------------------------------------------------------------ 3. yeni deney
  function renderForm() {
    $('btlab-code').innerHTML = st.catalog.map((c) => `<option value="${c.code}">${c.code} — ${esc(c.title)} (${c.kind})</option>`).join('');
    $('btlab-symbols').innerHTML = SYMS.map((s) => `<label class="flex items-center gap-1"><input type="checkbox" class="btlab-sym accent-blue-500" value="${s}" checked /> ${s}</label>`).join('');    const fill = () => {   // adayın hazır B ayarı (tek değişken) forma yazılır
      const c = st.catalog.find((x) => x.code === $('btlab-code').value);
      $('btlab-kv').value = c && c.b_kv ? JSON.stringify(c.b_kv) : '';
      $('btlab-forming').checked = !!(c && c.code === 'E01');
    };
    $('btlab-code').onchange = fill;
    fill();
  }

  async function btLabSubmit() {
    const msg = $('btlab-new-msg');
    const code = $('btlab-code').value; const start = $('btlab-start').value; const end = $('btlab-end').value;
    if (!start || !end || end <= start) { msg.textContent = 'Bitiş başlangıçtan sonra olmalı.'; return; }
    if (end > HOLDOUT) { msg.textContent = `Bitiş en fazla ${HOLDOUT} olabilir (kilitli dönem). Kilitli dönem ayrı panelden açılır.`; return; }
    let kv = {};
    const raw = $('btlab-kv').value.trim();
    if (raw) { try { kv = JSON.parse(raw); } catch (e) { msg.textContent = 'Ayar farkı geçerli JSON değil.'; return; } }
    const forming = $('btlab-forming').checked;
    if (!forming && !Object.keys(kv).length) { msg.textContent = 'B kolu A ile aynı: en az bir fark seçin (kapanmış mum ya da ayar).'; return; }
    if (forming && !Object.keys(kv).length && $('btlab-cadence').value === '0') {
      msg.textContent = 'Hızlı modda karar H1 kapanışında verilir; o anda oluşan mum yoktur, A ile B aynı çıkar. 5 dk ya da 1 dk mod seçin.'; return;
    }
    const symbols = [...document.querySelectorAll('.btlab-sym:checked')].map((x) => x.value);
    const cand = st.catalog.find((c) => c.code === code);
    const body = { code, kind: cand ? cand.kind : 'performance', symbols, start: start + '-01', end: end + '-01',
                   cadence_min: Number($('btlab-cadence').value), hypothesis: $('btlab-hypothesis').value,
                   b_overrides: Object.assign(forming ? { include_forming: false } : {}, Object.keys(kv).length ? { kv } : {}) };
    $('btlab-run-btn').disabled = true; msg.textContent = 'Ön kayıt yazılıyor…';
    try {
      const pre = await post('/api/v1/bt/experiments', body);
      msg.textContent = `Ön kayıt tamam${pre.commit ? ' (commit ' + pre.commit + ')' : ''}. Koşu başlatılıyor…`;
      const job = await post(`/api/v1/bt/experiments/${code}/run`);
      btLabOnProgress(job); startPolling(job.job_id);
      msg.textContent = `${code} çalışıyor (iş ${job.job_id}).`;
    } catch (e) { msg.textContent = 'Hata: ' + e.message; }
    finally { $('btlab-run-btn').disabled = false; await refreshLists(); }
  }

  function startPolling(jobId) {
    clearInterval(st.pollTimer);
    st.pollTimer = setInterval(async () => {  // WS yoksa yedek: 5 sn yoklama
      try { btLabOnProgress(await api(`/api/v1/bt/jobs/${jobId}`)); } catch (e) { clearInterval(st.pollTimer); }
    }, 5000);
  }

  function btLabOnProgress(job) {
    if (!job || !job.job_id) return;
    st.currentJob = job.job_id;
    $('btlab-progress').classList.remove('hidden');
    $('btlab-progress-bar').style.width = `${Math.round(100 * (job.progress || 0))}%`;
    $('btlab-progress-step').textContent = `${job.code}${job.holdout ? ' (kilitli dönem)' : ''}: ${job.step || job.status}`;
    $('btlab-progress-eta').textContent = job.eta_sec ? `~${Math.ceil(job.eta_sec / 60)} dk kaldı` : `%${Math.round(100 * (job.progress || 0))}`;
    if (['done', 'failed'].includes(job.status)) {
      clearInterval(st.pollTimer);
      $('btlab-progress-bar').className = `h-2 ${job.status === 'done' ? 'bg-emerald-500' : 'bg-rose-500'}`;
      refreshLists().then(() => {
        if (job.status !== 'done') return;
        if (job.kind === 'base' && job.run_id) btLabShowRun(job.run_id); else btLabShowExperiment(job.code);
      });
      if (job.kind === 'base') $('btlab-base-btn').disabled = false;
    }
  }

  async function refreshLists() {
    try { st.experiments = await api('/api/v1/bt/experiments'); st.runs = await api('/api/v1/bt/runs'); } catch (e) { return; }
    renderLedger(); renderRunSelect();
  }

  // ------------------------------------------------------------------ 4. sonuç
  function renderRunSelect() {
    $('btlab-run-select').innerHTML = st.runs.map((r) =>
      `<option value="${r.id}">#${r.id} ${esc(r.experiment)}/${esc(r.arm)} · n=${(r.metrics.net || {}).n ?? '?'}</option>`).join('');
  }

  const card = (label, val, sub, cls = '') => `<div class="bg-dark-950 border border-gray-800 rounded p-2"><div class="text-gray-500">${label}</div>` +
    `<div class="font-num text-sm ${cls}">${val}</div>${sub ? `<div class="text-[10px] text-gray-500 font-num">${sub}</div>` : ''}</div>`;
  const tone = (x) => x === null || x === undefined ? '' : x > 0 ? 'text-emerald-300' : x < 0 ? 'text-rose-300' : '';

  function setVerdict(v, reasons) {
    const el = $('btlab-verdict');
    const map = { kabul: ['Kabul önerisi', 'border-emerald-700 text-emerald-300 bg-emerald-950/40'],
                  red: ['Red', 'border-rose-700 text-rose-300 bg-rose-950/40'],
                  belirsiz: ['Belirsiz', 'border-amber-700 text-amber-300 bg-amber-950/40'] };
    const [t, c] = map[v] || ['Tek koşu', 'border-gray-700 text-gray-400'];
    el.textContent = t; el.className = `px-2 py-1 rounded border ${c}`;
    $('btlab-reasons').textContent = reasons ? 'Gerekçe: ' + reasons.join('; ') : '';
  }

  function breakdownTable(title, a, b) {
    const keys = [...new Set([...Object.keys(a || {}), ...Object.keys(b || {})])].sort();
    const two = !!b;
    return `<div class="text-gray-400 mb-1">${title}</div><table class="w-full font-num"><tr class="text-gray-500"><td></td><td class="text-right">n A</td><td class="text-right">E[R] A</td>${two ? '<td class="text-right">n B</td><td class="text-right">E[R] B</td>' : ''}</tr>` +
      keys.map((k) => `<tr><td class="text-gray-300">${esc(k)}</td><td class="text-right">${(a[k] || {}).n ?? '—'}</td><td class="text-right ${tone((a[k] || {}).expectancy_r)}">${fmt((a[k] || {}).expectancy_r, 2)}</td>` +
        (two ? `<td class="text-right">${(b[k] || {}).n ?? '—'}</td><td class="text-right ${tone((b[k] || {}).expectancy_r)}">${fmt((b[k] || {}).expectancy_r, 2)}</td>` : '') + '</tr>').join('') + '</table>';
  }

  function blockedTable(a, b) {
    const keys = [...new Set([...Object.keys(a || {}), ...Object.keys(b || {})])].sort();
    return `<div class="text-gray-400 mb-1">Engelleme nedenleri</div><table class="w-full font-num"><tr class="text-gray-500"><td></td><td class="text-right">A</td>${b ? '<td class="text-right">B</td>' : ''}</tr>` +
      keys.map((k) => `<tr><td class="text-gray-300">${esc(k)}</td><td class="text-right">${(a || {})[k] || 0}</td>${b ? `<td class="text-right">${(b || {})[k] || 0}</td>` : ''}</tr>`).join('') + '</table>';
  }

  function summaryCards(sa, sb) {
    const a = sa.net, b = sb && sb.net;
    const one = (s, lab) => [
      card(`İşlem ${lab}`, s.n, `kazanma %${s.win_rate ?? '—'}`),
      card(`Beklenti ${lab}`, fmt(s.expectancy_r), `[${fmt(s.ci_lo, 2)}; ${fmt(s.ci_hi, 2)}] R`, tone(s.expectancy_r)),
      card(`Toplam R ${lab}`, fmt(s.total_r, 1), `PF ${s.profit_factor ?? '—'}`, tone(s.total_r)),
      card(`Maks. düşüş ${lab}`, `${s.max_dd_r ?? '—'} R`, ''),
    ];
    let html = one(a, 'A').join('') + (b ? one(b, 'B').join('') : '');
    const vr = (sb || sa).vs_random;
    if (vr) html += card(`Rastgele yöne göre ${b ? '(B)' : ''}`, fmt(vr.delta), `[${fmt(vr.ci_lo, 2)}; ${fmt(vr.ci_hi, 2)}] · taban ${fmt(vr.random_expectancy, 2)} (${vr.basis === 'net' ? 'net, aynı maliyet' : 'eski kayıt: net↔brüt'})`, tone(vr.ci_lo > 0 ? 1 : vr.ci_hi < 0 ? -1 : 0));
    const g = (sb || sa).gross;
    if (g) html += card('Maliyetsiz (mid)', fmt(g.expectancy_r), 'net ile fark = spread etkisi');
    const cs = (sb || sa).cost_sensitivity;
    if (cs) html += card('Maliyet ×1 / ×1,5 / ×2', Object.values(cs).map((x) => fmt(x, 2)).join(' / '), 'net beklenti R');
    const acc = (sb || sa).accounting;
    if (acc) html += card('Muhasebe (V3)', acc.ok ? '✓ tutarlı' : '✗ fark var', `Σ PnL ${acc.sum_trade_pnl} $`, acc.ok ? 'text-emerald-300' : 'text-rose-300');
    $('btlab-cards').innerHTML = html;
  }

  function deltaBar(d) {
    if (!d) { $('btlab-delta-bar').innerHTML = ''; return; }
    const lo = Math.min(d.ci_lo, -0.05), hi = Math.max(d.ci_hi, 0.05), span = hi - lo;
    const x = (v) => `${(100 * (v - lo) / span).toFixed(1)}%`;
    $('btlab-delta-bar').innerHTML = `<div class="text-gray-400 mb-1">Δ beklenti (B − A): <b class="font-num ${tone(d.delta)}">${fmt(d.delta)} R</b> · %95 GA [${fmt(d.ci_lo)}; ${fmt(d.ci_hi)}] · gün ${d.days} · işlem A ${d.n_a} / B ${d.n_b}</div>
      <div class="relative h-4 bg-dark-950 rounded border border-gray-800">
        <div class="absolute top-0 h-4 ${d.ci_lo > 0 ? 'bg-emerald-700' : d.ci_hi < 0 ? 'bg-rose-700' : 'bg-amber-700'} opacity-70" style="left:${x(d.ci_lo)};width:calc(${x(d.ci_hi)} - ${x(d.ci_lo)})"></div>
        <div class="absolute top-0 h-4 w-0.5 bg-gray-200" style="left:${x(0)}" title="sıfır"></div>
        <div class="absolute top-0.5 h-3 w-1.5 rounded bg-white" style="left:${x(d.delta)}"></div></div>`;
  }

  function wfBars(wf, frac) {
    if (!wf || !wf.length) { $('btlab-wf').innerHTML = ''; return; }
    const m = Math.max(...wf.map((w) => Math.abs(w.delta)), 0.01);
    $('btlab-wf').innerHTML = `<div class="text-gray-400 mb-1">Walk-forward (6 aylık pencereler) · Δ &gt; 0 olan pencere: ${frac == null ? '—' : '%' + Math.round(100 * frac)} (eşik %60)</div>
      <div class="flex items-end gap-1 h-16">${wf.map((w) => `<div class="flex-1 flex flex-col justify-end items-center" title="${w.from} → ${w.to}: Δ ${fmt(w.delta)} R (n A ${w.n_a}, B ${w.n_b})">
        <div class="${w.delta >= 0 ? 'bg-emerald-600' : 'bg-rose-600'} w-full rounded-t" style="height:${Math.max(2, 56 * Math.abs(w.delta) / m)}px"></div>
        <div class="text-[9px] text-gray-500">${w.from.slice(2, 7)}</div></div>`).join('')}</div>`;
  }

  function parseTimeMs(iso) {
    if (!iso || typeof iso !== 'string') return NaN;
    const ms = Date.parse(iso);
    return Number.isFinite(ms) ? ms : NaN;
  }

  function finiteNumber(v) {
    if (v === null || v === undefined || typeof v === 'boolean') return NaN;
    if (typeof v === 'string' && v.trim() === '') return NaN;
    const n = Number(v);
    return Number.isFinite(n) ? n : NaN;
  }

  function equityForSymbol(trades, symbol) {
    const items = [];
    (trades || []).forEach((t, idx) => {
      if (!t || t.status !== 'CLOSED') return;
      if (String(t.symbol || '') !== symbol) return;
      const rNet = finiteNumber(t.r_net);
      const exitMs = parseTimeMs(t.exit_time);
      if (!Number.isFinite(rNet) || !Number.isFinite(exitMs)) return;
      items.push({ exitTime: t.exit_time, exitMs, rNet, idx });
    });
    items.sort((a, b) => a.exitMs - b.exitMs || a.idx - b.idx);
    let cum = 0;
    return items.map((item) => {
      cum += item.rNet;
      return { time: item.exitTime, r: Math.round(cum * 10000) / 10000 };
    });
  }

  function chartPoints(points) {
    const parsed = [];
    (points || []).forEach((p, idx) => {
      if (!p) return;
      const ms = parseTimeMs(p.time);
      const value = finiteNumber(p.r);
      if (!Number.isFinite(ms) || !Number.isFinite(value)) return;
      parsed.push({ time: Math.floor(ms / 1000), value, idx });
    });
    parsed.sort((a, b) => a.time - b.time || a.idx - b.idx);
    const out = [];
    for (const p of parsed) {
      if (out.length && out[out.length - 1].time === p.time) {
        out[out.length - 1].value = p.value;
      } else {
        out.push({ time: p.time, value: p.value });
      }
    }
    return out;
  }

  function equityChart(series) {
    const el = $('btlab-equity');
    if (!window.LightweightCharts) { el.textContent = 'Grafik kütüphanesi yüklenemedi'; return; }
    if (st.eqChart) { st.eqChart.remove(); st.eqChart = null; }
    const colors = ['#60a5fa', '#34d399'];
    const prepared = (series || []).map((s, i) => ({
      title: s.title,
      color: s.color || colors[i],
      data: chartPoints(s.points),
    })).filter((s) => s.data.length > 0);
    el.innerHTML = '';
    st.eqChart = LightweightCharts.createChart(el, { width: el.clientWidth > 0 ? el.clientWidth : 1, height: 224, layout: { background: { color: '#0b0f17' }, textColor: '#9ca3af' },
      grid: { vertLines: { color: '#111723' }, horzLines: { color: '#111723' } }, timeScale: { timeVisible: false },
      rightPriceScale: { borderColor: '#1e293b' } });
    prepared.forEach((s) => {
      const ls = st.eqChart.addLineSeries({ color: s.color, lineWidth: 2, title: s.title });
      ls.setData(s.data);
    });
    st.eqChart.timeScale().fitContent();
  }

  function renderEquityOptions(symbols, selectedSymbol) {
    const sel = $('btlab-equity-symbol');
    if (!sel) return;
    sel.innerHTML = ['<option value="">Tümü</option>']
      .concat((symbols || []).map((s) => `<option value="${esc(s)}">${esc(s)}</option>`))
      .join('');
    sel.value = selectedSymbol || '';
    sel.disabled = false;
  }

  function renderEquitySelection() {
    if (!st.equityView) return;
    const sym = st.equityView.selectedSymbol;
    const emptyArms = [];
    const series = st.equityView.arms.map((arm) => {
      const pts = sym ? equityForSymbol(arm.trades, sym) : arm.points;
      if (!chartPoints(pts).length) emptyArms.push(arm.label || arm.title);
      return {
        title: sym ? `${arm.title} · ${sym}` : arm.title,
        color: arm.color,
        points: pts,
      };
    });
    equityChart(series);
    const scope = $('btlab-equity-scope');
    if (scope) {
      if (emptyArms.length === series.length) {
        scope.textContent = sym
          ? `Grafik: ${sym} · Bu paritede kapanan işlem bulunamadı. Özet kartlar ve deney kararı tüm koşuya aittir.`
          : 'Grafik: Tümü · Bu koşuda kapanan işlem bulunamadı. Özet kartlar ve deney kararı tüm koşuya aittir.';
      } else if (emptyArms.length) {
        const emptyNote = emptyArms.map((lbl) => `${lbl}: kapanan işlem yok`).join(' · ');
        scope.textContent = `Grafik: ${sym || 'Tümü'} · Kümülatif net R (${emptyNote}). Özet kartlar ve deney kararı tüm koşuya aittir.`;
      } else {
        scope.textContent = `Grafik: ${sym || 'Tümü'} · Kümülatif net R. Özet kartlar ve deney kararı tüm koşuya aittir.`;
      }
    }
  }

  function btLabSetEquitySymbol(value) {
    if (!st.equityView) return;
    const next = typeof value === 'string' && st.equityView.symbols.includes(value) ? value : '';
    st.equityView.selectedSymbol = next;
    const sel = $('btlab-equity-symbol');
    if (sel) sel.value = next;
    renderEquitySelection();
  }

  function beginResultLoad(key) {
    const ticket = resultGate.begin(key);
    const sel = $('btlab-equity-symbol');
    if (sel) { sel.value = ''; sel.disabled = true; }
    const scope = $('btlab-equity-scope');
    if (scope) scope.textContent = 'Grafik yükleniyor…';
    return ticket;
  }

  function failResultLoad(ticket, message) {
    if (!resultGate.current(ticket)) return;
    st.shown = null;
    st.equityView = null;
    replayGate.invalidate();
    if (st.eqChart) { st.eqChart.remove(); st.eqChart = null; }
    const el = $('btlab-equity');
    if (el) el.innerHTML = '';
    renderEquityOptions([], '');
    const sel = $('btlab-equity-symbol');
    if (sel) sel.disabled = true;
    const scope = $('btlab-equity-scope');
    if (scope) scope.textContent = message;
    const reasons = $('btlab-reasons');
    if (reasons) reasons.textContent = message;
  }

  async function btLabShowRun(rid) {
    rid = Number(rid);
    const ticket = beginResultLoad(`run:${rid}`);
    try {
      const opts = ticket.signal ? { signal: ticket.signal } : undefined;
      const [run, eq, trades] = await Promise.all([
        api(`/api/v1/bt/runs/${rid}`, opts),
        api(`/api/v1/bt/runs/${rid}/equity`, opts),
        api(`/api/v1/bt/runs/${rid}/trades`, opts),
      ]);
      if (!resultGate.current(ticket)) return;
      st.shown = { kind: 'run', runId: rid, run };
      replayGate.invalidate();
      $('btlab-run-select').value = String(rid);
      $('btlab-result-title').textContent = `· koşu #${rid} ${run.experiment}/${run.arm} · ${run.spec.start} → ${run.spec.end} · ${run.spec.cadence_min === 0 ? 'hızlı' : run.spec.cadence_min + ' dk'} · ${run.git_commit.slice(0, 8)}`;
      setVerdict(null, null);
      summaryCards(run.metrics, null); deltaBar(null); wfBars(null);
      const symSet = new Set([
        ...((run.spec && run.spec.symbols) || []),
        ...Object.keys((run.metrics && run.metrics.net && run.metrics.net.by_symbol) || {}),
        ...(trades || []).map((t) => t && t.symbol).filter(Boolean),
      ]);
      st.equityView = {
        selectedSymbol: '',
        symbols: [...symSet].sort(),
        arms: [{ label: `${run.experiment}/${run.arm}`, title: `${run.experiment}/${run.arm}`, color: '#60a5fa', points: eq || [], trades: trades || [] }],
      };
      renderEquityOptions(st.equityView.symbols, '');
      renderEquitySelection();
      $('btlab-break-symbol').innerHTML = breakdownTable('Sembol', run.metrics.net.by_symbol);
      $('btlab-break-year').innerHTML = breakdownTable('Yıl', run.metrics.net.by_year);
      $('btlab-blocked').innerHTML = blockedTable(run.metrics.blocked_counts);
      renderTrades(trades, null, null);
    } catch (e) {
      if (e && e.name === 'AbortError') return;
      failResultLoad(ticket, `Koşu yüklenemedi: ${e && e.message ? e.message : 'hata'}`);
    }
  }

  async function btLabShowExperiment(code) {
    const ticket = beginResultLoad(`exp:${code}`);
    try {
      const opts = ticket.signal ? { signal: ticket.signal } : undefined;
      const ex = await api(`/api/v1/bt/experiments/${code}`, opts);
      if (!resultGate.current(ticket)) return;
      const r = ex.result && (ex.result.holdout_result || ex.result.oos_result);
      if (!r) { failResultLoad(ticket, `${code}: henüz sonuç yok (${ex.status}).`); return; }
      const [eqA, eqB, trA, trB, blB] = await Promise.all([
        api(`/api/v1/bt/runs/${r.run_a}/equity`, opts), api(`/api/v1/bt/runs/${r.run_b}/equity`, opts),
        api(`/api/v1/bt/runs/${r.run_a}/trades`, opts), api(`/api/v1/bt/runs/${r.run_b}/trades`, opts),
        api(`/api/v1/bt/runs/${r.run_b}/blocked`, opts)]);
      if (!resultGate.current(ticket)) return;
      const symSet = new Set([
        ...((ex.specs && ex.specs.A && ex.specs.A.symbols) || []),
        ...((ex.specs && ex.specs.B && ex.specs.B.symbols) || []),
        ...Object.keys((r.summary_a && r.summary_a.net && r.summary_a.net.by_symbol) || {}),
        ...Object.keys((r.summary_b && r.summary_b.net && r.summary_b.net.by_symbol) || {}),
        ...(trA || []).map((t) => t && t.symbol).filter(Boolean),
        ...(trB || []).map((t) => t && t.symbol).filter(Boolean),
      ]);
      const metaRuns = [...(ex.runs || []), ...(st.runs || [])];
      for (const runMeta of metaRuns) {
        if (runMeta && (runMeta.id === r.run_a || runMeta.id === r.run_b) && runMeta.spec && runMeta.spec.symbols) {
          runMeta.spec.symbols.forEach((s) => symSet.add(s));
        }
      }
      const hasSymbolsForArm = (arm, rid) =>
        !!(ex.specs && ex.specs[arm] && Array.isArray(ex.specs[arm].symbols)) ||
        metaRuns.some((m) => m && m.id === rid && m.spec && Array.isArray(m.spec.symbols));
      if (!hasSymbolsForArm('A', r.run_a) || !hasSymbolsForArm('B', r.run_b)) {
        const extra = await Promise.allSettled([
          api(`/api/v1/bt/runs/${r.run_a}`, opts),
          api(`/api/v1/bt/runs/${r.run_b}`, opts),
        ]);
        if (!resultGate.current(ticket)) return;
        extra.forEach((res) => {
          if (res.status === 'fulfilled' && res.value && res.value.spec && res.value.spec.symbols) {
            res.value.spec.symbols.forEach((s) => symSet.add(s));
          }
        });
      }
      st.shown = { kind: 'exp', code, runId: r.run_a };
      replayGate.invalidate();
      $('btlab-holdout-confirm').placeholder = `Onay için "${code}" yazın`;
      $('btlab-result-title').textContent = `· ${code} — ${ex.title} · A #${r.run_a} / B #${r.run_b} · deneme sayısı ${r.trials}${ex.result.holdout_result ? ' · KİLİTLİ DÖNEM' : ''}`;
      setVerdict(r.verdict.verdict, r.verdict.reasons);
      summaryCards(r.summary_a, r.summary_b); deltaBar(r.delta); wfBars(r.walkforward, r.wf_positive_frac);
      st.equityView = {
        selectedSymbol: '',
        symbols: [...symSet].sort(),
        arms: [
          { label: 'A', title: 'A (kontrol)', color: '#60a5fa', points: eqA || [], trades: trA || [] },
          { label: 'B', title: 'B (aday)', color: '#34d399', points: eqB || [], trades: trB || [] },
        ],
      };
      renderEquityOptions(st.equityView.symbols, '');
      renderEquitySelection();
      $('btlab-break-symbol').innerHTML = breakdownTable('Sembol', r.summary_a.net.by_symbol, r.summary_b.net.by_symbol);
      $('btlab-break-year').innerHTML = breakdownTable('Yıl', r.summary_a.net.by_year, r.summary_b.net.by_year);
      $('btlab-blocked').innerHTML = blockedTable(r.summary_a.blocked_counts, r.summary_b.blocked_counts);
      renderTrades(trA, trB, blB);
    } catch (e) {
      if (e && e.name === 'AbortError') return;
      failResultLoad(ticket, `Deney yüklenemedi: ${e && e.message ? e.message : 'hata'}`);
    }
  }

  // ------------------------------------------------------------------ 5. tekrar oynatma
  function renderTrades(a, b, blockedB) {
    const keyOf = (t) => `${t.symbol}|${t.direction}|${(t.entry_time || '').slice(0, 16)}`;
    const inB = b ? new Set(b.map(keyOf)) : null;
    const rows = a.slice(-400).reverse().map((t, i) => {
      let note = '';
      if (inB && !inB.has(keyOf(t))) {
        const et = new Date(t.entry_time).getTime();
        const near = (blockedB || []).find((x) => x.symbol === t.symbol && Math.abs(new Date(x.time).getTime() - et) <= 30 * 60e3);
        note = `<span class="text-amber-300">B'de yok${near ? ' · ' + esc(near.reason) : ''}</span>`;
      }
      const r = t.r_net;
      return `<tr class="border-b border-gray-900 hover:bg-dark-800 cursor-pointer" data-i="${i}">
        <td class="p-1 font-num text-gray-400">${tsi(t.entry_time)}</td><td class="p-1">${t.symbol}</td>
        <td class="p-1 ${t.direction === 'BUY' ? 'text-emerald-400' : 'text-rose-400'}">${t.direction}</td>
        <td class="p-1 text-right font-num ${tone(r)}">${r == null ? 'açık' : fmt(r, 2)}</td><td class="p-1">${note}</td></tr>`;
    });
    const list = a.slice(-400).reverse();
    $('btlab-trades-body').innerHTML = rows.join('') || '<tr><td class="p-2 text-gray-500">İşlem yok</td></tr>';
    [...$('btlab-trades-body').querySelectorAll('tr[data-i]')].forEach((tr) =>
      tr.addEventListener('click', () => replay(list[Number(tr.dataset.i)])));
  }

  function btLabToggleReplayContext(forceState) {
    st.replayShowContext = typeof forceState === 'boolean' ? forceState : !st.replayShowContext;
    const btn = $('btlab-replay-ctx-btn');
    if (btn) {
      btn.className = st.replayShowContext
        ? 'px-2 py-0.5 rounded text-[10px] font-bold bg-blue-950 text-blue-300 border border-blue-700'
        : 'px-2 py-0.5 rounded text-[10px] text-gray-400 bg-dark-950 border border-gray-800 hover:text-gray-200';
    }
    if (st.lastReplayTrade) return replay(st.lastReplayTrade);
    return Promise.resolve();
  }

  async function replay(t) {
    if (!t) return;
    st.lastReplayTrade = t;
    const runId = st.shown && st.shown.runId ? Number(st.shown.runId) : null;
    const et = new Date(t.entry_time), xt = t.exit_time ? new Date(t.exit_time) : new Date(et.getTime() + 6 * 3600e3);
    const hold = (xt - et) / 3600e3;
    const tf = hold < 3 ? 5 : hold < 24 ? 15 : 60;
    const from = new Date(et.getTime() - (tf === 60 ? 48 : tf === 15 ? 12 : 4) * 3600e3);
    const to = new Date(Math.min(xt.getTime() + (tf === 60 ? 12 : 3) * 3600e3, from.getTime() + 13.9 * 86400e3));
    const key = JSON.stringify([runId, t.id, t.symbol, t.entry_time, Boolean(st.replayShowContext)]);
    const ticket = replayGate.begin(key);
    const valid = () => replayGate.current(ticket) && (!runId || (st.shown && Number(st.shown.runId) === runId));

    const barsPromise = api(`/api/v1/bt/bars?symbol=${t.symbol}&start=${encodeURIComponent(from.toISOString())}&end=${encodeURIComponent(to.toISOString())}&tf=${tf}`, { signal: ticket.signal });
    const wantCtx = Boolean(st.replayShowContext && runId && t.id != null);
    const tfCtx = tf === 15 ? 'M15' : 'H1';
    const ctxPromise = wantCtx
      ? api(`/api/v1/signals-view/bt/runs/${runId}/trades/${t.id}/context?start=${Math.floor(from.getTime() / 1000)}&end=${Math.floor(to.getTime() / 1000)}&tf=${tfCtx}`, { signal: ticket.signal })
      : Promise.resolve(null);

    const [barsRes, ctxRes] = await Promise.allSettled([barsPromise, ctxPromise]);
    if (!valid()) return;

    const bars = barsRes.status === 'fulfilled' ? barsRes.value : [];
    const barsErr = barsRes.status === 'rejected' ? barsRes.reason : null;
    const ctxData = ctxRes.status === 'fulfilled' ? ctxRes.value : null;

    const lotLabel = t.lot_size != null ? ` · lot ${Number(t.lot_size).toFixed(2)}` : '';
    const ctxNote = ctxData && ctxData.events && ctxData.events.length ? ` · ${ctxData.events.length} haber (±15dk)` : '';
    $('btlab-replay-info').innerHTML = `<b>${t.symbol} ${t.direction}</b> · giriş ${tsi(t.entry_time)} @ ${t.entry_price}${lotLabel} · SL ${t.stop_loss} · TP ${t.take_profit} · ` +
      `çıkış ${t.exit_reason || 'açık'} ${t.exit_time ? tsi(t.exit_time) : ''} · R ${fmt(t.r_net, 2)} · ${tf} dk mum${ctxNote}` +
      (barsErr ? ` · <span class="text-rose-300">${esc(barsErr.message)}</span>` : '');

    const el = $('btlab-replay-chart');
    st.rpPrimitives = [];
    if (st.rpChart) { st.rpChart.remove(); st.rpChart = null; }
    if (!window.LightweightCharts) return;
    const prec = /XAU|NAS/.test(t.symbol) ? 2 : t.symbol.includes('JPY') ? 3 : 5;
    st.rpChart = LightweightCharts.createChart(el, { width: el.clientWidth > 0 ? el.clientWidth : 1, height: 256, layout: { background: { color: '#0b0f17' }, textColor: '#9ca3af' },
      grid: { vertLines: { color: '#111723' }, horzLines: { color: '#111723' } }, timeScale: { timeVisible: true } });
    const cs = st.rpChart.addCandlestickSeries({ upColor: '#0ecb81', downColor: '#f6465d', wickUpColor: '#0ecb81', wickDownColor: '#f6465d',
      borderVisible: false, priceFormat: { type: 'price', precision: prec, minMove: Math.pow(10, -prec) } });
    const utcBars = (bars || []).map((b) => ({ ...b, rawTime: b.time }));
    cs.setData(utcBars);
    cs.createPriceLine({ price: t.entry_price, color: '#60a5fa', lineWidth: 1, title: 'Giriş' });
    cs.createPriceLine({ price: t.stop_loss, color: '#f6465d', lineWidth: 1, lineStyle: 2, title: 'SL' });
    cs.createPriceLine({ price: t.take_profit, color: '#0ecb81', lineWidth: 1, lineStyle: 2, title: 'TP' });
    const snap = (d) => Math.floor(d.getTime() / 1000 / (tf * 60)) * tf * 60;
    const marks = [{ time: snap(et), position: t.direction === 'BUY' ? 'belowBar' : 'aboveBar', color: '#60a5fa',
                     shape: t.direction === 'BUY' ? 'arrowUp' : 'arrowDown', text: 'Giriş' }];
    if (t.exit_time) marks.push({ time: snap(xt), position: 'aboveBar', color: (t.r_net || 0) > 0 ? '#0ecb81' : '#f6465d', shape: 'circle', text: t.exit_reason });
    cs.setMarkers(marks);
    if (ctxData && window.SignalsEventContext && typeof cs.attachPrimitive === 'function') {
      const prims = window.SignalsEventContext.buildPrimitives(
        utcBars,
        ctxData,
        tf * 60,
        { showNews: true, showSessions: true }
      );
      prims.forEach((p) => { cs.attachPrimitive(p); st.rpPrimitives.push(p); });
    }
    st.rpChart.timeScale().fitContent();
  }

  // ------------------------------------------------------------------ 6. kilitli dönem
  async function btLabHoldout() {
    const code = (st.shown && st.shown.kind === 'exp') ? st.shown.code : null;
    const typed = $('btlab-holdout-confirm').value.trim().toUpperCase();
    if (!code) { alert('Önce karar defterinden bir deney seçin.'); return; }
    if (typed !== code) { alert(`Onay için deney kodunu (${code}) yazın.`); return; }
    if (!confirm(`${code} için kilitli dönem (2026-08 → bugün) BİR KEZ açılacak ve kayda geçecek. Bu deney için tekrar açılamaz. Devam?`)) return;
    try { const job = await post(`/api/v1/bt/experiments/${code}/holdout`, { confirm: code, note: 'Backtest Lab onayı' });
          btLabOnProgress(job); startPolling(job.job_id); }
    catch (e) { alert('Kilitli dönem açılamadı: ' + e.message); }
    loadBtLab();
  }

  // ------------------------------------------------------------------ 7. canlı izleme
  function renderLive(d) {
    const l = d.live || {}, e = d.expected;
    const cls = d.status === 'uyumlu' ? 'text-emerald-300' : d.status === 'uyarı' ? 'text-rose-300' : 'text-gray-400';
    $('btlab-live-monitor').innerHTML = `<div class="${cls} font-bold mb-1">${d.status.toUpperCase()}</div>
      <div class="font-num">Canlı (${l.days} gün): n=${l.n}${l.n ? ` · E[R] ${fmt(l.expectancy_r, 2)} [${fmt(l.ci_lo, 2)}; ${fmt(l.ci_hi, 2)}] · toplam ${fmt(l.total_r, 1)} R` : ''}</div>
      <div class="font-num text-gray-400">Beklenen (BASE${e ? ' #' + e.run_id : ''}): ${e ? `${fmt(e.expectancy_r, 2)} [${fmt(e.ci_lo, 2)}; ${fmt(e.ci_hi, 2)}]` : 'henüz BASE koşusu yok'}</div>
      <div class="text-[10px] text-gray-500 mt-1">Uyarı: canlı GA üst sınırı backtest beklentisinin altında kalırsa.</div>`;
  }

  function renderFlags(flags) {
    $('btlab-live-flags').innerHTML = flags.length ? flags.map((f) =>
      `<div class="flex items-center justify-between gap-2 border-t border-gray-800 pt-1"><span>${esc(f.code)} · ${esc(f.title || f.flag)}</span>
       <button class="px-2 py-0.5 rounded border ${f.enabled ? 'border-emerald-700 text-emerald-300' : 'border-gray-700'}" onclick="btLabToggleFlag('${f.flag}', ${!f.enabled})">${f.enabled ? 'AÇIK — kapat' : 'kapalı — aç'}</button></div>`).join('')
      : 'Canlı bayrak yok: kabul alan aday olunca burada onayla açılır/kapatılır.';
  }

  async function btLabToggleFlag(flag, enabled) {
    const typed = prompt(`Canlı motor davranışı değişecek (${flag} → ${enabled ? 'AÇIK' : 'KAPALI'}). Onay için bayrak adını yazın:`);
    if (typed !== flag || !confirm('Emin misiniz? Değişiklik bir sonraki döngüde canlıda geçerli olur.')) return;
    try { await post(`/api/v1/bt/live-flags/${flag}`, { enabled, confirm: flag }, 'PUT'); } catch (e) { alert(e.message); }
    renderFlags(await api('/api/v1/bt/live-flags'));
  }

  Object.assign(window, { loadBtLab, btLabOnProgress, btLabSubmit, btLabBaseRun, btLabShowRun, btLabShowExperiment, btLabHoldout, btLabToggleFlag, btLabToggleReplayContext, btLabReplayTrade: replay, btLabSetEquitySymbol });
})();
