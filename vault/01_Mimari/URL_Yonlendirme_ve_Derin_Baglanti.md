---
title: URL Yönlendirme ve Derin Bağlantı
created: 2026-12-08
type: architecture
tags: [ui, url, router, derin-baglanti, paylasim]
---

# URL Yönlendirme ve Derin Bağlantı (uniq URL)

- durum:: canli
- katman:: ui
- modul:: ui/router.js (window.AppRouter)
- sunucu_degisikligi:: yok

## Amaç
Her ekranın ve seçili kaydın tek bir adresi olsun: sayfa yenilenince kaldığı yerden devam, link paylaşımı, linkle doğrudan erişim. Bu değişiklikten önce gezinme durumu yalnız RAM'deydi (`let activeTab`, `currentSymbol`, `SignalsState.selected`); adres hep `/` olduğu için F5 her seferinde Kokpit'e ve watchlist'in ilk sembolüne dönüyordu.

## Neden hash (`/#/...`)
Hash sunucuya gitmez. Bu yüzden `src/api/main.py` (yalnız `/` → `index.html`), `AuthGate` (`303 → /login`) ve `permissions` hiç değişmedi. Tarayıcı 303 yönlendirmesinde hash'i korur. `ui/auth/login.js` girişten sonra yalnız `^#/[A-Za-z0-9_\-/?=&.%]{0,200}$` biçimindeki güvenli hash'e döner. Temiz path (`/sinyaller/...`) catch-all route, izin sınıflandırması ve `next=` açık yönlendirme koruması gerektirdiği için ayrı bir faza bırakıldı.

## Adres şeması
| Ekran | Adres |
|---|---|
| Kokpit | `#/kokpit/XAUUSD/M15` (H1 varsayılan, yazılmaz) |
| İşlemler / Bilgi | `#/islemler`, `#/bilgi` |
| Sinyaller | `#/sinyaller/canli/emir/123`, `/canli/sinyal/456`, `/canli/radar/XAUUSD`, `/gecmis/sinyal/456?tf=M15`, `/backtest/kosu/52/islem/1834` |
| Strateji | `#/strateji/ozet`, `#/strateji/grafik` |
| Ayarlar | `#/ayarlar/strateji\|sistem\|kullanici\|admin` |
| Backtest Lab | `#/backtest/kosu/52`, `#/backtest/deney/E19` |
| Notlar | `#/notlar/<uuid>` |

Doğrulama: sekme allowlist; id `^[1-9]\d{0,9}$`; sembol `^[A-Z0-9]{3,12}$` ve watchlist'te; TF ∈ H4/H1/M15; deney kodu `^[A-Z][A-Z0-9_]{0,23}$`; not UUID. Hash hiçbir zaman HTML'e yazılmaz (test: `router never writes hash content into HTML`).

## Akış
1. **Yazma:** Durum değiştiren fonksiyonlar `AppRouter.setTab(tab)` (yalnız `switchTab` başarılıysa) ve `AppRouter.update({...})` çağırır. Mikro görevde tek `history.pushState` (sekme değişimi) ya da `replaceState` (sekme içi seçim) yapılır; adres aynıysa yazılmaz. Bağlantı noktaları: `index.html` `switchTab`/`selectSymbol`/`selectTimeframe`/`renderSidebarWatchlist`, `signals_page.js` `syncAddress()` (tüm seçim, taraf ve TF değişimleri), `signals_bt_panel.js` `setRun`, `settings_shell.js` `switchSettingsPage`, `strategy_guide.js` `switchStrategySubtab`, `bt.js` `commitResultView`, `notes_page.js` seçim, oluşturma, kaydetme ve silme.
2. **Açılış:** `startApp` `window.AppRouterGate` kurar. Watchlist yüklenince `AppRouter.initialCockpit()` adresteki sembolü ve TF'yi uygular (ek `POST /market/symbol` yok; ilk `GET /market/state?symbol=` zaten doğru sembolü ister), ardından kapıyı açar. `router.boot()` önce `SinyalciSession.ready`'yi, sonra kapıyı bekler (8 sn güvenlik sınırı). Rotayı mevcut fonksiyonlarla uygular: Sinyaller için `SignalsPage.restoreSelection(route, {activate:false})` sekme açılmadan önce çalışır (`openTrade` ile aynı yol; feed ilk emri seçip linki ezmez). Ayarlar için `activeSettingsPage` önceden yazılır. Backtest Lab için `takePendingBt()` → `loadBtLab` en yeni koşu yerine linkteki koşuyu ya da deneyi açar. Notlar için sekme açıldıktan sonra `selectNote(id)` çağrılır.
3. **Geri/İleri:** `popstate` ve `hashchange` → `apply` → `writeNow(true)`. Ulaşılamayan rotada (uzman yetkisi, Notlar taslağı onayı reddedildi, watchlist dışı sembol, bilinmeyen sekme) adres görünen ekrana geri düzeltilir.
4. **Yetki:** İzin mantığı tekrar yazılmadı. `session.js`'in sardığı `switchTab` `false` dönerse rota uygulanmaz. Uzmanın `#/ayarlar/admin` linki `SETTINGS_ALLOWED_PAGES` → `#/ayarlar/kullanici` olur.
5. **Paylaşım:** Sinyaller inceleyici başlığında `#sig-copy-link` "🔗 Linki kopyala" düğmesi (`AppRouter.copyLink`) bekleyen adresi hemen yazar ve tam URL'yi panoya kopyalar. Uzmana da görünür; yazma işlemi değildir.

## Yük
Ağ isteği 0, zamanlayıcı 0, sunucu/DB/WS değişikliği 0 (test: `test_router_has_no_server_side_footprint`). Her durum değişimi en fazla 1 `replaceState`/`pushState` maliyeti getirir.

## Geri alma
`index.html`'deki `<script src="/static/router.js"></script>` satırı silinirse tüm kancalar `if (window.AppRouter)` korumasıyla no-op olur; statik dosya olduğu için restart gerekmez.

## Testler
`tests/ui_router.test.cjs` (28 Node: parse/build, güvenlik, açılış, yetki düşüşü, Geri/İleri, Kokpit, Sinyaller restore/404, alt sayfalar, kopyalama, login dönüşü), `tests/ui_bt_equity_filter.test.cjs` (+2: BT Lab adres + deep link önceliği), `tests/test_ui_router.py` (6: Node suite + index.html kablolama). Gerçek tarayıcı: `scripts/cdp_router_probe.py` (26 kontrol; geçici QA admin/uzman hesapları açar ve siler). Headless Chromium `--disable-dev-shm-usage` olmadan çalıştırılırsa (`/dev/shm` 64 MB) Sinyaller betikleri `ERR_INSUFFICIENT_RESOURCES` ile yüklenemez; bu bir test ortamı sorunu, uygulama hatası değil.

İlgili: [[01_Mimari/Sistem_Mimarisi]], [[04_Gelisme_ve_Hafiza/Uzman_Erisimi_Giris_ve_Yetki_2026-12-07]], [[01_Mimari/Notlar_Sayfasi_ve_Markdown_Deposu]]
