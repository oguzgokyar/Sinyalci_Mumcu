// ui/signals/signals_bt_panel.js — Sinyaller > Backtest (Sweep+CHoCH) modüler panel & doğruluk denetimi
(function () {
  const S = () => window.SignalsState;
  const tradesGate = window.ViewRuntime.latest();
  let runsPromise = null;
  let runsLoadedAt = 0;
  function btKey() {
    const st = S(), bt = st.bt;
    return JSON.stringify([st.sidebarTab, bt.runId, bt.outcome, st.symbolFilter, bt.sortBy, bt.offset, bt.limit]);
  }


  function dirBadge(dir) {
    const u = String(dir || '').toUpperCase();
    const buy = u.includes('BUY') || u.includes('BULL');
    return buy
      ? '<span class="text-[10px] font-black px-1.5 py-0.5 rounded bg-emerald-950 text-emerald-400 border border-emerald-800">BUY</span>'
      : '<span class="text-[10px] font-black px-1.5 py-0.5 rounded bg-red-950 text-red-400 border border-red-800">SELL</span>';
  }

  function cardBaseClass(active) {
    return active
      ? 'cursor-pointer rounded-md p-2.5 border border-l-4 border-l-blue-500 bg-dark-800/90 border-gray-700 shadow-md ring-1 ring-blue-500/30 transition shrink-0 w-60 lg:w-auto'
      : 'cursor-pointer rounded-md p-2.5 border border-l-4 border-l-transparent bg-dark-950/75 hover:bg-dark-800/50 border-gray-800/70 hover:border-gray-700 transition shrink-0 w-60 lg:w-auto';
  }

  function fmtR(r) {
    if (r === null || r === undefined || Number.isNaN(Number(r))) return 'Açık';
    const n = Number(r);
    return `${n > 0 ? '+' : ''}${n.toFixed(2)}R`;
  }

  function renderControls() {
    const st = S();
    const bt = st.bt;
    const runSel = document.getElementById('sig-bt-run-select');
    const summaryEl = document.getElementById('sig-bt-run-summary');
    const outSel = document.getElementById('sig-bt-outcome-filter');
    const sortSel = document.getElementById('sig-bt-sort');

    if (runSel) {
      if (!bt.runs.length) {
        runSel.innerHTML = '<option value="">Sweep+CHoCH koşusu yok</option>';
      } else {
        runSel.innerHTML = bt.runs.map((r) => {
          const lock = r.holdout_locked ? '🔒 ' : '';
          const wr = r.metrics.win_rate != null ? `%${r.metrics.win_rate}` : '-';
          const expR = r.metrics.expectancy_r != null
            ? `${r.metrics.expectancy_r >= 0 ? '+' : ''}${Number(r.metrics.expectancy_r).toFixed(3)}R`
            : '-';
          return `<option value="${r.id}">${lock}#${r.id} ${st.esc(r.experiment)}/${st.esc(r.arm)} · n=${r.metrics.n} · ${wr} · ${expR}</option>`;
        }).join('');
        if (bt.runId) runSel.value = String(bt.runId);
      }
    }

    if (outSel) outSel.value = bt.outcome;
    if (sortSel) sortSel.value = bt.sortBy;

    const feed = bt.feed;
    if (summaryEl && feed && feed.run) {
      const r = feed.run;
      const c = feed.counts || {};
      const m = r.metrics || {};
      const cfg = r.cfg || {};
      const lockBadge = r.holdout_locked
        ? '<span class="px-1.5 py-0.5 rounded bg-amber-950/80 text-amber-300 border border-amber-700/80 font-bold">🔒 Kilitli Dönem</span>'
        : '<span class="px-1.5 py-0.5 rounded bg-emerald-950/60 text-emerald-300 border border-emerald-800/80 font-semibold">OOS</span>';
      summaryEl.innerHTML = `
        <div class="flex flex-wrap items-center justify-between gap-1 text-[10px]">
          ${lockBadge}
          <span class="text-gray-400 font-num">${st.esc(r.start || '')} → ${st.esc(r.end || '')}</span>
        </div>
        <div class="flex flex-wrap items-center justify-between gap-1 text-[10px] font-num text-gray-300 pt-1">
          <span>R: ${cfg.r_min_atr ?? '-'}–${cfg.r_max_atr ?? '-'} ATR (${st.esc(cfg.entry_mode || '-')})</span>
          <span class="${Number(m.total_r || 0) >= 0 ? 'text-emerald-400' : 'text-red-400'} font-bold">${m.total_r != null ? (m.total_r >= 0 ? '+' : '') + Number(m.total_r).toFixed(2) + 'R' : '-'}</span>
        </div>
        <div class="grid grid-cols-3 gap-1 pt-1 text-[10px] font-num text-center">
          <span class="bg-dark-900 border border-gray-800 rounded py-0.5 text-emerald-400 font-bold">Kâr ${c.win ?? 0}</span>
          <span class="bg-dark-900 border border-gray-800 rounded py-0.5 text-red-400 font-bold">Zarar ${c.loss ?? 0}</span>
          <span class="bg-dark-900 border border-gray-800 rounded py-0.5 text-gray-300">Açık ${c.open ?? 0}</span>
        </div>`;
    }
  }

  function renderSidebarList() {
    const st = S();
    const bt = st.bt;
    const listEl = document.getElementById('sig-list-container');
    if (!listEl) return;

    renderControls();

    const feed = bt.feed;
    if (!feed) {
      listEl.innerHTML = '<div class="text-xs text-gray-500 text-center py-6">Backtest işlemleri yükleniyor...</div>';
      return;
    }

    const trades = feed.trades || [];
    if (!trades.length) {
      listEl.innerHTML = '<div class="text-xs text-gray-500 bg-dark-950 border border-gray-800 rounded p-4 text-center">Bu filtrede backtest işlemi bulunamadı.</div>';
      return;
    }

    const sel = st.selected;
    const cards = trades.map((t) => {
      const active = sel && sel.kind === 'bt_trade'
        && Number(sel.runId) === Number(t.run_id) && Number(sel.tradeId) === Number(t.trade_id);
      const isWin = t.outcome === 'win';
      const isOpen = t.outcome === 'open';
      const badge = isOpen
        ? '<span class="text-[9px] font-bold px-1.5 py-0.5 rounded bg-amber-950 text-amber-300 border border-amber-800">AÇIK</span>'
        : `<span class="text-[9px] font-bold px-1.5 py-0.5 rounded border ${isWin ? 'bg-emerald-950 text-emerald-300 border-emerald-800' : 'bg-red-950 text-red-300 border-red-800'}">${st.esc(t.exit_reason || 'KAPALI')}</span>`;
      const rCls = isOpen ? 'text-amber-300' : (isWin ? 'text-emerald-400' : 'text-red-400');
      const pnlStr = t.pnl != null ? st.fmtUsd(t.pnl) : 'Açık';
      return `
        <div data-sig-item="bt_trade" data-run-id="${t.run_id}" data-trade-id="${t.trade_id}"
             onclick="SignalsPage.selectBtTrade(${t.run_id}, ${t.trade_id}, '${st.esc(t.symbol)}')"
             class="${cardBaseClass(active)}">
          <div class="flex items-center justify-between gap-1.5">
            <div class="flex items-center gap-1.5">
              <span class="font-black text-sm text-white font-num">${st.esc(t.symbol)}</span>
              ${dirBadge(t.direction)}
            </div>
            ${badge}
          </div>
          <div class="flex items-center justify-between text-[11px] mt-1 font-num">
            <span class="text-gray-400">${pnlStr}</span>
            <span class="font-bold ${rCls}">${fmtR(t.r_net)}</span>
          </div>
          <div class="flex items-center justify-between text-[10px] text-gray-500 mt-1 font-num">
            <span>${st.fmtTsi(t.entry_time)}</span>
            <span>${st.esc(t.signal_uid || ('#' + t.trade_id))}</span>
          </div>
        </div>`;
    }).join('');

    const total = feed.filtered_total || 0;
    const shownFrom = bt.offset + 1;
    const shownTo = Math.min(total, bt.offset + trades.length);
    const hasPrev = bt.offset > 0;
    const hasNext = bt.offset + trades.length < total;
    const pager = total > bt.limit
      ? `<div class="flex items-center justify-between gap-1 pt-1 text-[10px] font-num shrink-0 w-60 lg:w-auto">
           <button type="button" ${hasPrev ? '' : 'disabled'} onclick="SignalsBtPanel.page(-1)" class="px-2 py-1 rounded border border-gray-800 bg-dark-950 text-gray-300 disabled:opacity-40">← Önceki</button>
           <span class="text-gray-400">${shownFrom}-${shownTo} / ${total}</span>
           <button type="button" ${hasNext ? '' : 'disabled'} onclick="SignalsBtPanel.page(1)" class="px-2 py-1 rounded border border-gray-800 bg-dark-950 text-gray-300 disabled:opacity-40">Sonraki →</button>
         </div>`
      : '';

    listEl.innerHTML = cards + pager;
  }

  function renderAuditHtml(d) {
    const a = d && d.audit;
    if (!a) return '';
    const st = S();
    const sym = d.symbol;
    const okPill = (ok, yes, no) => ok
      ? `<span class="text-emerald-400 font-bold">✓ ${st.esc(yes)}</span>`
      : `<span class="text-red-400 font-bold">✗ ${st.esc(no)}</span>`;

    const exitBadge = a.exit_m1_status === 'GAP_FILL'
      ? `✓ Açılış Gap (${st.esc(a.exit_m1_detail)})`
      : (a.exit_m1_ok ? `✓ ${st.esc(a.exit_m1_detail)}` : `✗ ${st.esc(a.exit_m1_detail)}`);
    const flipR = a.r_flip_sim != null
      ? `${Number(a.r_flip_sim) >= 0 ? '+' : ''}${Number(a.r_flip_sim).toFixed(2)}R`
      : '--';

    return `
      <div id="sig-bt-audit-box" class="bg-dark-950 border ${a.all_ok ? 'border-emerald-800/70' : 'border-red-800/80'} rounded p-2.5 space-y-1.5 text-[11px] font-num">
        <div class="flex items-center justify-between border-b border-gray-800/80 pb-1">
          <span class="font-bold text-gray-200 uppercase text-[10px] tracking-wider">Backtest Doğruluk Denetimi</span>
          ${okPill(a.all_ok, '%100 Doğrulandı', 'Sapma Tespit Edildi')}
        </div>
        <div class="grid grid-cols-1 sm:grid-cols-2 gap-1 text-[10px]">
          <div class="flex justify-between gap-2"><span class="text-gray-400">Lookahead=0 Kurulum:</span>${okPill(a.setup_ok, 'Eşleşti', a.setup_code)}</div>
          <div class="flex justify-between gap-2"><span class="text-gray-400">Yapısal SL &amp; 1:2R:</span>${okPill(a.sl_ok && a.rr_ok, `1:${a.rr_actual ?? 2}R`, `Sapma (${a.rr_actual ?? '-'}R)`)}</div>
          <div class="flex justify-between gap-2"><span class="text-gray-400">M1 Giriş Fiyatı:</span>${okPill(a.entry_m1_ok, a.entry_m1_price != null ? st.fmtPrice(a.entry_m1_price, sym) : 'OK', 'Uyuşmuyor')}</div>
          <div class="flex justify-between gap-2"><span class="text-gray-400">M1 Çıkış Teması:</span><span class="${a.exit_m1_ok ? 'text-emerald-400' : 'text-red-400'} font-bold truncate" title="${st.esc(a.exit_m1_detail)}">${exitBadge}</span></div>
        </div>
        <div class="flex flex-wrap items-center justify-between gap-2 pt-1 border-t border-gray-800/70 text-[10px] text-gray-300">
          <span>Brüt → Net: <b>${a.r_gross != null ? fmtR(a.r_gross) : '--'}</b> → <b>${a.r_net != null ? fmtR(a.r_net) : '--'}</b> (Spread: ${a.spread_cost_r != null ? a.spread_cost_r + 'R' : '--'})</span>
          <span>Ters Yön: <b class="${Number(a.r_flip_sim || 0) >= 0 ? 'text-emerald-400' : 'text-red-400'}">${flipR}</b></span>
        </div>
      </div>`;
  }

  async function ensureRunsLoaded() {
    const st = S();
    if (runsLoadedAt && Date.now() - runsLoadedAt < 60000) return st.bt.runs;
    if (runsPromise) return runsPromise;
    runsPromise = (async () => {
      const res = await st.apiJson('/api/v1/signals-view/bt/runs');
      st.bt.runs = res.runs || [];
      const el = document.getElementById('sig-bt-count');
      if (el) el.innerText = st.bt.runs.length;
      if (!st.bt.runId && st.bt.runs.length) {
        st.bt.runId = (st.bt.runs.find(r => !r.holdout_locked && r.experiment === 'E19' && r.arm === 'A')
          || st.bt.runs[0]).id;
      }
      runsLoadedAt = Date.now();
      return st.bt.runs;
    })();
    try { return await runsPromise; }
    finally { runsPromise = null; }
  }


  async function loadRunTrades(autoSelect = false) {
    const st = S(), bt = st.bt;
    if (st.sidebarTab !== 'backtest') return;
    const startingKey = btKey();
    const ticket = tradesGate.begin(startingKey);
    const selectionAtStart = JSON.stringify(st.selected);
    let key = startingKey;
    const valid = () => tradesGate.current(ticket) && st.sidebarTab === 'backtest' && btKey() === key;
    try {
      await ensureRunsLoaded();
      // İlk koşu listesi varsayılan runId atayabilir; diğer filtreler değişmişse devam etme.
      const before = JSON.parse(startingKey), after = JSON.parse(btKey());
      const assignedDefault = before[1] == null;
      if (assignedDefault) before[1] = after[1];
      if (!tradesGate.current(ticket) || st.sidebarTab !== 'backtest'
          || JSON.stringify(before) !== JSON.stringify(after)) return;
      key = btKey();
      if (!bt.runId) {
        bt.feed = null;
        renderSidebarList();
        return;
      }
      const qs = new URLSearchParams({ outcome: bt.outcome, symbol: st.symbolFilter,
        sort_by: bt.sortBy, offset: String(bt.offset), limit: String(bt.limit) });
      const data = await st.apiJson(`/api/v1/signals-view/bt/runs/${bt.runId}/trades?${qs.toString()}`,
        { signal: ticket.signal });
      if (!valid()) return;
      bt.feed = data;
      renderSidebarList();
      if (autoSelect && JSON.stringify(st.selected) === selectionAtStart && data.trades?.length) {
        const first = data.trades[0];
        window.SignalsPage.selectBtTrade(first.run_id, first.trade_id, first.symbol);
      }
    } catch (e) {
      if (!valid() || e.name === 'AbortError') return;
      const el = document.getElementById('sig-list-container');
      if (el) el.innerHTML = `<div class="text-xs text-red-400 p-3">Backtest yüklenemedi: ${st.esc(e.message)}</div>`;
    }
  }


  function setRun(runId) {
    const bt = S().bt;
    bt.runId = Number(runId) || null;
    bt.offset = 0;
    loadRunTrades(true);
  }

  function setOutcome(outcome) {
    const bt = S().bt;
    bt.outcome = outcome || 'all';
    bt.offset = 0;
    loadRunTrades(true);
  }

  function setSort(sortBy) {
    const bt = S().bt;
    bt.sortBy = sortBy || 'newest';
    bt.offset = 0;
    loadRunTrades(true);
  }

  function page(delta) {
    const bt = S().bt;
    bt.offset = Math.max(0, bt.offset + delta * bt.limit);
    loadRunTrades(true);
  }

  window.SignalsBtPanel = {
    invalidate: () => tradesGate.invalidate(),
    ensureRunsLoaded,
    loadRunTrades,
    renderSidebarList,
    renderAuditHtml,
    setRun,
    setOutcome,
    setSort,
    page,
  };
})();
