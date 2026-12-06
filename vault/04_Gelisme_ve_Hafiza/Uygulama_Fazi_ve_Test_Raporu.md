---
title: Uygulama Fazı ve Test Doğrulama Raporu
created: 2026-11-24
type: memory
tags: [gelistirme, testler, tdd, dogrulama, e2e]
---

# Uygulama Fazı ve Test Doğrulama Raporu

- durum:: tamamlandi
- toplam_test:: 651_passed
- son_guncelleme:: 2026-12-06_grafik_fiyat_ekseni_otomatik_olcek (master; 651 passed; `ui_chart_stability` Node 24 → 29)
- kod_kapsami:: tum_moduller_tdd_ile_dogrulandi
- dal_smc_v2:: 515_passed (dal `smc-v2`, birleştirilmedi; +40 `test_smc_v2.py`, `test_score_symbol.py`, H4 portu, zincir giriş/R bandı testleri; `golden_cycle.json` değişmedi)
- dal_exp_permanent_edge:: 528_passed (dal `exp/permanent-edge`, birleştirilmedi; +45 `test_market_tf.py`, `test_lot_and_atr_sl.py`, `test_chain_ab_flags.py`, `test_sweep_reversal.py`, `test_sweep_integration.py`)

## 1. Tamamlanan Modüller ve Mimari İlerleyişi
1. **Core & Config (`src/common/`):**
   - Pydantic v2 katı veri modelleri (`OHLCVBar`, `OrderBlock`, `FVG`, `SwingPoint`, `FSMState`).
   - YAML tabanlı parite ve risk konfigürasyon yöneticisi (`config.py`).
   - JSON dosya tabanlı ayar yöneticisi (`settings_manager.py`). Not: Observer/hot-reload tasarımı uygulanmadı; bkz. [[04_Gelisme_ve_Hafiza/Sinyal_Yasam_Dongusu_Hata_Cozumleri]].
   - `SignalLifecycleConfig` (Pydantic, `system_kv` üzerinden kalıcı; anında motora uygulanır).
2. **Ingestion & Storage (`src/ingestion/`, `src/storage/`):**
   - Biquote.io SignalR WebSocket yüksek hızlı kotasyon ve tick istemcisi (`biquote_ws.py`).
   - Deterministik ve sıfır lookahead garantili `BarSynthesizer` (M1 -> M15/H1/H4).
   - Hibrit depolama: SQLite WAL (canlı işlemler, ayarlar, sinyaller) + DuckDB (geçmiş zaman serisi analitiği).
3. **SMC & SMT Engine (`src/smc/`):**
   - `fvg_engine.py`: ATR adaptif FVG tespiti, Consequent Encroachment (%50 CE) ve mitigasyon takibi.
   - `structure_engine.py`: Fraktal swingler, gövde kapanışlı BOS/CHoCH ve Order Block Mean Threshold (%50 MT).
   - `cisd_trigger.py`: TTrades Change in State of Delivery mekanik tetikleyicisi.
   - `smt_engine.py`: EURUSD/DXY ve XAUUSD/DXY ters korelasyon uyumsuzluk motoru.
4. **AI & Piyasa Kalkanları (`src/ml/`):**
   - `regime_hmm.py`: Gaussian HMM ile 3 durumlu rejim tespiti (Trend/Range/Şok).
   - `news_guard.py`: Kırmızı klasör yüksek etkili haber karartması (±45 dk) ve `calendar_sync.py` otomatik arka plan çekimi.
   - `setup_scorer.py`: 12-puanlık confluence matrisi ve $P \ge 0.68$ başarı olasılık modeli.
