// ui/settings/settings_shell.js — Ayarlar sekmesi kabuğu: sol menü + Strateji / Sistem / Kullanıcı / Admin alt sayfaları
// Yalnız açık sayfanın verisi yüklenir; arka planda yoklama (polling) yoktur.
(function () {
  const PAGES = ['strategy', 'system', 'user', 'admin'];
  const STORAGE_KEY = 'sinyalci.settingsPage';
  const ACTIVE_CLS = 'settings-nav-btn shrink-0 md:w-full flex items-center gap-2 px-3 py-2 rounded text-xs font-bold text-white bg-blue-600 transition text-left';
  const IDLE_CLS = 'settings-nav-btn shrink-0 md:w-full flex items-center gap-2 px-3 py-2 rounded text-xs font-semibold text-gray-400 hover:text-white hover:bg-dark-800 transition text-left';

  // Sayfa açıldığında çağrılacak yükleyiciler (Kullanıcı/Admin giriş sistemiyle dolar)
  const loaders = {
    strategy: () => { if (typeof window.loadStrategySettingsPage === 'function') window.loadStrategySettingsPage(); },
    system: () => {
      if (typeof window.loadSettingsForForm === 'function') window.loadSettingsForForm();
      if (typeof window.loadChartDisplayConfig === 'function') window.loadChartDisplayConfig();
    },
    user: () => { if (typeof window.loadSettingsUserPage === 'function') window.loadSettingsUserPage(); },
    admin: () => { if (typeof window.loadSettingsAdminPage === 'function') window.loadSettingsAdminPage(); },
  };

  // Rol izinleri (ui/auth/session.js ayarlar); uzman yalnız 'user' sayfasını görür
  function allowedPages() {
    const a = window.SETTINGS_ALLOWED_PAGES;
    return Array.isArray(a) && a.length ? PAGES.filter(p => a.includes(p)) : PAGES;
  }

  function readStored() {
    try {
      const v = window.localStorage && window.localStorage.getItem(STORAGE_KEY);
      return PAGES.includes(v) ? v : null;
    } catch (_) { return null; }
  }

  function writeStored(v) {
    try { if (window.localStorage) window.localStorage.setItem(STORAGE_KEY, v); } catch (_) { /* yoksay */ }
  }

  function switchSettingsPage(page, opts) {
    const allowed = allowedPages();
    const target = allowed.includes(page) ? page : allowed[0];
    window.activeSettingsPage = target;
    PAGES.forEach((p) => {
      const section = document.getElementById(`settings-page-${p}`);
      const btn = document.getElementById(`settings-nav-${p}`);
      if (section) section.classList.toggle('hidden', p !== target);
      if (btn) {
        btn.className = p === target ? ACTIVE_CLS : IDLE_CLS;
        if (typeof btn.setAttribute === 'function') btn.setAttribute('aria-current', p === target ? 'page' : 'false');
      }
    });
    writeStored(target);
    if (window.AppRouter) window.AppRouter.update({ settingsPage: target });
    if (!(opts && opts.skipLoad)) loaders[target]();
    return target;
  }

  // Ayarlar sekmesi her açıldığında: son seçilen sayfayı göster ve yalnız onu yükle
  function onSettingsTabActivated() {
    return switchSettingsPage(window.activeSettingsPage || readStored() || 'strategy');
  }

  window.SETTINGS_PAGES = PAGES;
  window.switchSettingsPage = switchSettingsPage;
  window.onSettingsTabActivated = onSettingsTabActivated;
})();
