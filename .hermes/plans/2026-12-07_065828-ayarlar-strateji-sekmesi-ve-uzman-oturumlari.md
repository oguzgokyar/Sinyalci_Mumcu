# Ayarlar adı + Ayarlar → Strateji sayfası + uzmanda giriş geçmişini gizleme

- durum:: plan rev 2 (uygulayıcı seviyesi) — onay bekliyor ("başla")
- tarih:: 2026-12-07
- taban:: `7cfea8d` — bu turda ölçüldü: **703 passed** (pytest, 79 s) + **41 Node** pass
- kapsam:: UI (`ui/index.html`, `ui/settings/*`, `ui/auth/session.js`, `ui/strategy.js`) + `GET /api/v1/me/security` yanıtı + `src/security/permissions.py` haritası. Karar zinciri, `AutopilotEngine`, KV şeması ve kaydetme uçları **DEĞİŞMEZ**.

> rev 2 değişikliği: rev 1'deki üst seviye öneri; görev görev kopyala-yapıştır kod, testler, beklenen RED/GREEN sayıları ve doğrulama komutları eklendi. Kararlar K1–K7 önerilen varsayılanlarla işlendi; K8 (yeni bulgu) eklendi.
>
> **Plan kodu durumu:** plan modunda yazıldı, **çalıştırılmadı**. Yalnız taşıma betiği (`ast.parse`) ve `strategy_settings.js` (`node --check`) sözdizimi kontrolünden geçti. Taşıma betiğinin dayandığı çapaların `ui/index.html`'de tam bir kez geçtiği ve akordiyon bloklarının `<div>` dengesinin 0 olduğu salt-okunur bir probe ile ölçüldü. RED/GREEN sayıları beklentidir. "başla" gelince ilk iş, betiği `ui/index.html`'in scratch kopyası üzerinde çalıştırıp tam test paketini koşturmaktır.

---

## 0. Hedef
Üst menüdeki "Uygulama & API Ayarları" adını "Ayarlar" yap. Strateji sekmesindeki "Zincir Ayarları"nı Ayarlar'da yeni bir **Strateji** sayfasına taşı. Uzman hesapları kendi aktif oturumlarını görsün, giriş geçmişini görmesin.

## 1. Mevcut durum (bu turda kodla doğrulandı)

| Konu | Yer | Bugün |
|---|---|---|
| Menü adı | `ui/index.html:62` `#nav-settings` | `Uygulama & API Ayarları`; `tests/test_api.py:57` bu metni bekliyor |
| Uzmanda menü adı | `ui/auth/session.js` `applyRestrictions()` | uzmanda `Hesabım` yazıyor (K3: kalacak) |
| Zincir Ayarları | `ui/index.html` çapa `<!-- Strateji ayarları (yalnızca zincire bağlı olanlar) -->` … `</div><!-- /#strat-subtab-summary -->` | 6 akordiyon: `strat-acc-wallet`, `-lifecycle`, `-watchlist`, `-circuit`, `-mcal`, `-chart` (blok `<div>` dengesi 0, ölçüldü) |
| Strateji sekmesi yükleyicileri | `ui/index.html` `switchTab()` → `tab === 'strategy'` | `loadStrategyPipeline`, `loadMarketCalendar`, `loadWatchlistCheckboxes` (kasa formu + `loadCircuitConfig`), `loadSignalLifecycleSettings`, `loadChartDisplayConfig` |
| Ayarlar kabuğu | `ui/settings/settings_shell.js` | `PAGES=['system','user','admin']`, varsayılan `system` |
| Haber karartma dk | Ayarlar → Sistem → `acc-shields` (`set-news-before/after`), `loadSettingsForForm`/`saveAllSettings` | `AppSettings` içinde canlıya bağlı tek alan (`PUT /settings` → `news_service.apply_blackout_minutes`) |
| Uzman izin haritası | `src/security/permissions.py` `PAGE_API_MAP['strategy']` | pipeline + `market-calendar` + `signals/lifecycle` + `circuit-breaker` GET'leri. `market-calendar` yalnız `strategy` ile açılıyor; diğer ikisi `operations` ile de açık |
| Giriş geçmişi | `src/api/auth_routes.py:132` `my_security()` + `ui/settings/account_pages.js:93-94` | uzmana `logins` (son 20: IP, şehir, cihaz) dönüyor ve "Giriş geçmişim" kartında gösteriliyor |

## 2. Yaklaşım
Taşıma yeni bir uç eklemiyor: akordiyonlar **aynı DOM ID'leri ve aynı `save*`/`load*` fonksiyonlarıyla** `#settings-page-strategy` bölümüne taşınıyor. Bu sayfanın yükleme mantığı küçük bir modülde (`ui/settings/strategy_settings.js`) duruyor, böylece paylaşılan `ui/index.html` dosyasında yalnız taşıma yapılıyor. Giriş geçmişini sunucu gizliyor (`/me/security` uzmana `logins: []` döner); arayüz yalnız `show_logins` bayrağına uyuyor.

## 3. Kararlar (önerilen varsayılanlar — "başla" bunlarla uygular)

| # | Karar | Uygulanan varsayılan |
|---|---|---|
| K1 | Ayarlar sol menüsü | **Strateji · Sistem · Kullanıcı · Admin**; ilk açılış Strateji, sonra son seçilen sayfa (`localStorage`) |
| K2 | Haber karartma dakikaları | **Strateji → "6. Haber Kalkanı"**; Telegram alanları Sistem'de kalır |
| K3 | Uzmanda menü adı | **"Hesabım" kalır** |
| K4 | Kokpit grafik mum sayısı | **Sistem → "5. Kokpit Grafik & Mum Sayısı"** (`acc-chart`) |
| K5 | Strateji izni olan uzman zincir ayarlarını okuyabilsin mi | **Hayır**: `PAGE_API_MAP['strategy']` yalnız pipeline. `market-calendar` sadece admin'e açık; lifecycle ve circuit-breaker `operations` izniyle açık kalır |
| K6 | Kasa + Devre Kesici birleşimi | **Bu işte yok**; yalnız yeni sıralama: 1 Kasa, 2 Devre Kesici, 3 Sinyal Ömrü, 4 Pariteler, 5 Takvim, 6 Haber |
| K7 | Aktif çekirdek kartı | **Ekle**: salt okunur, `/strategy/pipeline` `params` alanından gelir, yeni uç yok |
| K8 | **Yeni bulgu:** `SettingsManager.save_settings` gizli alanları `**********` olarak yazıyor (aşağıda §8) | **Bu işte düzeltilmez**, ayrı plan: gizli alanlar git'te izlenen `config/app_settings.json` dışına taşınmalı |

---

## 4. Ön hazırlık (2 dk)

```bash
cd /opt/data/Sinyalci_Mumcu
git status --short ui src tests            # beklenen: yalnız ?? satırları (izlenen dosyada değişiklik yok)
git diff --quiet HEAD -- ui/index.html && echo CLEAN   # beklenen: CLEAN
cp ui/index.html /opt/data/cache/scratch/index_before_ayarlar_strateji.html
```
`CLEAN` gelmezse durun. Başka bir oturum `ui/index.html` dosyasını düzenliyor demektir: diff'i okuyun ve kullanıcıya sorun.

Tüm komutlar repo kökünden çalışır. Kısaltmalar:
```bash
PY="env -u PYTHONHOME PYTHONPATH=. .venv/bin/python"
PT="env -u PYTHONHOME PYTHONPATH=. .venv/bin/pytest -q -p no:cacheprovider"
NODE_UI="env TZ=UTC node --test tests/ui_chart_stability.test.cjs"
```

---

## Görev 1 — Uzman yalnız aktif oturumlarını görür (T3)

### 1a. RED testleri
`tests/test_auth_access.py` dosyasında `test_change_own_password` fonksiyonunun hemen altına ekleyin:

```python
def test_me_security_expert_sees_sessions_not_login_history(auth_env):
    client, *_ = auth_env
    _login(client, "uzman1", EXPERT_PW)
    r = client.get("/api/v1/me/security")
    assert r.status_code == 200
    d = r.json()
    assert d["show_logins"] is False and d["logins"] == []
    assert len(d["sessions"]) == 1 and d["sessions"][0]["current"] is True


def test_me_security_admin_keeps_login_history(auth_env):
    client, *_ = auth_env
    _login(client, "admin", ADMIN_PW)
    d = client.get("/api/v1/me/security").json()
    assert d["show_logins"] is True
    assert len(d["logins"]) >= 1 and d["logins"][0]["success"] == 1
    assert len(d["sessions"]) >= 1
```

`tests/ui_chart_stability.test.cjs` dosyasının **sonuna** ekleyin:

