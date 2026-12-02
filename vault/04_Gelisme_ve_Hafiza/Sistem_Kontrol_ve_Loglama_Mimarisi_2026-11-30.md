---
title: Sistem Kontrolü ve İşlem Loglama Mimarisi Analizi (30.11.2026)
created: 2026-11-30
updated: 2026-11-30
type: analysis
katman: gozlemlenebilirlik
durum: tamamlandi
tags: [analiz, loglama, audit, tarama, ayarlar]
---

# Sistem Kontrolü ve İşlem Loglama Mimarisi Analizi (30.11.2026)

Bu not, 30.11.2026 tarihinde canlı çalışan `:8000` süreci (`PID 3264412`) ve `master` kaynak kodu üzerinden yapılan doğrulamaların özetidir.

## 1. "Şimdi Tara & İşle" Butonu (`#op-scan-btn`)
- **Akış:** `ui/index.html:414` → `triggerOpScanNow()` (`ui/index.html:2591`) → `POST /api/v1/autopilot/scan-now` (`src/api/routes.py:238`) → `autopilot_engine.run_cycle()` (`src/execution/autopilot_engine.py:818`).
- **Durum:** Etkin. Canlı API çağrısı (`13:51:59 UTC`) `status: "success"`, `candidates_scanned: 5` döndü.
- **Tespit edilen UI hatası:** Arka plan 18 sn döngüsüyle çakıştığında (`status: "busy"`) veya devre kesici `generate_signals_when_locked=False` iken döndüğünde `d.candidates_scanned` / `d.signals_created` alanı olmadığı için `ui/index.html:2598` `undefined parite tarandı` yazar.

## 2. Etkin Pariteler ve Tarama Durumu
- **Canlı izleme listesi (`system_kv.watchlist_symbols`):** `["XAUUSD", "EURUSD", "GBPUSD", "USDJPY", "NAS100"]`.
- **Karar günlüğü kanıtı (`data/journal/2026-11-30.jsonl.gz`):**
  - `00:00:04 → 13:45:08 UTC` arasında yalnızca `XAUUSD` taranıyordu.
  - `13:45:08 UTC`'de 5 pariteye geçildi ve o andan itibaren her 18 sn döngüsünde 5 paritenin tamamı `sweep_reversal` çekirdeğiyle taranıyor (`13:51:35` itibarıyla tümü canlı fiyat ve `12:00 UTC` H1 mumuyla `score: 20, NO_ZONE`).

## 3. Strateji ve Uygulama & API Ayarları Denetimi
- **Strateji / `system_kv`:** `sweep_reversal`, `sl_mode=structural`, `lot_mode=risk_pct`, `closed_only=true`, `r_min_atr=1.0..4.5`, `reentry_cooldown_min=15.0`, `include_open_stop_risk=true`, `market_calendar_guard.enabled=true` (`block_weekly_open=true`) canlıda aktif.
  - *Dikkat notu:* `SignalLifecycleConfig.setup_loss_min_score=60` iken `sweep_reversal` skorları `0, 20, 40, 85` olduğundan `WAIT_ZONE` (`40`) durumunda bekleyen bir sinyal 3 tarama (~54 sn) sonra `SETUP_LOST` ile düşebilir.
- **Uygulama & API Ayarları (`#tab-settings`, `config/app_settings.json`):**
  - **Canlıya bağlı:** `shields.news_blackout_before_min=45` ve `news_blackout_after_min=15` (`routes.py:38, 479`).
  - **Ölü / bağlı olmayan alanlar:** `BrokerConfig` (`MT5/DEMO`), `MarketFeedConfig.secondary_provider` (`TWELVEDATA/FINNHUB`), `LLMConfig` (`google/gemini-2.0-flash-exp:free`), `NotificationConfig` (Telegram gönderici bağlı değil), `RiskStrategyConfig`, `MacroCalendarConfig`.
  - **UI / Test eksikleri:** `set-twelvedata-key`, `set-finnhub-key` JS'de okunmuyor/kaydedilmiyor; `set-tg-chat` form yüklemesinde doldurulmuyor; `SettingsManager.test_connection()` `llm`/`telegram`/`broker` için gerçek ağ/soket testi yapmadan `CONNECTED` dönüyor.

## 4. İşlem Loglama Mimarisi Uygulaması (30.11.2026)
- Plan: `.hermes/plans/2026-11-30_141500-islem-loglama-ve-loglar-sekmesi.md`
- **Katmanlar:**
  - `src/storage/db_manager.py`: SQLite `audit_events` tablosu (`SCAN`, `SIGNAL`, `TRADE`, `RISK`, `SYSTEM`), 5 indeks, `insert_audit_event`, `query_audit_events`, `get_signal_timeline`, `prune_audit_events` (30/180 gün).
  - `src/storage/event_logger.py`: `AuditLogger` ve 18 sn döngüsünde gereksiz satır şişmesini önleyen `ScanDiffTracker` (`MANUAL_SCAN`, `SCAN_STATE_CHANGE`, `SHIELD_BLOCKED`, `SCAN_HOURLY_SUMMARY`). `BacktestRunner` üzerinde kapalıdır.
  - `src/api/routes.py` & `src/api/main.py`: `GET /api/v1/logs`, `GET /api/v1/logs/timeline/{signal_uid}`, `GET /api/v1/logs/export` (CSV/JSON), thread-safe `ws_hub.broadcast("audit_event", ...)` yayını.
  - `ui/index.html`: `"📢 Üretilen Sinyaller"` kartında `Loglar` sekmesi (`#op-sigtab-logs`), filtre çubuğu (`#op-logs-toolbar`), `signal_uid` yaşam çizelgesi, Kokpit `#event-logs` başlangıç yüklemesi, `triggerOpScanNow()` `busy`/devre kesici düzeltmesi ve `#tab-settings` pasif rozetleri / form bağları.
  - `src/common/settings_manager.py`: Telegram `getMe`, LLM anahtar kontrolü ve Broker TCP soket doğrulaması.
- **Doğrulama:** `PYTHONPATH=. .venv/bin/pytest tests -q` → **545 passed**; canlı `:8000` ve headless Chromium DOM (`op-sigtab-logs`, `op-sig-logs-count`, `event-logs`) doğrulandı.
