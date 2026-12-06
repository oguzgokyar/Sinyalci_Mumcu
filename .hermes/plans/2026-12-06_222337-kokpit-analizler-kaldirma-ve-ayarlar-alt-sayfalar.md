# Kokpit Analizler Kaldırma + Ayarlar Alt Sayfaları — Plan rev 1

- tarih: 2026-12-06 22:23 UTC
- durum: onay bekliyor ("başla")
- ilişkili plan: `.hermes/plans/2026-12-06_212337-uzman-inceleme-modu-ve-erisim-korumasi.md` (rev 3) — Faz 4 "Kullanıcılar sekmesi" bu plandaki **Ayarlar → Admin** alt sayfasına taşınır.
- dokunulmayacak: karar zinciri, `autopilot_engine`, `screener_engine`, `sweep_reversal`, `live_feed`, Sinyaller modülleri, Strateji sekmesi, mevcut ayar input ID'leri ve `PUT /settings` davranışı

## 1. Sistem taraması (kodda doğrulandı)

### 1a. Kokpit → Analizler bağımlılıkları
| Katman | Yer | Not |
|---|---|---|
| UI bar | `ui/index.html:197-205` `#cockpit-subtabs` (Canlı Durum / Analizler) | |
| UI sarmalayıcı | `:206` `<div id="cockpit-subtab-live">` … `:404` kapanış | grafik ve kartları sarar |
| UI panel | `:406-440` `#cockpit-subtab-analytics` (`ck-an-*`: tarih seçici, teşhis, piyasa, beklenti, gün otopsisi) | |
| **Tuzak** | `:1508` `switchTab`: `tab==='cockpit' && chart && window.activeCockpitSubtab==='live'` | `activeCockpitSubtab` yalnız `cockpit_analytics.js`'de tanımlı → JS silinip bu satır kalırsa Kokpit'e dönüşte grafik genişliği yeniden uygulanmaz |
| UI çağrıları | `:1987` (sembol değişimi), `:2123-2125` (`signals_tick`), `:4097` (açılışta bir kez), `:4103-4107` (30 sn poll), `:4131` `<script>` | |
| JS modülü | `ui/cockpit_analytics.js` (337 satır) | başka modül kullanmıyor |
| API | `routes.py:179-195` `GET /cockpit/analytics` | |
| Servis | `src/execution/cockpit_analytics.py` (514 satır) | yalnız bu rota ve testler içe aktarıyor |
| Testler | `tests/test_cockpit_analytics.py` (3 test), `tests/ui_chart_stability.test.cjs` 2 test (`analytics rejects late day response`, `leaving analytics invalidates…`) | |
| Vault | `04_Gelisme_ve_Hafiza/Kokpit_Analizler_Sekmesi_2026-12-01.md`, `01_Mimari/Iletisim_ve_Port_Haritasi.md:27`, `00_Index.md` | |

Karar zinciri, otopilot, tarama, pozisyon yönetimi bu modülü **hiç** kullanmıyor → kaldırma işlem mantığını etkilemez.

**Analizler'de olup Sinyaller'de olmayanlar (kaybolacak):**
- Geçmiş gün otopsisi (tarih seçerek o günün kâr/zarar, açılan/kapanan, sembol kırılımı) — UI'da başka yerde yok (`/daily-stats` API'si var ama arayüzde kullanılmıyor).
- Run 35 OOS beklentisi vs canlı 30 gün karşılaştırması.
- BSL/SSL mesafeleri ve piyasa karakteri **Sinyaller'de zaten var** (`signals_view_service`, `sweep_anatomy`).

Yük etkisi: açılışta 1 istek + Analizler açıkken 30 sn poll + her `signals_tick`'te yeniden çekim kalkar; ~850 satır kod ve 1 API ucu azalır (ölçüm: uç 34 ms, 2,6 KB).

### 1b. Ayarlar sayfası
- `#tab-settings` (`index.html:965-1177`): başlık (Hepsini Aç/Kapat, Tüm Ayarları Kaydet) + 4 akordiyon: `acc-broker`, `acc-feeds`, `acc-llm`, `acc-shields`; JS `loadSettingsForForm`, `saveAllSettings`, `testTarget`, `toggleSettingsAccordion`, `toggleAllSettingsAccordions` (`:2183-2330`).
- Testler `tests/test_ui_settings_accordion.py`: 16 input ID, 4 akordiyon gövdesi varsayılan `hidden`, `testTarget` butonlarında `stopPropagation`.
- **Bulgu:** bu sayfadaki alanlardan yalnız **haber karartma dakikaları** canlı sisteme bağlı (`routes.py:39,64,598`). Broker, veri sağlayıcı anahtarları, LLM ve Telegram alanları kaydediliyor ama **hiçbir kod okumuyor**.
- Sağ kenar çubuğu (`#sidebar-watchlist`: kasa + pariteler) tüm sekmelerde görünüyor → Ayarlar'a sol menü eklenince masaüstünde 3 sütun olur.
- `test_ui_sidebar.py` `#tab-cockpit`/`#tab-operations`'ı `<div id="tab-operations"` / `<div id="tab-strategy"` çapalarıyla dilimliyor → Ayarlar değişikliği bunları etkilemez.

