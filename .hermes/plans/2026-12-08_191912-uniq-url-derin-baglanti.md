# Uniq URL (Derin Bağlantı) — Uygulama Planı

> Durum: **ONAY BEKLİYOR** (kod yazılmadı). Onay kelimesi: "başla".
> Kapsam: yalnız `ui/` (tarayıcı tarafı). Sunucu, AuthGate, izinler, işlem motoru, WS, DB **değişmez**.

**Amaç:** Her sayfanın ve seçili kaydın adres çubuğunda tek bir adresi olsun. Böylece (1) sayfa yenilenince kaldığın yerden devam edersin, (2) linki kopyalayıp paylaşabilirsin, (3) linkle doğrudan ilgili ekrana gidersin.

**Mimari:** Adresin `#` sonrası kısmını (hash) kullanan küçük bir yönlendirici `ui/router.js` eklenir. Durum değişince adres **sadece tarayıcıda** güncellenir (`history.replaceState`/`pushState`). Sayfa açılınca adres okunur ve mevcut `switchTab` / `selectSymbol` / `SignalsPage` fonksiyonlarıyla aynı ekran kurulur. Sunucuya yeni istek, yeni endpoint ya da yeni zamanlayıcı eklenmez.

**Teknoloji:** Vanilla JS (mevcut IIFE modül deseni), `node --test` + pytest sarmalayıcı, CDP ile gerçek tarayıcı doğrulaması.

---

## 1. Mevcut Durum (kodda doğrulandı)