5. **Execution, Autopilot & Risk (`src/execution/`):**
   - `state_machine.py`: 11 aşamalı FSM (SCAN_BIAS -> WAIT_TAP -> LTF_CONFIRM -> IN_POSITION -> SCALE_OUT).
   - `risk_manager.py`: Sabit sermaye riski (%0.75-1.0), dinamik ATR SL, 1:2.0R Breakeven, Rollover (20:45 UTC) ve Çarşamba Triple Swap kalkanı.
   - `autopilot_engine.py`: A+ sinyal tetikleyici, dinamik lot hesaplayıcı, devre kesici mantığı, anlık kâr/zarar motoru (`calculate_trade_metrics`).
   - `screener_engine.py`: Takip listesindeki tüm enstrümanların H1 SMC tarayıcısı ve skorlayıcısı.
   - ~~`backtest_engine.py`~~: 28.11'de kaldırıldı (INVARIANT 8; sentetik veriyle ayrı karar yolu). Backtest yalnızca Backtest Lab (`src/backtest/`).
   - `decision_chain.py`: tek karar zincirinin adımları, eleme nedenleri, iz satırı ve günlük huni → [[02_Cekirdek_Moduller/Karar_Zinciri_ve_Strateji_Sayfasi]].
   - `signal_lifecycle.py`: Sinyal TTL, H1 tavanı, R cinsinden fiyat kayması, SL/TP teması ve kurulum bozulması politikası; otopilot süpürücüsü (`_sweep_active_signals`) → [[02_Cekirdek_Moduller/Sinyal_Yasam_Dongusu_TTL]].
6. **Backend API & Web Kokpiti (`src/api/`, `ui/`):**
   - FastAPI REST uçları (`/api/v1/strategy`, `/positions`, `/market/state`, `/screener/radar`, `/operations/summary`, izole `/api/v1/signals-view`).
   - Olay güdümlü WebSocket hub (`/ws` üzerinden `market_tick` ve `positions_tick`).
   - TradingView Lightweight Charts grafikli, 7 sekmeli (Kokpit, İşlemler, Sinyaller, Strateji, Ayarlar, Bilgi Bankası, Backtest Lab) Web Arayüzü (`ui/index.html`, `ui/signals/*.js`, `ui/bt.js`).

## 2. Test Sonuçları