```js
function userPageEnv(role, security) {
  const e = environment();
  const root = e.node('settings-user-root'); root.querySelectorAll = () => [];
  e.ctx.SinyalciSession = { me: { username: 'u1', display_name: 'U1', role, pages: ['cockpit'], page_catalog: [], auth_enabled: true }, logout() {} };
  e.ctx.fetch = async () => ({ ok: true, status: 200, json: async () => security });
  e.load('ui/settings/account_pages.js');
  return { e, root };
}
const SEC = { sessions: [{ id: 's1', current: true, ip: '1.2.3.4', last_seen: '2026-12-07T06:00:00Z' }],
  logins: [{ ts: '2026-12-07T06:00:00Z', success: 1, ip: '1.2.3.4' }] };

test('expert user page shows active sessions but never login history', async () => {
  const { e, root } = userPageEnv('expert', { ...SEC, show_logins: false });
  await e.ctx.loadSettingsUserPage();
  assert.match(root.innerHTML, /Aktif oturumlarım/);
  assert.match(root.innerHTML, /bu cihaz/);
  assert.doesNotMatch(root.innerHTML, /Giriş geçmişim/);
});

test('admin user page keeps login history card', async () => {
  const { e, root } = userPageEnv('admin', { ...SEC, show_logins: true });
  await e.ctx.loadSettingsUserPage();
  assert.match(root.innerHTML, /Aktif oturumlarım/);
  assert.match(root.innerHTML, /Giriş geçmişim/);
});
```
Not: uzman testinde yanıtta `logins` dolu olsa da kart çizilmemeli. Arayüzün `show_logins` bayrağına uyduğunu kanıtlar.

Çalıştırın:
```bash
$PT tests/test_auth_access.py -k me_security     # beklenen: 2 failed (KeyError 'show_logins')
$NODE_UI 2>&1 | grep -E "^ℹ (pass|fail)"         # beklenen: pass 42, fail 1 (uzman testi)
```

### 1b. Uygulama
`src/api/auth_routes.py`, `my_security` fonksiyonunu tamamen değiştirin:

```python
@auth_router.get("/api/v1/me/security")
def my_security(request: Request):
    u = current_user(request)
    if not u.get("id"):
        return {"sessions": [], "logins": [], "show_logins": False}
    store = get_store()
    sessions = store.list_sessions(u["id"])
    for s in sessions:
        s["current"] = s["id"] == u.get("sid")
    # Uzman yalnız aktif oturumlarını görür; giriş geçmişi (IP/konum dökümü) yalnız admin'e döner.
    is_admin = u.get("role") == "admin"
    return {"sessions": sessions,
            "logins": store.list_logins(u["id"], limit=20) if is_admin else [],
            "show_logins": is_admin}
```

`ui/settings/account_pages.js`:
- Satır 69: `let sec = { sessions: [], logins: [] };` → `let sec = { sessions: [], logins: [], show_logins: false };`
- Satır 93–94'teki iki kart satırını aşağıdakiyle değiştirin:
```js
      <div class="${CARD}"><div class="text-xs font-bold text-gray-200">Aktif oturumlarım</div><div id="acc-sessions" class="space-y-2">${sessionRows(sec.sessions)}</div></div>
      ${sec.show_logins ? `<div id="acc-logins" class="${CARD}"><div class="text-xs font-bold text-gray-200">Giriş geçmişim (son 20)</div>${loginRows(sec.logins, false)}</div>` : ''}`;
```

`ui/index.html`, Kullanıcı sayfası açıklaması (`<section id="settings-page-user"` altında):
- eski: `<p class="text-xs text-gray-400">Profil, şifre değiştirme, aktif oturumlarınız ve giriş geçmişiniz (IP · cihaz · konum).</p>`
- yeni: `<p class="text-xs text-gray-400">Profil, şifre değiştirme ve aktif oturumlarınız (IP · cihaz · konum).</p>`

### 1c. GREEN + commit
```bash
node --check ui/settings/account_pages.js && echo OK
$PT tests/test_auth_access.py                    # beklenen: 34 passed
$NODE_UI 2>&1 | grep -E "^ℹ (pass|fail)"         # beklenen: pass 43, fail 0
git add src/api/auth_routes.py ui/settings/account_pages.js ui/index.html tests/test_auth_access.py tests/ui_chart_stability.test.cjs
git commit -m "feat(auth): experts see only active sessions; login history admin-only (/me/security show_logins)"
```
Uyarı: `git add ui/index.html` dosyanın tamamını sahneye alır. Önce `git diff ui/index.html` çalıştırın; yalnız bu açıklama satırı değişmiş olmalı.

---

## Görev 2 — Menü adı "Ayarlar" (T1)

### 2a. RED
`tests/test_api.py`, `test_serve_index_html` içinde:
- eski: `    assert "Uygulama & API Ayarları" in res.text`
- yeni:
```python
    assert ">Ayarlar</button>" in res.text
    assert "Uygulama & API Ayarları" not in res.text
```
`tests/test_ui_settings_pages.py` sonuna:
```python
def test_nav_label_is_ayarlar():
    assert re.search(r'id="nav-settings"[^>]*>\s*Ayarlar\s*</button>', _h())
```
```bash
$PT tests/test_api.py::test_serve_index_html tests/test_ui_settings_pages.py::test_nav_label_is_ayarlar   # beklenen: 2 failed
```

### 2b. Uygulama (`ui/index.html`, patch ile)
1. `>Uygulama & API Ayarları</button>` → `>Ayarlar</button>`
2. `  <!-- SEKME 3: UYGULAMA & API AYARLARI                                -->` → `  <!-- SEKME 3: AYARLAR (Strateji / Sistem / Kullanıcı / Admin)          -->`

### 2c. GREEN + commit
```bash
$PT tests/test_api.py tests/test_ui_settings_pages.py   # beklenen: hepsi passed
git diff --stat   # yalnız ui/index.html, tests/test_api.py, tests/test_ui_settings_pages.py
git add ui/index.html tests/test_api.py tests/test_ui_settings_pages.py
git commit -m "feat(ui): rename top nav 'Uygulama & API Ayarları' to 'Ayarlar'"
```

---

## Görev 3 — Strateji izni zincir ayarlarını okumaz (K5)

### 3a. RED
`tests/test_auth_access.py`, `test_expert_reads_follow_page_map` altına:
```python
def test_strategy_page_permission_does_not_open_settings_reads():
    assert perm.allowed("expert", ["strategy"], "GET", "/api/v1/strategy/pipeline")
    for p in ("/api/v1/operations/market-calendar", "/api/v1/signals/lifecycle",
              "/api/v1/signals/lifecycle/config", "/api/v1/operations/circuit-breaker"):
        assert not perm.allowed("expert", ["strategy"], "GET", p), p
    # İşlemler sayfası kendi uçlarını korur
    assert perm.allowed("expert", ["operations"], "GET", "/api/v1/operations/circuit-breaker")
```
Aynı dosyadaki `ADMIN_ONLY_GET` kümesine `"/api/v1/operations/market-calendar"` ekleyin:
```python
ADMIN_ONLY_GET = {
    "/api/v1/strategy", "/api/v1/news/calendar", "/api/v1/settings",
    "/api/v1/feed/biquote/raw", "/api/v1/journal/{day}", "/api/v1/logs/export", "/api/v1/smt/matrix",
    "/api/v1/operations/market-calendar",   # Ayarlar → Strateji (admin) — 07.12 taşıma
}
```
```bash
$PT tests/test_auth_access.py -k "strategy_page_permission or every_api_get"   # beklenen: 1 failed, 1 passed
```

### 3b. Uygulama
`src/security/permissions.py`:
```python
    "strategy": ("/api/v1/strategy/pipeline",),   # zincir ayarları Ayarlar → Strateji'de (yalnız admin)
