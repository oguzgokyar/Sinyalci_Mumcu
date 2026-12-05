---
title: Etkin Pariteler Sub-Second WS Akışı, Anlık TP/SL ve Minimum Sunucu Yükü (04.12.2026)
created: 2026-12-04
type: memory
tags: [websocket, sidebar, subsecond, sl_tp, screener, parquet, minimum_yuk, tdd]
---

# Etkin Pariteler Sub-Second WS Akışı, Anlık TP/SL ve Minimum Sunucu Yükü (04.12.2026)

- durum:: tamamlandi
- tarih:: 2026-12-04
- test_durumu:: 595_passed (`tests/test_fast_tick_and_cache.py`: +8 test, `tests/test_ui_sidebar.py`: +1 test)
- etki_alani:: [`src/storage/db_manager.py`, `src/execution/autopilot_engine.py`, `src/api/websocket_hub.py`, `src/ingestion/live_feed.py`, `src/execution/screener_engine.py`, `src/api/routes.py`, `src/api/main.py`, `ui/index.html`, `tests/test_fast_tick_and_cache.py`, `tests/test_ui_sidebar.py`]

---

## 1. Tespit Edilen Kök Nedenler
1. **Etkin Pariteler DOM Sıfırlama Çakışması (`ui/index.html`):** `main.py` her 2 sn'de bir `market_tick` yayınladıktan hemen sonra `positions_tick` yayınlıyordu. `ui/index.html` `market_tick` fiyatını bir JS önbelleğine kaydetmiyor, hemen ardından gelen `positions_tick` ise `renderPositionsData()` → `renderSidebarWatchlist()` tetikleyerek `#sidebar-symbol-cards` `innerHTML`'ini sıfırdan kurup canlı fiyatı `cachedRadarData[sym].price` ile eziyordu.
2. **2 Saniyelik Zemin (`src/api/main.py`):** Biquote SignalR WS saniyede ~1–5 tick (3 sn'de 32 tick) üretmesine rağmen `background_market_ticker` içindeki `asyncio.sleep(2.0)` hem UI güncellemesini hem `manage_positions()` TP/SL kontrolünü 2 saniyeye kısıtlıyordu.
3. **Sunucu, Disk ve Tarayıcı Yük İsrafı:**
   - `ScreenerEngine.analyze_symbol()` `sweep_reversal` (kapalı H1 mumları) modundayken bile her 18 sn'de 5× `fetch_biquote_bars(..., H1, limit=100)` REST isteği (~1.000/saat) atıyordu.
   - `LiveMarketEngine._prepend_biquote_archive_bars()` her 30 sn'de diskten `.parquet` okuyup Polars `group_by` çalıştırıyordu.
   - `WebSocketHub.broadcast()` bağlı istemci yokken bile `json.dumps` yapıyordu; `positions_tick` açık pozisyon yokken de her 2 sn basılıyordu.
   - Tarayıcı WS varken 4 sn `market/state`, 5 sn `positions` ve 15 sn `screener/radar` HTTP polling'i sürdürüyordu.

---

## 2. Uygulanan Çözümler
1. **`DatabaseManager` Açık İşlemler RAM Önbelleği (`src/storage/db_manager.py`):**
   - `get_open_trades()` `_open_trades_lock` korumalı bellek içi önbellekten döner; `record_trade`, `update_trade_fsm` ve `close_trade` mutasyonlarında önbellek anında geçersiz kılınır (boşta 0 SQLite sorgusu).
2. **Tick Anında (<5 ms) TP/SL Denetimi (`src/execution/autopilot_engine.py`):**
   - `manage_symbol_on_tick(symbol, price)` açık işlemlerden yalnızca ilgili sembol (ve `NAS100` ↔ `USTEC` aliası) ile eşleşenleri `_exit_lock` altında `evaluate_exit()` ile denetler; `_manage_open_trades()` ortak `_try_close_trade_at_price()` yardımcısını paylaşır ve 2 sn'lik güvenlik ağı olarak korunur.
3. **Sıfır Maliyetli WS Hub & Parquet Önbelleği (`src/api/websocket_hub.py`, `src/ingestion/live_feed.py`):**
   - `WebSocketHub.broadcast()` `active_connections` boşsa `json.dumps` öncesi erken döner.
   - `_prepend_biquote_archive_bars()` çıktısı `_ARCHIVE_PREFIX_CACHE` (max 32 kayıt) içinde önbelleklenir.
   - `LiveMarketEngine(..., on_fast_tick=...)` tüm izleme listesi ticklerini anında dışarı iletir.
4. **`ScreenerEngine` Kapalı H1 Mum Önbelleği (`src/execution/screener_engine.py`, `src/api/routes.py`):**
   - `sweep_reversal` + `H1` için kapanmış son bar beklenen önceki saate (`expected_closed_ts`) ulaşmışsa aynı saat içinde `_h1_bar_cache` yeniden kullanılır; canlı fiyat `_fresh_ws_price()` üzerinden güncellenir. `scan_now=true` (`force_refresh=True`) önbelleği aşar; `last_bars` korunur.
5. **250 ms Coalesced WS Streamer & `radar_tick` (`src/api/main.py`):**
   - `TickStreamCoalescer` bağlı istemci varken değişen fiyatları `250 ms` penceresinde birleştirip `market_tick` yayınlar; istemci yokken veya fiyat/timestamp değişmediyse yayınlamaz.
   - `make_fast_tick_handler()` her tick'te `manage_symbol_on_tick()` + alias çözümlü `coalescer.enqueue()` çalıştırır; anlık kapanışta `signals_tick` ve `positions_tick` yayınlar.
   - `background_market_ticker()` `positions_tick`'i yalnızca açık pozisyon varsa veya pozisyon sayısı `>0 → 0` düştüğünde yayınlar; `run_cycle()` sonunda `radar_tick` iter; WS tazeyken `update_fast_quote()` REST yedeğini atlar.
6. **Frontend DOM Koruma & Canlı Mum Akışı (`ui/index.html`):**
   - `livePrices` haritası eklendi; `renderPositionsData()` artık `renderSidebarWatchlist()` yerine yalnız `#sb-status-${sym}` güncelleyen `updateSidebarPositionBadges()` çağırır.
   - `market_tick` `#sb-price-${sym}` (FX 5, JPY 3, XAU/NAS/USTEC 2 ondalık) yanında aktif grafiğin H4/H1/M15 son mumunu `candleSeries.update()` ile sub-second günceller ve yeni mum sınırı açıldığında debounced `fetchLiveMarketData(false)` tetikler.
   - `radar_tick` dinlenir (`updateSidebarRadarCells()`); `setInterval(fetchPositions, 5000)` kaldırıldı, `market/state` ve `loadRadarCards` yedek aralıkları `30 sn` / `60 sn` (ve `!document.hidden`) olarak seyreltildi.

---

## 3. Doğrulama Kanıtları (04.12.2026)
- **Pytest Tam Paket:** `env -u PYTHONHOME PYTHONPATH=. .venv/bin/pytest tests -q --tb=line` → **595 passed** (586 mevcut + 9 yeni test).
- **Canlı Sunucu (`127.0.0.1:8000`, `run_server.sh` yeniden başlatıldı):**
  - `/ws` akışında `market_tick` ~270–318 ms aralıklarla 5 paritede (`XAUUSD`, `NAS100`, `EURUSD`, `GBPUSD`, `USDJPY`) gözlendi; açık pozisyon yokken `positions_tick` sayısı `0` doğrulandı.
- **Headless Chromium CDP:** `http://127.0.0.1:8000/` üzerinde 4 sn pencerede tüm 5 Etkin Pariteler kartı (`XAUUSD`, `EURUSD`, `GBPUSD`, `USDJPY` 3 ondalık, `NAS100` 2 ondalık) kesintisiz güncellendi, `lastChartBar: true`, `JS Exceptions: []`, 4 sn pencerede `/market/state`, `/positions`, `/screener/radar` polling isteği `0`.