> 06.12 R2 Grafik fiyat ekseni otomatik ölçek (`master`, pytest 651 → 651 passed; `tests/ui_chart_stability.test.cjs` +5 Node testi, 24 → 29, tek pytest wrapper): fiyat ekseni sürüklenince kalıcı `autoScale=false`, Sinyaller (Canlı/Geçmiş/**Backtest**) ve Kokpit'te yeni kayıt/parite/TF seçiminde geri açılır; katman toggle zoom'u korur; Kokpit `priceFormat` parite değişiminde güncellenir. 5 test RED→GREEN; Chromium CDP (koşu #41 NAS/JPY/GBP, canlı radar, Kokpit) + `vision_analyze` PASS. Bkz. [[04_Gelisme_ve_Hafiza/Grafik_Fiyat_Ekseni_Otomatik_Olcek_2026-12-06]].

> 06.12 Backtest Haber ±15dk, Seans Denetimi & Giriş Lotu (`master`, +44 test, 607 → 651 passed, ayrıca 31 Node testi): ücretsiz TradingView 4 yıllık takvim sağlayıcısı + sürümlü Parquet/SQLite depo (`src/backtest/event_context/`, `scripts/bt_import_calendar.py`), seans/tatil/rollover ayrımı (`sessions.py`) ve kesin UTC ilişkilendirme (`attribution.py`), talep-üzerine salt-okunur `backtest_context_service.py` + `/bt/*context*` API uçları, `signals_event_context.js` bar-içi oransal ±15dk/seans çizici, `ui/bt.js` Lab adaptörü ve Sinyaller Backtest/Geçmiş giriş `lot_size` görünümü. Gerçek DB (`#41`/`#44`) + izole Chromium CDP + `vision_analyze` PASS. Bkz. [[04_Gelisme_ve_Hafiza/Backtest_Haber_Ve_Seans_Denetimi_2026-12-06]].
toplam_test:: 651_passed

> R1 grafik kararlılığı: 606 → 607 pytest passed (Node suite tek pytest wrapper), ayrıca 24 Node davranış testi. Gerçek Chromium desktop/mobil CDP PASS; eski cevap/boş cevap, sekme/TF yarışı ve container-only resize korumaları. Motor/veri/ayar kodu değişmedi. Bağımsız inceleme bulguları testle doğrulandı ve düzeltildi; son full suite 607 passed, 24 Node ve CDP PASS. Bkz. [[04_Gelisme_ve_Hafiza/Grafik_Kararliligi_ve_Istek_Yarislari_2026-12-05]].

> 06.12 Sinyaller → Backtest (Sweep+CHoCH) görünümü & M1 doğruluk denetimi (`master`, +3 test, 603 → 606 passed; `b0fc7c8`, `ebc00ec`, `d0824c5`): izole `src/execution/backtest_view_service.py` (`list_sweep_backtest_runs` B1 `sweep_reversal` filtresi + B2 `🔒 Kilitli Dönem` rozeti, `get_backtest_run_trades` `all/win/loss/open` + `best_r/worst_r` + sayfalama ve B3 `bt_blocked` hariç tutumu, `_verify_trade_truth` 5 maddelik denetim, `build_backtest_trade_detail` `has_tp2=False`), `src/api/signals_routes.py` (`/bt/runs`, `/bt/runs/{id}/trades`, `/bt/runs/{id}/trades/{tid}`), `ui/signals/signals_bt_panel.js` (7. modül) ve `ui/index.html` (`#sig-tab-bt`, `#sig-bt-controls`, `#sig-legend-tp2`). Sıfır fallback: yalnızca `loader.load_mid()` HistData/Dukascopy M1; koşuya özgü `r_min_atr`/`r_max_atr`/`entry_mode` `spec.kv`/`extra.kv`'den okunur. Gerçek DB doğrulaması: `13` Sweep+CHoCH koşusu, `#44`/`#41`/`#36` kâr & zarar örneklerinde `audit.all_ok=True`. Testler: `tests/test_signals_bt_view.py` (3), `tests/test_ui_signals_page.py` (güncellendi). Bkz. [[04_Gelisme_ve_Hafiza/Sinyaller_Backtest_Gorunumu_2026-12-06]].

> 05.12 Sinyaller sayfası & modüler yapı ayrımı (`master`, +8 test, 595 → 603 passed): `src/smc/sweep_anatomy.py` (`extract_sweep_geometry`, `inspect_live_radar_structure`, `evaluate_signal_diagnostics`), `src/execution/signals_view_service.py` (Biquote LRU + RAM önbellek, `meaningful` 68 kayıt / `smc` / `all` filtresi), `src/api/signals_routes.py` (`/api/v1/signals-view`), `ui/signals/*.js` (6 modüler frontend bileşeni; `ZoneRectPrimitive`/`SegmentLinePrimitive` + `TP2` Y-eksen ölçekleme) ve `ui/index.html` (`İşlemler` + `Sinyaller` sekme ayrımı). Testler: `tests/test_signals_view.py` (6), `tests/test_ui_signals_page.py` (2), `tests/test_ui_audit_panel.py` (güncellendi). Bkz. [[04_Gelisme_ve_Hafiza/Sinyaller_Sayfasi_Ve_Moduler_Yapi_2026-12-05]].

> 04.12 Etkin Pariteler sub-second WS akışı, milisaniye TP/SL ve minimum sunucu yükü (`master`, +9 test, 586 → 595 passed): `DatabaseManager` açık işlem RAM önbelleği (`_open_trades_cache`), `AutopilotEngine.manage_symbol_on_tick()` (`_exit_lock` korumalı `<5 ms` TP/SL), `WebSocketHub.broadcast` boş istemci erken çıkışı, `_ARCHIVE_PREFIX_CACHE` Parquet RAM önbelleği, `ScreenerEngine` saatlik kapalı H1 bar önbelleği (`_h1_bar_cache`), `main.py` `TickStreamCoalescer` (250 ms) + `radar_tick` + boş `positions_tick` süzgeci, `ui/index.html` `livePrices` + ince DOM güncelleyicileri (`updateSidebarPositionBadges`/`updateSidebarRadarCells`) + WS `candleSeries.update()` + polling seyreltme. Testler: `tests/test_fast_tick_and_cache.py` (8), `tests/test_ui_sidebar.py` (+1). Bkz. [[04_Gelisme_ve_Hafiza/Etkin_Pariteler_SubSecond_WS_ve_Minimum_Yuk_2026-12-04]].

> 03.12 Canlı veri WebSocket kapsamı, REST bayatlık kalkanı ve Kokpit 200 mum / Strateji ayarı (`master`, +12 test, 574 → 586 passed; `2b0089e`, `f91027f`, `1c06280`, `d269dfb`): `BiquoteWebSocketClient` dinamik `Subscribe` (`add_symbols`/`ensure_subscribed`, `USTEC`/izleme listesi), `LiveMarketEngine` 15 sn WS bayatlık süzgeci + çift yönlü alias spread, `fetch_biquote_quote` (`stale: true` reddi + retry), `fetch_biquote_bars` (retry), `ScreenerEngine` WS-öncelikli fiyat + `last_bars` koruması, çoklu sembol `market_tick` yayını, `NAS100`/`USTEC`/`US30` 2 ondalık UI biçimi, `ChartDisplayConfig` (varsayılan `200`, `50–500`), yerel Biquote parquet arşiv tamamlama (`_prepend_biquote_archive_bars`), `GET/PUT /api/v1/market/chart-config` ve Strateji sekmesi 6. akordiyon. Testler: `tests/test_live_feed_ws.py` (12). Bkz. [[04_Gelisme_ve_Hafiza/Canli_Veri_WS_ve_Kokpit_Mum_Guncellemesi_2026-12-03]].

> 02.12 Karar zinciri & puanlama düzeltmeleri (`master`, +25 test, 549 → 574 passed): `screener_engine.SWEEP_WEIGHTS` (puan = kırılım toplamı), `decision_chain.base_code` (sweep takılma kodları, `CONFIG_INVALID`, `SWEEP_SETUP_PLAIN`, `_ttl_text`), `signals.zone_key` + `AutopilotEngine.zone_used_by_key` + elle uygulamada `ZONE_USED`, `journal_check.check_file(path, exp_cfg)` + günlük `state.exp_cfg`, bozuk zincir ayarında yeni işlem kilidi. Testler: `test_chain_scoring_audit.py` (19), `test_signal_api.py` (+3), `backtest/test_journal_check.py` (+3). Bkz. [[04_Gelisme_ve_Hafiza/Karar_Zinciri_Puanlama_Denetimi_2026-12-02]].

> 01.12 Canlı Kokpit alt sekmeleri (`Canlı Durum` + `Analizler`, `master`, +4 test, 545 → 549 passed): `src/storage/db_manager.py` (`get_trades_opened_between`, `get_signals_between`), `src/execution/cockpit_analytics.py` (`build_cockpit_analytics`), `src/api/routes.py` (`GET /api/v1/cockpit/analytics`), `ui/cockpit_analytics.js` ve `ui/index.html` (`<!-- Metric Cards -->` korundu, `#cockpit-subtab-live` + `#cockpit-subtab-analytics` + chart gizli sekme resize koruması). Testler: `tests/test_cockpit_analytics.py` (4). Bkz. [[04_Gelisme_ve_Hafiza/Kokpit_Analizler_Sekmesi_2026-12-01]].

> 30.11 İşlem Loglama Mimarisi, "Üretilen Sinyaller → Loglar" sekmesi & Ayar/Bağlantı doğrulaması (`master`, +12 test, 533 → 545 passed): `src/storage/db_manager.py` (`audit_events` tablosu + indeksler + filtreli sorgu + timeline + pruning), `src/storage/event_logger.py` (`AuditLogger` + akıllı `ScanDiffTracker`), `AutopilotEngine` / `routes.py` / `main.py` (`audit_event` WS yayını, `/api/v1/logs`, `/logs/timeline/{uid}`, `/logs/export`), `ui/index.html` (`#op-sigtab-logs`, `#op-logs-toolbar`, Kokpit kalıcı loglar, `Şimdi Tara` `busy` düzeltmesi, `#tab-settings` pasif rozetler + eksik form bağları) ve `SettingsManager.test_connection` gerçek doğrulamaları. Testler: `test_audit_logging.py` (6), `test_audit_api.py` (2), `test_ui_audit_panel.py` (2), `test_settings_connection.py` (2). Bkz. [[04_Gelisme_ve_Hafiza/Sistem_Kontrol_ve_Loglama_Mimarisi_2026-11-30]].

> 30.11 Yeni mimariye tam geçiş (`master` ← `exp/permanent-edge`, 533 passed): `Sweep + CHoCH` (`r_min_atr=1.0`, `r_max_atr=4.5`), yapısal SL, `%1` risk bazlı dinamik lot ve `closed_only=True` canlıya alındı (`chain_experiment_config` + `reentry_cooldown_min=15.0`); `ScreenerCandidate.strategy_core` + `score_breakdown`, `decision_chain.stages_with_rules` (`notes=[]`), `strategy_changelog.json` ve Kokpit `#cockpit-chain-card` (`ui/index.html`) güncellendi (`tests/test_decision_chain.py::test_stages_with_rules_sweep_reversal_closes_legacy_notes`). Bkz. [[04_Gelisme_ve_Hafiza/Kalici_Cozum_Ablasyon_ve_Sweep_CHoCH_2026-11-30]].

> 30.11 Kokpit sağ pozisyon kolonu & Karar Zinciri Puan Kartı (`master`): +2 test (485 → 487) — `tests/core/test_score_bars.py::test_score_bars_populates_score_breakdown` (`score_breakdown` 6 bölüm puanı) ve `tests/test_ui_sidebar.py::test_cockpit_layout_positions_only_right_and_chain_card_beside_radar` (sağ kolon yalnızca `#cockpit-positions-panel`, sol 2 kolonda Radar + Karar Zinciri yan yana, POI + Loglar alt satırda). Bkz. [[04_Gelisme_ve_Hafiza/Etkin_Pariteler_Kenar_Cubugu_ve_Kokpit_Grid_2026-11-27]].

> 30.11 Kokpit & İşlemler açık emirler tam yükseklik (`master`): +1 test (484 → 485) — `tests/test_ui_sidebar.py::test_cockpit_and_operations_positions_full_height_without_footer_or_scroll` (`Algoritmik Pozisyon & Kurulum` alt bilgi alanı kaldırıldı; `#op-positions-container` scroll kısıtı kaldırıldı). Bkz. [[04_Gelisme_ve_Hafiza/Etkin_Pariteler_Kenar_Cubugu_ve_Kokpit_Grid_2026-11-27]].

> 30.11 Kokpit varsayılan ilk parite (`master`): +1 test (483 → 484) — `tests/test_ui_sidebar.py::test_cockpit_defaults_to_first_active_watchlist_symbol` (`startApp()` içinde `await loadWatchlistCheckboxes()` sonrası `currentSymbol = currentWatchlist[0]`). Bkz. [[04_Gelisme_ve_Hafiza/Etkin_Pariteler_Kenar_Cubugu_ve_Kokpit_Grid_2026-11-27]].

> 30.11 Faz 0 canlı korumalar (`master`): +4 test (479 → 483) — `test_live_feed_closed.py` (`isOpen` işaretleme ve `closed_only`), `test_breaker_open_risk.py` (2: `E12` açık SL riski ve lock altındayken açık işlem yönetimi), `test_api.py` (`/knowledge` canlı zincir hizası). Ayrı `exp/permanent-edge` dalında +45 test (`483 → 528`). Bkz. [[04_Gelisme_ve_Hafiza/Kalici_Cozum_Ablasyon_ve_Sweep_CHoCH_2026-11-30]].

> 28.11 P0 ölçüm bütünlüğü: +6 test (473 → 479). `test_bt_api.py` +3 (kodu olmayan aday reddi, B kolunun adayın bayrağına dokunma zorunluluğu, geçersiz deney çalışamaz), `backtest/test_compare.py` +1 (rastgele taban net↔net, maliyet çarpanı tabana da), `backtest/test_runner.py` +1 (işlemde sinyal skoru/gerekçesi), `backtest/test_pipeline.py` +1 (toplam karşılaştırma sayacı). Bkz. [[01_Mimari/Backtest_Lab_Mimarisi]].
> 28.11 Tek karar zinciri ve Strateji sayfası: +34 / −4 test (443 → 473). Yeni: `test_decision_chain.py` (20: sabitler, kalkan/kilit sırası, döngü izi ve `blocked` paritesi, sinyal–işlem uid bağı, aynı döngüde 5 pozisyon sınırı, huni, günlükten geri yükleme, değişiklik günlüğü, kural metinleri), `test_ui_strategy_page.py` (7), `test_signal_api.py` +4 (elle uygulama: devre kesici, açık sembol, haber, otopilot kapalı), `test_new_endpoints.py` (`/strategy/pipeline`; `/strategy/steps` ve `/backtest/run` 404). Silinen: `test_backtest_engine.py`, `test_run_backtest_endpoint`, `test_get_strategy_steps`, `test_old_card_marked_not_evidence_with_link`. Değişen: `tests/backtest/test_runner.py::test_max_open_counts_like_live` (artık 5), `test_api.py` (duraklat = otopilot kapalı). Bkz. [[02_Cekirdek_Moduller/Karar_Zinciri_ve_Strateji_Sayfasi]].

> 28.11 Backtest Lab temel koşu düğmesi: +4 test — `test_bt_api.py` (`POST /bt/base-run` tek koşu işi, kilit: kuyruktaki iş ve terminal süreci, `/proc` taraması `--job`'lu Lab işlerini saymaz), `test_ui_bt.py` (kart ve JS) → 441.
> 27.11 Etkin Pariteler Kenar Çubuğu (Sidebar) & Kokpit 3'lü Analiz Grid'i: +10 test — `tests/test_ui_sidebar.py` (sağ kenar çubuğu `md:order-last`, en üst kasa kartı, büyük sembol adı + sağda fiyat + altta rozet/skor kart tasarımı, işlem kartlarında UID ve M15 rozetinin temizlenmesi, logodan 12-72h Swing Algo rozetinin kaldırılması, operasyon masasından radarın kalkması, kokpit 3'lü grid, JS senkronizasyonu ve ID koruma) → 437. Bkz. [[04_Gelisme_ve_Hafiza/Etkin_Pariteler_Kenar_Cubugu_ve_Kokpit_Grid_2026-11-27]].
> 27.11 Kalite raporu takvime bağlandı: +9 test — `test_resample_quality_parity.py` (kış CME arası boşluk değil, FX/CME farkı, kış hafta sonu, Noel), `test_market_calendar.py` (24.12/31.12 akşamı kapalı, ABD erken kapanışta CME 13:00 NY durur) → 427.
> 27.11 Zaman kuralları tekilleştirme: +15 test — tek rollover tanımı (`test_market_calendar.py` eski canlı pencereyle sınır eşitliği, göç), `test_market_calendar_guard.py` (ROLLOVER raporu), `test_risk_manager.py`/`test_config.py` (ölü alanlar yok), `test_api.py` (/strategy canlı guards), `test_news_service.py` (haber dakikaları uygulanıyor), `test_live_feed.py` (kokpit = otopilot takvim kararı), Bilgi Bankası ve kokpit HTML → 418. Bkz. [[04_Gelisme_ve_Hafiza/Zaman_Kurallari_Tekillestirme_2026-11-27]].
> 27.11 Piyasa Takvimi Kalkanı: +55 test — `test_market_calendar.py` (NYSE/UK/TARGET2/Japonya resmi listeleri, seans kapanışları, NY rollover, evaluate), `test_news_holidays.py`, `test_market_calendar_guard.py` (otopilot kapısı, varsayılan kapalı), `test_market_calendar_api.py` (API, Lab canlı bayrağı, Bilgi Bankası), backtest P0 (kapalı piyasada fiyat yok) ve E14 replay → 403. Bkz. [[04_Gelisme_ve_Hafiza/Tatil_Etkisi_Analizi_2026-11-27]].
> 27.11 Backtest Lab (BT0–BT7): `tests/backtest/` (dukascopy, store, recorders, bt0 hooks, resample/kalite/parite, market, runner, eval, pipeline, compare, e2e, validation V3/V7/V8, reconcile V4, journal_check V5), `tests/core/` (karakterizasyon golden, portlar, score_bars), `tests/test_bt_api.py` (10), `tests/test_ui_bt.py` (6) → 348. Bkz. [[01_Mimari/Backtest_Lab_Mimarisi]].
> 27.11 backtest altyapısı (BT0–BT7, başka oturum) 313'e çıkardı. HistData veri kaynağı: +27 test — `tests/backtest/test_histdata.py` (form/anahtar, NY duvar saati→UTC ve DST günleri, ZIP), `test_histdata_store.py` (ay bazında kaynak seçimi, ASK'nin yalnız Dukascopy BID ile eşlenmesi, birleştirme), `test_histdata_fetch.py` (indirme planı, aya taşan saatler, parite kayması, Dukascopy iş listesi). Bkz. [[04_Gelisme_ve_Hafiza/HistData_Veri_Kaynagi_2026-11-27]].
> 26.11 acil düzeltmeler (A1–A8): +47 test — `test_isolation.py`, `test_close_all.py`, `test_cooldown.py`, `test_breaker_recheck.py`, `test_daily_pnl.py`, `test_entry_gate.py`, `test_ob_lifecycle.py`, `test_news_service.py`. Test oturumu artık canlı DB/ayar/takvim dosyalarına dokunmaz (`tests/conftest.py`); panik testi yeniden etkin. Bkz. [[04_Gelisme_ve_Hafiza/Acil_Duzeltmeler_2026-11-26]].

Tüm modüller TDD (Test-Driven Development) kırmızı-yeşil-refactor döngüsüyle doğrulanmıştır. `PYTHONPATH=. .venv/bin/pytest tests -q` ile 114 testin tamamı yeşildir (Hermes ortamında `PYTHONPATH=.` zorunlu).

| Test dosyası | Kapsam | Test |
|---|---|---|
| `tests/backtest/test_calendar_history_provider.py` + `test_calendar_history_store.py` | TradingView ücretsiz 4 yıllık sağlayıcı sözleşmesi, 2000-satır bisect, EUR eşlemesi, tentative koruması, atomik publish, resume, `UNKNOWN` kapsam | 12 |
| `tests/backtest/test_session_context.py` + `test_trade_event_context.py` | NY DST, nakit seans vs CFD, banka tatili vs FX, koşu kuralı, ±15dk sınırlar, M1 çıkış sınır teması, union maruziyet, hafta sonu taşıma, OPEN sansürü | 17 |
| `tests/test_backtest_context_api.py` + `test_ui_event_context.py` → `ui_event_context.test.cjs` | Talep-üzerine zero-IO, index planı, sınırlı sorgu, tekil subprocess işçi, sayfalama öncesi filtre, `lot_size` & H1/H4 bar-içi çizim + Lab replay yarışı | 15 pytest / 7 Node |
| `tests/test_ui_chart_stability.py` → `tests/ui_chart_stability.test.cjs` | Gerçek UI modülleri, ters async cevaplar, cache TTL, sekme/TF kimliği, görünürlük/boyut gözlemcisi, seçili kart | 1 pytest / 24 Node |
| `tests/test_signals_bt_view.py` | Sinyaller → Backtest: B1 `sweep_reversal` koşu filtresi, B2 `🔒 Kilitli Dönem` rozeti, B3 `bt_blocked` hariç tutumu + kâr/zarar/açık sayımları, `has_tp2=False` ve 5 maddelik M1 doğruluk denetimi (lookahead=0 kurulum, yapısal SL, 1:2R, M1 giriş/çıkış teması) | 3 |
| `tests/test_signals_view.py` + `tests/test_ui_signals_page.py` | `sweep_anatomy` koordinat & teşhis motoru, canlı radar BSL/SSL, `/api/v1/signals-view` (`meaningful`/`smc`/`all`, Biquote/RAM önbellek) ve `İşlemler`/`Sinyaller` modüler UI sözleşmesi (7 modül + `#sig-tab-bt` kontrolleri) | 8 |
| `tests/test_fast_tick_and_cache.py` | Açık işlem RAM önbelleği, `manage_symbol_on_tick` `<5 ms` TP/SL çıkış kontrolü, boş WS hub erken çıkışı, Parquet arşiv RAM önbelleği, `on_fast_tick`, `ScreenerEngine` saatlik H1 önbelleği, `TickStreamCoalescer` ve alias yönlendirmesi | 8 |
| `tests/test_ui_strategy_accordion.py` | Strateji sekmesi akordiyon DOM yapısı, varsayılan kapalı olma durumu, girdi/panel ID koruması (devre kesici dahil), buton event bubbling kalkanı, Günlük Kâr/Zarar kartlarının tek yazıcı kuralı | 5 |
| `tests/test_live_feed_ws.py` | Dinamik WS `USTEC`/izleme listesi aboneliği, 15 sn bayatlık süzgeci, REST `stale: true`/retry kalkanı, `ScreenerEngine` WS önceliği & `last_bars`, çoklu sembol `market_tick` + `NAS100` 2 ondalık, `ChartDisplayConfig` 200 mum + Biquote arşiv tamamlama + `/market/chart-config` + Strateji 6. akordiyon | 12 |
| `tests/test_ui_settings_accordion.py` | Ayarlar sekmesi akordiyon DOM yapısı, varsayılan kapalı olma durumu, 16 input ID'sinin korunması, buton event bubbling kalkanı | 4 |
| `tests/test_signal_lifecycle.py` | Ayar modeli, TTL/H1 tavanı, geçerlilik kuralları (BUY/SELL, öncelik) | 17 |
| `tests/test_autopilot_lifecycle.py` | Süpürücü, devre kesici altında süpürme, kurulum toleransı, KV ayar, eski kayıtlar; günlük PnL ayrımı, dünkü zararın kilitlememesi, kilitliyken sinyal/işlem davranışı, aç/kapa, bugünkü override, gün sınırı, 200+ işlem kasası | 23 |
| `tests/test_signal_api.py` | Elle uygulama (canlı fiyat/red/uyar), `/signals` alanları, ayar uç noktaları, Bilgi Bankası | 13 |
| `tests/test_storage.py` (ek) | Migration, expire, süreye bağlı mükerrer kontrolü, sayaç, doldurma, istatistik | +8 |
| Önceki modüller | SMC, FSM, risk, PnL, API, veri akışı | 44 | Detaylı PnL ve veri akışı hata çözümleri için bakınız: [[04_Gelisme_ve_Hafiza/Canli_Piyasa_Verisi_ve_PnL_Hata_Cozumleri]].
| `tests/test_exit_rules.py` + `tests/test_autopilot_lifecycle.py` (ek) | `evaluate_exit` BUY/SELL/RISK_FREE, TP1 tam kapanış, SL, aradaki fiyatta açık kalma, eski RISK_FREE kaydı, `close_trade` idempotensi | +17 |