```
(eski 4 öğeli demetin yerine)

### 3c. GREEN + commit
```bash
$PT tests/test_auth_access.py    # beklenen: 35 passed
git add src/security/permissions.py tests/test_auth_access.py
git commit -m "fix(security): strategy page permission no longer opens chain-settings reads (market-calendar admin-only)"
```

---

## Görev 4 — `ui/settings/strategy_settings.js` modülü (yükleyici, haber kalkanı, çekirdek kartı)

### 4a. RED (Node)
`tests/ui_chart_stability.test.cjs` sonuna:
```js
test('strategy settings page runs each chain loader once, fills news minutes, core card escapes', async () => {
  const e = environment(); const calls = []; const tabs = [];
  for (const f of ['loadWatchlistCheckboxes', 'loadSignalLifecycleSettings', 'loadMarketCalendar', 'loadStrategyPipeline'])
    e.ctx[f] = () => calls.push(f);
  e.ctx.fetch = async () => ({ ok: true, status: 200, json: async () => ({ shields: { news_blackout_before_min: 60, news_blackout_after_min: 20 } }) });
  e.load('ui/settings/strategy_settings.js');
  e.ctx.loadStrategySettingsPage(); await settle();
  assert.equal(JSON.stringify(calls), JSON.stringify(['loadWatchlistCheckboxes', 'loadSignalLifecycleSettings', 'loadMarketCalendar', 'loadStrategyPipeline']));
  assert.equal(String(e.node('set-news-before').value), '60');
  assert.equal(String(e.node('set-news-after').value), '20');
  e.ctx.renderStrategyCoreCard({ params: { strategy_core: 'sweep_reversal', r_min_atr: 1, r_max_atr: 4.5, sl_mode: 'structural',
    entry_mode: 'confirm', lot_mode: 'risk_pct', tp_r: 2, closed_only: true } });
  const html = e.node('strat-core-card').innerHTML;
  assert.match(html, /Sweep\+CHoCH/); assert.match(html, /1–4\.5 ATR/); assert.match(html, /TP 2R/);
  e.ctx.renderStrategyCoreCard({ params: { strategy_core: '<img src=x>' } });
  assert.doesNotMatch(e.node('strat-core-card').innerHTML, /<img/);
  e.ctx.switchTab = t => tabs.push(`${t}:${e.ctx.activeSettingsPage}`);
  e.ctx.goToStrategySettings();
  assert.equal(JSON.stringify(tabs), JSON.stringify(['settings:strategy']));
});

