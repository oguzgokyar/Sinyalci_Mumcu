// ui/router.js — Derin bağlantı (uniq URL): ekran durumunu adresin # kısmında tutar.
// Yalnız tarayıcı tarafı: sunucuya istek atmaz, zamanlayıcı kurmaz. Hash hiçbir zaman HTML'e yazılmaz.
// Uygulama durum değişince AppRouter.setTab/update çağırır; açılışta ve Geri/İleri'de adres okunup
// mevcut fonksiyonlarla (switchTab, selectSymbol, SignalsPage, switchSettingsPage...) aynı ekran kurulur.
(function () {
  const TAB_TO_SLUG = { cockpit: 'kokpit', operations: 'islemler', signals: 'sinyaller', strategy: 'strateji',
    settings: 'ayarlar', knowledge: 'bilgi', btlab: 'backtest', notes: 'notlar' };
  const SLUG_TO_TAB = Object.fromEntries(Object.entries(TAB_TO_SLUG).map(([k, v]) => [v, k]));
  const SIDE_TO_SLUG = { live: 'canli', history: 'gecmis', backtest: 'backtest' };
  const SLUG_TO_SIDE = { canli: 'live', gecmis: 'history', backtest: 'backtest' };
  const SETTINGS_TO_SLUG = { strategy: 'strateji', system: 'sistem', user: 'kullanici', admin: 'admin' };
  const SLUG_TO_SETTINGS = Object.fromEntries(Object.entries(SETTINGS_TO_SLUG).map(([k, v]) => [v, k]));
  const SUB_TO_SLUG = { summary: 'ozet', guide: 'grafik' };
  const SLUG_TO_SUB = { ozet: 'summary', grafik: 'guide' };
  const TFS = ['H4', 'H1', 'M15'];
  const ID_RE = /^[1-9]\d{0,9}$/;
  const SYM_RE = /^[A-Z0-9]{3,12}$/;
  const CODE_RE = /^[A-Z][A-Z0-9_]{0,23}$/;
  const UUID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;

  // ------------------------------------------------------------------ saf ayrıştırma / üretim
  function dec(s) { try { return decodeURIComponent(s); } catch (_) { return null; } }
  const id = (s) => (s != null && ID_RE.test(s) ? Number(s) : null);
  const sym = (s) => { const u = String(s == null ? '' : s).toUpperCase(); return SYM_RE.test(u) ? u : null; };

  function parseSignals(seg, tf) {
    const side = SLUG_TO_SIDE[seg[1]] || 'live';
    const out = { side, tf, runId: null, sel: null };
    if (side === 'backtest') {
      if (seg[2] === 'kosu') out.runId = id(seg[3]);
      const tradeId = out.runId && seg[4] === 'islem' ? id(seg[5]) : null;
      if (tradeId) out.sel = { kind: 'bt_trade', runId: out.runId, tradeId };
      return out;
    }
    const kind = seg[2], val = seg[3];
    if (side === 'live' && kind === 'emir' && id(val)) out.sel = { kind: 'open_order', tradeId: id(val) };
    else if (kind === 'sinyal' && id(val)) out.sel = { kind: side === 'live' ? 'active_signal' : 'history_signal', signalId: id(val) };
    else if (side === 'live' && kind === 'radar' && sym(val)) out.sel = { kind: 'live_radar', symbol: sym(val) };
    return out;
  }

  function parse(hash) {
    const h = String(hash || '');
    if (!h.startsWith('#/')) return null;
    const q = h.indexOf('?');
    const path = q >= 0 ? h.slice(2, q) : h.slice(2);
    const query = new URLSearchParams(q >= 0 ? h.slice(q + 1) : '');
    const seg = path.split('/').map(dec);
    const tab = SLUG_TO_TAB[seg[0]];
    if (!tab) return null;
    const r = { tab };
    if (tab === 'cockpit') {
      if (sym(seg[1])) r.symbol = sym(seg[1]);
      if (r.symbol && TFS.includes(seg[2])) r.tf = seg[2];
    } else if (tab === 'signals') {
      const tf = query.get('tf');
      r.signals = parseSignals(seg, TFS.includes(tf) ? tf : 'H1');
    } else if (tab === 'settings') {
      if (SLUG_TO_SETTINGS[seg[1]]) r.settingsPage = SLUG_TO_SETTINGS[seg[1]];
    } else if (tab === 'strategy') {
      if (SLUG_TO_SUB[seg[1]]) r.sub = SLUG_TO_SUB[seg[1]];
    } else if (tab === 'btlab') {
      r.btlab = null;
      if (seg[1] === 'kosu' && id(seg[2])) r.btlab = { kind: 'run', id: id(seg[2]) };
      const code = String(seg[2] == null ? '' : seg[2]).toUpperCase();
      if (seg[1] === 'deney' && CODE_RE.test(code)) r.btlab = { kind: 'exp', code };
    } else if (tab === 'notes') {
      const nid = String(seg[1] == null ? '' : seg[1]).toLowerCase();
      if (UUID_RE.test(nid)) r.noteId = nid;
    }
    return r;
  }

  function buildSignals(s) {
    s = s || {};
    const side = SIDE_TO_SLUG[s.side] ? s.side : 'live';
    let p = `#/sinyaller/${SIDE_TO_SLUG[side]}`;
    const sel = s.sel || null;
    if (side === 'backtest') {
      if (id(String(s.runId))) {
        p += `/kosu/${s.runId}`;
        if (sel && sel.kind === 'bt_trade' && Number(sel.runId) === Number(s.runId) && id(String(sel.tradeId))) p += `/islem/${sel.tradeId}`;
      }
    } else if (sel) {
      const isSignal = sel.kind === 'active_signal' || sel.kind === 'history_signal';
      if (isSignal && id(String(sel.signalId))) p += `/sinyal/${sel.signalId}`;
      else if (side === 'live' && sel.kind === 'open_order' && id(String(sel.tradeId))) p += `/emir/${sel.tradeId}`;
      else if (side === 'live' && sel.kind === 'live_radar' && sym(sel.symbol)) p += `/radar/${sym(sel.symbol)}`;
    }
    if (TFS.includes(s.tf) && s.tf !== 'H1') p += `?tf=${s.tf}`;
    return p;
  }

  function build(st) {
    st = st || {};
    const tab = TAB_TO_SLUG[st.tab] ? st.tab : 'cockpit';
    if (tab === 'cockpit') {
      const s = sym(st.symbol);
      if (!s) return '#/kokpit';
      return `#/kokpit/${s}${TFS.includes(st.tf) && st.tf !== 'H1' ? '/' + st.tf : ''}`;
    }
    if (tab === 'signals') return buildSignals(st.signals);
    if (tab === 'settings') return SETTINGS_TO_SLUG[st.settingsPage] ? `#/ayarlar/${SETTINGS_TO_SLUG[st.settingsPage]}` : '#/ayarlar';
    if (tab === 'strategy') return SUB_TO_SLUG[st.sub] ? `#/strateji/${SUB_TO_SLUG[st.sub]}` : '#/strateji';
    if (tab === 'btlab') {
      const b = st.btlab;
      if (b && b.kind === 'run' && id(String(b.id))) return `#/backtest/kosu/${b.id}`;
      if (b && b.kind === 'exp' && CODE_RE.test(String(b.code || ''))) return `#/backtest/deney/${b.code}`;
      return '#/backtest';
    }
    if (tab === 'notes') return UUID_RE.test(String(st.noteId || '')) ? `#/notlar/${st.noteId}` : '#/notlar';
    return `#/${TAB_TO_SLUG[tab]}`;
  }

  // ------------------------------------------------------------------ canlı durum + adres yazımı
  const cur = { tab: 'cockpit' };
  let ready = false;       // açılış geri yüklemesi bitene kadar adres yazılmaz (derin link ezilmesin)
  let applying = false;    // adresten ekran kurulurken sekme değişimi geçmişe eklenmez
  let pushPending = false;
  let flushQueued = false;
  let pendingBt = null;
  let watchlist = null;

  const btKey = (b) => (b ? `${b.kind}:${b.kind === 'run' ? b.id : b.code}` : '');
  const fire = (fn, ...args) => (typeof window[fn] === 'function' ? window[fn](...args) : undefined);

  function writeNow(forceReplace) {
    flushQueued = false;
    const push = pushPending && !forceReplace;
    pushPending = false;
    if (!ready) return;
    const url = build(cur);
    if (url === window.location.hash) return;
    const full = `${window.location.pathname || '/'}${window.location.search || ''}${url}`;
    try {
      if (push) window.history.pushState(null, '', full);
      else window.history.replaceState(null, '', full);
    } catch (_) { /* yoksay: adres yazılamazsa uygulama aynen çalışır */ }
  }

  function schedule() {
    if (!ready || flushQueued) return;
    flushQueued = true;
    (typeof queueMicrotask === 'function' ? queueMicrotask : (f) => Promise.resolve().then(f))(() => writeNow(false));
  }

  function setTab(tab) {
    if (!TAB_TO_SLUG[tab]) return;
    if (tab !== cur.tab && ready && !applying) pushPending = true;
    cur.tab = tab;
    schedule();
  }

  function update(partial) {
    if (!partial || typeof partial !== 'object') return;
    Object.assign(cur, partial);
    schedule();
  }

  // Link ile erişim: admin'in adres çubuğunda ?t=<anahtar> tutulur (her sayfada kopyalanabilir link).
  // null → kaldır. Diğer sorgu parametreleri ve #/ rotası korunur. Geçmişe kayıt eklenmez.
  const SHARE_RE = /^[A-Za-z0-9]{6,32}$/;
  function setShareToken(token) {
    const want = token && SHARE_RE.test(String(token)) ? String(token) : null;
    let params;
    try { params = new URLSearchParams(String(window.location.search || '').replace(/^\?/, '')); } catch (_) { return; }
    if ((params.get('t') || null) === want) return;
    if (want) params.set('t', want); else params.delete('t');
    const qs = params.toString();
    const full = `${window.location.pathname || '/'}${qs ? '?' + qs : ''}${window.location.hash || ''}`;
    try { window.history.replaceState(null, '', full); } catch (_) { /* yoksay */ }
  }

  function setWatchlist(list) { watchlist = Array.isArray(list) ? list : null; }

  function initialCockpit(list, fallbackSymbol, fallbackTf) {
    setWatchlist(list);
    const r = parse(window.location.hash);
    let symbol = fallbackSymbol, tf = fallbackTf;
    if (r && r.tab === 'cockpit') {
      if (r.symbol && (list || []).includes(r.symbol)) symbol = r.symbol;
      if (r.tf) tf = r.tf;
    }
    cur.symbol = symbol;
    cur.tf = tf;
    return { symbol, tf };
  }

  function takePendingBt() { const b = pendingBt; pendingBt = null; return b; }

  // Adresteki rotayı mevcut uygulama fonksiyonlarıyla uygular. Dönüş: ekran rotaya ulaştı mı.
  function apply(route) {
    if (!route) return false;
    const tab = route.tab;
    const prevBt = cur.btlab;
    if (tab !== cur.tab) {
      // Sekme açılmadan önce hedef seçim yazılır (yükleyiciler varsayılanı seçmesin)
      if (tab === 'settings' && route.settingsPage) window.activeSettingsPage = route.settingsPage;
      if (tab === 'signals' && route.signals && window.SignalsPage && window.SignalsPage.restoreSelection) {
        window.SignalsPage.restoreSelection(route.signals, { activate: false });
      }
      if (tab === 'btlab' && route.btlab) { pendingBt = route.btlab; cur.btlab = route.btlab; }
      if (tab === 'notes' && route.noteId) cur.noteId = route.noteId;
      if (typeof window.switchTab !== 'function' || window.switchTab(tab) === false || cur.tab !== tab) {
        pendingBt = null;
        cur.btlab = prevBt;
        return false;
      }
    } else if (tab === 'signals' && route.signals && window.SignalsPage && window.SignalsPage.restoreSelection
        && buildSignals(route.signals) !== buildSignals(cur.signals)) {
      window.SignalsPage.restoreSelection(route.signals, { activate: true });
    } else if (tab === 'settings' && route.settingsPage && route.settingsPage !== cur.settingsPage) {
      fire('switchSettingsPage', route.settingsPage);
    } else if (tab === 'btlab' && route.btlab && btKey(route.btlab) !== btKey(cur.btlab)) {
      if (route.btlab.kind === 'run') fire('btLabShowRun', route.btlab.id);
      else fire('btLabShowExperiment', route.btlab.code);
    }
    // Sekme açıldıktan sonra uygulanan alt durumlar
    if (tab === 'cockpit') {
      if (route.symbol && route.symbol !== cur.symbol && watchlist && watchlist.includes(route.symbol)) fire('selectSymbol', route.symbol);
      const tf = route.symbol ? (route.tf || 'H1') : null;
      if (tf && cur.symbol === route.symbol && tf !== cur.tf) fire('selectTimeframe', tf);
    } else if (tab === 'strategy') {
      const sub = route.sub || 'summary';
      if (sub !== cur.sub) fire('switchStrategySubtab', sub);
    } else if (tab === 'notes' && route.noteId && window.NotesPage && typeof window.NotesPage.selectNote === 'function') {
      const st = window.NotesState && window.NotesState.state;
      if (!st || st.selectedId !== route.noteId) window.NotesPage.selectNote(route.noteId);
    }
    return true;
  }

  function onNavigate() {
    if (!ready || applying) return;
    if (window.location.hash === build(cur)) return;   // popstate + hashchange çift tetiklenmesi
    applying = true;
    try { apply(parse(window.location.hash)); } finally { applying = false; }
    writeNow(true);                                     // ulaşılamayan rota → görünen ekranın adresi
  }

  async function boot() {
    const sess = window.SinyalciSession;
    if (sess && sess.ready) { try { await sess.ready; } catch (_) { /* yoksay */ } }
    // index.html startApp watchlist + ilk sembolü belirleyene kadar bekle (adres erken ezilmesin)
    if (window.AppRouterGate) {
      try { await Promise.race([window.AppRouterGate, new Promise(r => setTimeout(r, 8000))]); } catch (_) { /* yoksay */ }
    }
    applying = true;
    try { apply(parse(window.location.hash)); } catch (e) { console.error('AppRouter restore', e); } finally { applying = false; }
    ready = true;
    writeNow(true);
  }

  async function copyLink(btn) {
    writeNow(false);
    const href = window.location.href;
    let ok = false;
    try {
      if (window.navigator && window.navigator.clipboard && window.navigator.clipboard.writeText) {
        await window.navigator.clipboard.writeText(href);
        ok = true;
      }
    } catch (_) { ok = false; }
    if (btn) {
      const prev = btn.textContent;
      btn.textContent = ok ? '✓ Kopyalandı' : 'Adres çubuğundan kopyalayın';
      setTimeout(() => { btn.textContent = prev; }, 1500);
    }
    return ok;
  }

  window.AppRouter = { parse, build, setTab, update, setWatchlist, setShareToken, initialCockpit, takePendingBt, copyLink,
    get state() { return { ...cur }; } };

  if (typeof window.addEventListener === 'function') {
    window.addEventListener('popstate', onNavigate);
    window.addEventListener('hashchange', onNavigate);
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot);
  else setTimeout(boot, 0);
})();
