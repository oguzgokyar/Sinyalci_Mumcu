# Plan: İşlem Loglama Mimarisi & Ayar/Tarama İyileştirmeleri

## Goal
Taramalar, üretilen/düşen sinyaller, açılan/kapanan işlemler ve kalkan/risk kararlarının uçtan uca izlenebileceği kalıcı bir **İşlem Loglama Mimarisi** kurmak; ayrıca `#op-scan-btn` kenar durumlarını ve `Uygulama & API Ayarları` (`#tab-settings`) sekmesindeki ölü/eksik bağlantıları temizlemek.

## Current Behaviour (Koddan Doğrulandı)
1. **Şimdi Tara & İşle (`ui/index.html:414, 2591` → `src/api/routes.py:238` → `src/execution/autopilot_engine.py:818`):**
   - `triggerOpScanNow()` `POST /api/v1/autopilot/scan-now` çağırır ve `autopilot_engine.run_cycle()`'ı anında tetikler.
   - 18 sn arka plan döngüsüyle çakışırsa `_cycle_lock` `{"status": "busy"}` döner (`autopilot_engine.py:822`); devre kesici `generate_signals_when_locked=False` ile kısa devre yaparsa `signals_created` dönmez (`autopilot_engine.py:936`). JS satır `ui/index.html:2598` bunları kontrol etmediği için `undefined parite tarandı` yazar.
2. **Etkin Pariteler (`system_kv.watchlist_symbols`):**
   - Canlıda `["XAUUSD", "EURUSD", "GBPUSD", "USDJPY", "NAS100"]` tanımlı ve `13:45:08 UTC` sonrası tüm döngülerde 5 paritenin tamamı `sweep_reversal` çekirdeğiyle taranıyor (`00:00–13:45 UTC` arası yalnızca `XAUUSD` izleme listesindeydi).
3. **Ayarlar (`#tab-settings`, `src/common/settings_schema.py`, `src/common/settings_manager.py`):**
   - **Canlıya bağlı:** `shields.news_blackout_before_min` / `after_min` (`routes.py:38, 479` → `news_service.apply_blackout_minutes`).
   - **Bağlı olmayan / ölü alanlar:** `BrokerConfig` (`MT5`/`DEMO` — infaz tamamen Paper), `MarketFeedConfig.secondary_provider` (`TWELVEDATA`/`FINNHUB` failover kodu yok), `LLMConfig` (`google/gemini-2.0-flash-exp:free` — okuyan modül yok), `NotificationConfig` (Telegram gönderici bağlı değil), `RiskStrategyConfig` ve `MacroCalendarConfig` (otopilot `system_kv` kullanır).
   - **UI ↔ Schema kopukluğu:** `ui/index.html:968, 972` (`set-twelvedata-key`, `set-finnhub-key`) JS'de okunup kaydedilmiyor; `set-tg-chat` (`ui/index.html:1046`) `loadSettingsForForm()` içinde yüklenmiyor; `SettingsManager.test_connection()` (`settings_manager.py:85-118`) `llm`, `telegram` ve `broker` için gerçek kontrol yapmadan sabit `CONNECTED` dönüyor.
4. **Mevcut Loglama Boşluğu:**
   - `JournalWriter` (`src/backtest/recorder.py:95`) yalnızca 18 sn `run_cycle()` ham verisini `data/journal/YYYY-MM-DD.jsonl.gz` içine yazar (sorgulanamaz; 2 sn'lik `manage_positions` kapanışlarını, manuel kapanışları, panic close'u, sinyal TTL düşüşlerini ve ayar/kasa/otopilot aksiyonlarını kaydetmez).
   - `#event-logs` / `logEvent()` (`ui/index.html:1300`) yalnızca tarayıcı RAM'inde son 20 satırı tutar; sayfa yenilenince silinir.
   - Veritabanında (`src/storage/db_manager.py`) olay bazlı bir zaman çizelgesi tablosu veya `/api/v1/logs` sorgu endpoint'i yoktur.

## Decisions

