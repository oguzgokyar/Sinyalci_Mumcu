// ui/signals/signals_state.js — Sinyaller sayfası durum yönetimi, yardımcılar ve kısa istemci önbelleği
(function () {
  const STORAGE_KEY = 'sinyalci_sig_layers_v1';
  const DEFAULT_LAYERS = {
    structure: true, fvg: true, rr: true, tp2: false, liquidity: true,
    news: false, sessions: false,
    focus: true,   // R3: seviyesi olan kayıtta kurulum odağı (false → tüm pencere)
  };

  function loadLayers() {
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      if (!raw) return { ...DEFAULT_LAYERS };
      return { ...DEFAULT_LAYERS, ...JSON.parse(raw) };
    } catch (e) {
      return { ...DEFAULT_LAYERS };
    }
  }

  function saveLayers(layers) {
    try { localStorage.setItem(STORAGE_KEY, JSON.stringify(layers)); } catch (e) {}
  }

  function esc(s) {
    return String(s ?? '').replace(/[&<>"']/g, (c) => ({
      '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
    }[c]));
  }

  function normalizeSym(sym) {
    const u = String(sym || '').trim().toUpperCase();
    return (u === 'USTEC' || u === 'US100' || u === 'NDX') ? 'NAS100' : u;
  }

  function decimalsFor(sym) {
    const u = normalizeSym(sym);
    if (u.includes('XAU') || u.includes('NAS') || u.includes('US30') || u.includes('SPX')) return 2;
    if (u.includes('JPY')) return 3;
    return 5;
  }

  function fmtPrice(v, sym) {
    if (v === null || v === undefined || Number.isNaN(Number(v))) return '--';
    return Number(v).toFixed(decimalsFor(sym));
  }

  function fmtUsd(v) {
    if (v === null || v === undefined || Number.isNaN(Number(v))) return '--';
    const n = Number(v);
    return `${n > 0 ? '+' : (n < 0 ? '-' : '')}$${Math.abs(n).toLocaleString('en-US', {
      minimumFractionDigits: 2, maximumFractionDigits: 2
    })}`;
  }

  function fmtTsi(iso) {
    if (!iso) return '--';
    return new Date(iso).toLocaleString('tr-TR', {
      timeZone: 'Europe/Istanbul', day: '2-digit', month: '2-digit',
      hour: '2-digit', minute: '2-digit'
    });
  }

  function fmtRemaining(sec) {
    sec = Math.max(0, Math.floor(Number(sec || 0)));
    const m = Math.floor(sec / 60), s = sec % 60;
    return `${m}:${String(s).padStart(2, '0')}`;
  }

  async function apiJson(url, opts) {
    const res = await fetch(url, opts);
    let data = null;
    try { data = await res.json(); } catch (e) { data = null; }
    if (!res.ok) throw new Error((data && (data.detail || data.message)) || `HTTP ${res.status}`);
    return data;
  }

  window.SignalsState = {
    sidebarTab: 'live',        // 'live' | 'history' | 'backtest'
    filterMode: 'meaningful',  // 'meaningful' | 'smc' | 'all'
    symbolFilter: 'ALL',
    tf: 'H1',
    bt: {
      runs: [],
      runId: null,
      outcome: 'all',          // 'all' | 'win' | 'loss' | 'open'
      sortBy: 'newest',        // 'newest' | 'oldest' | 'best_r' | 'worst_r'
      contextFilter: 'all',    // 'all' | 'entry_news' | 'hold_news' | 'exit_news' | 'session_closed' | 'cash_closed' | 'bank_holiday' | 'rollover' | 'weekend_hold' | 'unknown'
      offset: 0,
      limit: 80,
      feed: null,
      contextSummary: null,
      analyzing: false,
    },
    selected: null,            // { kind: 'open_order'|'active_signal'|'history_signal'|'live_radar'|'bt_trade', ... }
    feed: null,
    detail: null,
    detailCache: new Map(),    // key -> { ts, data }
    layers: loadLayers(),
    saveLayers,
    esc,
    normalizeSym,
    decimalsFor,
    fmtPrice,
    fmtUsd,
    fmtTsi,
    fmtRemaining,
    apiJson,
  };
})();
