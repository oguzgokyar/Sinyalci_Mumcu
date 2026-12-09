// ui/signals/signals_page.js — Sinyaller sayfası ana orkestratör ve WS köprüsü
(function () {
  const S = () => window.SignalsState;
  const detailGate = window.ViewRuntime.latest();
  const feedGate = window.ViewRuntime.latest();
  let renderedSelectionKey = null;

  // Derin bağlantı: Sinyaller durumunu adrese bildir (ui/router.js; yoksa no-op)
  function syncAddress() {
    if (!window.AppRouter) return;
    const st = S();
    window.AppRouter.update({ signals: { side: st.sidebarTab, tf: st.tf, runId: st.bt ? st.bt.runId : null,
      sel: st.selected ? { ...st.selected } : null } });
  }

  function selectionKey() {
    const st = S();
    const s = st.selected || {};
    return JSON.stringify([st.sidebarTab, st.tf, s.kind, s.signalId, s.tradeId, s.runId, s.symbol]);
  }


  async function refreshBadge() {
    try {
      const data = await S().apiJson('/api/v1/signals-view/feed?filter_mode=meaningful&limit=1');
      const c = data.counts || {};
      const el = document.getElementById('nav-signals-badge');
      if (el) el.innerText = c.live_total ?? 0;
      const opAct = document.getElementById('op-active-signals-count');
      if (opAct) opAct.innerText = c.active_signals ?? 0;
    } catch (e) {}
  }

  async function loadFeed(autoSelect = false) {
    const st = S();
    const requestKey = JSON.stringify([st.filterMode, st.symbolFilter]);
    const ticket = feedGate.begin(requestKey);
    const tabAtStart = st.sidebarTab;
    const selectionAtStart = selectionKey();
    const qs = new URLSearchParams({ filter_mode: st.filterMode, symbol: st.symbolFilter, limit: '120' });
    const valid = () => feedGate.current(ticket)
      && JSON.stringify([st.filterMode, st.symbolFilter]) === requestKey;
    try {
      const data = await st.apiJson(`/api/v1/signals-view/feed?${qs.toString()}`, { signal: ticket.signal });
      if (!valid()) return;
      st.feed = data;
      window.SignalsSidebar.render();
      if (st.sidebarTab !== 'backtest' && st.sidebarTab === tabAtStart
          && selectionKey() === selectionAtStart && (autoSelect || !st.selected)) {
        pickDefaultItem();
      }
    } catch (e) {
      if (!valid() || e.name === 'AbortError' || st.sidebarTab !== tabAtStart || st.sidebarTab === 'backtest') return;
      const el = document.getElementById('sig-list-container');
      if (el) el.innerHTML = `<div class="text-xs text-red-400 p-3">Yüklenemedi: ${st.esc(e.message)}</div>`;
    }
  }


  function pickDefaultItem() {
    const st = S();
    const f = st.feed;
    if (!f) return;
    if (st.sidebarTab === 'live') {
      if ((f.open_orders || []).length) {
        const o = f.open_orders[0];
        return selectOpenOrder(o.trade_id, o.signal_id, o.symbol);
      }
      if ((f.active_signals || []).length) {
        const a = f.active_signals[0];
        return selectSignal(a.signal_id, a.symbol);
      }
      if ((f.radar_pairs || []).length) {
        return selectRadar(f.radar_pairs[0].symbol);
      }
    } else if ((f.history_signals || []).length) {
      const h = f.history_signals[0];
      return selectSignal(h.signal_id, h.symbol);
    }
  }

  async function loadSelectedDetail(forceRefresh = false) {
    const st = S();
    const key = selectionKey();
    const ticket = detailGate.begin(key);
    const sel = st.selected;
    if (!sel) return;
    const valid = () => detailGate.current(ticket) && selectionKey() === key;
    let url = '';
    const wantCtx = Boolean(st.layers && (st.layers.news || st.layers.sessions));
    if (sel.kind === 'bt_trade' && sel.runId && sel.tradeId) {
      url = `/api/v1/signals-view/bt/runs/${sel.runId}/trades/${sel.tradeId}?tf=${st.tf}${wantCtx ? '&include_context=true' : ''}`;
    } else if (sel.kind === 'open_order' && sel.tradeId) {
      url = `/api/v1/signals-view/trade/${sel.tradeId}?tf=${st.tf}`;
    } else if (sel.kind === 'live_radar') {
      url = `/api/v1/signals-view/live/${encodeURIComponent(sel.symbol)}?tf=${st.tf}`;
    } else if (sel.signalId) {
      url = `/api/v1/signals-view/signal/${sel.signalId}?tf=${st.tf}`;
    }
    if (!url) return;
    const noticeEl = document.getElementById('sig-chart-notice');
    const container = document.getElementById('sig-chart-container');
    const cached = !forceRefresh && st.detailCache.get(url);
    const ttlMs = (sel.kind === 'history_signal' || sel.kind === 'bt_trade') ? 300000 : 8000;
    if (container) container.setAttribute('aria-busy', 'true');
    if (noticeEl) {
      noticeEl.innerText = 'Seçilen kaydın grafiği yükleniyor…';
      noticeEl.classList.remove('hidden');
    }
    try {
      const data = cached && Date.now() - cached.ts < ttlMs
        ? cached.data
        : await st.apiJson(url, { signal: ticket.signal });
      if (!valid()) return;
      if (!cached || data !== cached.data) st.detailCache.set(url, { ts: Date.now(), data });
      if (st.detailCache.size > 40) st.detailCache.delete(st.detailCache.keys().next().value);
      st.detail = data;
      renderedSelectionKey = key;
      window.SignalsInspector.renderAll(data);
      window.SignalsChart.renderDetail(data);
    } catch (e) {
      if (!valid() || e.name === 'AbortError') return;
      if (noticeEl) {
        noticeEl.innerText = `Detay yüklenemedi: ${e.message}`;
        noticeEl.classList.remove('hidden');
      }
    } finally {
      if (valid() && container) container.setAttribute('aria-busy', 'false');
    }
  }


  function selectOpenOrder(tradeId, signalId, symbol) {
    S().selected = { kind: 'open_order', tradeId, signalId, symbol };
    syncAddress();
    window.SignalsSidebar.render();
    loadSelectedDetail();
  }

  function selectSignal(signalId, symbol) {
    const feed = S().feed || {};
    const isActive = (feed.active_signals || []).some((x) => x.signal_id === signalId);
    S().selected = { kind: isActive ? 'active_signal' : 'history_signal', signalId, symbol };
    syncAddress();
    window.SignalsSidebar.render();
    loadSelectedDetail();
  }

  function selectRadar(symbol) {
    S().selected = { kind: 'live_radar', symbol };
    syncAddress();
    window.SignalsSidebar.render();
    loadSelectedDetail();
  }

  function selectBtTrade(runId, tradeId, symbol) {
    S().selected = { kind: 'bt_trade', runId: Number(runId), tradeId: Number(tradeId), symbol };
    if (S().bt) S().bt.runId = Number(runId);
    syncAddress();
    window.SignalsSidebar.render();
    loadSelectedDetail();
  }

  function setSidebarTab(tab) {
    const st = S();
    detailGate.invalidate();
    const container = document.getElementById('sig-chart-container');
    if (container) container.setAttribute('aria-busy', 'false');
    const notice = document.getElementById('sig-chart-notice');
    if (notice && notice.innerText === 'Seçilen kaydın grafiği yükleniyor…') notice.classList.add('hidden');
    feedGate.invalidate();
    if (window.SignalsBtPanel) window.SignalsBtPanel.invalidate();
    st.sidebarTab = ['live', 'history', 'backtest'].includes(tab) ? tab : 'live';
    syncAddress();
    window.SignalsSidebar.render();
    if (st.sidebarTab === 'backtest') {
      if (window.SignalsBtPanel) window.SignalsBtPanel.loadRunTrades(true).catch(console.error);
      return;
    }
    if (st.feed) pickDefaultItem();
    else loadFeed(true);
  }


  function setFilterMode(mode) {
    S().filterMode = mode;
    loadFeed(true);
  }

  function setSymbolFilter(sym) {
    S().symbolFilter = sym || 'ALL';
    if (S().sidebarTab === 'backtest' && window.SignalsBtPanel) {
      S().bt.offset = 0;
      window.SignalsBtPanel.loadRunTrades(true);
      return;
    }
    loadFeed(true);
  }

  function setTimeframe(tf) {
    S().tf = tf;
    syncAddress();
    loadSelectedDetail(true);
  }

  function toggleLayer(name) {
    const st = S();
    st.layers[name] = !st.layers[name];
    st.saveLayers(st.layers);
    if (name === 'focus') {
      // Odak çizimleri değiştirmez; yalnızca görünümü anında yeniden konumlar (zoom bilinçli sıfırlanır).
      if (st.detail && renderedSelectionKey === selectionKey()) {
        window.SignalsInspector.renderHeader(st.detail);
        window.SignalsChart.refocus();
      }
      return;
    }
    if (st.detail && renderedSelectionKey === selectionKey()) {
      const needsContextFetch = (name === 'news' || name === 'sessions')
        && st.layers[name]
        && st.detail.kind === 'bt_trade'
        && !st.detail.market_context;
      if (needsContextFetch) {
        loadSelectedDetail(true);
        return;
      }
      if (!st.layers.news && !st.layers.sessions && st.detail.kind === 'bt_trade') {
        st.detail.market_context = null;
      }
      window.SignalsInspector.renderHeader(st.detail);
      window.SignalsInspector.renderMetricsCard(st.detail);
      window.SignalsChart.renderDetail(st.detail);
    }
  }

  async function executeSelected(signalId, force = false) {
    try {
      const d = await S().apiJson(`/api/v1/signals/${signalId}/execute${force ? '?force=true' : ''}`, { method: 'POST' });
      if (d.status === 'ok') {
        S().detailCache.clear();
        await loadFeed(false);
        if (d.trade_id) selectOpenOrder(d.trade_id, signalId, S().selected?.symbol);
      } else if (d.status === 'confirm_required') {
        if (confirm(`Sinyal kaydı geçersiz (${d.label}). Yine de açılsın mı?`)) {
          return executeSelected(signalId, true);
        }
      } else {
        alert(d.message || d.label || d.code || 'İşlem açılamadı');
      }
    } catch (e) { alert(e.message); }
  }

  async function dismissSelected(signalId) {
    try {
      await S().apiJson(`/api/v1/signals/${signalId}/dismiss`, { method: 'POST' });
      S().detailCache.clear();
      await loadFeed(true);
    } catch (e) { alert(e.message); }
  }

  async function closeTrade(tradeId) {
    if (!confirm(`İşlem #${tradeId} piyasa fiyatından kapatılsın mı?`)) return;
    try {
      await S().apiJson(`/api/v1/positions/${tradeId}/close`, { method: 'POST' });
      S().detailCache.clear();
      await loadFeed(true);
    } catch (e) { alert(e.message); }
  }

  function openTrade(tradeId, symbol) {
    S().sidebarTab = 'live';
    S().selected = { kind: 'open_order', tradeId, symbol };
    if (typeof switchTab === 'function') switchTab('signals');
    else onTabActivated();
  }

  // Adresteki kaydı geri yükler. activate=false: switchTab('signals') ardından onTabActivated yükler
  // (openTrade ile aynı yol). activate=true: sayfa zaten açıkken (Geri/İleri) yerinde yükler.
  function restoreSelection(route, opts) {
    const st = S();
    if (!route) return;
    detailGate.invalidate();
    feedGate.invalidate();
    if (window.SignalsBtPanel) window.SignalsBtPanel.invalidate();
    st.sidebarTab = ['live', 'history', 'backtest'].includes(route.side) ? route.side : 'live';
    st.tf = ['H4', 'H1', 'M15'].includes(route.tf) ? route.tf : 'H1';
    if (st.sidebarTab === 'backtest' && route.runId && st.bt.runId !== Number(route.runId)) {
      st.bt.runId = Number(route.runId);
      st.bt.contextFilter = 'all';
      st.bt.contextSummary = null;
      st.bt.offset = 0;
    }
    st.selected = route.sel ? { ...route.sel } : null;
    st.detail = null;
    renderedSelectionKey = null;
    syncAddress();
    window.SignalsSidebar.render();          // sol sekme (Canlı/Geçmiş/Backtest) hemen doğru vurgulansın
    if (opts && opts.activate) {
      onTabActivated();
    }
  }

  function onTabActivated() {
    window.SignalsChart.resize();
    if (S().sidebarTab === 'backtest' && window.SignalsBtPanel) {
      window.SignalsBtPanel.loadRunTrades(!S().selected || S().selected.kind !== 'bt_trade').catch(console.error);
      if (S().selected && S().selected.kind === 'bt_trade') loadSelectedDetail(true);
      return;
    }
    loadFeed(!S().selected);
    if (S().selected) loadSelectedDetail(true);
  }


  function onWsTick(sym, price, updatedAt) {
    if (typeof activeTab === 'undefined' || activeTab !== 'signals') return;
    if (renderedSelectionKey !== selectionKey()) return;
    window.SignalsChart.onWsPrice(sym, price, updatedAt);
  }

  function onPositionsTick(positions) {
    if (typeof activeTab !== 'undefined' && activeTab === 'signals') {
      loadFeed(false);
      if (S().detail && S().detail.trade) {
        const liveMatch = (positions || []).find((p) => p.id === S().detail.trade.id);
        if (liveMatch) {
          S().detail.trade.live = liveMatch;
          window.SignalsInspector.renderMetricsCard(S().detail);
        }
      }
    } else {
      refreshBadge();
    }
  }

  function onSignalsTick() {
    S().detailCache.clear();
    if (typeof activeTab !== 'undefined' && activeTab === 'signals') {
      loadFeed(false);
    } else {
      refreshBadge();
    }
  }

  function onRadarTick() {
    if (typeof activeTab !== 'undefined' && activeTab === 'signals' && S().sidebarTab === 'live') {
      loadFeed(false);
    }
  }

  window.SignalsPage = {
    refreshBadge,
    loadFeed,
    selectOpenOrder,
    selectSignal,
    selectRadar,
    selectBtTrade,
    setSidebarTab,
    restoreSelection,
    setFilterMode,
    setSymbolFilter,
    setTimeframe,
    toggleLayer,
    executeSelected,
    dismissSelected,
    closeTrade,
    openTrade,
    onTabActivated,
    onWsTick,
    onPositionsTick,
    onSignalsTick,
    onRadarTick,
  };
})();
