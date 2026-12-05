---
title: Backtest Haber ±15dk, Seans Denetimi ve Giriş Lotu Görünümü
created: 2026-12-06
type: feature
tags: [backtest, news, sessions, ui, sinyaller, tdd]
---

# Backtest Haber ±15dk, Seans Denetimi ve Giriş Lotu

durum:: uygulandi_test_edildi
katman:: backend_ve_frontend
toplam_test:: 651_passed
node_test:: 31_passed

## Özet ve Mimari
Kayıtlı `data/backtest.duckdb` koşularına ve canlı işlem üretim kurallarına dokunmadan, geriye dönük 4 yıllık ekonomik veri saatlerini (`2022-12-05 → 2026-12-05`) ve piyasa/seans durumlarını salt-okunur denetim katmanı olarak Sinyaller → Backtest ve Backtest Lab tekrar oynatma grafiklerine bağladık.

### 1. Ücretsiz Tarihsel Veri Deposu (`src/backtest/event_context/`)
- **Sağlayıcı (`providers.py`):** Ücretsiz, API anahtarsız `https://economic-calendar.tradingview.com/events` (`robots.txt` `Allow: /events`). Tek sorgudaki `2.000` satır sınırına karşı haftalık parçalama ve `>= 1800` satırda otomatik aralık bölme (bisect) uygulanır. Offset içermeyen tarih veya `DATE_ONLY`/tentative kayıtlarına sahte `00:00 ±15dk` bandı üretilmez. Euro Bölgesi üye ülkeleri (`EU, DE, FR, IT, ES...`) `EUR` olarak eşlenir; belirsiz para birimi `UNKNOWN` kalır.
- **Sürümlü Depo (`store.py`, `coverage.py`, `scripts/bt_import_calendar.py`):** `data/calendar_history/` (testlerde `SINYALCI_CALENDAR_HISTORY_DIR`) altında ham yanıtlar, Parquet arşivi (`events.parquet`, `coverage.parquet`), `manifest.json` ve salt-okunur `context.sqlite` (`idx_events_currency_time(currency, scheduled_ts)` indeksli) atomik yayınlanır. Eksik/başarısız parçalar asla "olay yok" sayılmaz, `UNKNOWN` döner.
- **Çekilen Gerçek 4 Yıllık Veri:** `tv_4y_20261205` sürümü (`209/209` parça `COMPLETE`, `45.594` olay, `USD/EUR/GBP/JPY`, `15.52 MB` SQLite).

### 2. Seans Ayrımı ve İşlem İlişkilendirme (`sessions.py`, `attribution.py`)
- Mevcut `src/common/market_calendar.py` tek kaynak olarak okunarak `INSTRUMENT_CLOSED`, `CASH_SESSION_CLOSED` (örn. Nasdaq nakit seansı kapalı ama CFD açık), `BANK_HOLIDAY`, `ROLLOVER`, `RULE_BLOCK` (koşunun kendi KV kuralı) ve `SESSION_UNKNOWN` ayrıştırılır.
- Her işlemde `entry_in_news_window`, `exit_recorded_in_news_window`, `held_through_news_window`, `exit_touch_overlap` (`YES`/`POSSIBLE`/`NO`/`OPEN`/`UNKNOWN`) ve kapsam eksikliğinde `UNKNOWN` üretilir; saatler önce açılıp sonradan haberde SL olan işlem "haber anında açılmış" yazılmaz.

### 3. Talep-Üzerine Servis, Grafik ve Giriş Lotu (`backtest_context_service.py`, `ui/signals/signals_event_context.js`)
- Haber/seans katmanları varsayılan kapalıdır (`DEFAULT_LAYERS.news=false, sessions=false`); katman açılmadığında `build_backtest_trade_detail` ek context I/O yapmaz ve sunucu açılışında 4 yıllık tarihçe RAM'e yüklenmez.
- Toplu koşu analizi (`POST /bt/runs/{id}/context-summary/analyze`) yalnız kullanıcı isteğiyle tekil işçi subprocess'te çalışıp sonucu yan dosyaya (`summaries/`) yazar; liste filtresi (`context_filter`) sayfalama öncesi uygulanır.
- H1/H4 üzerinde 30 dk (`±15 dk`) bant `toChartTime` yuvarlaması olmadan `resolveUtcX` ile mum içi oransal konumlanır (`ContextLayerGroupPrimitive`, `zOrder: 'bottom'`); çakışan üst rozetler 3 katlı yerleşim + nokta pini ile temizlenir; hafta sonu boşluklarına sahte mum eklenmez (`GapDividerPrimitive`). `ui/bt.js` replay paneli aynı renderer'a `ViewRuntime.latest()` korumasıyla bağlandı.
- **Giriş `lot_size` görünümü:** `signals_view_service.py` geçmiş özetine `lot_size` eklendi; `signals_bt_panel.js`, `signals_sidebar.js` (Geçmiş kartları) ve `signals_inspector.js` (kapalı & dönem sonu açık detay satırı) tüm gerçekleşmiş işlemlerde kayıtlı lot değerini gösterir.

## Doğrulama
- `pytest tests/` → **651 passed** (+44 yeni test: `test_calendar_history_provider.py` 6, `test_calendar_history_store.py` 6, `test_session_context.py` 7, `test_trade_event_context.py` 10, `test_backtest_context_api.py` 14, `test_ui_event_context.py` 1 wrapper).
- `node --test tests/ui_chart_stability.test.cjs tests/ui_event_context.test.cjs` → **31 passed**.
- Gerçek DB duman testi (`#41` 426 işlem `1.11 s`, `#44` 38 işlem `117 ms`, `audit.all_ok=True`) + izole Headless Chromium CDP (`1440×900` & `390×844`, `vision_analyze` ile görsel doğrulama, 0 JS exception, 0 overflow) geçti.
- Canlı `uvicorn` süreci bu ortamda çalışmadığından canlı sunucu yeniden başlatılmadı; doğrulama izole localhost test sunucusu üzerinden yapıldı.

Plan: `.hermes/plans/2026-12-05_205211-backtest-haber-seans-denetim-mimarisi.md` (Rev 1.3).