test('news blackout save sends full settings payload with only shields changed and validates range', async () => {
  const e = environment(); const sent = [];
  e.ctx.alert = () => {};
  e.ctx.fetch = async (url, opts) => {
    if (opts && opts.method === 'PUT') { const b = JSON.parse(opts.body); sent.push(b); return { ok: true, status: 200, json: async () => ({ settings: b }) }; }
    return { ok: true, status: 200, json: async () => ({ broker: { broker_type: 'PAPER' }, notifications: { telegram_chat_id: '42' },
      shields: { news_blackout_before_min: 45, news_blackout_after_min: 15 } }) };
  };
  e.load('ui/settings/strategy_settings.js');
  e.node('set-news-before').value = '60'; e.node('set-news-after').value = '20';
  await e.ctx.saveNewsBlackout();
  assert.equal(sent.length, 1);
  assert.equal(sent[0].broker.broker_type, 'PAPER');
  assert.equal(sent[0].notifications.telegram_chat_id, '42');
  assert.equal(sent[0].shields.news_blackout_before_min, 60);
  assert.equal(sent[0].shields.news_blackout_after_min, 20);
  e.node('set-news-before').value = '5';           // ShieldsConfig: before 15–120 → gönderilmez
  await e.ctx.saveNewsBlackout();
  assert.equal(sent.length, 1);
});
```
```bash
$NODE_UI 2>&1 | grep -E "^ℹ (pass|fail)"   # beklenen: pass 43, fail 2 (ENOENT strategy_settings.js)
```

### 4b. Uygulama: yeni dosya `ui/settings/strategy_settings.js`
```js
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
      <div class="text-[10px] text-gray-500 mt-1">Salt okunur. Bu kurallar buradan değişmez; değişiklik önce Backtest Lab'da ölçülür (tek karar zinciri).</div>`;
  }

  function loadStrategySettingsPage() {
    PAGE_LOADERS.forEach((fn) => { if (typeof window[fn] === 'function') window[fn](); });
    loadNewsBlackout();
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
```

`ui/strategy.js`, `loadStrategyPipeline` içinde:
- eski: `      if (window.renderStrategyGuide) window.renderStrategyGuide(d);`
- yeni:
```js
      if (window.renderStrategyGuide) window.renderStrategyGuide(d);
      if (window.renderStrategyCoreCard) window.renderStrategyCoreCard(d);   // Ayarlar → Strateji çekirdek kartı (aynı fetch)
```

### 4c. GREEN + commit
```bash
node --check ui/settings/strategy_settings.js && node --check ui/strategy.js && echo OK
$NODE_UI 2>&1 | grep -E "^ℹ (pass|fail)"   # beklenen: pass 45, fail 0
git add ui/settings/strategy_settings.js ui/strategy.js tests/ui_chart_stability.test.cjs
git commit -m "feat(ui): strategy settings module (page loader, news blackout save, read-only core card)"
```

---

## Görev 5 — Akordiyonları Ayarlar → Strateji'ye taşı (T2)

### 5a. RED testleri (Python)

`tests/test_ui_settings_pages.py`:

**(i)** `test_settings_nav_has_three_pages_in_order` fonksiyonunu şununla değiştirin:
```python
def test_settings_nav_has_four_pages_in_order():
    h = _h()
    nav = re.search(r'<nav id="settings-nav".*?</nav>', h, re.DOTALL)
    assert nav, "#settings-nav eksik"
    ids = re.findall(r'id="settings-nav-(\w+)"', nav.group(0))
    assert ids == ["strategy", "system", "user", "admin"]
    labels = re.findall(r"<span>(Strateji|Sistem|Kullanıcı|Admin)</span>", nav.group(0))
    assert labels == ["Strateji", "Sistem", "Kullanıcı", "Admin"]
    for p in ids:
        assert f"switchSettingsPage('{p}')" in nav.group(0)
```
**(ii)** `test_system_page_contains_all_accordions_and_save` içindeki demete `"acc-chart"` ekleyin:
`for acc in ("acc-broker", "acc-feeds", "acc-llm", "acc-shields", "acc-chart"):`

**(iii)** `test_default_page_is_system_and_others_hidden` fonksiyonunu şununla değiştirin:
```python
def test_default_page_is_strategy_and_others_hidden():
    h = _h()
    assert not re.search(r'<section id="settings-page-strategy"[^>]*class="[^"]*\bhidden\b', h)
    for p in ("system", "user", "admin"):
        assert re.search(rf'<section id="settings-page-{p}"[^>]*class="[^"]*\bhidden\b', h), p
    assert re.search(r'id="settings-nav-strategy"[^>]*aria-current="page"[^>]*bg-blue-600', h)
    assert not re.search(r'id="settings-nav-system"[^>]*aria-current="page"', h)
```
**(iv)** `test_unwired_fields_labeled_wired_news_not` fonksiyonunu ikiye bölün:
```python
def test_unwired_fields_labeled_on_system_page():
    sys_html = _section(_h(), "system")
    for k in ("broker", "feeds", "llm", "telegram"):
        assert f'data-unwired="{k}"' in sys_html, k
    assert 'data-wired="news-blackout"' not in sys_html


def test_news_blackout_on_strategy_page_telegram_on_system():
    h = _h()
    strat, sys_html = _section(h, "strategy"), _section(h, "system")
    assert 'data-wired="news-blackout"' in strat and "saveNewsBlackout()" in strat
    for fid in ("set-news-before", "set-news-after"):
        assert f'id="{fid}"' in strat and f'id="{fid}"' not in sys_html
        lbl = re.search(rf'<label[^>]*>([^<]*)</label>\s*<input[^>]*id="{fid}"', strat)
        assert lbl and "bağlı değil" not in lbl.group(1)
    assert 'id="set-tg-token"' in sys_html and 'id="set-tg-chat"' in sys_html
```
**(v)** `test_expert_ui_hides_every_write_control` içindeki fonksiyon demetine `"saveNewsBlackout"` ekleyin. Son satırı şununla değiştirin:
```python
    assert "#settings-nav-admin" in js and "#settings-nav-system" in js and "#settings-nav-strategy" in js
    assert "#strat-settings-link" in js
```
**(vi)** Dosya sonuna yeni testler:
```python
STRAT_ACC_ORDER = ("strat-acc-wallet", "strat-acc-circuit", "strat-acc-lifecycle", "strat-acc-watchlist",
                   "strat-acc-mcal", "strat-acc-news")


def test_strategy_settings_page_holds_chain_accordions_in_order():
    from test_ui_strategy_accordion import REQUIRED_STRATEGY_IDS
    sec = _section(_h(), "strategy")
    pos = [sec.index(f'id="{a}-body"') for a in STRAT_ACC_ORDER]
    assert pos == sorted(pos)
    for i in REQUIRED_STRATEGY_IDS:
        assert f'id="{i}"' in sec, i
    assert 'id="strat-core-card"' in sec and "toggleAllStrategyAccordions(true)" in sec
    for n, title in enumerate(("Sanal Kasa", "Devre Kesici & Günlük Limit", "Sinyal Yaşam Döngüsü",
                               "Radar & Otopilot Pariteleri", "Piyasa Takvimi Kalkanı", "Haber Kalkanı"), 1):
        assert f">{n}. {title}" in sec, title


def test_strategy_tab_has_no_settings_accordions():
    h = _h()
    tab = h[h.index('<div id="tab-strategy"'):h.index('<div id="tab-settings"')]
    for bad in ("strat-acc-", "saveWalletConfig", "Zincir Ayarları", "chart-candle-count"):
        assert bad not in tab, bad
    assert 'id="strat-settings-link"' in tab and "goToStrategySettings()" in tab
    assert "&amp; ayarlar" not in tab
    sw = re.search(r"function switchTab\(tab\) \{.*?\n    \}\n", h, re.DOTALL).group(0)
    strat_branch = sw.split("tab === 'strategy'", 1)[1].split("} else if", 1)[0]
    for fn in ("loadMarketCalendar", "loadWatchlistCheckboxes", "loadSignalLifecycleSettings", "loadChartDisplayConfig"):
        assert fn not in strat_branch, fn


def test_strategy_settings_module_wired():
    h = _h()
    assert '<script src="/static/settings/strategy_settings.js"></script>' in h
    assert h.index('/static/settings/account_pages.js') < h.index('/static/settings/strategy_settings.js')
    r = subprocess.run(["node", "--check", "ui/settings/strategy_settings.js"], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
```

`tests/test_ui_strategy_accordion.py`: `STRATEGY_ACCORDION_SECTIONS` listesine `"strat-acc-news",` ekleyin. `REQUIRED_STRATEGY_IDS` değişmez.

`tests/test_live_feed_ws.py`, `test_strategy_page_has_chart_candle_count_accordion` fonksiyonunu şununla değiştirin:
```python
def test_system_settings_page_has_chart_candle_count_accordion():
    html = Path("ui/index.html").read_text(encoding="utf-8")
    assert "strat-acc-chart" not in html
    assert re.search(r'id="acc-chart-body"[^>]*class="[^"]*\bhidden\b[^"]*"', html)
    assert 'id="acc-chart-chevron"' in html
    assert 'id="chart-candle-count"' in html
    assert 'id="chart-cfg-badge"' in html
    assert "function loadChartDisplayConfig" in html
    assert "function saveChartDisplayConfig" in html
    assert "'acc-chart'" in html
    sys_html = re.search(r'<section id="settings-page-system".*?</section><!-- /#settings-page-system -->', html, re.DOTALL).group(0)
    assert 'id="chart-candle-count"' in sys_html
    assert html.count("<div") == html.count("</div>")
```

### 5b. RED testleri (Node)
`tests/ui_chart_stability.test.cjs`, `'settings shell shows one page and loads only the active page'` testini şununla değiştirin:
```js
test('settings shell opens strategy first and loads only the active page', () => {
  const e = environment(); let sys = 0, strat = 0, chart = 0;
  e.ctx.loadSettingsForForm = () => { sys++; }; e.ctx.loadStrategySettingsPage = () => { strat++; };
  e.ctx.loadChartDisplayConfig = () => { chart++; };
  const store = {}; e.ctx.localStorage = { getItem: k => store[k] ?? null, setItem: (k, v) => { store[k] = v; } };
  e.load('ui/settings/settings_shell.js');
  assert.equal(e.ctx.onSettingsTabActivated(), 'strategy'); assert.equal(strat, 1); assert.equal(sys, 0);
  assert.equal(e.node('settings-page-strategy').classList.contains('hidden'), false);
  assert.equal(e.node('settings-page-system').classList.contains('hidden'), true);
  assert.equal(e.ctx.switchSettingsPage('system'), 'system'); assert.equal(sys, 1); assert.equal(chart, 1); assert.equal(strat, 1);
  assert.equal(e.ctx.switchSettingsPage('admin'), 'admin'); assert.equal(sys, 1);
  assert.equal(e.node('settings-page-admin').classList.contains('hidden'), false);
  assert.equal(e.node('settings-page-system').classList.contains('hidden'), true);
  assert.match(e.node('settings-nav-admin').className, /bg-blue-600/);
  assert.doesNotMatch(e.node('settings-nav-strategy').className, /bg-blue-600/);
  assert.equal(e.ctx.switchSettingsPage('bogus'), 'strategy'); assert.equal(strat, 2);
  e.ctx.switchSettingsPage('user'); e.ctx.activeSettingsPage = undefined;
  assert.equal(e.ctx.onSettingsTabActivated(), 'user'); assert.equal(strat, 2);
});
```
`'settings shell limits expert to the user page and loads account pages'` testinde:
- ilk satırdaki tanımlara `let st=0;` ekleyin ve `e.ctx.loadStrategySettingsPage=()=>{st++;};` yazın,
- `assert.equal(e.ctx.switchSettingsPage('system'),'user');` satırının altına `assert.equal(e.ctx.switchSettingsPage('strategy'),'user');assert.equal(st,0);` ekleyin,
- `usr` beklentisini `3` yerine `4` yapın (bir çağrı daha var),
- `e.ctx.SETTINGS_ALLOWED_PAGES=['system','user','admin'];` → `['strategy','system','user','admin']`.

Dosya sonuna:
```js
test('strategy tab only refreshes the pipeline (chain settings moved to Ayarlar)', () => {
  const e = environment(); const h = fs.readFileSync('ui/index.html', 'utf8');
  const a = h.indexOf('    function switchTab(tab) {'), b = h.indexOf('    function isTwoDecSymbol(', a);
  const calls = [];
  const stubs = ['loadStrategyPipeline', 'loadMarketCalendar', 'loadWatchlistCheckboxes', 'loadSignalLifecycleSettings', 'loadChartDisplayConfig']
    .map(f => `function ${f}(){calls.push('${f}');}`).join('');
  vm.runInContext(`let activeTab='cockpit';let chart=null;` + stubs + h.slice(a, b), Object.assign(e.ctx, { calls }));
  vm.runInContext("switchTab('strategy')", e.ctx);
  assert.equal(JSON.stringify(calls), JSON.stringify(['loadStrategyPipeline']));
});
```
```bash
$PT tests/test_ui_settings_pages.py tests/test_ui_strategy_accordion.py tests/test_live_feed_ws.py 2>&1 | tail -3
# beklenen: yaklaşık 9 failed (nav, default, news, tab, holds, module, expert-hide, accordion news, chart); geri kalanı passed
$NODE_UI 2>&1 | grep -E "^ℹ (pass|fail)"   # beklenen: fail 3 (shell strategy, expert strategy, switchTab strategy)
```

### 5c. Uygulama: `ui/index.html` taşıma betiği (çapalara göre, satır numarası kullanmaz)
Aşağıdaki betiği `/opt/data/cache/scratch/move_strategy_settings.py` olarak kaydedin ve **bir kez** çalıştırın: `$PY /opt/data/cache/scratch/move_strategy_settings.py`. Her çapanın tam bir kez geçtiğini kontrol eder; bir kontrol başarısız olursa dosyaya hiç yazmaz.

```python
"""Ayarlar → Strateji taşıma: ui/index.html üzerinde sabit çapalarla tek seferlik düzenleme (satır no. yok)."""
from pathlib import Path

P = Path("ui/index.html")
h = P.read_text(encoding="utf-8")
assert "settings-page-strategy" not in h, "betik zaten çalışmış"
assert h.count("<div") == h.count("</div>")


def one(src, s):
    n = src.count(s)
    assert n == 1, (n, s[:90])
    return src.index(s)


def bal(block, name):
    d = block.count("<div") - block.count("</div>")
    assert d == 0, (name, d)
    return block


def sub1(src, old, new):
    one(src, old)
    return src.replace(old, new, 1)


# ---- 1) Strateji sekmesindeki "Zincir Ayarları" kartını kes, akordiyonları ayır ----
W_START = "    <!-- Strateji ayarları (yalnızca zincire bağlı olanlar) -->\n"
W_END = "    </div><!-- /#strat-subtab-summary -->"
i, j = one(h, W_START), one(h, W_END)
wrapper = bal(h[i:j], "wrapper")
ANCH = {
    "wallet": "          <!-- Accordion 2: Sanal Kasa & Devre Kesici -->\n",
    "lifecycle": "          <!-- Accordion 3: Sinyal Yaşam Döngüsü (TTL) -->\n",
    "watchlist": "          <!-- Accordion 4: Radar & Otopilot Pariteleri -->\n",
    "circuit": "          <!-- Accordion 5: Devre Kesici & Günlük Limit -->\n",
    "mcal": "          <!-- Accordion 6: Piyasa Takvimi Kalkanı (tatil, kapalı seans, NY rollover) -->\n",
    "chart": "          <!-- Accordion 6: Kokpit Grafik & Mum Sayısı -->\n",
}
order = list(ANCH)
pos = {k: one(wrapper, v) for k, v in ANCH.items()}
assert [pos[k] for k in order] == sorted(pos.values())
STACK_END = "\n        </div>\n      </div>\n\n    </div>\n"
end_all = wrapper.rindex(STACK_END) + 1
assert wrapper[end_all:] == STACK_END[1:], repr(wrapper[end_all:])
blocks = {}
for n, k in enumerate(order):
    b = pos[order[n + 1]] if n + 1 < len(order) else end_all
    blocks[k] = bal(wrapper[pos[k]:b], k)
assert 'id="chart-candle-count"' in blocks["chart"]

# Yeni sıra numaraları ve yorumlar (K6: birleştirme yok)
blocks["circuit"] = sub1(blocks["circuit"], ">4. Devre Kesici & Günlük Limit</span>", ">2. Devre Kesici & Günlük Limit</span>")
blocks["lifecycle"] = sub1(blocks["lifecycle"], ">2. Sinyal Yaşam Döngüsü (TTL)</span>", ">3. Sinyal Yaşam Döngüsü (TTL)</span>")
blocks["watchlist"] = sub1(blocks["watchlist"], ">3. Radar & Otopilot Pariteleri</span>", ">4. Radar & Otopilot Pariteleri</span>")
for k, t in {"wallet": "1: Sanal Kasa & Risk", "circuit": "2: Devre Kesici & Günlük Limit",
             "lifecycle": "3: Sinyal Yaşam Döngüsü (TTL)", "watchlist": "4: Radar & Otopilot Pariteleri",
             "mcal": "5: Piyasa Takvimi Kalkanı"}.items():
    blocks[k] = blocks[k].replace(ANCH[k], f"          <!-- Strateji {t} -->\n", 1)

CHEVRON = ('<svg id="{id}-chevron" class="w-4 h-4 text-gray-400 transform transition-transform duration-200" fill="none" '
           'stroke="currentColor" viewBox="0 0 24 24">\n                  <path stroke-linecap="round" stroke-linejoin="round" '
           'stroke-width="2" d="M19 9l-7 7-7-7"></path>\n                </svg>')
INPUT_CLS = "w-full bg-dark-950 border border-gray-800 rounded p-1.5 text-gray-100 font-num text-xs"

NEWS = f"""          <!-- Strateji 6: Haber Kalkanı (AppSettings.shields → PUT /settings; ui/settings/strategy_settings.js) -->
          <div class="bg-dark-950/80 border border-gray-800 rounded-lg overflow-hidden shadow transition-all">
            <div onclick="toggleStrategyAccordion('strat-acc-news', event)" class="flex justify-between items-center p-3 bg-dark-900 hover:bg-dark-800/60 cursor-pointer select-none transition">
              <div class="flex items-center gap-2">
                {CHEVRON.format(id='strat-acc-news')}
                <span class="font-bold text-gray-200 text-xs">6. Haber Kalkanı</span>
              </div>
              <span class="text-[10px] text-emerald-300 bg-emerald-950/60 border border-emerald-800/70 px-1.5 py-0.5 rounded" data-wired="news-blackout" title="Haber karartma dakikaları canlı haber kalkanına anında uygulanır.">Haber Karartma Aktif</span>
            </div>
            <div id="strat-acc-news-body" class="hidden p-3.5 border-t border-gray-800/70 bg-dark-950/40 space-y-2.5">
              <p class="text-[11px] text-gray-400">Yüksek etkili haberden önce ve sonra <b>yeni işlem açılmaz</b>; açık pozisyonların SL/TP yönetimi ve radar sürer.</p>
              <div class="grid grid-cols-2 gap-2">
                <div>
                  <label class="block text-[11px] text-gray-400 mb-1">Haber Öncesi Karartma (Dk):</label>
                  <input type="number" id="set-news-before" value="45" min="15" max="120" step="5" class="{INPUT_CLS}" />
                </div>
                <div>
                  <label class="block text-[11px] text-gray-400 mb-1">Haber Sonrası Karartma (Dk):</label>
                  <input type="number" id="set-news-after" value="15" min="5" max="60" step="5" class="{INPUT_CLS}" />
                </div>
              </div>
              <button type="button" onclick="saveNewsBlackout()" class="w-full bg-blue-600 hover:bg-blue-700 text-white font-bold py-1.5 rounded text-xs transition">
                Haber Kalkanı Ayarlarını Kaydet
              </button>
            </div>
          </div>

"""

HDR_BTN = "bg-dark-800 hover:bg-dark-700 border border-gray-700 text-gray-300 px-2.5 py-1.5 rounded text-xs transition"
SECTION = f"""        <!-- Sayfa: Strateji (zincirin canlıya bağlı ayarları; ID'ler Strateji sekmesinden taşındı — ui/settings/strategy_settings.js) -->
        <section id="settings-page-strategy" data-settings-section="strategy" class="space-y-4">
        <div class="flex flex-wrap items-center justify-between border-b border-gray-800 pb-2 gap-2">
          <div>
            <h2 class="text-sm font-bold text-gray-100 flex items-center gap-2">
              <span>Strateji Ayarları</span>
              <span class="text-[10px] text-blue-400 font-normal bg-blue-950 border border-blue-800 px-1.5 py-0.5 rounded">Canlı Hot-Reload</span>
            </h2>
            <p class="text-xs text-gray-400">Karar zincirinin canlıya bağlı ayarları: kasa ve risk, devre kesici, sinyal ömrü, pariteler, piyasa takvimi, haber kalkanı. Kayıt canlı motora anında uygulanır.</p>
          </div>
          <div class="flex items-center gap-2">
            <button type="button" onclick="toggleAllStrategyAccordions(true)" class="{HDR_BTN}">Hepsini Aç</button>
            <button type="button" onclick="toggleAllStrategyAccordions(false)" class="{HDR_BTN}">Hepsini Kapat</button>
          </div>
        </div>
        <!-- Aktif çekirdek (salt okunur): /api/v1/strategy/pipeline params — renderStrategyCoreCard -->
        <div id="strat-core-card" class="bg-dark-900 border border-gray-800 rounded-lg p-3 text-[11px] text-gray-300 font-num">Aktif çekirdek yükleniyor...</div>
        <div class="space-y-2.5 text-xs">
{blocks['wallet']}{blocks['circuit']}{blocks['lifecycle']}{blocks['watchlist']}{blocks['mcal']}{NEWS}        </div>
        </section><!-- /#settings-page-strategy -->

"""
bal(SECTION, "SECTION")

LINK = """    <!-- Zincir ayarları Ayarlar → Strateji sayfasına taşındı (ui/settings/strategy_settings.js) -->
    <div id="strat-settings-link" class="bg-dark-900 border border-gray-800 rounded p-3 shadow flex flex-wrap items-center justify-between gap-2 text-[11px] text-gray-400">
      <span>Kasa &amp; risk, devre kesici, sinyal ömrü, pariteler, piyasa takvimi ve haber kalkanı ayarları <b class="text-gray-200">Ayarlar › Strateji</b> sayfasında.</span>
      <button type="button" onclick="goToStrategySettings()" class="bg-blue-600 hover:bg-blue-500 text-white font-bold px-3 py-1 rounded text-[11px] transition whitespace-nowrap">Ayarlara git →</button>
    </div>
"""
h = h[:i] + LINK + h[j:]

# ---- 2) Strateji alt sekme ipucu ----
h = sub1(h, "Canlı karar zinciri &amp; ayarlar / Görsel strateji rehberi", "Canlı karar zinciri / Görsel strateji rehberi")

# ---- 3) Ayarlar sol menü: Strateji düğmesi (aktif) + Sistem pasif ----
ACTIVE = "settings-nav-btn shrink-0 md:w-full flex items-center gap-2 px-3 py-2 rounded text-xs font-bold text-white bg-blue-600 transition text-left"
IDLE = "settings-nav-btn shrink-0 md:w-full flex items-center gap-2 px-3 py-2 rounded text-xs font-semibold text-gray-400 hover:text-white hover:bg-dark-800 transition text-left"
OLD_SYS = (f'          <button id="settings-nav-system" type="button" onclick="switchSettingsPage(\'system\')" '
           f'data-settings-page="system" aria-current="page" class="{ACTIVE}">')
NEW_SYS = (f'          <button id="settings-nav-strategy" type="button" onclick="switchSettingsPage(\'strategy\')" '
           f'data-settings-page="strategy" aria-current="page" class="{ACTIVE}">\n'
           '            <span aria-hidden="true">🎯</span><span>Strateji</span>\n'
           '          </button>\n'
           f'          <button id="settings-nav-system" type="button" onclick="switchSettingsPage(\'system\')" '
           f'data-settings-page="system" class="{IDLE}">')
h = sub1(h, OLD_SYS, NEW_SYS)

# ---- 4) Strateji bölümünü Sistem'den önce ekle; Sistem varsayılan gizli ----
SYS_COMMENT = "        <!-- Sayfa: Sistem (mevcut uygulama ayarları; ID'ler değişmedi) -->\n"
h = sub1(h, SYS_COMMENT, SECTION + SYS_COMMENT)
h = sub1(h, '<section id="settings-page-system" data-settings-section="system" class="space-y-4">',
         '<section id="settings-page-system" data-settings-section="system" class="hidden space-y-4">')

# ---- 5) Sistem → Bildirimler: haber alanlarını çıkar, başlığı sadeleştir ----
h = sub1(h, '<span class="font-bold text-gray-200 text-sm whitespace-nowrap">4. Bildirimler & Piyasa Kalkanları</span>',
         '<span class="font-bold text-gray-200 text-sm whitespace-nowrap">4. Bildirimler (Telegram)</span>')
h = sub1(h, '                  <span class="text-[10px] text-gray-400 font-mono bg-dark-950 px-2 py-0.5 rounded border border-gray-800">Telegram / News Blackout</span>\n', '')
h = sub1(h, '                  <span class="text-[10px] text-emerald-300 bg-emerald-950/60 border border-emerald-800/70 px-1.5 py-0.5 rounded" data-wired="news-blackout" title="Haber karartma dakikaları canlı haber kalkanına anında uygulanır.">Haber Karartma Aktif</span>\n', '')
OLD_NEWS_GRID = """              <div class="grid grid-cols-1 md:grid-cols-2 gap-3">
                <div>
                  <label class="text-gray-400 block mb-1">Haber Öncesi Karartma (Dk):</label>
                  <input type="number" id="set-news-before" value="45" class="w-full bg-dark-950 border border-gray-800 rounded p-1.5 font-num" />
                </div>
                <div>
                  <label class="text-gray-400 block mb-1">Haber Sonrası Karartma (Dk):</label>
                  <input type="number" id="set-news-after" value="15" class="w-full bg-dark-950 border border-gray-800 rounded p-1.5 font-num" />
                </div>
              </div>
"""
h = sub1(h, OLD_NEWS_GRID, '              <p class="text-[11px] text-gray-500">Haber karartma dakikaları: Ayarlar › Strateji › 6. Haber Kalkanı.</p>\n')

# ---- 6) Sistem → 5. Kokpit Grafik & Mum Sayısı (acc-chart; iç ID'ler aynı) ----
CHART_CHEVRON = CHEVRON.format(id="acc-chart").replace('class="w-4 h-4 text-gray-400', 'class="w-4 h-4 shrink-0 text-gray-400')
CHART_SYS = f"""
          <!-- Accordion 5: Kokpit Grafik & Mum Sayısı (görünüm ayarı; KV chart_display_config) -->
          <div class="bg-dark-900 border border-gray-800 rounded-lg shadow-xl overflow-hidden transition-all">
            <div onclick="toggleSettingsAccordion('acc-chart', event)" class="flex justify-between items-center gap-3 p-3.5 bg-dark-900 hover:bg-dark-800/60 cursor-pointer select-none transition">
              <div class="flex items-center gap-2.5 min-w-0">
                {CHART_CHEVRON}
                <div class="flex flex-wrap items-center gap-x-2 gap-y-1 min-w-0">
                  <span class="font-bold text-gray-200 text-sm whitespace-nowrap">5. Kokpit Grafik &amp; Mum Sayısı</span>
                  <span id="chart-cfg-badge" class="text-[10px] text-cyan-300 font-num bg-dark-950 px-1.5 py-0.5 rounded border border-gray-800">200 Mum</span>
                </div>
              </div>
            </div>
            <div id="acc-chart-body" class="hidden p-4 border-t border-gray-800/70 bg-dark-950/40 space-y-3">
              <p class="text-[11px] text-gray-400">Canlı Kokpit grafiğinde gösterilecek mum sayısını ayarlayın (50–500). Sağlayıcı REST tavanının (H1: 169, H4: 181, M15: 193) ötesi yerel Biquote arşivinden tamamlanır.</p>
              <div class="flex flex-wrap gap-1">
                <button type="button" onclick="setChartCountPreset(100)" class="px-2 py-0.5 rounded bg-dark-950 border border-gray-800 text-gray-300 text-[10px] font-num">100</button>
                <button type="button" onclick="setChartCountPreset(200)" class="px-2 py-0.5 rounded bg-emerald-950 border border-emerald-800 text-emerald-300 text-[10px] font-bold font-num">200 (Varsayılan)</button>
                <button type="button" onclick="setChartCountPreset(350)" class="px-2 py-0.5 rounded bg-dark-950 border border-gray-800 text-gray-300 text-[10px] font-num">350</button>
                <button type="button" onclick="setChartCountPreset(500)" class="px-2 py-0.5 rounded bg-dark-950 border border-gray-800 text-gray-300 text-[10px] font-num">500</button>
              </div>
              <div>
                <label class="block text-[11px] text-gray-400 mb-1">Gösterilecek Mum Sayısı:</label>
                <input type="number" id="chart-candle-count" step="10" min="50" max="500" value="200" class="w-full bg-dark-950 border border-gray-800 rounded p-1.5 text-gray-100 font-num text-xs" />
              </div>
              <button type="button" onclick="saveChartDisplayConfig()" class="w-full bg-blue-600 hover:bg-blue-700 text-white font-bold py-1.5 rounded text-xs transition">
                Grafik Mum Sayısını Kaydet
              </button>
            </div>
          </div>
"""
bal(CHART_SYS, "CHART_SYS")
SYS_TAIL = "          </div>\n        </div>\n        </section><!-- /#settings-page-system -->"
h = sub1(h, SYS_TAIL, "          </div>\n" + CHART_SYS + "        </div>\n        </section><!-- /#settings-page-system -->")

# ---- 7) Son kontroller ----
assert h.count("<div") == h.count("</div>"), "div dengesi"
assert h.count("<section") == h.count("</section>"), "section dengesi"
for i_ in ("set-news-before", "set-news-after", "chart-candle-count", "chart-cfg-badge", "wallet-balance-input",
           "sig-enabled", "circuit-enabled", "mcal-enabled", "strat-core-card", "strat-settings-link"):
    assert h.count(f'id="{i_}"') == 1, i_
tab = h[h.index('<div id="tab-strategy"'):h.index('<div id="tab-settings"')]
assert "strat-acc-" not in tab
P.write_text(h, encoding="utf-8")
print("OK: ui/index.html güncellendi")
```
Beklenen çıktı: `OK: ui/index.html güncellendi`.

### 5d. Uygulama: `ui/index.html` JS düzeltmeleri (patch aracıyla, her biri tek eşleşme)

1. `switchTab` içindeki Strateji dalı:
```js
      } else if (tab === 'strategy') {
        loadStrategyPipeline();
        loadMarketCalendar();
        loadWatchlistCheckboxes();
        loadSignalLifecycleSettings();
        loadChartDisplayConfig();
      } else if (tab === 'settings') {
```
→
```js
      } else if (tab === 'strategy') {
        // Zincir ayarları Ayarlar → Strateji'de (ui/settings/strategy_settings.js yükler)
        loadStrategyPipeline();
      } else if (tab === 'settings') {
```
2. `STRATEGY_SECTIONS` dizisinin son iki öğesi: `      'strat-acc-mcal',\n      'strat-acc-chart'\n    ];` → `      'strat-acc-mcal',\n      'strat-acc-news'\n    ];`
3. `const SETTINGS_SECTIONS = ['acc-broker', 'acc-feeds', 'acc-llm', 'acc-shields'];` → `const SETTINGS_SECTIONS = ['acc-broker', 'acc-feeds', 'acc-llm', 'acc-shields', 'acc-chart'];`
4. `loadSettingsForForm` içinden şu iki satırı silin (değerleri artık `loadNewsBlackout` yazıyor; tek sahip):
```js
        document.getElementById('set-news-before').value = cachedSettings.shields?.news_blackout_before_min || 45;
        document.getElementById('set-news-after').value = cachedSettings.shields?.news_blackout_after_min || 15;