| Karar | Seçenekler | Önerilen Varsayılan |
|---|---|---|
| Tarama (`SCAN`) log yoğunluğu | **(A) Akıllı Hibrit:** Yalnızca anlamlı taramalar (`signals_created > 0`, `trades_opened > 0`, `trades_blocked > 0`, skor/kod değişimi, manuel `scan-now` veya hata) + saatlik özet `audit_events`'e yazılır; ham 18 sn verisi mevcut `JournalWriter`'da kalır.<br>(B) Her 18 sn döngüsünün tüm 5 paritesini DB'ye yazmak (~24.000 satır/gün) | **(A) Akıllı Hibrit:** Veritabanını şişirmeden hem her karar değişimini hem saatlik tarama nabzını sorgulanabilir tutar. |
| Depolama katmanı | **(A) SQLite `audit_events` tablosu** (`data/sinyalci.db`, WAL modu)<br>(B) Ayrı DuckDB/dosya logu | **(A) SQLite `audit_events`:** `trades` ve `signals` ile aynı işlem bütünlüğünde (`signal_uid`, `trade_id`), hızlı indeksli sorgu ve backtest/test izolasyonu (`SINYALCI_SQLITE_PATH`) otomatik çalışır. |
| `Uygulama & API Ayarları` temizliği | **(A) Dürüst Durum + Gerçek Testler:** Ölü/gelecek modülleri (`MT5/cTrader`, `LLM`, `TwelveData/Finnhub`) UI'da `"Aktif Değil (Paper / Biquote Modu)"` rozetiyle işaretlemek, `SettingsManager.test_connection` içinde gerçek doğrulama (Telegram `getMe`, LLM key/endpoint kontrolü) yapmak, eksik JS alanlarını (`set-tg-chat`, `set-twelvedata-key`, `set-finnhub-key`) bağlamak.<br>(B) Kullanılmayan tüm sekmeleri tamamen silmek | **(A) Dürüst Durum + Gerçek Testler:** İleriye dönük entegrasyon şemasını korur ama kullanıcıyı yanıltmaz. |
| Telegram Canlı Bildirim Bağlantısı | **(A) Bu planda yalnızca test + ayar kaydını düzeltmek, canlı bildirim göndermeyi sonraki faza bırakmak**<br>(B) `audit_events` üzerinden `TRADE_OPENED` / `TRADE_CLOSED` olaylarını `telegram_enabled=true` iken Telegram'a da yollamak | **(A) Önce test/ayar düzeltmesi** (Telegram aktif edilecekse ayrı onaylı adım). |

## Proposed Architecture (`İşlem Loglama Mimarisi`)

### 1. Veri Modeli (`src/storage/db_manager.py`)
Yeni tablo `audit_events`:
- `id INTEGER PRIMARY KEY AUTOINCREMENT`
- `ts TEXT NOT NULL` (UTC ISO8601, `idx_audit_ts`)
- `category TEXT NOT NULL` (`SCAN`, `SIGNAL`, `TRADE`, `RISK`, `SYSTEM`, `idx_audit_cat_ts`)
- `event_type TEXT NOT NULL` (`MANUAL_SCAN`, `SCAN_ALERT`, `SCAN_HOURLY_SUMMARY`, `SIGNAL_CREATED`, `SIGNAL_EXPIRED`, `SIGNAL_EXECUTED`, `SIGNAL_CANCELLED`, `TRADE_OPENED`, `TRADE_CLOSED`, `PANIC_CLOSE`, `CIRCUIT_LOCKED`, `SHIELD_BLOCKED`, `AUTOPILOT_TOGGLED`, `WALLET_RESET`, `SETTINGS_UPDATED`)
- `severity TEXT NOT NULL DEFAULT 'INFO'` (`INFO`, `WARN`, `ERROR`)
- `symbol TEXT` (`idx_audit_symbol`)
- `signal_uid TEXT` (`idx_audit_signal_uid`)
- `trade_id INTEGER` (`idx_audit_trade_id`)
- `source TEXT NOT NULL DEFAULT 'autopilot'` (`autopilot`, `manual`, `position_mgr`, `api`, `ws`)
- `summary TEXT NOT NULL`
- `details_json TEXT`

Saklama / Temizlik:
- `DatabaseManager.prune_audit_events(scan_days=30, default_days=180)` (günlük ledger döngüsünde çağrılır; `SIGNAL`/`TRADE` olayları 180 gün, `SCAN` olayları 30 gün tutulur).

### 2. Merkezi Olay Yayıcı (`src/storage/event_logger.py`)
```python
class AuditLogger:
    def __init__(self, db: DatabaseManager, broadcaster: Optional[Callable[[str, dict], None]] = None, enabled: bool = True): ...
    def log(self, category: str, event_type: str, summary: str, *, severity: str = "INFO",
            symbol: Optional[str] = None, signal_uid: Optional[str] = None,
            trade_id: Optional[int] = None, source: str = "autopilot",
            details: Optional[Dict[str, Any]] = None) -> Optional[int]: ...
```
- Backtest `BacktestRunner` (`src/backtest/runner.py`) `enabled=False` ile başlar (backtest koşuları log tablosunu kirletmez ve yavaşlatmaz).
- Canlıda `log()` SQLite'a yazar ve `ws_hub.broadcast("audit_event", row)` ile UI'a anında iletir (hata olursa ana motoru asla durdurmaz).

