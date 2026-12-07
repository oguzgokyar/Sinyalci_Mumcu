---
title: Ayarlar → Strateji Sayfası ve Uzmanda Yalnız Aktif Oturumlar
created: 2026-12-07
type: feature
tags: [ui, ayarlar, strateji, guvenlik, uzman-paylasim]
---

# Ayarlar → Strateji Sayfası ve Uzmanda Yalnız Aktif Oturumlar

- durum:: canli
- tarih:: 2026-12-07
- katman:: ui + api(auth) + security
- commit:: 22209b1, 7b3beaf, befca44, b0a136d, 2c21fc4
- toplam_test:: 711_passed
- node_test:: 46_passed
- canli_dogrulama:: CDP admin 1440/390 + uzman 1440/390, 0 JS hatası, kaydet smoke diff = [] (yalnız bilinen `telegram_chat_id` null→"" geri alındı)
- plan:: `.hermes/plans/2026-12-07_065828-ayarlar-strateji-sekmesi-ve-uzman-oturumlari.md`

## Ne değişti
1. **Menü adı:** "Uygulama & API Ayarları" → **"Ayarlar"** (uzmanda "Hesabım" kalır, `session.js`).
2. **Ayarlar → Strateji sayfası** (`#settings-page-strategy`, sol menüde ilk ve varsayılan). Strateji sekmesindeki "Zincir Ayarları" kartı buraya **aynı DOM ID'leri ve aynı `save*`/`load*` fonksiyonlarıyla** taşındı. Strateji sekmesinde yalnız `#strat-settings-link` ("Ayarlara git →", uzmanda gizli) kaldı; `switchTab('strategy')` artık yalnız `loadStrategyPipeline()` çağırır (4 gereksiz fetch kalktı).
3. **Uzman hesapları:** Kullanıcı sayfasında yalnız **Aktif oturumlarım** (Kapat + "bu cihaz"). `GET /api/v1/me/security` uzmana `logins: []`, `show_logins: false` döner (koruma sunucuda); admin aynı sayfada giriş geçmişini görmeye devam eder. Giriş kaydı tutulmaya devam eder (KVKK notu aynı).

## Yeni sıra (Ayarlar → Strateji)
| # | Akordiyon | ID | Kayıt ucu |
|---|---|---|---|
| — | Aktif çekirdek kartı (salt okunur) | `#strat-core-card` | `/strategy/pipeline` `params` (yeni uç yok; `strategy.js` her yüklemede çizer) |
| 1 | Sanal Kasa & Devre Kesici | `strat-acc-wallet` | `POST /operations/wallet/config` |
| 2 | Devre Kesici & Günlük Limit | `strat-acc-circuit` | `PUT /operations/circuit-breaker` |
| 3 | Sinyal Yaşam Döngüsü (TTL) | `strat-acc-lifecycle` | `PUT /signals/lifecycle/config` |
| 4 | Radar & Otopilot Pariteleri | `strat-acc-watchlist` | `/strategy/watchlist` |
| 5 | Piyasa Takvimi Kalkanı | `strat-acc-mcal` | `PUT /operations/market-calendar` |
| 6 | **Haber Kalkanı** (Sistem'den taşındı) | `strat-acc-news` | `PUT /settings` tam yük, yalnız `shields` değişir (`saveNewsBlackout`, sınır 15–120 / 5–60 dk) |

Sistem sayfasına: **5. Kokpit Grafik & Mum Sayısı** (`acc-chart`, iç ID'ler `chart-candle-count`, `chart-cfg-badge` aynı). Sistem → 4 artık "Bildirimler (Telegram)"; `saveAllSettings` `shields` alanına dokunmaz (GET'ten gelen değeri aynen gönderir, tek sahip `saveNewsBlackout`).

## Modüller
- `ui/settings/strategy_settings.js` (yeni): `loadStrategySettingsPage` (sırayla `loadWatchlistCheckboxes` → `loadSignalLifecycleSettings` → `loadMarketCalendar` → `loadStrategyPipeline` + `loadNewsBlackout`), `saveNewsBlackout`, `renderStrategyCoreCard` (esc'li), `goToStrategySettings`.
- `ui/settings/settings_shell.js`: `PAGES = strategy, system, user, admin`; varsayılan `strategy`; `system` yükleyicisi `loadChartDisplayConfig`'i de çağırır.
- `ui/auth/session.js`: admin 4 sayfa, uzman `['user']`; `EXPERT_HIDE` + `#settings-nav-strategy`, `#strat-settings-link`, `saveNewsBlackout`.

## İzinler (K5)
`PAGE_API_MAP['strategy']` artık yalnız `/api/v1/strategy/pipeline`. `/operations/market-calendar` yalnız admin; `/signals/lifecycle` ve `/operations/circuit-breaker` uzmana yalnız `operations` izniyle açık (önceki davranış). Canlı ölçüm (uzman, sayfalar cockpit+strategy): pipeline 200, market-calendar 403, lifecycle 403.

## Bulgular (ayrı iş)
- **K8 — gizli alanlar `**********` yazılıyor:** `SettingsManager.save_settings` `SecretStr` alanlarını `model_dump(mode="json")` ile maskeli yazıyor; maskeli GET→PUT gidiş-dönüşü gerçek anahtarı kaybeder (scratch'te kanıtlandı). Bugün canlı dosyada hiçbir gizli alan dolu değil → kayıp yok. Düzeltme `config/app_settings.json` git'te izlendiği için gizli alanları önce `.env`/izlenmeyen dosyaya taşımayı gerektirir.
- Bilinen: `saveAllSettings` boş Telegram Chat ID'yi `""` yazar (null yerine); smoke testten sonra dosya geri yüklendi.
- Görsel QA notları (bu işte değişmedi): Pariteler listesi (`max-h-44`) ve TTL tablosu iç kaydırmalı → "Hepsini Aç" görünümünde 5. satır kısmen kesik; 390 px'te Ayarlar yatay menüsünde "Admin" sağa taşar (kaydırılabilir, ipucu yok).

## Testler
- `tests/test_auth_access.py` +3 (uzman `logins==[]`, admin geçmişi korur, strategy izni ayar okumalarını açmaz; `ADMIN_ONLY_GET` + market-calendar).
- `tests/test_ui_settings_pages.py` +5 / güncellendi (4 sayfa sırası, Strateji varsayılan, haber Strateji'de, Telegram Sistem'de, akordiyon sırası, Strateji sekmesinde ayar yok, modül bağlı, uzman gizleme).
- `tests/test_live_feed_ws.py` mum sayısı → Sistem `acc-chart`; `tests/test_ui_strategy_accordion.py` + `strat-acc-news`; `tests/test_api.py` menü adı.
- Node +5: uzman/admin kullanıcı sayfası, strateji sayfası yükleyicisi + çekirdek kartı + yönlendirme, haber kaydı tam yük + aralık, kabuk Strateji-öncelikli, `switchTab('strategy')` yalnız pipeline.

## İlgili
- [[04_Gelisme_ve_Hafiza/Uzman_Erisimi_Giris_ve_Yetki_2026-12-07]]
- [[02_Cekirdek_Moduller/Karar_Zinciri_ve_Strateji_Sayfasi]]
- [[01_Mimari/Ayarlar_ve_Entegrasyonlar_Mimarisi]]