```
5. `saveAllSettings` içinden şu iki satırı silin (`cachedSettings.shields` GET'ten ya da `saveNewsBlackout`'tan gelen değeri aynen gönderir):
```js
        cachedSettings.shields.news_blackout_before_min = parseInt(document.getElementById('set-news-before').value);
        cachedSettings.shields.news_blackout_after_min = parseInt(document.getElementById('set-news-after').value);
```
6. Yorum: `    // KOKPİT GRAFİK MUM SAYISI AYARI (Strateji sekmesi)` → `    // KOKPİT GRAFİK MUM SAYISI AYARI (Ayarlar › Sistem)`
7. Betik etiketi: `  <script src="/static/settings/account_pages.js"></script>` satırının hemen altına `  <script src="/static/settings/strategy_settings.js"></script>`

### 5e. Uygulama: kabuk ve oturum
`ui/settings/settings_shell.js`:
- Satır 1 yorumu: `Sistem / Kullanıcı / Admin` → `Strateji / Sistem / Kullanıcı / Admin`
- `const PAGES = ['system', 'user', 'admin'];` → `const PAGES = ['strategy', 'system', 'user', 'admin'];`
- `loaders` nesnesini değiştirin:
```js
  const loaders = {
    strategy: () => { if (typeof window.loadStrategySettingsPage === 'function') window.loadStrategySettingsPage(); },
    system: () => {
      if (typeof window.loadSettingsForForm === 'function') window.loadSettingsForForm();
      if (typeof window.loadChartDisplayConfig === 'function') window.loadChartDisplayConfig();
    },
    user: () => { if (typeof window.loadSettingsUserPage === 'function') window.loadSettingsUserPage(); },
    admin: () => { if (typeof window.loadSettingsAdminPage === 'function') window.loadSettingsAdminPage(); },
  };
```
- `onSettingsTabActivated`: `|| 'system');` → `|| 'strategy');`

