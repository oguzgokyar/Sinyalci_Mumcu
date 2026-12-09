/* Backtest Lab (BT7) — /api/v1/bt uçlarını kullanır. Ağır hesap sunucuda ayrı süreçte koşar. */
(function () {
  const HOLDOUT = '2026-08';           // K3: 2026-08 → bugün kilitli (sunucu da reddeder)
  const SYMS = ['XAUUSD', 'EURUSD', 'GBPUSD', 'USDJPY', 'NAS100'];
  const st = { catalog: [], experiments: [], runs: [], status: null, currentJob: null, pollTimer: null,
               eqChart: null, rpChart: null, rpPrimitives: [], shown: null, resultView: null,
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
    if (!st.shown) {
      // Derin bağlantı (#/backtest/kosu/N, #/backtest/deney/KOD) en yeni koşuya göre önceliklidir
      const want = window.AppRouter && window.AppRouter.takePendingBt ? window.AppRouter.takePendingBt() : null;
      if (want && want.kind === 'exp') btLabShowExperiment(want.code);
      else if (want && want.kind === 'run') btLabShowRun(want.id);
      else if (st.runs.length) btLabShowRun(st.runs[0].id);
    }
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
    const ledgerItems = [...st.catalog, ...st.experiments.filter(e => /^E08-[A-F0-9]{12}$/.test(e.experiment))
      .map(e => ({code: e.experiment, title: e.title || 'Risk / SL / TP deneyi', kind: (e.result || {}).kind || 'performance'}))];
    const rows = ledgerItems.map((c) => {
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
    $('btlab-symbols').innerHTML = SYMS.map((s) => `<label class="flex items-center gap-1"><input type="checkbox" class="btlab-sym accent-blue-500" value="${s}" checked /> ${s}</label>`).join('');
    const fill = async () => {   // adayın hazır B ayarı (tek değişken) forma yazılır
      const c = st.catalog.find((x) => x.code === $('btlab-code').value);
      $('btlab-kv').value = c && c.b_kv ? JSON.stringify(c.b_kv) : '';
      $('btlab-forming').checked = !!(c && c.code === 'E01');
      const isR = c && c.code === 'E08';
      const isH = c && c.code === 'E22';
      const hp = $('btlab-hours-panel');
      if (hp) hp.classList.toggle('hidden', !isH);
      if (isH && window.BtHourly) BtHourly.renderHourPicker();
      $('btlab-kv').disabled = !!isH;
      $('btlab-r-panel').classList.toggle('hidden', !isR);
      $('btlab-forming').disabled = !!isR;
      if (isR) {
        $('btlab-r-control').textContent = 'Canlı ayarlar yükleniyor…';
        $('btlab-run-btn').disabled = true;
        try {
          const d = await api('/api/v1/operations/trade-geometry');
          if ($('btlab-code').value !== 'E08') return;
          if (d.error) throw new Error(d.error);
          $('btlab-r-sl').value = d.config.sl_distance_mult;
          $('btlab-r-tp').value = d.config.tp_r_multiple;
          $('btlab-r-risk').value = d.risk_pct;
          $('btlab-r-control').textContent = `A: SL ×${d.config.sl_distance_mult} / TP ${d.config.tp_r_multiple}R / kasa riski %${d.risk_pct}. Ön kayıtta yeniden sabitlenir.`;
        } catch (e) { $('btlab-r-control').textContent = 'Yüklenemedi: ' + e.message; }
        finally { $('btlab-run-btn').disabled = false; }
      }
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
    if (code === 'E08' && !$('btlab-r-json').checked) {
      if (raw) { msg.textContent = 'Form ve JSON birlikte kullanılamaz; JSON modunu seçin veya JSON alanını temizleyin.'; return; }
      const sl = Number($('btlab-r-sl').value), tp = Number($('btlab-r-tp').value), risk = Number($('btlab-r-risk').value);
      if (![sl, tp, risk].every(Number.isFinite) || sl < 0.25 || sl > 4 || tp < 0.25 || tp > 10 || risk < 0.1 || risk > 2) {
        msg.textContent = 'SL: 0,25–4; TP: 0,25–10R; kasa riski: %0,1–2 olmalı.'; return;
      }
      kv = {trade_geometry_config: JSON.stringify({sl_distance_mult: sl, tp_r_multiple: tp}), paper_risk_pct: String(risk)};
    }
    if (code === 'E22') {
      const hours = window.BtHourly ? BtHourly.checkedHours() : [];
      if (!hours.length) { msg.textContent = 'E22 için en az bir saat seçin (UTC).'; return; }
      kv = BtHourly.buildE22Kv(hours);   // sunucu canlı zincirin tam kopyasına birleştirir
    }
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

  function setVerdict(v, reasons, opts = {}) {
    const el = $('btlab-verdict');
    const map = { kabul: ['Kabul önerisi', 'border-emerald-700 text-emerald-300 bg-emerald-950/40'],
                  red: ['Red', 'border-rose-700 text-rose-300 bg-rose-950/40'],
                  belirsiz: ['Belirsiz', 'border-amber-700 text-amber-300 bg-amber-950/40'],
                  yetersiz_veri: ['Yetersiz veri', 'border-gray-700 text-gray-300 bg-gray-900'] };
    const [baseTitle, baseCls] = map[v] || ['Tek koşu', 'border-gray-700 text-gray-400'];
    const label = opts.exploratory ? `Keşif: ${baseTitle}` : baseTitle;
    const cls = opts.exploratory ? 'border-amber-700 text-amber-300 bg-amber-950/40' : baseCls;
    if (el) { el.textContent = label; el.className = `px-2 py-1 rounded border ${cls}`; }
    const reasonParts = [];
    if (opts.prefix) reasonParts.push(opts.prefix);
    if (reasons && reasons.length) reasonParts.push('Gerekçe: ' + reasons.join('; '));
    if (opts.formalNote) reasonParts.push(opts.formalNote);
    if ($('btlab-reasons')) $('btlab-reasons').textContent = reasonParts.join(' · ');
  }

  function breakdownTable(title, a, b) {
    const sa = a || {};
    const keys = [...new Set([...Object.keys(sa), ...Object.keys(b || {})])].sort();
    const two = !!b;
    const body = keys.length
      ? keys.map((k) => `<tr><td class="text-gray-300">${esc(k)}</td><td class="text-right">${(sa[k] || {}).n ?? '—'}</td><td class="text-right ${tone((sa[k] || {}).expectancy_r)}">${fmt((sa[k] || {}).expectancy_r, 2)}</td>` +
          (two ? `<td class="text-right">${(b[k] || {}).n ?? '—'}</td><td class="text-right ${tone((b[k] || {}).expectancy_r)}">${fmt((b[k] || {}).expectancy_r, 2)}</td>` : '') + '</tr>').join('')
      : `<tr><td colspan="${two ? 5 : 3}" class="text-gray-500">Veri yok</td></tr>`;
    return `<div class="text-gray-400 mb-1">${title}</div><table class="w-full font-num"><tr class="text-gray-500"><td></td><td class="text-right">n A</td><td class="text-right">E[R] A</td>${two ? '<td class="text-right">n B</td><td class="text-right">E[R] B</td>' : ''}</tr>` +
      body + '</table>';
  }

  function blockedTable(a, b, coverageNote) {
    const ba = a || {};
    const keys = [...new Set([...Object.keys(ba), ...Object.keys(b || {})])].sort();
    const body = keys.length
      ? keys.map((k) => `<tr><td class="text-gray-300">${esc(k)}</td><td class="text-right">${ba[k] || 0}</td>${b ? `<td class="text-right">${(b || {})[k] || 0}</td>` : ''}</tr>`).join('')
      : `<tr><td colspan="${b ? 3 : 2}" class="text-gray-500">Engellenen işlem yok</td></tr>`;
    const note = coverageNote ? `<div class="text-[10px] text-amber-300 mb-1">${esc(coverageNote)}</div>` : '';
    return `<div class="text-gray-400 mb-1">Engelleme nedenleri</div>${note}<table class="w-full font-num"><tr class="text-gray-500"><td></td><td class="text-right">A</td>${b ? '<td class="text-right">B</td>' : ''}</tr>` +
      body + '</table>';
  }

  function summaryCards(sa, sb, availability, isFiltered) {
    const a = (sa && sa.net) || {};
    const b = sb && sb.net;
    const one = (s, lab) => [
      card(`İşlem ${lab}`, s.n ?? 0, `kazanma ${s.win_rate != null ? '%' + s.win_rate : '—'}`),
      card(`Beklenti ${lab}`, fmt(s.expectancy_r), `[${fmt(s.ci_lo, 2)}; ${fmt(s.ci_hi, 2)}] R`, tone(s.expectancy_r)),
      card(`Toplam R ${lab}`, fmt(s.total_r, 1), `PF ${s.profit_factor != null ? s.profit_factor : '—'}`, tone(s.total_r)),
      card(`Maks. düşüş ${lab}`, s.max_dd_r != null ? `${s.max_dd_r} R` : '—', ''),
    ];
    let html = one(a, 'A').join('') + (b ? one(b, 'B').join('') : '');
    const primary = sb || sa || {};
    const vr = primary.vs_random;
    if (vr) html += card(`Rastgele yöne göre ${b ? '(B)' : ''}`, fmt(vr.delta), `[${fmt(vr.ci_lo, 2)}; ${fmt(vr.ci_hi, 2)}] · taban ${fmt(vr.random_expectancy, 2)} (${vr.basis === 'net' ? 'net, aynı maliyet' : 'eski kayıt: net↔brüt'})`, tone(vr.ci_lo > 0 ? 1 : vr.ci_hi < 0 ? -1 : 0));
    const g = primary.gross;
    if (g) html += card('Maliyetsiz (mid)', fmt(g.expectancy_r), 'net ile fark = spread etkisi');
    const cs = primary.cost_sensitivity;
    if (cs) html += card('Maliyet ×1 / ×1,5 / ×2', Object.values(cs).map((x) => fmt(x, 2)).join(' / '), 'net beklenti R');
    const acc = primary.accounting;
    const globalAcc = !isFiltered && (!availability || availability.accounting_is_global !== false) && acc;
    if (globalAcc) {
      html += card('Muhasebe (V3)', acc.ok ? '✓ tutarlı' : '✗ fark var', `Σ PnL ${acc.sum_trade_pnl ?? '—'} $`, acc.ok ? 'text-emerald-300' : 'text-rose-300');
    } else {
      const pnl = primary.selected_pnl_usd;
      html += card('Seçili işlem PnL', pnl != null ? `${fmt(pnl, 2)} $` : '—', 'V3 onayı yalnız tüm koşuya ait', tone(pnl));
    }
    $('btlab-cards').innerHTML = html;
  }

  function deltaBar(d, label, isExploratory) {
    if (!d || d.delta == null || d.ci_lo == null || d.ci_hi == null) {
      $('btlab-delta-bar').innerHTML = isExploratory ? `<div class="text-gray-500">${esc(label || 'Alt küme')}: A/B Δ hesaplamak için yetersiz veri.</div>` : '';
      return;
    }
    const lo = Math.min(d.ci_lo, -0.05), hi = Math.max(d.ci_hi, 0.05), span = hi - lo;
    const x = (v) => `${(100 * (v - lo) / span).toFixed(1)}%`;
    const tag = isExploratory ? `<span class="text-amber-300 mr-1">[${esc(label || 'Keşif')}]</span>` : '';
    $('btlab-delta-bar').innerHTML = `<div class="text-gray-400 mb-1">${tag}Δ beklenti (B − A): <b class="font-num ${tone(d.delta)}">${fmt(d.delta)} R</b> · %95 GA [${fmt(d.ci_lo)}; ${fmt(d.ci_hi)}] · gün ${d.days ?? '—'} · işlem A ${d.n_a ?? '—'} / B ${d.n_b ?? '—'}</div>
      <div class="relative h-4 bg-dark-950 rounded border border-gray-800">
        <div class="absolute top-0 h-4 ${d.ci_lo > 0 ? 'bg-emerald-700' : d.ci_hi < 0 ? 'bg-rose-700' : 'bg-amber-700'} opacity-70" style="left:${x(d.ci_lo)};width:calc(${x(d.ci_hi)} - ${x(d.ci_lo)})"></div>
        <div class="absolute top-0 h-4 w-0.5 bg-gray-200" style="left:${x(0)}" title="sıfır"></div>
        <div class="absolute top-0.5 h-3 w-1.5 rounded bg-white" style="left:${x(d.delta)}"></div></div>`;
  }

  function wfBars(wf, frac) {
    if (!wf || !wf.length) { $('btlab-wf').innerHTML = ''; return; }
    const m = Math.max(...wf.map((w) => Math.abs(w.delta || 0)), 0.01);
    $('btlab-wf').innerHTML = `<div class="text-gray-400 mb-1">Walk-forward (6 aylık pencereler) · Δ &gt; 0 olan pencere: ${frac == null ? '—' : '%' + Math.round(100 * frac)} (eşik %60)</div>
      <div class="flex items-end gap-1 h-16">${wf.map((w) => `<div class="flex-1 flex flex-col justify-end items-center" title="${esc(w.from)} → ${esc(w.to)}: Δ ${fmt(w.delta)} R (n A ${w.n_a}, B ${w.n_b})">
        <div class="${(w.delta || 0) >= 0 ? 'bg-emerald-600' : 'bg-rose-600'} w-full rounded-t" style="height:${Math.max(2, 56 * Math.abs(w.delta || 0) / m)}px"></div>
        <div class="text-[9px] text-gray-500">${esc((w.from || '').slice(2, 7))}</div></div>`).join('')}</div>`;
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
    if (!prepared.length) {
      el.innerHTML = '<div class="h-full flex items-center justify-center text-xs text-gray-500">Seçili paritelerde kapanan işlem bulunamadı.</div>';
      return;
    }
    st.eqChart = LightweightCharts.createChart(el, { width: el.clientWidth > 0 ? el.clientWidth : 1, height: 224, layout: { background: { color: '#0b0f17' }, textColor: '#9ca3af' },
      grid: { vertLines: { color: '#111723' }, horzLines: { color: '#111723' } }, timeScale: { timeVisible: false },
      rightPriceScale: { borderColor: '#1e293b' } });
    prepared.forEach((s) => {
      const ls = st.eqChart.addLineSeries({ color: s.color, lineWidth: 2, title: s.title });
      ls.setData(s.data);
    });
    st.eqChart.timeScale().fitContent();
  }

  function orderSymbols(symbols, universe) {
    const set = new Set((symbols || []).map((s) => String(s || '').trim().toUpperCase()).filter(Boolean));
    const ordered = (universe || []).filter((s) => set.has(s));
    const extras = [...set].filter((s) => !(universe || []).includes(s)).sort();
    return [...ordered, ...extras];
  }

  function canonicalSymbolsKey(symbols, universe) {
    const ordered = orderSymbols(symbols, universe);
    if (!universe || !universe.length) return '__ALL__';
    if (ordered.length === universe.length && universe.every((s) => ordered.includes(s))) return '__ALL__';
    return ordered.join(',');
  }

  function buildResultViewUrl(kind, id, symbols, universe) {
    const base = kind === 'run'
      ? `/api/v1/bt/runs/${Number(id)}/result-view`
      : `/api/v1/bt/experiments/${encodeURIComponent(id)}/result-view`;
    if (canonicalSymbolsKey(symbols, universe) === '__ALL__' || !symbols || !symbols.length) return base;
    return `${base}?${orderSymbols(symbols, universe).map((s) => `symbol=${encodeURIComponent(s)}`).join('&')}`;
  }

  function isValidResultView(rv, expectedKind, expectedId) {
    if (!rv || typeof rv !== 'object') return false;
    if (rv.kind !== expectedKind) return false;
    if (!rv.selection || !Array.isArray(rv.selection.available_symbols)) return false;
    if (!rv.source || typeof rv.source !== 'object') return false;
    if (!rv.arms || !rv.arms.A || !rv.arms.A.summary || !rv.arms.A.summary.net) return false;
    if (expectedKind === 'run') {
      return Number(rv.source.run_id) === Number(expectedId);
    }
    if (expectedKind === 'experiment') {
      return String(rv.source.experiment || '').toUpperCase() === String(expectedId).toUpperCase()
        && !!(rv.arms.B && rv.arms.B.summary && rv.arms.B.summary.net);
    }
    return false;
  }

  function renderSymbolControls(opts = {}) {
    const rvState = st.resultView;
    const container = $('btlab-result-symbols');
    const applyBtn = $('btlab-result-apply');
    const allBtn = $('btlab-result-all');
    const clearBtn = $('btlab-result-clear');
    const msgEl = $('btlab-result-filter-msg');
    const loading = Boolean(opts.loading);

    if (!rvState) {
      if (container) container.innerHTML = '';
      if (applyBtn) applyBtn.disabled = true;
      if (allBtn) allBtn.disabled = true;
      if (clearBtn) clearBtn.disabled = true;
      if (msgEl && !opts.preserveMsg) msgEl.textContent = '';
      return;
    }

    const draftSet = new Set(rvState.draftSymbols || []);
    if (container) {
      container.innerHTML = (rvState.availableSymbols || []).map((sym) => {
        const checked = draftSet.has(sym) ? 'checked' : '';
        return `<label class="inline-flex items-center gap-1 px-1.5 py-0.5 rounded border border-gray-800 bg-dark-900 cursor-pointer">` +
          `<input type="checkbox" class="btlab-res-sym accent-blue-500" value="${esc(sym)}" ${checked} ${loading ? 'disabled' : ''} onchange="btLabToggleResultSymbol('${esc(sym)}', this.checked)" />` +
          `<span class="font-num">${esc(sym)}</span></label>`;
      }).join('');
    }

    const emptyDraft = (rvState.draftSymbols || []).length === 0;
    if (applyBtn) applyBtn.disabled = loading || emptyDraft;
    if (allBtn) allBtn.disabled = loading || !(rvState.availableSymbols || []).length;
    if (clearBtn) clearBtn.disabled = loading || !(rvState.availableSymbols || []).length;
    if (msgEl && !opts.preserveMsg) {
      msgEl.textContent = loading ? 'Yükleniyor…' : emptyDraft ? 'En az bir parite seçin' : '';
    }
  }

  function btLabToggleResultSymbol(symbol, checked) {
    if (!st.resultView) return;
    const sym = String(symbol || '').trim().toUpperCase();
    if (!st.resultView.availableSymbols.includes(sym)) return;
    const next = new Set(st.resultView.draftSymbols || []);
    if (checked) next.add(sym); else next.delete(sym);
    st.resultView.draftSymbols = orderSymbols([...next], st.resultView.availableSymbols);
    renderSymbolControls();
  }

  function btLabSelectAllSymbols() {
    if (!st.resultView) return;
    st.resultView.draftSymbols = [...st.resultView.availableSymbols];
    renderSymbolControls();
  }

  function btLabClearSymbols() {
    if (!st.resultView) return;
    st.resultView.draftSymbols = [];
    renderSymbolControls();
  }

  function clearReplayPanel(reason) {
    replayGate.invalidate();
    st.lastReplayTrade = null;
    st.rpPrimitives = [];
    if (st.rpChart) { st.rpChart.remove(); st.rpChart = null; }
    const chartEl = $('btlab-replay-chart');
    if (chartEl) chartEl.innerHTML = '';
    const infoEl = $('btlab-replay-info');
    if (infoEl) infoEl.textContent = reason || '—';
  }

  function renderReplayArmButtons() {
    const rvState = st.resultView;
    const wrap = $('btlab-replay-arms');
    const btnA = $('btlab-replay-arm-a');
    const btnB = $('btlab-replay-arm-b');
    if (!wrap) return;
    if (!rvState || rvState.kind !== 'exp') {
      wrap.classList.add('hidden');
      return;
    }
    wrap.classList.remove('hidden');
    const activeCls = 'px-2 py-0.5 rounded border border-blue-700 bg-blue-950 text-blue-300 font-bold';
    const idleCls = 'px-2 py-0.5 rounded border border-gray-800 bg-dark-950 text-gray-400 hover:text-gray-200';
    if (btnA) btnA.className = rvState.replayArm === 'A' ? activeCls : idleCls;
    if (btnB) btnB.className = rvState.replayArm === 'B' ? activeCls : idleCls;
  }

  function tradeMatchesScope(trade, rvState) {
    if (!trade || !rvState || !rvState.view) return false;
    const sym = String(trade.symbol || '').trim().toUpperCase();
    if (!(rvState.appliedSymbols || []).includes(sym)) return false;
    const armKey = rvState.kind === 'exp' ? rvState.replayArm : 'A';
    const arm = rvState.view.arms && rvState.view.arms[armKey];
    if (!arm || !Array.isArray(arm.trades)) return false;
    return arm.trades.some((t) =>
      t && Number(t.run_id) === Number(trade.run_id)
      && (t.id != null && trade.id != null ? t.id === trade.id : (t.entry_time === trade.entry_time && t.symbol === trade.symbol && t.direction === trade.direction))
    );
  }

  function renderReplayFromResultView() {
    const rvState = st.resultView;
    if (!rvState || !rvState.view) return;
    const rv = rvState.view;
    renderReplayArmButtons();
    if (rv.kind === 'experiment') {
      const armKey = rvState.replayArm === 'B' ? 'B' : 'A';
      const otherKey = armKey === 'A' ? 'B' : 'A';
      const primaryTrades = (rv.arms[armKey] && rv.arms[armKey].trades) || [];
      const otherTrades = (rv.arms[otherKey] && rv.arms[otherKey].trades) || [];
      renderTrades(primaryTrades, otherTrades, otherKey);
    } else {
      renderTrades((rv.arms.A && rv.arms.A.trades) || [], null, null);
    }
    if (st.lastReplayTrade && !tradeMatchesScope(st.lastReplayTrade, rvState)) {
      clearReplayPanel('Seçili kapsamda bu işlem yok — listeden işlem seçin');
    }
  }

  function btLabSetReplayArm(arm) {
    if (!st.resultView || st.resultView.kind !== 'exp') return;
    const next = arm === 'B' ? 'B' : 'A';
    if (st.resultView.replayArm === next) return;
    st.resultView.replayArm = next;
    replayGate.invalidate();
    renderReplayFromResultView();
  }

  function renderTestInfo(rv) {
    const el = $('btlab-test-info');
    if (!el) return;
    const info = rv.test_info;
    if (!info) {
      el.textContent = 'Test açıklaması bu yanıtta bulunmuyor.';
      return;
    }
    const value = (v, available) => !available ? 'Kaydedilmemiş'
      : v === null ? 'Bilinmiyor' : v === true ? 'Açık' : v === false ? 'Kapalı'
      : Array.isArray(v) ? v.join(', ') : String(v);
    const rows = (items, two) => (items || []).map(d => `<tr class="border-b border-gray-800"><td class="py-1 pr-3">${esc(d.label)}</td>` +
      `<td class="py-1 pr-3 break-words">${esc(value(d.a, d.a_available))}</td>` +
      (two ? `<td class="py-1 break-words">${esc(value(d.b, d.b_available))}</td>` : '') + '</tr>').join('');
    const two = info.mode === 'experiment';
    el.innerHTML = '<h4 class="font-bold text-gray-100">Bu test neyi ölçüyor?</h4>' +
      `<p class="text-gray-300 break-words"><b>${esc((info.purpose || {}).source || 'Kayıtlı açıklama')}:</b> ${esc((info.purpose || {}).text || 'Test amacı belirtilmemiş.')}</p>` +
      (info.arms || []).map(a => `<p class="text-gray-400 break-words"><b>${two ? esc(a.arm) + (a.arm === 'A' ? ' — Kontrol' : ' — Aday') : 'Tek koşu'} #${esc(a.run_id)}:</b> ${esc(a.description)}</p>`).join('') +
      (two ? '<div class="overflow-x-auto"><table class="w-full text-left text-[11px]"><thead class="text-gray-500"><tr><th>Değişen kayıtlı alan</th><th>A</th><th>B</th></tr></thead><tbody>' +
        (rows(info.differences, true) || '<tr><td colspan="3">Kayıtlı ayar farkı bulunamadı.</td></tr>') + '</tbody></table></div>' : '') +
      `<p class="text-blue-300 break-words"><b>Görüntülenen kapsam:</b> ${esc((rv.selection || {}).label || 'Tümü')}${(rv.selection || {}).is_filtered ? ' · Kayıtlı sonucun alt kümesi; yeni test değildir.' : ''}</p>` +
      '<details id="btlab-test-info-details"><summary class="cursor-pointer text-gray-400">Test koşulları ve kaynak ayrıntıları</summary>' +
      '<div class="overflow-x-auto mt-2"><table class="w-full text-left text-[11px]"><tbody>' + rows(info.shared_conditions, false) + '</tbody></table></div>' +
      `<p class="text-gray-500 mt-2 break-words">${esc(info.provenance)}</p>` +
      (info.arms || []).map(a => `<p class="font-num text-[10px] text-gray-500 break-all">#${esc(a.run_id)} · kod ${esc(a.git_commit)} · spec ${esc(a.spec_hash)}</p>`).join('') + '</details>' +
      (info.warnings || []).map(w => `<p class="text-amber-300 text-[11px] break-words">${esc(w)}</p>`).join('');
  }

  function commitResultView(rv, meta = {}) {
    renderTestInfo(rv);
    const rvState = st.resultView;
    const sel = rv.selection || {};
    const available = sel.available_symbols || [];
    const selected = sel.selected_symbols || available;
    const isFiltered = Boolean(sel.is_filtered);

    rvState.view = rv;
    rvState.availableSymbols = [...available];
    rvState.appliedSymbols = [...selected];
    rvState.draftSymbols = [...selected];
    rvState.meta = { ...rvState.meta, ...meta };

    if (rv.kind === 'experiment') {
      const src = rv.source || {};
      const fv = rv.formal_verdict || {};
      const cmp = rv.comparison || {};
      st.shown = { kind: 'exp', code: src.experiment, runId: src.run_a_id, runIds: src.run_ids || [src.run_a_id, src.run_b_id] };
      if (window.AppRouter && src.experiment) window.AppRouter.update({ btlab: { kind: 'exp', code: String(src.experiment).toUpperCase() } });
      const titleText = rvState.meta.title ? ` — ${rvState.meta.title}` : '';
      const trialsText = fv.trials != null ? ` · deneme sayısı ${fv.trials}` : '';
      const holdoutText = fv.holdout_used ? ' · KİLİTLİ DÖNEM' : '';
      $('btlab-holdout-confirm').placeholder = `Onay için "${src.experiment}" yazın`;
      $('btlab-result-title').textContent = `· ${src.experiment}${titleText} · A #${src.run_a_id} / B #${src.run_b_id}${trialsText}${holdoutText}`;

      if (isFiltered) {
        const subVerdict = (cmp.verdict && cmp.verdict.verdict) || 'belirsiz';
        const subReasons = (cmp.verdict && cmp.verdict.reasons) || [];
        setVerdict(subVerdict, subReasons, {
          exploratory: true,
          prefix: cmp.label || 'Keşif amaçlı alt küme değerlendirmesi',
          formalNote: `Özgün resmi deney kararı: ${fv.verdict || '—'}`,
        });
      } else {
        const verdictCode = fv.verdict || (cmp.verdict && cmp.verdict.verdict);
        const reasons = (fv.reasons && fv.reasons.length) ? fv.reasons : (cmp.verdict && cmp.verdict.reasons);
        setVerdict(verdictCode, reasons);
      }

      const armA = rv.arms.A || {};
      const armB = rv.arms.B || {};
      summaryCards(armA.summary, armB.summary, rv.availability, isFiltered);
      deltaBar(cmp.delta, cmp.label, isFiltered);
      wfBars(cmp.walkforward, cmp.wf_positive_frac);
      equityChart([
        { title: isFiltered ? `A (kontrol) · ${sel.label}` : 'A (kontrol)', color: '#60a5fa', points: armA.equity || [] },
        { title: isFiltered ? `B (aday) · ${sel.label}` : 'B (aday)', color: '#34d399', points: armB.equity || [] },
      ]);
      $('btlab-break-symbol').innerHTML = breakdownTable('Sembol', armA.summary.net.by_symbol, armB.summary.net.by_symbol);
      $('btlab-break-year').innerHTML = breakdownTable('Yıl', armA.summary.net.by_year, armB.summary.net.by_year);
      const covNote = isFiltered && rv.availability && rv.availability.blocked_symbol_coverage && rv.availability.blocked_symbol_coverage !== 'complete'
        ? 'Sembolsüz eski engelleme kayıtları alt küme sayımına dahil değil' : '';
      $('btlab-blocked').innerHTML = blockedTable(armA.summary.blocked_counts, armB.summary.blocked_counts, covNote);
    } else {
      const src = rv.source || {};
      const armA = rv.arms.A || {};
      const runMeta = rvState.meta || {};
      st.shown = { kind: 'run', runId: src.run_id, runIds: [src.run_id] };
      if (window.AppRouter && src.run_id) window.AppRouter.update({ btlab: { kind: 'run', id: Number(src.run_id) } });
      if ($('btlab-run-select')) $('btlab-run-select').value = String(src.run_id);
      const cadText = runMeta.cadence_min != null ? ` · ${runMeta.cadence_min === 0 ? 'hızlı' : runMeta.cadence_min + ' dk'}` : '';
      const commitText = runMeta.git_commit ? ` · ${String(runMeta.git_commit).slice(0, 8)}` : '';
      $('btlab-result-title').textContent = `· koşu #${src.run_id} ${src.experiment || ''}/${src.arm || 'A'} · ${src.start || '—'} → ${src.end || '—'}${cadText}${commitText}`;
      setVerdict(null, null);
      summaryCards(armA.summary, null, rv.availability, isFiltered);
      deltaBar(null);
      wfBars(null);
      equityChart([
        { title: isFiltered ? `${src.experiment || ''}/${src.arm || 'A'} · ${sel.label}` : `${src.experiment || ''}/${src.arm || 'A'}`, color: '#60a5fa', points: armA.equity || [] },
      ]);
      $('btlab-break-symbol').innerHTML = breakdownTable('Sembol', armA.summary.net.by_symbol);
      $('btlab-break-year').innerHTML = breakdownTable('Yıl', armA.summary.net.by_year);
      const covNote = isFiltered && rv.availability && rv.availability.blocked_symbol_coverage && rv.availability.blocked_symbol_coverage !== 'complete'
        ? 'Sembolsüz eski engelleme kayıtları alt küme sayımına dahil değil' : '';
      $('btlab-blocked').innerHTML = blockedTable(armA.summary.blocked_counts, null, covNote);
    }

    const scopeEl = $('btlab-result-scope');
    if (scopeEl) {
      scopeEl.textContent = isFiltered
        ? `${sel.label} · Kayıtlı koşunun seçili parite sonuçları. Bağımsız yeniden backtest değildir; diğer pariteler çıkarılarak yeniden emir simülasyonu yapılmaz.`
        : 'Tümü · Kayıtlı koşunun tüm parite sonuçları.';
    }

    const warnEl = $('btlab-result-warnings');
    if (warnEl) {
      const ws = rv.warnings || [];
      if (ws.length) {
        warnEl.innerHTML = ws.map((w) => `<div>• ${esc(w)}</div>`).join('');
        warnEl.classList.remove('hidden');
      } else {
        warnEl.innerHTML = '';
        warnEl.classList.add('hidden');
      }
    }

    renderSymbolControls();
    renderReplayFromResultView();
    if (window.BtHourly) {   // saatlik kart: aynı kayıt + aynı parite seçimi (filtre yoksa Tümü)
      const hk = rv.kind === 'experiment' ? 'experiment' : 'run';
      const hid = rv.kind === 'experiment' ? (rv.source || {}).experiment : (rv.source || {}).run_id;
      if (hid !== undefined && hid !== null) BtHourly.load(hk, hid, isFiltered ? selected : null);
    }
  }

  async function btLabApplyResultFilter() {
    const rvState = st.resultView;
    if (!rvState || !rvState.draftSymbols || !rvState.draftSymbols.length) return;
    const draft = orderSymbols(rvState.draftSymbols, rvState.availableSymbols);
    const cacheKey = canonicalSymbolsKey(draft, rvState.availableSymbols);
    const sourceKey = rvState.sourceKey;
    const expectedKind = rvState.kind === 'run' ? 'run' : 'experiment';
    const expectedId = rvState.kind === 'run' ? rvState.runId : rvState.code;

    if (rvState.cache.has(cacheKey)) {
      resultGate.begin(`${sourceKey}:${cacheKey}`);
      commitResultView(rvState.cache.get(cacheKey));
      return;
    }

    const ticket = resultGate.begin(`${sourceKey}:${cacheKey}`);
    renderSymbolControls({ loading: true });
    try {
      const opts = ticket.signal ? { signal: ticket.signal } : undefined;
      const url = buildResultViewUrl(rvState.kind, expectedId, draft, rvState.availableSymbols);
      const rv = await api(url, opts);
      if (!resultGate.current(ticket)) return;
      if (!st.resultView || st.resultView.sourceKey !== sourceKey) return;
      if (!isValidResultView(rv, expectedKind, expectedId)) {
        throw new Error('Geçersiz result-view yanıtı');
      }
      if (rvState.cache.size >= 16) {
        const firstKey = rvState.cache.keys().next().value;
        rvState.cache.delete(firstKey);
      }
      rvState.cache.set(cacheKey, rv);
      commitResultView(rv);
    } catch (e) {
      if (e && e.name === 'AbortError') return;
      if (!resultGate.current(ticket)) return;
      renderSymbolControls({ preserveMsg: true });
      const msgEl = $('btlab-result-filter-msg');
      if (msgEl) msgEl.textContent = `Filtre uygulanamadı: ${e && e.message ? e.message : 'hata'}`;
    }
  }

  function beginResultLoad(key) {
    const ticket = resultGate.begin(key);
    renderSymbolControls({ loading: true });
    const scope = $('btlab-result-scope');
    if (scope) scope.textContent = 'Sonuç yükleniyor…';
    return ticket;
  }

  function failResultLoad(ticket, message) {
    if (!resultGate.current(ticket)) return;
    st.shown = null;
    st.resultView = null;
    clearReplayPanel('—');
    if (st.eqChart) { st.eqChart.remove(); st.eqChart = null; }
    const el = $('btlab-equity');
    if (el) el.innerHTML = '';
    const testInfo = $('btlab-test-info');
    if (testInfo) testInfo.innerHTML = '';
    const cards = $('btlab-cards');
    if (cards) cards.innerHTML = '';
    const delta = $('btlab-delta-bar');
    if (delta) delta.innerHTML = '';
    const wf = $('btlab-wf');
    if (wf) wf.innerHTML = '';
    const bs = $('btlab-break-symbol');
    if (bs) bs.innerHTML = '';
    const by = $('btlab-break-year');
    if (by) by.innerHTML = '';
    const bl = $('btlab-blocked');
    if (bl) bl.innerHTML = '';
    if (window.BtHourly) BtHourly.clear('');
    const tb = $('btlab-trades-body');
    if (tb) tb.innerHTML = '<tr><td class="p-2 text-gray-500">İşlem yok</td></tr>';
    const warn = $('btlab-result-warnings');
    if (warn) { warn.innerHTML = ''; warn.classList.add('hidden'); }
    renderSymbolControls();
    renderReplayArmButtons();
    const scope = $('btlab-result-scope');
    if (scope) scope.textContent = message;
    const reasons = $('btlab-reasons');
    if (reasons) reasons.textContent = message;
  }

  async function btLabShowRun(rid) {
    rid = Number(rid);
    const sourceKey = `run:${rid}`;
    const ticket = beginResultLoad(sourceKey);
    try {
      const opts = ticket.signal ? { signal: ticket.signal } : undefined;
      const [rv, runMeta] = await Promise.all([
        api(`/api/v1/bt/runs/${rid}/result-view`, opts),
        api(`/api/v1/bt/runs/${rid}`, opts).catch(() => null),
      ]);
      if (!resultGate.current(ticket)) return;
      if (!isValidResultView(rv, 'run', rid)) {
        throw new Error('Geçersiz result-view yanıtı');
      }
      const cache = new Map();
      cache.set('__ALL__', rv);
      st.resultView = {
        kind: 'run',
        runId: rid,
        code: null,
        sourceKey,
        meta: runMeta && runMeta.spec ? { cadence_min: runMeta.spec.cadence_min, git_commit: runMeta.git_commit } : {},
        availableSymbols: [...(rv.selection.available_symbols || [])],
        appliedSymbols: [...(rv.selection.selected_symbols || [])],
        draftSymbols: [...(rv.selection.selected_symbols || [])],
        view: rv,
        replayArm: 'A',
        cache,
      };
      clearReplayPanel('—');
      commitResultView(rv);
    } catch (e) {
      if (e && e.name === 'AbortError') return;
      failResultLoad(ticket, `Koşu yüklenemedi: ${e && e.message ? e.message : 'hata'}`);
    }
  }

  async function btLabShowExperiment(code) {
    const codeUp = String(code || '').toUpperCase();
    const sourceKey = `exp:${codeUp}`;
    const ticket = beginResultLoad(sourceKey);
    try {
      const opts = ticket.signal ? { signal: ticket.signal } : undefined;
      const [rv, exMeta] = await Promise.all([
        api(`/api/v1/bt/experiments/${encodeURIComponent(codeUp)}/result-view`, opts),
        api(`/api/v1/bt/experiments/${encodeURIComponent(codeUp)}`, opts).catch(() => null),
      ]);
      if (!resultGate.current(ticket)) return;
      if (!isValidResultView(rv, 'experiment', codeUp)) {
        throw new Error('Geçersiz result-view yanıtı');
      }
      const listed = (st.experiments || []).find((e) => String(e.experiment || '').toUpperCase() === codeUp);
      const title = (exMeta && exMeta.title) || (listed && listed.title) || '';
      const cache = new Map();
      cache.set('__ALL__', rv);
      st.resultView = {
        kind: 'exp',
        runId: rv.source.run_a_id,
        code: codeUp,
        sourceKey,
        meta: { title },
        availableSymbols: [...(rv.selection.available_symbols || [])],
        appliedSymbols: [...(rv.selection.selected_symbols || [])],
        draftSymbols: [...(rv.selection.selected_symbols || [])],
        view: rv,
        replayArm: 'A',
        cache,
      };
      clearReplayPanel('—');
      commitResultView(rv);
    } catch (e) {
      if (e && e.name === 'AbortError') return;
      failResultLoad(ticket, `Deney yüklenemedi: ${e && e.message ? e.message : 'hata'}`);
    }
  }

  // ------------------------------------------------------------------ 5. tekrar oynatma
  function renderTrades(primary, other, otherArmLabel) {
    const keyOf = (t) => `${t.symbol}|${t.direction}|${(t.entry_time || '').slice(0, 16)}`;
    const inOther = other ? new Set(other.map(keyOf)) : null;
    const list = (primary || []).slice(-400).reverse();
    const rows = list.map((t, i) => {
      let note = '';
      if (inOther && !inOther.has(keyOf(t))) {
        note = `<span class="text-amber-300">${esc(otherArmLabel || 'B')}'de yok</span>`;
      }
      const r = t.r_net;
      return `<tr class="border-b border-gray-900 hover:bg-dark-800 cursor-pointer" data-i="${i}">` +
        `<td class="p-1 font-num text-gray-400">${tsi(t.entry_time)}</td><td class="p-1">${esc(t.symbol)}</td>` +
        `<td class="p-1 ${t.direction === 'BUY' ? 'text-emerald-400' : 'text-rose-400'}">${esc(t.direction)}</td>` +
        `<td class="p-1 text-right font-num ${tone(r)}">${r == null ? 'açık' : fmt(r, 2)}</td><td class="p-1">${note}</td></tr>`;
    });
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
    const runId = t.run_id != null ? Number(t.run_id) : (st.shown && st.shown.runId ? Number(st.shown.runId) : null);
    const et = new Date(t.entry_time), xt = t.exit_time ? new Date(t.exit_time) : new Date(et.getTime() + 6 * 3600e3);
    const hold = (xt - et) / 3600e3;
    const tf = hold < 3 ? 5 : hold < 24 ? 15 : 60;
    const from = new Date(et.getTime() - (tf === 60 ? 48 : tf === 15 ? 12 : 4) * 3600e3);
    const to = new Date(Math.min(xt.getTime() + (tf === 60 ? 12 : 3) * 3600e3, from.getTime() + 13.9 * 86400e3));
    const key = JSON.stringify([runId, t.id, t.symbol, t.entry_time, Boolean(st.replayShowContext)]);
    const ticket = replayGate.begin(key);
    const valid = () => {
      if (!replayGate.current(ticket) || !st.shown) return false;
      if (runId && Array.isArray(st.shown.runIds) && !st.shown.runIds.includes(runId)) return false;
      if (st.resultView && Array.isArray(st.resultView.appliedSymbols) && !st.resultView.appliedSymbols.includes(String(t.symbol || '').trim().toUpperCase())) return false;
      return true;
    };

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

  Object.assign(window, { loadBtLab, btLabOnProgress, btLabSubmit, btLabBaseRun, btLabShowRun, btLabShowExperiment, btLabHoldout, btLabToggleFlag, btLabToggleReplayContext, btLabReplayTrade: replay, btLabToggleResultSymbol, btLabSelectAllSymbols, btLabClearSymbols, btLabApplyResultFilter, btLabSetReplayArm });
})();