### 3. Olay Üretim Noktaları (`src/execution/autopilot_engine.py`, `src/api/routes.py`)
- **Taramalar (`SCAN`):**
  - `run_cycle(manual: bool = False)`: manuel `scan-now` çağrısı her zaman `MANUAL_SCAN` loglar (tüm sembol skor/kod özetleriyle).
  - Otomatik döngüler: bir sembolün `(code, setup, score)` durumu bir önceki döngüye göre değiştiyse veya `signals_created`/`trades_opened`/`trades_blocked` varsa `SCAN_STATE_CHANGE` / `SCAN_BLOCKED` yazar; ayrıca her saat başı `SCAN_HOURLY_SUMMARY` yazar.
- **Sinyaller (`SIGNAL`):**
  - `record_signal` yeni kayıt → `SIGNAL_CREATED` (`signal_uid`, `score`, `entry`, `sl`, `tp1`, `expires_at`).
  - `_sweep_active_signals` düşürme → `SIGNAL_EXPIRED` (`reason`: `TTL_EXPIRED`, `PRICE_DRIFT`, `SETUP_LOST`).
  - `dismiss_signal` → `SIGNAL_CANCELLED`.
  - `execute_signal` → `SIGNAL_EXECUTED` (veya reddedilirse `SIGNAL_REJECTED`).
- **İşlemler (`TRADE`):**
  - `open_paper_trade` → `TRADE_OPENED` (`trade_id`, `signal_uid`, `lot`, `entry`, `sl`, `tp`, `source=autopilot|manual`).
  - `_manage_open_trades` / `close_single_position` / `close_all` → `TRADE_CLOSED` (`trade_id`, `exit_price`, `pnl`, `exit_reason`, `holding_minutes`).
  - `panic_close` → `PANIC_CLOSE`.
- **Risk & Sistem (`RISK` / `SYSTEM`):**
  - Devre kesici durum geçişi (serbest → kilitli / kilitli → serbest) → `CIRCUIT_LOCKED` / `CIRCUIT_CLEARED`.
  - `toggle_autopilot`, `reset_wallet`, `set_watchlist`, `update_settings`, `update_circuit_breaker`, `update_market_calendar` → `SYSTEM` olayı.

### 4. API & UI Katmanı (`src/api/routes.py`, `ui/index.html`)
- **Yeni API endpoint'leri:**
  - `GET /api/v1/logs`: `category`, `symbol`, `event_type`, `severity`, `signal_uid`, `trade_id`, `q`, `since`, `until`, `limit` (varsayılan 100, maks 500), `offset` ile sayfalı sorgu.
  - `GET /api/v1/logs/timeline/{signal_uid}`: aynı `signal_uid`'ye bağlı tüm tarama/sinyal/işlem olaylarını kronolojik döner.
  - `GET /api/v1/logs/export`: filtrelenmiş kayıtları CSV veya JSONL olarak indirir.
- **UI iyileştirmeleri (`ui/index.html`):**
  - Kokpit `#cockpit-logs-card`: açılışta `/api/v1/logs?limit=30` ile geçmişi yükler; WS `audit_event` mesajlarıyla canlı güncellenir (tarayıcı yenilenince kaybolmaz).
  - İşlemler & Sinyaller (`#tab-operations`) altına kompakt **İşlem & Sinyal Denetim Günlüğü** paneli: kategori sekmeleri (`Tümü`, `Taramalar`, `Sinyaller`, `İşlemler`, `Risk/Sistem`), sembol filtresi, `signal_uid` yaşam döngüsü modalı/çekmecesi ve dışa aktar butonu.
  - `triggerOpScanNow()` düzeltmesi (`ui/index.html:2598`): `d.status === 'busy'` ve `d.status === 'circuit_breaker_active'` durumları için net Türkçe mesaj.

### 5. Ayarlar Temizliği (`ui/index.html`, `src/common/settings_manager.py`)
- `loadSettingsForForm()` ve `saveAllSettings()`: `set-tg-chat`, `set-twelvedata-key`, `set-finnhub-key` bağlarının düzeltilmesi.
- `SettingsManager.test_connection()`: `telegram` için gerçek `getMe` isteği (token yoksa `FAILED`), `llm` için API anahtarı/endpoint doğrulaması (anahtar yoksa `FAILED`), `broker` için `PAPER` modunda bilgilendirici durum, `MT5/CTRADER` için TCP soket bağlantı testi (`server_host:server_port`).
- `#tab-settings` başlıklarına aktif/pasif durum rozetleri (`Haber Karartma: AKTİF`, `Broker/LLM/Yedek Feed: PASİF — Paper/Biquote Modu`) eklenmesi.