`ui/auth/session.js`:
- `'#settings-nav-system', '#settings-nav-admin',` → `'#settings-nav-system', '#settings-nav-admin', '#settings-nav-strategy', '#strat-settings-link',`
- `'[onclick^="applySignalLifecyclePreset"]', '[onclick^="setChartCountPreset"]',` → `'[onclick^="applySignalLifecyclePreset"]', '[onclick^="setChartCountPreset"]', '[onclick^="saveNewsBlackout"]',`
- `window.SETTINGS_ALLOWED_PAGES = me.role === 'admin' ? ['system', 'user', 'admin'] : ['user'];` → `window.SETTINGS_ALLOWED_PAGES = me.role === 'admin' ? ['strategy', 'system', 'user', 'admin'] : ['user'];`

### 5f. GREEN + commit
```bash
for f in ui/settings/settings_shell.js ui/auth/session.js ui/settings/strategy_settings.js ui/strategy.js; do node --check $f || echo FAIL $f; done
$PT tests/test_ui_settings_pages.py tests/test_ui_strategy_accordion.py tests/test_live_feed_ws.py tests/test_ui_settings_accordion.py tests/test_ui_strategy_page.py tests/test_ui_sidebar.py tests/test_api.py
# beklenen: hepsi passed
$NODE_UI 2>&1 | grep -E "^ℹ (pass|fail)"   # beklenen: pass 46, fail 0
$PT tests 2>&1 | tail -2                    # beklenen: 711 passed (703 + 3 auth + 5 settings-pages)
git diff --stat                             # yalnız: ui/index.html ui/settings/settings_shell.js ui/auth/session.js + 5 test dosyası
git add ui/index.html ui/settings/settings_shell.js ui/auth/session.js tests/test_ui_settings_pages.py \
        tests/test_ui_strategy_accordion.py tests/test_live_feed_ws.py tests/ui_chart_stability.test.cjs
git commit -m "feat(ui): move chain settings to Ayarlar → Strateji page (news blackout in, chart count to Sistem); strategy tab loads pipeline only"
```
Sayı tutmazsa (ör. 710/712) eklenen ve kaldırılan test fonksiyonlarını yeniden sayın. Testi zayıflatarak sayıyı tutturmayın.

