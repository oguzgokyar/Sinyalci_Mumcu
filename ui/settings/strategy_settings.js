// ui/settings/strategy_settings.js — Ayarlar → Strateji: zincirin canlıya bağlı ayarları + aktif çekirdek kartı (salt okunur).
// Yalnız sayfa açılınca yüklenir; arka planda yoklama yok. Kaydetme uçları değişmedi (index.html'deki save* fonksiyonları).
(function () {
  const esc = (s) => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const CORE_LABEL = { sweep_reversal: 'Sweep+CHoCH', legacy: 'Eski 6 maddelik puanlama' };
  const SL_LABEL = { structural: 'yapısal', atr: 'k×ATR', fixed: 'sabit mesafe' };
  const ENTRY_LABEL = { confirm: 'CHoCH onayı', retest: 'FVG geri testi', legacy: 'eski' };
  const LOT_LABEL = { risk_pct: 'işlem başı % risk', fixed: 'sabit lot' };
  // index.html'de tanımlı mevcut yükleyiciler (Strateji sekmesinden taşındı); sıra testle sabit
  const PAGE_LOADERS = ['loadWatchlistCheckboxes', 'loadSignalLifecycleSettings', 'loadMarketCalendar', 'loadStrategyPipeline'];

  async function loadNewsBlackout() {
    try {
      const r = await fetch('/api/v1/settings', { cache: 'no-store' });
      if (!r.ok) return;
      const sh = (await r.json()).shields || {};
      const b = document.getElementById('set-news-before');
      const a = document.getElementById('set-news-after');
      if (b) b.value = sh.news_blackout_before_min ?? 45;
      if (a) a.value = sh.news_blackout_after_min ?? 15;
    } catch (e) { console.error('Haber kalkanı yüklenemedi', e); }
  }

  async function saveNewsBlackout() {
    const before = parseInt(document.getElementById('set-news-before').value, 10);
    const after = parseInt(document.getElementById('set-news-after').value, 10);
    // ShieldsConfig sınırları: önce 15–120, sonra 5–60 dk
    if (!(before >= 15 && before <= 120)) { alert('Haber öncesi karartma 15–120 dk olmalı.'); return; }
    if (!(after >= 5 && after <= 60)) { alert('Haber sonrası karartma 5–60 dk olmalı.'); return; }
    try {
      // Tam yük: PUT /settings tüm AppSettings'i bekler; yalnız shields değişir (gizli alanlar maskeli döner, sunucu eskisini korur)
      const cur = await (await fetch('/api/v1/settings', { cache: 'no-store' })).json();
      const body = { ...cur, shields: { ...(cur.shields || {}), news_blackout_before_min: before, news_blackout_after_min: after } };
      const res = await fetch('/api/v1/settings', { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
      const d = await res.json();
      if (!res.ok) throw new Error(d && d.detail ? JSON.stringify(d.detail) : 'HTTP ' + res.status);
      // Sistem sayfasının önbelleği (index.html `let cachedSettings`) eski değeri geri yazmasın
      if (typeof cachedSettings !== 'undefined' && cachedSettings && d.settings) cachedSettings.shields = d.settings.shields;
      alert(`Haber kalkanı güncellendi: ${before} dk önce / ${after} dk sonra.`);
      if (typeof logEvent === 'function') logEvent(`Haber karartma ${before}/${after} dk olarak güncellendi.`);
    } catch (e) { alert('Haber kalkanı kaydedilemedi: ' + e.message); }
  }

  function renderStrategyCoreCard(d) {
    const el = document.getElementById('strat-core-card');
    if (!el || !d || !d.params) return;
    const p = d.params;
    el.innerHTML = `<div class="flex flex-wrap items-center gap-x-2 gap-y-1">
      <span class="text-gray-500">Aktif çekirdek:</span>
      <span class="text-gray-100 font-bold">${esc(CORE_LABEL[p.strategy_core] || p.strategy_core)}</span>
      <span>· R bandı ${esc(p.r_min_atr)}–${esc(p.r_max_atr)} ATR</span>
      <span>· SL ${esc(SL_LABEL[p.sl_mode] || p.sl_mode)}</span>
      <span>· Giriş ${esc(ENTRY_LABEL[p.entry_mode] || p.entry_mode)}</span>
      <span>· Lot ${esc(LOT_LABEL[p.lot_mode] || p.lot_mode)}</span>
      <span>· TP ${esc(p.tp_r)}R</span>
      <span>· ${p.closed_only ? 'yalnız kapanmış H1 mumu' : 'oluşan mum dahil'}</span></div>
      <div class="text-[10px] text-gray-500 mt-1">Çekirdek salt okunur. SL/TP aşağıdaki karttan yönetilir; farklı değerleri önce Backtest Lab'da ölçün.</div>`;
  }

  async function loadTradeGeometry() {
    const msg = document.getElementById('set-geometry-msg');
    try {
      const r = await fetch('/api/v1/operations/trade-geometry', { cache: 'no-store' });
      if (!r.ok) throw new Error('HTTP ' + r.status);
      const d = await r.json();
      document.getElementById('set-sl-mult').value = d.config.sl_distance_mult;
      document.getElementById('set-tp-r').value = d.config.tp_r_multiple;
      if (typeof SIG_TP_RR !== 'undefined') SIG_TP_RR = d.config.tp_r_multiple;
      msg.textContent = d.error || `Kasa riski mevcut kasa ayarından: %${d.risk_pct}.`;
      return d;
    } catch (e) { msg.textContent = 'SL/TP yüklenemedi: ' + e.message; }
  }

  async function saveTradeGeometry() {
    const msg = document.getElementById('set-geometry-msg');
    const sl = Number(document.getElementById('set-sl-mult').value);
    const tp = Number(document.getElementById('set-tp-r').value);
    if (!Number.isFinite(sl) || sl < 0.25 || sl > 4 || !Number.isFinite(tp) || tp < 0.25 || tp > 10) {
      msg.textContent = 'SL çarpanı 0,25–4; TP 0,25–10R olmalı.'; return;
    }
    try {
      const r = await fetch('/api/v1/operations/trade-geometry', {method: 'PUT',
        headers: {'Content-Type': 'application/json'}, body: JSON.stringify({sl_distance_mult: sl, tp_r_multiple: tp})});
      if (!r.ok) throw new Error('HTTP ' + r.status);
      const d = await loadTradeGeometry();
      if (!d || d.config.sl_distance_mult !== sl || d.config.tp_r_multiple !== tp) throw new Error('Kayıt doğrulanamadı');
      msg.textContent = 'SL/TP kaydedildi. Yeni sinyallere uygulanır; eski bekleyen sinyaller iptal edildi. Açık işlemler değişmedi.';
      if (typeof window.loadStrategyPipeline === 'function') window.loadStrategyPipeline();
    } catch (e) { msg.textContent = 'Kaydedilemedi: ' + e.message; }
  }

  window.loadTradeGeometry = loadTradeGeometry;
  window.saveTradeGeometry = saveTradeGeometry;

  function loadStrategySettingsPage() {
    PAGE_LOADERS.forEach((fn) => { if (typeof window[fn] === 'function') window[fn](); });
    loadNewsBlackout();
    loadTradeGeometry();
  }

  // Strateji sekmesindeki "Ayarlara git" bağlantısı: tek yükleme için sayfayı önceden seç
  function goToStrategySettings() {
    window.activeSettingsPage = 'strategy';
    if (typeof window.switchTab === 'function') window.switchTab('settings');
  }

  window.loadStrategySettingsPage = loadStrategySettingsPage;
  window.loadNewsBlackout = loadNewsBlackout;
  window.saveNewsBlackout = saveNewsBlackout;
  window.renderStrategyCoreCard = renderStrategyCoreCard;
  window.goToStrategySettings = goToStrategySettings;
})();
