// ui/auth/session.js — oturum bilgisi (/api/v1/me), rol ve sayfa izinlerine göre arayüz kısıtları, çıkış.
// Asıl koruma sunucudadır (AuthGate); buradaki gizleme yalnız kullanıcı deneyimi içindir.
(function () {
  const TAB_PAGE = { cockpit: 'cockpit', operations: 'operations', signals: 'signals', strategy: 'strategy',
    knowledge: 'knowledge', btlab: 'btlab', notes: 'notes', settings: '*' };
  const TAB_ORDER = ['cockpit', 'operations', 'signals', 'strategy', 'knowledge', 'btlab', 'notes', 'settings'];

  // Uzmanda gizlenen yazma kontrolleri (dinamik kartlar dahil: onclick öneki ile)
  const EXPERT_HIDE = [
    '#panic-btn', '#pause-btn', '#op-autopilot-btn', '#op-scan-btn', '#btlab-run-btn', '#btlab-holdout-btn', '#btlab-base-btn',
    '[onclick^="askPanicClose"]', '[onclick^="togglePause"]', '[onclick^="toggleOpAutopilot"]', '[onclick^="triggerOpScanNow"]',
    '[onclick^="saveWalletConfig"]', '[onclick^="resetWalletBalance"]', '[onclick^="saveSignalLifecycleSettings"]',
    '[onclick^="saveChartDisplayConfig"]', '[onclick^="saveCircuitConfig"]', '[onclick^="toggleCircuitOverride"]',
    '[onclick^="addNewWatchlistSymbol"]', '[onclick^="removeWatchlistSymbol"]', '[onclick^="clearSigTtl"]',
    '[onclick^="applySignalLifecyclePreset"]', '[onclick^="setChartCountPreset"]', '[onclick^="saveNewsBlackout"]',
    '[onclick^="executeSignalManually"]', '[onclick^="dismissSignal"]', '[onclick^="closeSinglePosition"]',
    '[onclick^="SignalsPage.executeSelected"]', '[onclick^="SignalsPage.dismissSelected"]', '[onclick^="SignalsPage.closeTrade"]',
    '[onclick^="SignalsBtPanel.analyzeRunContext"]', '[onclick^="btLabToggleFlag"]', '[onclick^="btLabSubmit"]',
    '[onclick^="btLabHoldout"]', '[onclick^="btLabBaseRun"]',
    '#settings-nav-system', '#settings-nav-admin', '#settings-nav-strategy', '#strat-settings-link',
    '#notes-new-btn', '#notes-edit-btn', '#notes-delete-btn', '#notes-save-btn', '#notes-cancel-btn', '#notes-tag-add-btn',
  ];

  const state = { me: null, ready: null };

  function injectStyle() {
    if (document.getElementById('role-expert-style')) return;
    const st = document.createElement('style');
    st.id = 'role-expert-style';
    st.textContent = EXPERT_HIDE.map(s => `body.role-expert ${s}`).join(',\n') + ' { display: none !important; }\n' +
      'body.role-expert #tab-strategy input, body.role-expert #tab-strategy select, body.role-expert #tab-btlab input,' +
      ' body.role-expert #tab-btlab select, body.role-expert #tab-btlab textarea, body.role-expert #sidebar-watchlist input' +
      ' { pointer-events: none; opacity: .6; }';
    document.head.appendChild(st);
  }

  // Oturum düşerse tek seferde girişe yönlendir
  let redirecting = false;
  const origFetch = window.fetch ? window.fetch.bind(window) : null;
  if (origFetch) {
    window.fetch = async function (input, init) {
      const res = await origFetch(input, init);
      try {
        const url = typeof input === 'string' ? input : (input && input.url) || '';
        if (res.status === 401 && url.indexOf('/api/') !== -1 && url.indexOf('/auth/login') === -1 && !redirecting) {
          redirecting = true;
          window.location.replace('/login');
        }
      } catch (_) { /* yoksay */ }
      return res;
    };
  }

  // Link ile erişim açıkken admin'in adres çubuğunda ?t=<anahtar> durur (her sayfa paylaşılabilir)
  function applyShareAddress() {
    const me = state.me;
    if (!me || me.role !== 'admin' || !window.AppRouter || !window.AppRouter.setShareToken) return;
    window.AppRouter.setShareToken(me.share && me.share.token ? me.share.token : null);
  }

  function canSeeTab(tab) {
    const me = state.me;
    if (!me || me.role === 'admin') return true;
    const page = TAB_PAGE[tab];
    if (page === '*') return !me.shared;
    return !!page && (me.pages || []).includes(page);
  }

  function isAdmin() { return !state.me || state.me.role === 'admin'; }

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  }

  function renderUserChip() {
    const me = state.me;
    const anchor = document.getElementById('connection-status');
    if (!me || !anchor || document.getElementById('session-chip') || me.auth_enabled === false) return;
    const chip = document.createElement('div');
    chip.id = 'session-chip';
    // Kontrol satırının en sonunda, işlem düğmelerinden (PANIC/DURAKLAT) ayırıcıyla ayrık
    chip.className = 'flex items-center gap-1.5 text-xs md:ml-2 md:pl-3 md:border-l md:border-gray-800';
    if (me.shared) {
      // Link ile erişim ziyaretçisi: hesap yok, çıkış yok — yalnız salt okunur bilgi çipi
      chip.innerHTML = '<span class="px-2 py-1 rounded border text-sky-300 border-sky-800 bg-sky-950/40 font-semibold whitespace-nowrap" title="Link ile erişim · yalnız görüntüleme">Paylaşılan görünüm · salt okunur</span>';
      anchor.parentNode.appendChild(chip);
      return;
    }
    const roleCls = me.role === 'admin' ? 'text-amber-300 border-amber-800 bg-amber-950/40' : 'text-sky-300 border-sky-800 bg-sky-950/40';
    const roleTxt = me.role === 'admin' ? 'Yönetici' : 'Uzman';
    const name = me.display_name || me.username;
    const label = name.toLowerCase() === me.role || name.toLowerCase() === roleTxt.toLowerCase() ? esc(name) : `${esc(name)} · ${roleTxt}`;
    chip.innerHTML = `<span class="px-2 py-1 rounded border ${roleCls} font-semibold whitespace-nowrap" title="@${esc(me.username)} (${roleTxt})">${label}</span>` +
      '<button id="logout-btn" type="button" class="px-2 py-1 rounded border border-gray-700 text-gray-300 hover:text-white hover:border-gray-500 transition">Çıkış</button>';
    anchor.parentNode.appendChild(chip);
    document.getElementById('logout-btn').addEventListener('click', logout);
  }

  async function logout() {
    try { await origFetch('/api/v1/auth/logout', { method: 'POST', credentials: 'same-origin' }); } catch (_) { /* yoksay */ }
    window.location.replace('/login');
  }

  function applyRestrictions() {
    const me = state.me;
    if (!me) return;
    document.body.classList.toggle('role-expert', me.role !== 'admin');
    document.body.classList.toggle('role-admin', me.role === 'admin');
    window.SETTINGS_ALLOWED_PAGES = me.role === 'admin' ? ['strategy', 'system', 'user', 'admin'] : ['user'];
    applyShareAddress();
    TAB_ORDER.forEach(tab => {
      const btn = document.getElementById(`nav-${tab}`);
      if (btn) btn.style.display = canSeeTab(tab) ? '' : 'none';
    });
    if (me.shared) {
      // Paylaşım ziyaretçisinin hesabı yok: Ayarlar/Hesabım sekmesi gizli
      const settingsBtn = document.getElementById('nav-settings');
      if (settingsBtn) settingsBtn.style.display = 'none';
    }
    if (me.role !== 'admin') {
      // Sinyaller → Backtest alt sekmesi ayrı izin
      const bt = document.getElementById('sig-tab-bt');
      if (bt) bt.style.display = (me.pages || []).includes('signals.backtest') ? '' : 'none';
      const settingsBtn = document.getElementById('nav-settings');
      if (settingsBtn) settingsBtn.textContent = 'Hesabım';
      if (!canSeeTab(window.activeTab || 'cockpit')) {
        const first = TAB_ORDER.find(canSeeTab) || 'settings';
        if (typeof window.switchTab === 'function') window.switchTab(first);
      }
    }
  }

  function wrapSwitchTab() {
    const orig = window.switchTab;
    if (typeof orig !== 'function' || orig.__sessionWrapped) return;
    const wrapped = function (tab) {
      if (!canSeeTab(tab)) return false;
      const res = orig.apply(this, arguments);
      if (res === false) return false;
      if (state.me && state.me.role !== 'admin' && state.me.auth_enabled !== false && !state.me.shared) {
        try {
          origFetch('/api/v1/me/page-open', { method: 'POST', credentials: 'same-origin',
            headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ page: tab }) });
        } catch (_) { /* yoksay */ }
      }
      return res;
    };
    wrapped.__sessionWrapped = true;
    window.switchTab = wrapped;
  }

  async function load() {
    injectStyle();
    try {
      const res = await (origFetch || window.fetch)('/api/v1/me', { credentials: 'same-origin', cache: 'no-store' });
      if (res.status === 401) { window.location.replace('/login'); return null; }
      state.me = await res.json();
    } catch (_) {
      state.me = null;
    }
    wrapSwitchTab();
    applyRestrictions();
    renderUserChip();
    return state.me;
  }

  window.SinyalciSession = {
    get me() { return state.me; },
    ready: null,
    isAdmin,
    canSeeTab,
    esc,
    logout,
    reload: load,
    applyShareAddress,
  };
  window.SinyalciSession.ready = load();
})();