## Step-by-Step Tasks (Onay Sonrası)
1. **Faz 1 — Veritabanı & `AuditLogger` Çekirdeği:**
   - `src/storage/db_manager.py`: `audit_events` tablosu + indeksler + `insert_audit_event`, `query_audit_events`, `get_signal_timeline`, `prune_audit_events`.
   - `src/storage/event_logger.py`: `AuditLogger` ve döngüsel durum-değişimi algılayıcısı (`ScanDiffTracker`).
   - TDD testleri: `tests/test_audit_logging.py`.
2. **Faz 2 — Motor & API Entegrasyonu:**
   - `src/execution/autopilot_engine.py`: `run_cycle(manual=...)`, `_manage_open_trades`, `_sweep_active_signals`, `open_paper_trade`, `close_single_position`, `close_all`, `toggle_autopilot`, `reset_wallet` içine `audit_logger` bağlanması; `BacktestRunner`'da `audit_logger.enabled = False`.
   - `src/api/routes.py` & `src/api/main.py`: `ws_hub` yayını, `/api/v1/logs`, `/api/v1/logs/timeline/{signal_uid}`, `/api/v1/logs/export`, `/autopilot/scan-now` (`manual=True`), sinyal/ayar/watchlist olay logları.
   - TDD testleri: `tests/test_audit_api.py`, `tests/test_signal_api.py` güncellemeleri.
3. **Faz 3 — UI Günlük Paneli & Ayar/Buton Düzeltmeleri:**
   - `ui/index.html`: `#cockpit-logs-card` kalıcı yükleme + WS akışı, `#tab-operations` Denetim Günlüğü tablosu & filtreleri, `triggerOpScanNow()` `busy`/`circuit` düzeltmesi, `#tab-settings` form bağları + dürüst durum rozetleri.
   - `src/common/settings_manager.py`: gerçek `test_connection` doğrulamaları.
   - TDD testleri: `tests/test_settings_connection.py`, `tests/test_ui_audit_panel.py`.
4. **Faz 4 — Tam Doğrulama, Deploy & Vault Senkronizasyonu:**
   - `PYTHONPATH=. .venv/bin/pytest tests -q` ile tüm suite doğrulaması.
   - Canlı `uvicorn` restart + `/api/v1/logs`, `/api/v1/autopilot/scan-now`, headless DOM kontrolü.
   - `vault/` dokümantasyonu ve `Uygulama_Fazi_ve_Test_Raporu.md` güncellemesi.

## TDD Test Names
- `tests/test_audit_logging.py`:
  - `test_audit_events_table_and_indexes_created`
  - `test_insert_and_query_audit_events_with_filters`
  - `test_scan_diff_tracker_logs_only_changes_hourly_and_manual`
  - `test_signal_timeline_returns_chronological_lifecycle`
  - `test_prune_audit_events_respects_retention_windows`
  - `test_backtest_runner_disables_audit_logger`
- `tests/test_audit_api.py`:
  - `test_scan_now_records_manual_scan_event`
  - `test_autopilot_open_and_close_record_trade_events`
  - `test_signal_expire_and_manual_execute_record_events`
  - `test_logs_endpoint_filters_and_csv_export`
- `tests/test_settings_connection.py`:
  - `test_test_connection_rejects_missing_telegram_or_llm_credentials`
  - `test_test_connection_broker_tcp_probe_handles_closed_port`
- `tests/test_ui_audit_panel.py`:
  - `test_ui_contains_audit_log_filters_and_settings_field_bindings`

## Acceptance Criteria
1. `Şimdi Tara & İşle` tıklandığında hem anlık tarama gerçekleşir hem `audit_events`'e `MANUAL_SCAN` düşer; `busy`/devre kesici durumunda `undefined` yazmaz.
2. Tüm tarama durum değişiklikleri, sinyal oluşum/düşüşleri, işlem açılış/kapanışları ve risk/sistem olayları kalıcı olarak SQLite `audit_events`'e yazılır ve UI'da sayfa yenilense bile görünür.
3. `#tab-settings` altındaki form alanları eksiksiz yüklenip kaydedilir, sahte `CONNECTED` dönüşleri kaldırılır ve aktif olmayan entegrasyonlar açıkça belirtilir.
4. Tüm `pytest` testleri yeşil geçer; canlı `:8000` doğrulaması ve `vault/` güncellemesi tamamlanır.