---

## Görev 6 — Canlıya alma ve gerçek tarayıcıda doğrulama

### 6a. Yeniden başlatma (`auth_routes.py` ve `permissions.py` değişti)
```bash
ps aux | grep [u]vicorn                      # PID'yi okuyun
kill <PID>                                   # pkill -f KULLANMAYIN (kendi kabuğunu da öldürür)
for i in $(seq 1 30); do sleep 2; curl -s -o /dev/null -w "%{http_code}\n" http://127.0.0.1:8000/api/v1/health | grep -q 200 && break; done
```

### 6b. Geçici QA hesapları (şifre ekrana basılmaz)
```bash
$PY scripts/auth_users.py create --username qa_admin --role admin --out /opt/data/cache/scratch/.creds_qa.json
$PY scripts/auth_users.py create --username qa_uzman --pages cockpit,strategy --out /opt/data/cache/scratch/.creds_qa.json
```

### 6c. CDP betiği `/opt/data/cache/scratch/cdp_ayarlar_strateji.py`
`/opt/data/cache/scratch/cdp_auth_ui.py` dosyasını şablon olarak kopyalayın (Chromium başlatma, `send`/`ev`, giriş akışı aynı). Değişiklikler:
- `CREDS = {c["role"]: c for c in json.load(open("/opt/data/cache/scratch/.creds_qa.json"))}`
- Girişten sonraki ölçüm bloğunu aşağıdakiyle değiştirin:
```python
        st = {}
        st["navLabel"] = await ev("document.getElementById('nav-settings').innerText.trim()")
        await ev("localStorage.removeItem('sinyalci.settingsPage');window.activeSettingsPage=undefined;window.alert=m=>{window.__alerts=(window.__alerts||[]).concat([m])}")
        await ev("switchTab('settings')"); await asyncio.sleep(4)
        st["settingsNav"] = await ev("['strategy','system','user','admin'].filter(p=>{const e=document.getElementById('settings-nav-'+p);return e&&getComputedStyle(e).display!=='none'})")
        st["page"] = await ev("window.activeSettingsPage")
        if role == "admin":
            st["core"] = await ev("document.getElementById('strat-core-card').innerText.slice(0,120)")
            st["newsBefore"] = await ev("document.getElementById('set-news-before').value")
            st["walletBal"] = await ev("document.getElementById('wallet-balance-input').value")
            st["stratTabAcc"] = await ev("document.querySelectorAll('#tab-strategy [id^=\"strat-acc-\"]').length")
            # Kaydet smoke: önce/sonra aynı olmalı (yüklenen değerler geri kaydediliyor)
            snap = """(async()=>{const g=async u=>(await fetch(u,{cache:'no-store'})).json();const s=await g('/api/v1/settings');
              const c=await g('/api/v1/operations/circuit-breaker');const o=await g('/api/v1/operations/summary');
              return JSON.stringify({shields:s.shields,notif:s.notifications,lc:await g('/api/v1/signals/lifecycle/config'),cb:c.config,
                mc:(await g('/api/v1/operations/market-calendar')).config,chart:await g('/api/v1/market/chart-config'),
                w:[o.risk_pct_per_trade,o.daily_drawdown_limit_pct,o.reentry_cooldown_min]})})()"""
            before = await ev(snap)
            for fn in ("saveNewsBlackout", "saveWalletConfig", "saveSignalLifecycleSettings", "saveCircuitConfig"):
                await ev(f"{fn}()"); await asyncio.sleep(1.5)
            after = await ev(snap)
            b, a = json.loads(before), json.loads(after)
            st["saveDiffKeys"] = [k for k in b if b[k] != a[k]]          # beklenen: []
            st["alerts"] = await ev("(window.__alerts||[]).length")       # beklenen: 4
            await ev("switchSettingsPage('system')"); await asyncio.sleep(3)
            st["sysChart"] = await ev("!!document.querySelector('#settings-page-system #chart-candle-count')")
            await ev("switchSettingsPage('user')"); await asyncio.sleep(3)
            st["userHasHistory"] = await ev("document.getElementById('settings-user-root').innerText.includes('Giriş geçmişim')")  # True
            await ev("switchTab('strategy')"); await asyncio.sleep(2)
            st["linkVisible"] = await ev("getComputedStyle(document.getElementById('strat-settings-link')).display!=='none'")  # True
        else:
            st["userText"] = await ev("document.getElementById('settings-user-root').innerText")
            st["hasSessions"] = "Aktif oturumlarım" in (st["userText"] or "")      # True
            st["hasHistory"] = "Giriş geçmişim" in (st["userText"] or "")          # False
            st.pop("userText")
            st["apiLogins"] = await ev("(async()=>(await (await fetch('/api/v1/me/security')).json()).logins.length)()")  # 0
            st["mcal403"] = await ev("(async()=>(await fetch('/api/v1/operations/market-calendar')).status)()")         # 403
            await ev("switchTab('strategy')"); await asyncio.sleep(2)
            st["linkHidden"] = await ev("getComputedStyle(document.getElementById('strat-settings-link')).display==='none'")  # True
        st["overflow"] = await ev("document.body.scrollWidth-window.innerWidth")   # <= 0
```
- Ekran görüntüsü yolu: `f"{OUT}/ayarlar_strateji_{role}_{w}.png"` (`OUT` klasörü `mkdir -p` ile oluşturulsun). Sekme `settings` için önce `switchTab('settings')` yeniden çağrılsın, sonra yakalansın.
- Döngü: `(("admin",1440,900),("expert",1440,900),("expert",390,844),("admin",390,844))`.

