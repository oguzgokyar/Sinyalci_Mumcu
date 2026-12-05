// ui/signals/signals_sidebar.js — Sol Sidebar: Canlı (Açık Emirler, Aktif Sinyaller, Canlı Radar) ve Geçmiş
(function () {
  const S = () => window.SignalsState;

  function itemKey(it) {
    if (!it) return '';
    if (it.kind === 'bt_trade') return `bt:${it.runId ?? it.run_id}:${it.tradeId ?? it.trade_id}`;
    if (it.kind === 'open_order') return `trade:${it.tradeId ?? it.trade_id}`;
    if (it.kind === 'live_radar') return `radar:${it.symbol}`;
    return `sig:${it.signalId ?? it.signal_id}`;
  }


  function isSelected(it) {
    const sel = S().selected;
    if (!sel || !it) return false;
    return itemKey(sel) === itemKey(it);
  }

  function cardBaseClass(active) {
    return active
      ? 'cursor-pointer rounded-md p-2.5 border border-l-4 border-l-blue-500 bg-dark-800/90 border-gray-700 shadow-md ring-1 ring-blue-500/30 transition shrink-0 w-60 lg:w-auto'
      : 'cursor-pointer rounded-md p-2.5 border border-l-4 border-l-transparent bg-dark-950/75 hover:bg-dark-800/50 border-gray-800/70 hover:border-gray-700 transition shrink-0 w-60 lg:w-auto';
  }

  function dirBadge(dir) {
    const buy = String(dir || '').toUpperCase().includes('BUY') || String(dir || '').toUpperCase().includes('BULL');
    return buy
      ? '<span class="text-[10px] font-black px-1.5 py-0.5 rounded bg-emerald-950 text-emerald-400 border border-emerald-800">BUY</span>'
      : '<span class="text-[10px] font-black px-1.5 py-0.5 rounded bg-red-950 text-red-400 border border-red-800">SELL</span>';
  }

  function renderOpenOrderCard(o) {
    const st = S();
    const active = isSelected(o);
    const pnl = Number(o.pnl || 0);
    const pnlCls = pnl >= 0 ? 'text-emerald-400' : 'text-red-400';
    const strat = o.strategy_core === 'sweep_reversal' ? 'Sweep+CHoCH' : 'Legacy OB';
    return `
      <div data-sig-item="open_order" data-trade-id="${o.trade_id}" data-signal-id="${o.signal_id || ''}" data-symbol="${st.esc(o.symbol)}"
           onclick="SignalsPage.selectOpenOrder(${o.trade_id}, ${o.signal_id || 'null'}, '${st.esc(o.symbol)}')"
           class="${cardBaseClass(active)}">
        <div class="flex items-center justify-between gap-1.5">
          <div class="flex items-center gap-1.5">
            <span class="font-black text-sm text-white font-num">${st.esc(o.symbol)}</span>
            ${dirBadge(o.direction)}
          </div>
          <span class="text-[9px] font-bold px-1.5 py-0.5 rounded bg-amber-950 text-amber-300 border border-amber-800">AÇIK EMİR</span>
        </div>
        <div class="flex items-center justify-between text-[11px] mt-1 font-num">
          <span class="text-gray-400">${strat} · ${o.lot_size} lot</span>
          <span class="font-bold ${pnlCls}">${st.fmtUsd(pnl)} (${o.r_live >= 0 ? '+' : ''}${o.r_live}R)</span>
        </div>
        <div class="flex items-center justify-between text-[10px] text-gray-500 mt-1 font-num">
          <span>${st.fmtTsi(o.created_at)}</span>
          <span>${o.holding_minutes || 0} dk açık</span>
        </div>
      </div>`;
  }

  function renderActiveSignalCard(a) {
    const st = S();
    const active = isSelected(a);
    const strat = a.strategy_core === 'sweep_reversal' ? 'Sweep+CHoCH' : 'Legacy OB';
    const rem = a.expires_at ? st.fmtRemaining((new Date(a.expires_at).getTime() - Date.now()) / 1000) : '--';
    return `
      <div data-sig-item="active_signal" data-signal-id="${a.signal_id}" data-symbol="${st.esc(a.symbol)}"
           onclick="SignalsPage.selectSignal(${a.signal_id}, '${st.esc(a.symbol)}')"
           class="${cardBaseClass(active)}">
        <div class="flex items-center justify-between gap-1.5">
          <div class="flex items-center gap-1.5">
            <span class="font-black text-sm text-white font-num">${st.esc(a.symbol)}</span>
            ${dirBadge(a.direction)}
          </div>
          <span class="text-[9px] font-bold px-1.5 py-0.5 rounded bg-blue-950 text-blue-300 border border-blue-800">AKTİF</span>
        </div>
        <div class="flex items-center justify-between text-[11px] mt-1 font-num">
          <span class="text-gray-400">${strat}</span>
          <span class="font-bold text-blue-300">${a.score}/100</span>
        </div>
        <div class="flex items-center justify-between text-[10px] text-gray-500 mt-1 font-num">
          <span>${st.fmtTsi(a.created_at)}</span>
          <span class="text-amber-400">⏳ ${rem}</span>
        </div>
      </div>`;
  }

  function renderRadarCard(r) {
    const st = S();
    const active = isSelected(r);
    const hasSetup = r.setup === 'BUY' || r.setup === 'SELL';
    const statusBadge = r.has_open_position
      ? '<span class="text-[9px] font-bold px-1.5 py-0.5 rounded bg-amber-950 text-amber-300 border border-amber-800">İŞLEMDE</span>'
      : (hasSetup
        ? dirBadge(r.setup)
        : '<span class="text-[9px] px-1.5 py-0.5 rounded bg-gray-800 text-gray-400 border border-gray-700">İZLEMEDE</span>');
    return `
      <div data-sig-item="live_radar" data-symbol="${st.esc(r.symbol)}"
           onclick="SignalsPage.selectRadar('${st.esc(r.symbol)}')"
           class="${cardBaseClass(active)}">
        <div class="flex items-center justify-between gap-1.5">
          <span class="font-black text-sm text-white font-num">${st.esc(r.symbol)}</span>
          ${statusBadge}
        </div>
        <div class="flex items-center justify-between text-[11px] mt-1 font-num">
          <span class="text-cyan-300 font-bold">${r.price ? st.fmtPrice(r.price, r.symbol) : '--'}</span>
          <span class="${r.score >= 75 ? 'text-emerald-400' : 'text-gray-400'} font-bold">${r.score}/100</span>
        </div>
        <div class="text-[10px] text-gray-500 mt-1 truncate">${st.esc(r.reason)}</div>
      </div>`;
  }

  function renderHistoryCard(h) {
    const st = S();
    const active = isSelected(h);
    const tr = h.trade;
    let badge = '<span class="text-[9px] font-bold px-1.5 py-0.5 rounded bg-gray-800 text-gray-300 border border-gray-700">KAPALI</span>';
    let rightMeta = `${h.score}/100`;
    let rightCls = 'text-gray-400';

    if (tr) {
      const win = Number(tr.pnl || 0) >= 0;
      badge = `<span class="text-[9px] font-bold px-1.5 py-0.5 rounded ${win ? 'bg-emerald-950 text-emerald-300 border-emerald-800' : 'bg-red-950 text-red-300 border-red-800'} border">${st.esc(tr.exit_reason || 'KAPANDI')}</span>`;
      rightMeta = `${st.fmtUsd(tr.pnl)}${tr.r_multiple != null ? ' (' + (tr.r_multiple >= 0 ? '+' : '') + tr.r_multiple + 'R)' : ''}`;
      rightCls = win ? 'text-emerald-400' : 'text-red-400';
    } else if (h.status === 'EXPIRED') {
      badge = '<span class="text-[9px] font-bold px-1.5 py-0.5 rounded bg-amber-950 text-amber-300 border border-amber-800">DÜŞTÜ</span>';
      rightMeta = h.invalidation_label || 'Süre doldu';
    } else if (h.status === 'CANCELLED') {
      badge = '<span class="text-[9px] font-bold px-1.5 py-0.5 rounded bg-gray-900 text-gray-400 border border-gray-700">İPTAL</span>';
    }

    const strat = h.strategy_core === 'sweep_reversal' ? 'Sweep+CHoCH' : 'Legacy OB';
    const lotLabel = tr && tr.lot_size != null ? ` · ${Number(tr.lot_size).toFixed(2)} lot` : '';
    return `
      <div data-sig-item="history_signal" data-signal-id="${h.signal_id}" data-symbol="${st.esc(h.symbol)}"
           onclick="SignalsPage.selectSignal(${h.signal_id}, '${st.esc(h.symbol)}')"
           class="${cardBaseClass(active)}">
        <div class="flex items-center justify-between gap-1.5">
          <div class="flex items-center gap-1.5">
            <span class="font-black text-sm text-white font-num">${st.esc(h.symbol)}</span>
            ${dirBadge(h.direction)}
          </div>
          ${badge}
        </div>
        <div class="flex items-center justify-between text-[11px] mt-1 font-num">
          <span class="${h.strategy_core === 'sweep_reversal' ? 'text-blue-300 font-semibold' : 'text-gray-500'}">${strat}${lotLabel}</span>
          <span class="font-bold ${rightCls}">${st.esc(rightMeta)}</span>
        </div>
        <div class="flex items-center justify-between text-[10px] text-gray-500 mt-1 font-num">
          <span>${st.fmtTsi(h.created_at)}</span>
          <span>${st.esc(h.signal_uid || '')}</span>
        </div>
      </div>`;
  }

  function render() {
    const st = S();
    const feed = st.feed;
    const listEl = document.getElementById('sig-list-container');
    if (!listEl) return;

    const tabLive = document.getElementById('sig-tab-live');
    const tabHist = document.getElementById('sig-tab-history');
    const tabBt = document.getElementById('sig-tab-bt');
    const histBar = document.getElementById('sig-hist-filter-row');
    const btControls = document.getElementById('sig-bt-controls');
    const activeCls = 'flex-1 py-1.5 rounded text-xs font-bold bg-blue-600 text-white transition';
    const idleCls = 'flex-1 py-1.5 rounded text-xs font-semibold text-gray-400 hover:text-white transition';
    if (tabLive) tabLive.className = st.sidebarTab === 'live' ? activeCls : idleCls;
    if (tabHist) tabHist.className = st.sidebarTab === 'history' ? activeCls : idleCls;
    if (tabBt) tabBt.className = st.sidebarTab === 'backtest' ? activeCls : idleCls;
    if (histBar) histBar.classList.toggle('hidden', st.sidebarTab !== 'history');
    if (btControls) btControls.classList.toggle('hidden', st.sidebarTab !== 'backtest');

    if (st.sidebarTab === 'backtest') {
      if (window.SignalsBtPanel) window.SignalsBtPanel.renderSidebarList();
      return;
    }

    if (!feed) {
      listEl.innerHTML = '<div class="text-xs text-gray-500 text-center py-6">Sinyaller yükleniyor...</div>';
      return;
    }

    const c = feed.counts || {};
    const liveCntEl = document.getElementById('sig-live-count');
    const histCntEl = document.getElementById('sig-history-count');
    const navBadge = document.getElementById('nav-signals-badge');
    if (liveCntEl) liveCntEl.innerText = c.live_total ?? 0;
    if (histCntEl) histCntEl.innerText = c.meaningful_history ?? (feed.history_signals || []).length;
    if (navBadge) navBadge.innerText = c.live_total ?? 0;

    if (st.sidebarTab === 'live') {
      const openHtml = (feed.open_orders || []).map(renderOpenOrderCard).join('');
      const actHtml = (feed.active_signals || []).map(renderActiveSignalCard).join('');
      const radHtml = (feed.radar_pairs || []).map(renderRadarCard).join('');

      let html = '';
      if (openHtml) {
        html += `<div class="text-[10px] font-bold uppercase tracking-wider text-amber-400 px-1 pt-1">Açık Emirler (${feed.open_orders.length})</div>${openHtml}`;
      }
      if (actHtml) {
        html += `<div class="text-[10px] font-bold uppercase tracking-wider text-blue-400 px-1 pt-2">Aktif Sinyaller (${feed.active_signals.length})</div>${actHtml}`;
      }
      if (!openHtml && !actHtml) {
        html += '<div class="text-[11px] text-gray-500 bg-dark-950 border border-gray-800/80 rounded p-2.5 text-center shrink-0">Şu an açık emir veya bekleyen sinyal yok.</div>';
      }
      html += `<div class="text-[10px] font-bold uppercase tracking-wider text-gray-400 px-1 pt-2">Canlı Strateji İzleme (${(feed.radar_pairs || []).length})</div>${radHtml}`;
      listEl.innerHTML = html;
      return;
    }

    const hist = feed.history_signals || [];
    if (!hist.length) {
      listEl.innerHTML = '<div class="text-xs text-gray-500 bg-dark-950 border border-gray-800 rounded p-4 text-center">Bu filtrede geçmiş sinyal yok.</div>';
      return;
    }
    listEl.innerHTML = hist.map(renderHistoryCard).join('');
  }

  window.SignalsSidebar = { render, itemKey };
})();