### 1c. Ön koşul
`ui/index.html` ve `tests/ui_chart_stability.test.cjs` başka oturumların commit edilmemiş değişikliklerini taşıyor (Strateji alt sekmeleri, odak testleri). İki iş de bu dosyalara dokunur → **önce K9** (bekleyen 15 dosyanın commit'i).

## 2. İş A — Kokpit Analizler'i kaldırma (~1 saat)

Adımlar (tek commit):
1. `index.html`: `#cockpit-subtabs` barını ve `#cockpit-subtab-analytics` panelini sil; `#cockpit-subtab-live` açılış/kapanış satırlarını birlikte kaldır (içerik aynen kalır, div dengesi korunur).
2. `:1508` → `if (tab === 'cockpit' && chart) {` (tuzak kapanır).
3. `:1987`, `:2123-2125`, `:4097`, `:4103-4107` analytics satırlarını sil; `:4131` script etiketini sil.
4. `ui/cockpit_analytics.js` sil.
5. `routes.py:179-195` rotayı ve `src/execution/cockpit_analytics.py`'yi sil (K-A1).
6. `tests/test_cockpit_analytics.py` sil; `ui_chart_stability.test.cjs`'den 2 analytics testini çıkar.
7. Vault: Analizler notuna `durum:: kaldırıldı (2026-12-xx)` + gerekçe, port haritasından satırı çıkar, `00_Index.md` açıklamasını güncelle, test raporu.

Yeni testler (`tests/test_ui_cockpit_single_view.py`):
- `test_cockpit_has_no_analytics_subtab` (`cockpit-subtabs`, `ck-subtab-btn-analytics`, `cockpit-subtab-analytics`, `ck-an-` yok)
- `test_no_reference_to_cockpit_analytics_anywhere` (`ui/`, `src/` içinde `cockpit_analytics`, `activeCockpitSubtab`, `loadCockpitAnalytics`, `/cockpit/analytics` yok)
- `test_switch_tab_cockpit_resizes_chart_without_subtab_flag` (Node: `switchTab('cockpit')` → `chart.applyOptions({width})` çağrılır)
- `test_cockpit_analytics_route_removed` (`GET /api/v1/cockpit/analytics` → 404)
- `test_div_balance`, mevcut `test_ui_sidebar.py` aynen yeşil

Kabul: tam paket yeşil; Chromium'da Kokpit → İşlemler → Kokpit geçişinde grafik genişliği doğru, `Runtime.exceptionThrown` yok, masaüstü + 390 px ekran görüntüsü.

## 3. İş B — Ayarlar alt sayfaları (sol menü)

### Yerleşim
```
Masaüstü (md+)                       Mobil (<md)
┌──────────┬────────────────────┐    ┌─────────────────────────┐
│ ⚙ Sistem │  [seçili sayfa]    │    │ [Sistem][Kullanıcı][Admin]  ← yatay sekme
│ 👤 Kullanıcı│                 │    ├─────────────────────────┤
│ 🛡 Admin  │                   │    │ [seçili sayfa]          │
└──────────┴────────────────────┘    └─────────────────────────┘
```
- `#tab-settings` içinde `flex flex-col md:flex-row`; sol menü `#settings-nav` (`md:w-48`), içerik `#settings-content` (`flex-1 min-w-0`).
- Sayfalar: `#settings-page-system`, `#settings-page-user`, `#settings-page-admin`; menü düğmeleri `#settings-nav-system|user|admin`.
- Geçiş: `ui/settings/settings_shell.js` → `switchSettingsPage(id)`; son sayfa `localStorage`'da; yalnız açılan sayfanın verisi yüklenir (arka plan poll yok).
- K-B3: Ayarlar sekmesinde sağdaki kasa/parite kenar çubuğu gizlenir (`switchTab` içinde tek `classList.toggle`).

### Sayfa içerikleri
| Sayfa | İçerik | Kim görür | Ne zaman dolar |
|---|---|---|---|
| **Sistem** | Bugünkü 4 akordiyon + Hepsini Aç/Kapat + Tüm Ayarları Kaydet, **ID'ler aynen**. Canlıya bağlı olmayan alanlara küçük "henüz sisteme bağlı değil" etiketi (K-B4) | admin | şimdi |
| **Kullanıcı** | Profil (görünen ad, kullanıcı adı salt-okunur, rol), şifre değiştir, kendi aktif oturumlarım + son girişlerim (IP · cihaz · konum), diğer oturumlarımı kapat, çıkış | her giriş yapan | auth Faz 1 ile; o zamana kadar "Giriş sistemi etkinleştirildiğinde aktif olur" |
| **Admin** | (1) Kullanıcılar & sayfa izinleri (ekle, pasifleştir, şifre sıfırla, sil, izin işaretle ⚠), (2) Aktif oturumlar & giriş kayıtları (IP · cihaz · konum, oturum kapat), (3) Erişim kayıtları (sayfa açılışları, 403/429) | admin | auth Faz 1–2 ile; o zamana kadar yer tutucu |

Yetki etkisi (ana plana işlenecek): **Ayarlar sekmesi her giriş yapana görünür**, ama uzman yalnız **Kullanıcı** sayfasını görür; `Sistem` ve `Admin` + `/api/v1/settings*` + `/api/v1/admin/*` yalnız admin. Ana plandaki ayrı `#tab-users` sekmesi **açılmaz**.

K-B2: panic close, duraklat, otopilot, kasa sıfırlama yerlerinde kalır (başlık, İşlemler, Strateji); uzmanda zaten gizlenecekler. Admin sayfası yalnız kullanıcı/güvenlik yönetimi.

### Adımlar
- **B1 (şimdi, ~2 saat, tek commit):** kabuk + menü + Sistem sayfası (akordiyonlar taşınır) + Kullanıcı/Admin yer tutucuları + mobil yatay sekme + kenar çubuğu gizleme + K-B4 etiketleri.
- **B2 (auth Faz 1 ile):** Kullanıcı sayfası.
- **B3 (auth Faz 2 ile):** Admin sayfası (ana plandaki Faz 4'ün yerini alır).

Testler (B1, `tests/test_ui_settings_pages.py`):
- `test_settings_nav_has_three_pages_in_order` (Sistem, Kullanıcı, Admin)
- `test_system_page_contains_all_accordions` (4 akordiyon `#settings-page-system` içinde)
- `test_default_page_is_system_and_others_hidden`
- `test_settings_layout_min_w_0_and_mobile_horizontal` (`md:flex-row`, `min-w-0`, mobilde `overflow-x-auto`)
- `test_watchlist_sidebar_hidden_only_on_settings` (Node: `switchTab('settings')` gizler, `switchTab('cockpit')` gösterir)
- `test_switch_settings_page_loads_only_active_page` (Node)
- `test_unwired_fields_labeled` (broker/feeds/llm/telegram etiketli, haber karartma etiketsiz)
- `node --check ui/settings/settings_shell.js`, `test_div_balance`
- Mevcut `tests/test_ui_settings_accordion.py` **değişmeden** yeşil (16 input ID, 4 gövde `hidden`, `stopPropagation`).

Kabul: Sistem sayfasında kaydet → `PUT /settings` yanıtı ve haber karartma değeri önce/sonra aynı (`GET /settings` karşılaştırması, test değeri geri alınır); masaüstü + 390 px ekran görüntüsü (`vision_analyze`), yatay taşma yok, JS hatası yok.

## 4. Sıra ve efor
| Sıra | İş | Efor | Bağımlılık |
|---|---|---|---|
| 0 | K9: bekleyen 15 dosyanın commit'i | 15 dk | kullanıcı onayı |
| 1 | A — Analizler kaldırma | ~1 sa | K9 |
| 2 | B1 — Ayarlar kabuğu + Sistem | ~2 sa | K9 |
| 3 | B2 — Kullanıcı sayfası | ana plan Faz 1 içinde | auth |
| 4 | B3 — Admin sayfası | ana plan Faz 4 yerine | auth |

A ve B1 ayrı commit, ayrı geri alınabilir; yalnız statik dosyalar ve 1 rota silinir → yayın için uvicorn yeniden başlatma yalnız A'nın rota silimi için gerekir (UI değişiklikleri `/static/`'ten anında gelir).

## 5. Kararlar (varsayılan = önerilen)
| # | Karar | Önerilen | Alternatif |
|---|---|---|---|
| K-A1 | Analizler arka ucu | API + servis + testler de silinsin (ölü kod kalmasın; git geçmişinde durur) | Yalnız UI kaldır, API kalsın |
| K-A2 | Kaybolan "geçmiş gün otopsisi" | Kabul (şimdilik yok) | İleride İşlemler sekmesine küçük "gün seç" kartı |
| K-B2 | Admin sayfası kapsamı | Kullanıcı/izin/oturum/kayıt yönetimi; acil kontroller yerinde kalır | Panic/otopilot/kasa da Admin'e taşınsın |
| K-B3 | Ayarlar'da sağ kenar çubuğu | Gizle | Göster |
| K-B4 | Bağlı olmayan ayar alanları | "henüz bağlı değil" etiketi | Olduğu gibi bırak / kaldır |
| K-B5 | Kullanıcı/Admin sayfaları | Kabuk şimdi, içerik auth fazlarında | Hepsini auth ile birlikte yap |