| Bulgu | Kanıt |
|---|---|
| Sekme durumu yalnız RAM'de: `let activeTab = 'cockpit'` | `ui/index.html` (`let activeTab`, ~1607) |
| `switchTab(tab)` sadece DOM gizle/göster + yükleyici çağırır; adres yazmaz | `ui/index.html` `function switchTab(` (~1638) |
| Açılışta her zaman Kokpit + `currentWatchlist[0]` seçilir | `ui/index.html` `async function startApp(` (~4206–4223) |
| Hiçbir dosyada `location.hash`, `pushState`, `popstate` yok | `grep` sonucu boş |
| Yalnız iki alt durum kalıcı: Ayarlar alt sayfası (`localStorage sinyalci.settingsPage`) ve Sinyaller katmanları | `ui/settings/settings_shell.js:5`, `ui/signals/signals_state.js:3` |
| Sunucu sadece `/` için `index.html` döner; diğer yollar 404 | `src/api/main.py:357-360` |
| Oturumsuz istek `303 → /login`; girişten sonra `location.replace('/')` | `src/security/gate.py:107`, `ui/auth/login.js:29` |
| Uzman izinleri `session.js` içinde `switchTab` sarmalanarak uygulanıyor | `ui/auth/session.js:114-131` |
| Sinyaller'de derin seçim zaten mümkün (`openTrade` önce `selected`, sonra `switchTab`) | `ui/signals/signals_page.js:254-270` |
| Backtest Lab açılınca `!st.shown` ise **ilk koşuyu** gösterir (deep link'i ezer) | `ui/bt.js:53` |
| Notlar açılınca `!selectedId` ise ilk notu seçer | `ui/notes/notes_page.js:448` |
| Başlangıç test durumu: **785 passed** (`PYTHONPATH=. .venv/bin/pytest tests -q`) | bu oturumda çalıştırıldı |

**Kök neden:** Uygulama tek sayfalık (SPA) ve tüm gezinme durumu bellekte; adres çubuğu hep `/`. Yenileme = sıfırdan başlangıç.

---

## 2. Neden Hash (`/#/...`) — Path (`/sinyaller/...`) değil

| Kriter | Hash `/#/sinyaller/...` (önerilen) | Path `/sinyaller/...` |
|---|---|---|
| Sunucu değişikliği | **Yok** | Catch-all route + `index.html` |
| AuthGate / izin haritası | **Dokunulmaz** (hash sunucuya gitmez) | Her yeni yol `permissions.allowed` + `test_every_api_get_route_is_classified` etkiler |
| Giriş sonrası geri dönüş | Tarayıcı 303'te hash'i korur; `login.js`'e 1 satır | `?next=` parametresi + açık yönlendirme (open redirect) koruması |
| Geri alma | `<script src="/static/router.js">` satırını silmek yeter | Sunucu + istemci geri alma |
| Görünüm | `…/#/sinyaller/canli/emir/123` | `…/sinyaller/canli/emir/123` |

Path daha temiz görünür ama sunucu ve güvenlik katmanına dokunur. Talep "sistem arızasına neden olmayacak" olduğu için **hash** öneriliyor (Karar K1).

---

## 3. Adres Şeması (Türkçe, okunur)

| Ekran | Adres örneği |
|---|---|
| Kokpit | `#/kokpit/XAUUSD/H1` |
| İşlemler | `#/islemler` |
| Sinyaller · Canlı · açık emir | `#/sinyaller/canli/emir/123` |
| Sinyaller · Canlı · aktif sinyal | `#/sinyaller/canli/sinyal/456` |
| Sinyaller · Canlı · radar | `#/sinyaller/canli/radar/XAUUSD` |
| Sinyaller · Geçmiş · sinyal | `#/sinyaller/gecmis/sinyal/456` |
| Sinyaller · Backtest işlemi | `#/sinyaller/backtest/kosu/52/islem/1834` |
| Sinyaller zaman dilimi (isteğe bağlı) | `…?tf=M15` (H1 varsayılan, yazılmaz) |
| Strateji | `#/strateji/ozet`, `#/strateji/grafik` |
| Ayarlar | `#/ayarlar/strateji`, `/sistem`, `/kullanici`, `/admin` |
| SMC Bilgi Bankası | `#/bilgi` |
| Backtest Lab | `#/backtest/kosu/52`, `#/backtest/deney/E19` |
| Notlar | `#/notlar/<uuid>` |

**Doğrulama kuralları (güvenlik):** sekme adı allowlist; sayılar `^[1-9]\d{0,9}$`; sembol `^[A-Z0-9]{3,12}$` ve watchlist'te olmalı; TF ∈ {H4,H1,M15}; deney kodu `^[A-Z][A-Z0-9_]{0,15}$`; not id UUID. Hash içeriği **hiçbir zaman** `innerHTML`'e yazılmaz. Geçersiz adres → sessizce en yakın geçerli ekran + adres düzeltilir.

**Geçmiş (Geri tuşu):** sekme değişimi `pushState` (Geri tuşu önceki sekmeye döner); sekme içi seçimler `replaceState` (geçmiş şişmez). (Karar K3)

---

## 4. Yük ve Risk Tablosu

| Bileşen | Ek maliyet |
|---|---|
| Durum değişiminde adres güncelleme | 1 mikro-görev + 1 `replaceState` (~µs), ağ yok |
| Açılışta adres okuma | 1 regex ayrıştırma; sonra kullanıcının tıklayacağı yükleyicinin **aynısı** çalışır |
| Sunucu / DB / WS | **0** |
| Yeni zamanlayıcı / polling | **0** |

**Yapılmayacaklar:** sunucu route'u, AuthGate/izin değişikliği, yeni endpoint, yeni `setInterval`, karar zinciri/işlem motoru değişikliği, `POST /market/symbol` sayısını artırma (açılış sembolü mevcut GET `/market/state?symbol=` yoluyla seçilir — bugünkü davranışla aynı), Kokpit'in açılış yüklerini yeniden sıralama (ayrı performans işi).

**Korunan yollar:** `src/**`, `config/**`, `data/**`, `ui/auth/session.js` izin mantığı, `ui/index.html` içinde `fetchLiveMarketData`…`renderPositionsData` bloğu (grafik testleri bu dilimi kesip çalıştırıyor).

**Geri alma tetikleyicisi:** yenilemede boş sayfa, sekme açılmaması, konsolda `AppRouter` hatası, test düşüşü. **Geri alma:** `index.html`'deki `router.js` script satırını sil → tüm kancalar `window.AppRouter &&` korumalı olduğu için no-op olur; sunucu yeniden başlatma gerekmez (statik dosya).

---

## 5. Fazlar (her faz ayrı commit, ayrı geri alınabilir)

### Faz 1 — Çekirdek yönlendirici (saf fonksiyonlar, DOM'a dokunmaz)
**Dosya:** Oluştur `ui/router.js` (~150 satır, IIFE, `window.AppRouter`).
- `parse(hash) → {tab, sub, params}` / `build(state) → '#/...'` — saf, test edilebilir.
- `sync(kind)` → `queueMicrotask` ile tek seferde `build(currentState())`; adres aynıysa yazmaz. `kind==='tab'` ise `pushState`, değilse `replaceState`.
- `restoring` bayrağı: açılış/geri tuşu sırasında `sync` susturulur (döngü yok).
- TR↔iç ad haritası: `kokpit→cockpit, islemler→operations, sinyaller→signals, strateji→strategy, ayarlar→settings, bilgi→knowledge, backtest→btlab, notlar→notes`.
**Test (RED→GREEN):** `tests/ui_router.test.cjs` + `tests/test_ui_router.py` (mevcut `test_ui_chart_stability.py` deseni):
`parse_roundtrip_all_routes`, `parse_rejects_bad_ids_and_symbols`, `parse_unknown_tab_falls_back_to_null`, `build_omits_default_tf`, `hash_never_reaches_innerHTML` (kaynakta `innerHTML` + `location.hash` yan yana yok).

### Faz 2 — Sekme seviyesi (yenilemede aynı sekme)
**Dosyalar:** `ui/index.html` (anchor: `function switchTab(` sonundaki `return true;` öncesi → `window.AppRouter && AppRouter.sync('tab')`; `<script src="/static/settings/settings_shell.js">` öncesine `<script src="/static/router.js"></script>`), `ui/index.html` `startApp()` sonu → `window.AppRouter && AppRouter.restore()`.
- `restore()` `await SinyalciSession.ready` sonrası çalışır → uzman yetkisi olmayan sekme linki açarsa mevcut `canSeeTab` kuralı ilk izinli sekmeye düşürür, adres düzeltilir (izin mantığı tekrar yazılmaz).
- Notlar'da kaydedilmemiş taslak varken Geri tuşu: `switchTab` `false` dönerse adres eski haline geri yazılır.
- `popstate` dinleyicisi: Geri/İleri → `restore()`.
**Testler:** `restore_switches_to_hash_tab`, `restore_denied_tab_falls_back_and_rewrites_hash`, `popstate_blocked_by_notes_draft_restores_url`, `switchTab_pushes_once_no_loop`.

### Faz 3 — Kokpit sembol + TF
**Dosya:** `ui/index.html`.
- `startApp()`'te `currentSymbol = currentWatchlist[0]` satırı → `currentSymbol = AppRouter.initialSymbol(currentWatchlist) || currentWatchlist[0]` (watchlist dışı sembol reddedilir). TF için aynı şekilde `currentTimeframe` + `tf-*` buton sınıfı.
- `selectSymbol` / `selectTimeframe` sonuna `AppRouter.sync('sub')`.
- Açılışta ek `POST /market/symbol` **yapılmaz**; mevcut ilk `fetchLiveMarketData(true)` zaten `?symbol=` ile doğru sembolü ister.
**Testler:** `cockpit_initial_symbol_from_hash`, `cockpit_rejects_symbol_not_in_watchlist`, `selectSymbol_updates_hash_replace`.

### Faz 4 — Sinyaller kaydı (paylaşımın asıl değeri)
**Dosyalar:** `ui/signals/signals_page.js`, `ui/signals/signals_bt_panel.js`.
- `restore()` Sinyaller için: `S().sidebarTab`, `S().tf`, `S().selected = {kind, …}` (bt için `S().bt.runId` de) **önce** atanır, sonra `switchTab('signals')` — `openTrade()` ile aynı kanıtlanmış yol; `onTabActivated` seçili varken varsayılan seçmez.
- `selectOpenOrder/selectSignal/selectRadar/selectBtTrade/setSidebarTab/setTimeframe` sonuna `AppRouter.sync('sub')`.
- `sinyal/456` aktif mi geçmiş mi: `selectSignal` zaten feed'e bakıp `kind`'ı belirliyor; detay URL'i ikisinde de aynı (`/signal/{id}`) → kapanmış sinyal linki de çalışır.
- Kayıt bulunamazsa (silinmiş/404): mevcut "Detay yüklenemedi" bildirimi gösterilir, ekran çökmez.
**Testler:** `signals_restore_open_order_before_tab_activation`, `signals_restore_bt_trade_sets_run_id`, `signals_selection_updates_hash`, `signals_404_keeps_page_usable`.

### Faz 5 — Alt sayfalar: Ayarlar, Strateji, Backtest Lab, Notlar
- `settings_shell.js` `switchSettingsPage` sonu → `sync('sub')`; `restore` hash'teki sayfayı `window.activeSettingsPage`'e yazar (localStorage hatırlama korunur, hash öncelikli).
- `strategy_guide.js` `switchStrategySubtab` sonu → `sync('sub')`.
- `bt.js`: `btLabShowRun` / `btLabShowExperiment` başarı yolunda `sync('sub')`; `loadBtLab` satır 53 → `if (!st.shown && st.runs.length) { const want = AppRouter && AppRouter.pendingBt(); want ? (want.kind==='exp' ? btLabShowExperiment(want.code) : btLabShowRun(want.id)) : btLabShowRun(st.runs[0].id); }`.
- `notes_page.js`: `selectNote` başarı yolunda `sync('sub')`; `loadList` satır 448'deki "ilk notu seç" öncesi `pendingNote()` kontrolü.
**Testler:** `settings_page_from_hash_overrides_localStorage`, `btlab_deep_link_beats_first_run`, `notes_deep_link_selects_note` (+ mevcut `ui_bt_equity_filter`, `ui_notes_page` suite'leri yeşil kalmalı).

### Faz 6 — Giriş sonrası aynı adrese dönüş + "Linki kopyala"
- `ui/auth/login.js:29` → `window.location.replace('/' + (location.hash || ''))` (303 yönlendirmesinde tarayıcı hash'i korur; sunucu değişmez). Yalnız `#/` ile başlayan hash kabul edilir.
- Sinyaller inceleyici başlığına küçük "🔗 Linki kopyala" düğmesi (`navigator.clipboard.writeText(location.href)`), uzmana da görünür (yazma işlemi değil).
**Testler:** `login_redirect_preserves_hash_only_hash_route`, `copy_link_button_present_for_expert`.

### Faz 7 — Gerçek tarayıcı doğrulaması + vault
- CDP senaryosu (`scripts/cdp_router_probe.py`): her rota için aç → **F5** → aynı ekran/kayıt mı; Geri/İleri; uzman hesapla yetkisiz link; çıkış→giriş→aynı adres; konsolda hata 0. Ekran görüntüsü kanıtı.
- Vault: `vault/01_Mimari/Sistem_Mimarisi.md` (yeni "Adres/Derin Bağlantı" bölümü), yeni `vault/01_Mimari/URL_Yonlendirme_ve_Derin_Baglanti.md`, `00_Index.md` wikilink, `Uygulama_Fazi_ve_Test_Raporu.md` test sayısı.

---

## 6. Kabul Kriterleri
1. Her sekmede ve Sinyaller/Backtest/Notlar seçili kayıtta **F5 → aynı ekran, aynı kayıt**.
2. Kopyalanan link başka tarayıcıda (girişten sonra) aynı ekranı açar.
3. Geri/İleri sekmeler arasında çalışır; sekme içi tıklamalar geçmişi şişirmez.
4. Uzman, izni olmayan sayfa linkiyle o sayfayı göremez (mevcut kural aynen).
5. Bozuk/eski link hata vermez, en yakın geçerli ekrana düşer.
6. Sunucu tarafı diff'i **boş** (`git diff --stat src/ config/` bu iş için 0 satır).
7. Testler: 785 mevcut + yeni Node suite'leri yeşil; konsolda yeni hata yok.

## 7. Uygulama Sırası ve Doğrulama
1. Başlangıç: `git status` — `ui/index.html`, `ui/bt.js`, `ui/signals/*` şu an **başka oturumun commitlenmemiş değişiklikleriyle kirli**. Önce kullanıcıya sor: o değişiklikler önce commitlensin mi (önerilen), yoksa sadece kendi hunk'larım mı ayrılarak commitlensin.
2. Faz 1→7 sırayla; her fazda RED → GREEN → `PYTHONPATH=. .venv/bin/pytest tests -q` → commit.
3. Statik dosya olduğu için deploy = sayfayı yenilemek (uvicorn restart gerekmez). Üretim worktree'si `/opt/data/Sinyalci` için ayrıca senkron gerekiyorsa push sonrası.

## 8. Kararlar

| # | Karar | Önerilen |
|---|---|---|
| K1 | Adres biçimi: hash `/#/sinyaller/...` mi, temiz path `/sinyaller/...` mi | **Hash** (sunucu/güvenlik katmanına dokunmaz; path ileride ayrı faz) |
| K2 | Adres dili | **Türkçe** (`kokpit`, `sinyaller`, `gecmis`) |
| K3 | Geri tuşu | **Sekme değişimi geçmişe girer, kayıt seçimi girmez** |
| K4 | Kapsam ilk sürüm | **Faz 1–4** (sekme + Kokpit + Sinyaller) önce canlıya; Faz 5–6 ikinci paket |
| K5 | "Linki kopyala" düğmesi | **Evet**, yalnız Sinyaller inceleyicisinde |
| K6 | Kirli çalışma ağacı | **Önceki oturumun değişikliklerini önce kendi commit'leriyle ayır**, sonra bu iş |