Çalıştırın: `env -u PYTHONHOME .venv/bin/python /opt/data/cache/scratch/cdp_ayarlar_strateji.py`

Kabul (her satır JSON):
- admin: `navLabel=="Ayarlar"`, `settingsNav==["strategy","system","user","admin"]`, `page=="strategy"`, `core` içinde `Sweep+CHoCH` ve `1–4.5 ATR`, `newsBefore=="45"`, `stratTabAcc==0`, `saveDiffKeys==[]`, `alerts==4`, `sysChart==true`, `userHasHistory==true`, `linkVisible==true`, `errs==[]`, `overflow<=0`.
- uzman: `navLabel=="Hesabım"`, `settingsNav==["user"]`, `page=="user"`, `hasSessions==true`, `hasHistory==false`, `apiLogins==0`, `mcal403==403`, `linkHidden==true`, `errs==[]`, `overflow<=0`.
- 4 ekran görüntüsünü `vision_analyze` ile inceleyin: başlık ve rozetlerde kesilme olmamalı, 390 px'te sol menü yatay kaymalı, akordiyon başlıkları sığmalı.

### 6d. Sistem "Tümünü Kaydet" smoke testi (`saveAllSettings` değişti)
Skill'deki bilinen davranış: boş Telegram Chat ID `null` yerine `""` olarak yazılır. Bunu dikkate alarak:
```bash
$PY -c "from src.common.settings_manager import SettingsManager as S;import json;open('/opt/data/cache/scratch/settings_before.json','w').write(S.load_settings().model_dump_json())"
```
Admin CDP oturumunda `switchTab('settings');switchSettingsPage('system')` → `saveAllSettings()` çalıştırın (alert stub'lı). Sonra:
```bash
$PY - <<'EOF'
import json
from src.common.settings_manager import SettingsManager as S
from src.common.settings_schema import AppSettings
b = json.load(open('/opt/data/cache/scratch/settings_before.json')); a = json.loads(S.load_settings().model_dump_json())
diff = [f"{s}.{k}" for s in b for k in (b[s] if isinstance(b[s], dict) else {}) if b[s].get(k) != a.get(s, {}).get(k)]
print("diff:", diff)                       # beklenen: [] veya yalnız ['notifications.telegram_chat_id']
if diff:
    S.save_settings(AppSettings.model_validate(b)); a2 = json.loads(S.load_settings().model_dump_json())
    print("restored identical:", a2 == b)  # beklenen: True
EOF
```
`shields` farkı çıkarsa durun: kayıt yolu bozulmuş demektir.

### 6e. Temizlik
```bash
$PY -c "from src.security.users import get_store as g;s=g();[print(u['username'], s.delete_user(u['id'])) for u in s.list_users() if u['username'] in ('qa_admin','qa_uzman')]"
rm -f /opt/data/cache/scratch/.creds_qa.json
$PY scripts/auth_users.py list             # qa_* yok; admin ve uzman1 duruyor
```

---

## Görev 7 — Vault senkronu + son commit
1. `vault/04_Gelisme_ve_Hafiza/Ayarlar_Strateji_Sayfasi_ve_Uzman_Oturumlari_2026-12-07.md` (yeni atomik not). İçerik: ne değişti (3 madde), taşınan ID listesi, yeni sıra, K1–K8, test sayıları, CDP sonuçları ve `durum:: canli`, `toplam_test:: 711_passed`, `node_test:: 46_passed` Dataview alanları.
2. `vault/04_Gelisme_ve_Hafiza/Uzman_Erisimi_Giris_ve_Yetki_2026-12-07.md`: "Arayüz" bölümünde "giriş geçmişim" ifadesi → "aktif oturumlarım (giriş geçmişi yalnız admin)". "Kurallar"a ekleyin: `strategy` izni yalnız `/strategy/pipeline`; `market-calendar` yalnız admin'e açık.
3. `vault/02_Cekirdek_Moduller/Karar_Zinciri_ve_Strateji_Sayfasi.md`: "Zincir Ayarları" → "Ayarlar › Strateji (`ui/settings/strategy_settings.js`)".
4. `vault/01_Mimari/Ayarlar_ve_Entegrasyonlar_Mimarisi.md`: sayfa listesi Strateji/Sistem/Kullanıcı/Admin; haber karartma Strateji'de, mum sayısı Sistem'de.
5. `vault/04_Gelisme_ve_Hafiza/Uygulama_Fazi_ve_Test_Raporu.md`: `toplam_test:: 711_passed` + tablo satırı. Satır başka bir oturumun yaptığı commit'lenmemiş değişiklikle çakışıyorsa kendi hunk'ınızı ayrı sahneleyin.
6. `vault/00_Index.md`: yeni notun wikilink'i.
```bash
git add <yukarıdaki 6 dosya tek tek>    # dizin ekleme yok (git add vault/ YASAK)
git commit -m "docs(vault): Ayarlar → Strateji page, expert sessions-only, test report (711 passed + 46 Node)"
```
Push yalnız kullanıcı "pushla" ya da "canlıya al" derse yapılır.

---

## 8. Riskler, ödünleşimler, açık noktalar
1. **K8, gizli alan hatası (yeni bulgu, kapsam dışı):** scratch'te bir deneme yaptım. `SettingsManager.save_settings`, `SecretStr` alanlarını `model_dump(mode="json")` ile `"**********"` olarak yazıyor. Maskeli değerle gidip gelen bir kayıt da gerçek anahtarı kaybediyor (`file has real secret: False`). Bugün canlı dosyada hiç gizli alan dolu değil, yani zarar yok. Yeni `saveNewsBlackout` da var olan `saveAllSettings` ile aynı yolu kullanıyor. Hata ayrıca düzeltilirse gerçek anahtarlar **git'te izlenen** `config/app_settings.json` dosyasına yazılır. Bu yüzden çözüm önce gizli alanları `.env` dosyasına ya da izlenmeyen bir dosyaya taşımak olmalı. Bu işte dokunulmuyor; ayrı plan öneriliyor.
2. **Paylaşılan `ui/index.html`:** taşıma betiği çapa bulamazsa yazmadan durur. Önce §4'teki temiz başlangıç kontrolü yapılır, snapshot `/opt/data/cache/scratch/index_before_ayarlar_strateji.html` adresinde. Geri dönmek için: `git checkout ui/index.html` ya da snapshot'ı geri kopyalayın.
3. **Alışkanlık değişikliği:** Ayarlar artık Strateji sayfasıyla açılıyor (K1). Daha önce Sistem'i açmış tarayıcılar `localStorage` sayesinde Sistem'de açılmaya devam eder.
4. **`goToStrategySettings` sonrası yükleme:** `switchTab('settings')` sırasında yalnız Strateji sayfasının yükleyicileri çalışır. Sistem sayfasının `GET /settings` çağrısı yapılmaz; ihtiyaç da yok.
5. **İşlemler izni olan uzman** `/signals/lifecycle` ve `/operations/circuit-breaker` uçlarını hâlâ okuyabilir (`/api/v1/signals` öneki). Bu bugünkü davranış; bu işte değişmiyor.
6. **Doğrulanmayan:** mobil Safari ve gerçek bir uzman cihazı; yalnız headless Chromium (1440/390) denenir.
7. **Geri alma:** her görev ayrı commit. Sorun çıkarsa `git revert <sha>`. Sunucu değişikliği yalnız Görev 1 ve 3'te; yeniden başlatma gerekir.

## 9. Uygulama sırası ve beklenen sayılar
| Görev | Commit | pytest | Node |
|---|---|---|---|
| 1 Uzman oturumları | `feat(auth)…` | 705 | 43 |
| 2 "Ayarlar" adı | `feat(ui): rename…` | 706 | 43 |
| 3 İzin haritası | `fix(security)…` | 707 | 43 |
| 4 strategy_settings.js | `feat(ui): strategy settings module…` | 707 | 45 |
| 5 Taşıma | `feat(ui): move chain settings…` | 711 | 46 |
| 6 Canlı + CDP | — | — | — |
| 7 Vault | `docs(vault)…` | 711 | 46 |
