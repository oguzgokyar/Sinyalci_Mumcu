# Etkin Pariteler Canlı Güncelleme, Sub-Second Fiyat Akışı, Milisaniye TP/SL ve Minimum Sunucu Yükü Planı

**Tarih:** 2026-12-04  
**Hedef:** Sinyalci Mumcu'da "Etkin Pariteler" kenar çubuğunun canlı fiyatları sıfırlanmadan **≤ 0,5 sn** gecikmeyle göstermesini, H4/H1/M15 grafik mumlarının WebSocket üzerinden akıcı güncellenmesini, açık pozisyon TP/SL kontrollerinin tick geldiği anda (**< 5 ms**) çalışmasını ve tüm bunların **minimum sunucu/ağ yükü** (`0` boşta DB/WS maliyeti, saatlik REST OHLC isteklerinde `%95+` azalma) ile sağlanmasını gerçekleştirmek.

---

## Mevcut Durum ve Kök Nedenler (Doğrulanan Bulgular)

1. **Etkin Pariteler Fiyat Ezilmesi (`ui/index.html`):**
   - `src/api/main.py:60-71` her **2 saniyede bir** izleme listesindeki tüm pariteler için `market_tick` yayınlar; `ui/index.html:1830-1839` yalnızca `#sb-price-${sym}` metnini günceller ancak JS belleğine (`livePrices`) yazmaz.
   - Hemen ardından `src/api/main.py:84-87` `positions_tick` yayınlar; `ui/index.html:1627-1631` içindeki `renderPositionsData()` her çağrıda `renderSidebarWatchlist()` (`ui/index.html:3013-3071`) tetikleyerek `#sidebar-symbol-cards` `innerHTML`'ini sıfırdan kurar ve fiyatı yalnız `cachedRadarData[sym].price` üzerinden yazar. Böylece canlı tick fiyatı milisaniyeler içinde silinir.
2. **2 Saniyelik Yapay Zemin (`src/api/main.py:55`):**
   - Biquote SignalR WS saniyede ~1–5 tick (ölçülen: 3 sn'de 32 tick; `USTEC` ~200 ms, `EURUSD`/`XAUUSD` ~500 ms) üretmesine rağmen `background_market_ticker()` `await asyncio.sleep(2.0)` ile uyuduğu için hem UI fiyat akışı hem `autopilot_engine.manage_positions()` en iyi ihtimalle 2 saniyede bir tetiklenir; ara iğneler (wick) kaçabilir.
3. **Gereksiz Sunucu, Disk ve Tarayıcı Yükü:**
   - `ScreenerEngine.analyze_symbol()` (`src/execution/screener_engine.py:336-357`) her 18 sn'de 5 sembol için `fetch_biquote_bars(..., H1, limit=100)` REST çağrısı yapar (~1.000 istek/saat), oysa `sweep_reversal` yalnızca kapanmış H1 mumlarını kullanır.
   - `LiveMarketEngine.update_all_timeframes()` (`src/ingestion/live_feed.py:350-358`) her 30 sn'de `_prepend_biquote_archive_bars()` ile diskten `.parquet` okuyup Polars `group_by` çalıştırır.
   - `WebSocketHub.broadcast()` (`src/api/websocket_hub.py:27`) bağlı istemci yokken bile JSON serileştirme yapar; `main.py` boş pozisyon ve değişmemiş fiyatları 2 sn'de bir tekrar yayınlar.
   - Tarayıcı (`ui/index.html:3778-3794`) WS aktifken bile 4 sn'de bir `GET /api/v1/market/state` (200 mum), 5 sn'de bir `GET /api/v1/positions` ve 15 sn'de bir `GET /api/v1/screener/radar` poll eder.

---

## Önerilen Mimari

- **Veri & Karar Yolu:** Biquote `ReceiveTick` geldiği anda (`on_ws_tick`) iki hafif olay tetiklenir: (1) RAM'de tutulan açık pozisyon önbelleğine karşı `< 5 ms` TP/SL kontrolü (`0` boşta SQLite sorgusu), (2) bağlı tarayıcı varsa 250 ms pencereyle birleştirilmiş (`dirty-check`) `market_tick` WS yayını.
- **Arka Plan Motor Güvenliği:** `manage_positions()` (2 sn güvenlik ağı), `run_cycle()` (18 sn; H1 barları saatlik kapalı bar önbelleğinden okunur, canlı fiyat WS'ten alınır), `update_all_timeframes()` (30 sn; Parquet arşivi RAM önbelleğinden gelir), `update_daily_ledger()` ve `record_biquote()` tarayıcı açık olmasa da çalışmayı sürdürür; yalnızca WS paketleme/yayın atlanır.
- **Arayüz (UI):** Kart DOM'u yalnız açılışta ve izleme listesi değişince kurulur; `market_tick` hem `livePrices` + `#sb-price-${sym}` hem de `candleSeries.update()` (H4/H1/M15 canlı mum akışı) günceller; `positions_tick` yalnız pozisyon rozetini, `radar_tick` yalnız skor/yön rozetini günceller; gereksiz HTTP polling kaldırılır/seyreltilir.

---

## Adım Adım Görevler

### Görev 1: `DatabaseManager` Açık İşlemler RAM Önbelleği (0 Boşta SQLite Sorgusu)

**Amaç:** `get_open_trades()` her tick ve 2 sn'lik güvenlik döngüsünde SQLite dosyası açmasın; doğrudan `db.record_trade(...)` çağıran testler dahil tüm yazmalarda otomatik geçersiz kılınsın.

1. **Test dosyası oluştur:** `tests/test_fast_tick_and_cache.py`
   ```python
   # tests/test_fast_tick_and_cache.py
   import sqlite3
   from src.storage.db_manager import DatabaseManager


   def test_db_open_trades_cache_hits_and_invalidates_on_mutations(tmp_path, monkeypatch):
       db = DatabaseManager(
           sqlite_path=str(tmp_path / "t.db"),
           duckdb_path=str(tmp_path / "a.duckdb"),
       )
       # İlk okuma boş döner ve önbelleğe alır
       assert db.get_open_trades() == []

       real_connect = sqlite3.connect
       connect_calls = []

       def counting_connect(*args, **kwargs):
           connect_calls.append(args[0])
           return real_connect(*args, **kwargs)

       monkeypatch.setattr(sqlite3, "connect", counting_connect)

       # Önbellekten gelmeli: 0 SQLite bağlantısı
       assert db.get_open_trades() == []
       assert db.get_open_trades() == []
       assert len(connect_calls) == 0

       # record_trade önbelleği geçersiz kılar
       tid = db.record_trade(
           symbol="EURUSD", direction="BUY", entry_price=1.1000,
           stop_loss=1.0950, take_profit=1.1100, lot_size=0.1,
       )
       trades = db.get_open_trades()
       assert len(trades) == 1 and trades[0]["id"] == tid
       before = len(connect_calls)
       assert db.get_open_trades()[0]["id"] == tid
       assert len(connect_calls) == before  # ikinci okuma tekrar önbellekten

       # update_trade_fsm ve close_trade önbelleği geçersiz kılar
       db.update_trade_fsm(tid, "RISK_FREE", stop_loss=1.1000)
       assert db.get_open_trades()[0]["fsm_state"] == "RISK_FREE"
       assert db.close_trade(tid, exit_price=1.1100, pnl=100.0, exit_reason="TP1_HIT") is True
       assert db.get_open_trades() == []
   ```
2. **Testi çalıştır (RED):**
   ```bash
   env -u PYTHONHOME PYTHONPATH=. .venv/bin/pytest tests/test_fast_tick_and_cache.py -q
   ```
   Beklenen: `AssertionError: assert 2 == 0` (önbellek henüz yok).
3. **Uygula (`src/storage/db_manager.py`):**
   - Dosya başına `import threading` ekle.
   - `DatabaseManager.__init__` içinde:
     ```python
     self._open_trades_lock = threading.Lock()
     self._open_trades_cache: Optional[List[Dict[str, Any]]] = None
     ```
   - `record_trade`, `update_trade_fsm` ve `close_trade` metotlarının dönüşünden hemen önce (ve `with sqlite3.connect(...)` bloğundan çıktıktan sonra) `with self._open_trades_lock: self._open_trades_cache = None` ekle.
   - `get_open_trades(self)` metodunu güncelle:
     ```python
     def get_open_trades(self) -> List[Dict[str, Any]]:
         with self._open_trades_lock:
             if self._open_trades_cache is not None:
                 return [dict(row) for row in self._open_trades_cache]
         with sqlite3.connect(self.sqlite_path) as conn:
             conn.row_factory = sqlite3.Row
             cursor = conn.cursor()
             cursor.execute("SELECT * FROM trades WHERE status = 'OPEN'")
             rows = [dict(row) for row in cursor.fetchall()]
         with self._open_trades_lock:
             self._open_trades_cache = [dict(row) for row in rows]
         return [dict(row) for row in rows]
     ```
4. **Testi çalıştır (GREEN):**
   ```bash
   env -u PYTHONHOME PYTHONPATH=. .venv/bin/pytest tests/test_fast_tick_and_cache.py tests/test_cooldown.py tests/test_autopilot_lifecycle.py -q
   ```
   Beklenen: tümü `passed`.
5. **Commit:** `perf(db): cache open trades in RAM with write-through invalidation`

---

### Görev 2: `AutopilotEngine` Tick Bazlı Anlık (< 5 ms) TP/SL Çıkış Kontrolü

**Amaç:** WS tick'i geldiği anda sadece ilgili sembolde açık işlem varsa anında TP/SL değerlendirmesi yapmak; çift kapanış kilidi ile koruma sağlamak.

1. **Test ekle (`tests/test_fast_tick_and_cache.py`):**
   ```python
   def test_autopilot_manage_symbol_on_tick_closes_matching_symbol_immediately(tmp_path):
       from src.execution.autopilot_engine import AutopilotEngine
       from src.execution.screener_engine import ScreenerEngine
       from src.storage.db_manager import DatabaseManager

       db = DatabaseManager(
           sqlite_path=str(tmp_path / "t2.db"),
           duckdb_path=str(tmp_path / "a2.duckdb"),
       )
       eng = AutopilotEngine(db=db, screener=ScreenerEngine())
       tid = db.record_trade(
           symbol="NAS100", direction="BUY", entry_price=27000.0,
           stop_loss=26950.0, take_profit=27100.0, lot_size=1.0,
       )
       # Farklı sembol veya TP/SL dışı fiyat -> kapanmaz
       assert eng.manage_symbol_on_tick("EURUSD", 1.1000) == []
       assert eng.manage_symbol_on_tick("NAS100", 27050.0) == []
       assert len(db.get_open_trades()) == 1

       # Alias (USTEC) ile TP teması -> anında kapanır
       closed = eng.manage_symbol_on_tick("USTEC", 27101.0)
       assert len(closed) == 1
       assert closed[0]["id"] == tid
       assert closed[0]["reason"] == "TP1_HIT"
       assert db.get_open_trades() == []

       # Aynı fiyatta ikinci çağrı çift kapanış yapmaz
       assert eng.manage_symbol_on_tick("NAS100", 27101.0) == []
   ```
2. **Testi çalıştır (RED):** `AttributeError: 'AutopilotEngine' object has no attribute 'manage_symbol_on_tick'`.
3. **Uygula (`src/execution/autopilot_engine.py`):**
   - `import threading` ekle; `__init__` içinde `self._exit_lock = threading.Lock()` tanımla.
   - Yardımcı ortak kapanış metodunu çıkar (DRY: `_manage_open_trades` ve `manage_symbol_on_tick` aynı kapanış bloğunu paylaşır):
     ```python
     def _try_close_trade_at_price(self, t: Dict[str, Any], curr_price: float) -> Optional[Dict[str, Any]]:
         if not curr_price or curr_price <= 0:
             return None
         sym = t["symbol"]
         entry = t["entry_price"]
         direction = t["direction"]
         sl = t["stop_loss"]
         tp = t["take_profit"]
         lot = t["lot_size"]
         fsm = t.get("fsm_state") or "IN_POSITION"

         decision = evaluate_exit(direction, sl, tp, curr_price, fsm)
         if decision is None:
             return None
         reason, exit_price = decision
         pnl, _, _, _, _, _ = calculate_trade_metrics(sym, direction, entry, exit_price, sl, tp, lot)
         if self.db.close_trade(t["id"], exit_price=exit_price, pnl=round(pnl, 2), exit_reason=reason):
             closed_pnl = round(pnl, 2)
             self.set_symbol_cooldown(sym)
             self.audit_logger.log(
                 "TRADE",
                 "TRADE_CLOSED",
                 f"{sym} #{t['id']} kapandı ({reason}) @ {exit_price} · PnL: {closed_pnl:+.2f} $",
                 severity="WARN" if closed_pnl < 0 else "INFO",
                 symbol=sym,
                 signal_uid=t.get("signal_uid"),
                 trade_id=t["id"],
                 source="position_mgr",
                 details={"reason": reason, "exit_price": exit_price, "pnl": closed_pnl},
             )
             return {"id": t["id"], "symbol": sym, "reason": reason, "pnl": closed_pnl}
         return None

     def manage_symbol_on_tick(self, symbol: str, price: float) -> List[Dict[str, Any]]:
         """Tick geldiği milisaniyede yalnızca ilgili sembolün açık işlemlerini TP/SL için denetler."""
         if not price or price <= 0:
             return []
         open_trades = self.db.get_open_trades()
         if not open_trades:
             return []
         sym_u = symbol.strip().upper()
         tick_norm = SYMBOL_ALIAS_MAP.get(sym_u, sym_u)
         matching = [
             t for t in open_trades
             if SYMBOL_ALIAS_MAP.get(t["symbol"].strip().upper(), t["symbol"].strip().upper()) == tick_norm
         ]
         if not matching:
             return []
         closed: List[Dict[str, Any]] = []
         with self._exit_lock:
             for t in matching:
                 res = self._try_close_trade_at_price(t, float(price))
                 if res is not None:
                     closed.append(res)
         return closed
     ```
   - `_manage_open_trades` metodunu `with self._exit_lock:` altında `self._try_close_trade_at_price(t, curr_price)` kullanacak şekilde sadeleştir (`if not open_trades: return []` erken dönüşü ile).
4. **Testi çalıştır (GREEN):**
   ```bash
   env -u PYTHONHOME PYTHONPATH=. .venv/bin/pytest tests/test_fast_tick_and_cache.py tests/test_audit_logging.py tests/core/test_ports.py -q
   ```
5. **Commit:** `feat(autopilot): add lock-protected sub-second manage_symbol_on_tick exit check`

---

### Görev 3: `WebSocketHub` Erken Çıkış & `LiveMarketEngine` Parquet Arşiv Önbelleği ve Tick Hook

**Amaç:** Bağlı tarayıcı yokken WS JSON serileştirmesini sıfırlamak, 30 sn'lik `update_all_timeframes()` içinde diskten tekrarlı Parquet okuma/Polars resample'ı RAM'de önbelleklemek ve `on_ws_tick` üzerinden tüm parite ticklerini anlık dinleyebilmek.

1. **Test ekle (`tests/test_fast_tick_and_cache.py`):**
   - `WebSocketHub.broadcast` bağlı istemci yokken `json.dumps` çağırmadığını doğrular.
   - `_prepend_biquote_archive_bars` aynı `(bdir, symbol, tf, oldest_ts, target_count)` için ikinci çağrıda `pl.read_parquet` çağırmadığını doğrular.
   - `LiveMarketEngine(..., on_fast_tick=cb)` kurulduğunda `primary_symbol` dışındaki sembollerin (`XAUUSD`) `on_ws_tick` çağrısında `cb` tetiklendiğini doğrular.
   ```python
   def test_ws_hub_broadcast_skips_json_when_no_clients(monkeypatch):
       import asyncio, json
       from src.api.websocket_hub import WebSocketHub

       hub = WebSocketHub()
       called = []
       monkeypatch.setattr(json, "dumps", lambda *a, **k: called.append(1) or "{}")
       asyncio.run(hub.broadcast("market_tick", {"symbol": "EURUSD", "current_price": 1.1}))
       assert called == []


   def test_prepend_archive_bars_caches_parquet_reads(tmp_path, monkeypatch):
       from datetime import datetime, timezone, timedelta
       import polars as pl
       import src.ingestion.live_feed as lf
       from src.common.types import OHLCVBar, TimeFrame

       bdir = tmp_path / "biquote" / "EURUSD" / "5m"
       bdir.mkdir(parents=True)
       base_ts = datetime(2026, 12, 1, 0, 0, tzinfo=timezone.utc)
       df = pl.DataFrame({
           "ts": [base_ts + timedelta(minutes=15 * i) for i in range(20)],
           "open": [1.08] * 20, "high": [1.081] * 20, "low": [1.079] * 20,
           "close": [1.0805] * 20, "volume": [100.0] * 20,
       })
       df.write_parquet(bdir / "2026-12.parquet")
       monkeypatch.setattr("src.backtest.paths.market_dir", lambda: tmp_path)
       lf._ARCHIVE_PREFIX_CACHE.clear()

       live_start = base_ts + timedelta(minutes=15 * 20)
       live_bars = [
           OHLCVBar(
               symbol="EURUSD", timeframe=TimeFrame.M15,
               timestamp=live_start + timedelta(minutes=15 * j),
               open=1.09, high=1.091, low=1.089, close=1.0905, volume=100.0,
           )
           for j in range(10)
       ]

       reads = []
       real_read = pl.read_parquet
       monkeypatch.setattr(pl, "read_parquet", lambda p: reads.append(p) or real_read(p))

       res1 = lf._prepend_biquote_archive_bars("EURUSD", TimeFrame.M15, live_bars, 25)
       res2 = lf._prepend_biquote_archive_bars("EURUSD", TimeFrame.M15, live_bars, 25)
       assert len(res1) == 25 and len(res2) == 25
       assert len(reads) == 1


   def test_live_engine_invokes_on_fast_tick_for_all_watchlist_symbols():
       from src.ingestion.live_feed import LiveMarketEngine

       seen = []
       eng = LiveMarketEngine(primary_symbol="EURUSD", on_fast_tick=lambda t: seen.append(t["symbol"]))
       eng.on_ws_tick({"symbol": "USTEC", "mid": 27000.0, "bid": 26999.5, "spread_pips": 0.6, "epoch": 1.0})
       assert seen == ["USTEC"]
   ```
2. **Testi çalıştır (RED):** `pytest tests/test_fast_tick_and_cache.py -q`.
3. **Uygula:**
   - `src/api/websocket_hub.py:27`: `broadcast` başına:
     ```python
     if not self.active_connections:
         return
     ```
   - `src/ingestion/live_feed.py`:
     - `_ARCHIVE_PREFIX_CACHE: Dict[tuple, List[OHLCVBar]] = {}` ekle (max 32 kayıt; aşınca en eski silinir).
     - `_prepend_biquote_archive_bars` içinde `oldest_live = live_bars[0].timestamp.astimezone(timezone.utc)` ve `need = target_count - len(live_bars)` sonrası anahtar `(str(bdir), symbol.upper(), timeframe.value, oldest_live.isoformat(), need)` ile önbelleğe bak; varsa `(cached_prefix + live_bars)[-target_count:]` dön; yoksa okuyup `prefix`'i önbelleğe yaz.
     - `LiveMarketEngine.__init__` imzasına `on_fast_tick: Optional[Callable[[Dict[str, Any]], None]] = None` parametresi ekle ve `self.on_fast_tick = on_fast_tick` olarak sakla.
     - `on_ws_tick(self, tick)` sonunda:
       ```python
       if self.on_fast_tick is not None:
           try:
               self.on_fast_tick(tick)
           except Exception:
               pass
       ```
4. **Testi çalıştır (GREEN):**
   ```bash
   env -u PYTHONHOME PYTHONPATH=. .venv/bin/pytest tests/test_fast_tick_and_cache.py tests/test_live_feed_ws.py -q
   ```
5. **Commit:** `perf(ws,feed): skip empty broadcasts, cache parquet prefixes, add on_fast_tick hook`

---

### Görev 4: `ScreenerEngine` Kapalı H1 Mum Önbelleği (REST İsteklerinde %95+ Azalma)

**Amaç:** `sweep_reversal` / `closed_only` modunda her 18 sn'de bir 5× `fetch_biquote_bars` HTTP isteği atmak yerine, kapanmış H1 mumlarını saatlik önbellekte tutmak ve aradaki döngülerde yalnızca `ws_client`'taki canlı fiyatı kullanmak (not: `last_bars` ve `test_score_bars` paritesi korunur).

1. **Test ekle (`tests/test_fast_tick_and_cache.py`):**
   ```python
   def test_screener_reuses_closed_h1_bars_within_same_hour_and_refreshes_on_new_hour(monkeypatch):
       from datetime import datetime, timezone, timedelta
       import src.execution.screener_engine as se
       from src.common.settings_schema import ChainExperimentConfig
       from src.common.types import OHLCVBar, TimeFrame

       class FakeWS:
           def __init__(self, px):
               self.px = px
           def get_latest_tick(self, symbol, max_age_seconds=None):
               return {"symbol": symbol, "mid": self.px, "bid": self.px, "epoch": 9999999999.0}

       class FakeNow:
           def __init__(self, dt):
               self.dt = dt

       fake_now = FakeNow(datetime(2026, 12, 4, 9, 10, tzinfo=timezone.utc))

       class FrozenDT(datetime):
           @classmethod
           def now(cls, tz=None):
               return fake_now.dt

       monkeypatch.setattr(se, "datetime", FrozenDT)

       fetches = []
       def fake_fetch_bars(ticker, tf, limit=100, closed_only=False):
           fetches.append((ticker, limit, closed_only))
           end_closed = fake_now.dt.replace(minute=0, second=0, microsecond=0) - timedelta(hours=1)
           start = end_closed - timedelta(hours=24)
           return [
               OHLCVBar(
                   symbol=ticker, timeframe=tf, timestamp=start + timedelta(hours=i),
                   open=1.08, high=1.082, low=1.078, close=1.081, volume=100.0, is_open=False,
               )
               for i in range(25)
           ]

       monkeypatch.setattr(se, "fetch_biquote_bars", fake_fetch_bars)
       ws = FakeWS(1.0815)
       eng = se.ScreenerEngine(watchlist=["EURUSD"], ws_client=ws)
       eng.exp_cfg = ChainExperimentConfig(strategy_core="sweep_reversal", closed_only=True)

       c1 = eng.analyze_symbol("EURUSD", TimeFrame.H1)
       ws.px = 1.0830
       c2 = eng.analyze_symbol("EURUSD", TimeFrame.H1)
       assert len(fetches) == 1  # aynı saat içinde REST tekrarı yok
       assert c1.price == 1.0815 and c2.price == 1.083  # canlı WS fiyatı güncel!
       assert len(eng.last_bars["EURUSD"]) == 25

       # Yeni H1 saati -> yeniden çeker
       fake_now.dt = datetime(2026, 12, 4, 10, 0, 15, tzinfo=timezone.utc)
       eng.analyze_symbol("EURUSD", TimeFrame.H1)
       assert len(fetches) == 2
   ```
2. **Testi çalıştır (RED):** `assert len(fetches) == 1` başarısız olur (`2 == 1`).
3. **Uygula (`src/execution/screener_engine.py`):**
   - `from datetime import datetime, timezone, timedelta` import et.
   - `ScreenerEngine.__init__` içinde:
     `self._h1_bar_cache: Dict[str, tuple] = {}`
   - `analyze_symbol(self, ticker: str, timeframe: TimeFrame = TimeFrame.H1, force_refresh: bool = False)` imzasını güncelle.
   - `bars` çekimini akıllı önbelleğe al:
     ```python
     now_utc = datetime.now(timezone.utc)
     expected_closed_ts = now_utc.replace(minute=0, second=0, microsecond=0) - timedelta(hours=1)
     can_cache_h1 = (
         not force_refresh
         and timeframe == TimeFrame.H1
         and cfg is not None
         and cfg.strategy_core == "sweep_reversal"
     )
     sym_u = ticker.upper()
     bars = None
     if can_cache_h1:
         entry = self._h1_bar_cache.get(sym_u)
         if entry and entry[0] == (lim, bool(cfg.closed_only)) and entry[1] >= expected_closed_ts:
             bars = entry[2]
     if bars is None:
         if cfg and cfg.closed_only:
             bars = fetch_biquote_bars(ticker, timeframe, limit=lim, closed_only=True)
         else:
             bars = fetch_biquote_bars(ticker, timeframe, limit=lim)
         if bars:
             self.last_bars[sym_u] = bars
             if can_cache_h1:
                 from src.smc import sweep_reversal as sr
                 c_bars = sr.closed_bars(bars, now_utc)
                 if len(c_bars) >= 15 and c_bars[-1].timestamp.astimezone(timezone.utc) >= expected_closed_ts:
                     self._h1_bar_cache[sym_u] = ((lim, bool(cfg.closed_only)), c_bars[-1].timestamp.astimezone(timezone.utc), bars)
     else:
         self.last_bars[sym_u] = bars
     ```
   - `src/api/routes.py:103` üzerinde `scan_now=True` ise `await screener_engine.scan_all(force_refresh=True)` geçir (`scan_all` imzasına `force_refresh: bool = False` ekleyerek).
4. **Testi çalıştır (GREEN):**
   ```bash
   env -u PYTHONHOME PYTHONPATH=. .venv/bin/pytest tests/test_fast_tick_and_cache.py tests/test_live_feed_ws.py tests/core/test_score_bars.py -q
   ```
5. **Commit:** `perf(screener): cache closed H1 bars per hour while using live WS price`

---

### Görev 5: Sub-Second Coalesced WS Streamer + Anlık TP/SL Hook + `radar_tick` (`src/api/main.py`)

**Amaç:** UI fiyatlarını `250 ms` coalescing penceresiyle sub-second yayınlamak, her tick'te anlık TP/SL kontrolü yapmak, istemci yokken ve veri değişmemişken WS yükünü sıfırlamak, radar tarama bitiminde `radar_tick` yayınlamak.

1. **Test ekle (`tests/test_fast_tick_and_cache.py`):**
   - `TickBroadcaster` (veya `main.py` yardımcısı):
     1. `ws_hub.active_connections` boşken `enqueue_tick` sonrası `broadcast` çağrılmaz.
     2. Aynı `(epoch, price)` tekrar gelirse ikinci kez yayınlanmaz; fiyat değişince yayınlanır.
     3. Açık işlem TP'ye değdiğinde `on_ws_tick_hook` üzerinden anında kapanır ve `signals_tick` kuyruklanır.
2. **Testi çalıştır (RED).**
3. **Uygula (`src/api/main.py`):**
   - `TickStreamCoalescer` sınıfı (veya `src/api/main.py` içinde küçük bir yardımcı sınıf, dışa test edilebilir):
     - `pending: Dict[str, Dict[str, Any]] = {}`, `last_sent: Dict[str, tuple] = {}`, `event: asyncio.Event`
     - `enqueue(symbol: str, payload: Dict[str, Any])`: bağlı istemci yoksa (`not ws_hub.active_connections`) hemen döner; `(payload.get("updated_at"), round(float(payload.get("current_price") or 0.0), 6))` `last_sent.get(sym)` ile aynıysa atlar; değilse `pending[sym] = payload` + `event.set()`.
     - `flush_loop(interval: float = 0.25)`: `await event.wait()` → `await asyncio.sleep(interval)` (250 ms pencere içinde gelenleri biriktirir) → `event.clear()` → `pending` boşaltıp her biri için `await ws_hub.broadcast("market_tick", payload)` çağırır ve `last_sent` günceller.
   - `lifespan` içinde `live_engine.on_fast_tick` bağlanır:
     - `loop.call_soon_threadsafe` ile veya doğrudan aynı event loop'ta:
       1. `closed = autopilot_engine.manage_symbol_on_tick(sym, price)` (eğer `closed` doluysa `signals_tick` + güncel `positions_tick` anında `ws_hub.broadcast` edilir).
       2. `sym` `primary_symbol` veya `autopilot_engine.get_watchlist()` içinde (alias dahil) ise `coalescer.enqueue(...)` çağrılır.
   - `background_market_ticker()` içinde:
     - `2.0s` uyku yalnız güvenlik ağı görevleri için kalır:
       - `await live_engine.update_fast_quote()` yalnızca `not live_engine.ws_client.is_connected` ise veya açık pozisyon/aktif istemci varsa REST yedeği olarak çalışır (WS bağlıyken ekstra REST çağrısı yok!).
       - `closed_now = await asyncio.to_thread(autopilot_engine.manage_positions)` (RAM önbelleği sayesinde açık pozisyon yoksa `0` SQLite sorgusu).
       - `positions_tick` yayını: Yalnız `ws_hub.active_connections` doluysa ve (`len(live_pos) > 0` veya `prev_pos_count > 0`) ise yayınlanır; açık pozisyon yokken ve önceki tur da `0` idiyse her 2 sn'de boş paket atılmaz!
       - `tick_count % 9 == 0` (`run_cycle`): tamamlandığında `ws_hub.active_connections` doluysa değişen/güncel radar özetlerini `ws_hub.broadcast("radar_tick", {"candidates": [c.model_dump() for c in screener_engine.get_cached_radar()], "last_scan": ...})` olarak yayınla (`score`, `setup`, `bar_time` imzası değiştiyse veya her tarama sonunda tek hafif frame).
       - `bt_job_progress`: `if ws_hub.active_connections:` koşulu altına al.
4. **Testi çalıştır (GREEN):**
   ```bash
   env -u PYTHONHOME PYTHONPATH=. .venv/bin/pytest tests/test_fast_tick_and_cache.py tests/test_live_feed_ws.py -q
   ```
5. **Commit:** `feat(ws,main): sub-second coalesced market_tick, instant tick SL/TP hook, radar_tick`

---

### Görev 6: Frontend `ui/index.html` DOM Koruma, Canlı Mum Akışı ve Polling Temizliği

**Amaç:** Etkin Pariteler kartlarını asla yeniden inşa edip canlı fiyatları ezmemek, H4/H1/M15 grafiğini `market_tick` ile sub-second güncellemek, gereksiz 4s/5s/15s HTTP polling'i kesmek.

1. **Test ekle (`tests/test_ui_sidebar.py`):**
   - `livePrices` nesnesinin tanımlı olduğunu ve `market_tick` içinde güncellendiğini doğrula.
   - `renderPositionsData` fonksiyonunun içinde `renderSidebarWatchlist()` çağrılmadığını (yerine `updateSidebarPositionBadges()` çağrıldığını) doğrula.
   - `market_tick` içinde `candleSeries.update` çağrıldığını ve `setInterval(fetchPositions` polling'inin kaldırıldığını doğrula.
   - Mevcut tüm `test_ui_sidebar.py` ve `test_ui_strategy_accordion.py` kalkanlarının (fonksiyon adları, `#sb-price-${sym}`, `startApp()` sırası, `op-floating-pnl`/`op-realized-pnl`) korunduğunu doğrula.
2. **Testi çalıştır (RED):** `env -u PYTHONHOME PYTHONPATH=. .venv/bin/pytest tests/test_ui_sidebar.py -q`.
3. **Uygula (`ui/index.html`):**
   - State değişkenleri (`let cachedSummaryData = null;` yakınına):
     ```javascript
     let livePrices = {};
     let lastChartBar = null;
     let rolloverFetchPending = false;

     function normalizeSidebarSymbol(sym) {
       const u = String(sym || '').toUpperCase();
       if (u === 'USTEC' || u === 'US100' || u === 'NDX') {
         return currentWatchlist.includes('NAS100') ? 'NAS100' : u;
       }
       return u;
     }

     function sidebarDecimals(sym) {
       const u = String(sym || '').toUpperCase();
       if (u.includes('XAU') || u.includes('NAS') || u.includes('USTEC') || u.includes('US30')) return 2;
       if (u.includes('JPY')) return 3;
       return 5;
     }

     function tfSeconds(tf) {
       if (tf === 'M15') return 900;
       if (tf === 'H4') return 14400;
       return 3600;
     }
     ```
   - `fetchLiveMarketData` içinde `candleSeries.setData(...)` / `candleSeries.update(...)` sonrasında son barı sakla:
     `lastChartBar = { ...localizedCandles[localizedCandles.length - 1] };`
     (Ayrıca `selectSymbol` ve `selectTimeframe` içinde `lastChartBar = null;` sıfırla.)
   - `renderSidebarWatchlist()` (`ui/index.html:3013`) içinde fiyat satırını güncelle:
     ```javascript
     const livePx = livePrices[sym] ?? (sym === 'NAS100' ? livePrices['USTEC'] : undefined);
     const displayPx = (livePx && livePx > 0) ? livePx : cand.price;
     let priceStr = '--';
     if (displayPx) priceStr = '$' + Number(displayPx).toFixed(sidebarDecimals(sym));
     ```
   - İnce güncelleyiciler ekle (DOM yıkımı yok!):
     - `updateSidebarPositionBadges()`: Her `sym` için yalnız `#sb-status-${sym}` içeriğini günceller (`hasPos` kontrolü `USTEC <-> NAS100` çift yönlü aliaslı); skor metnine yalnız gerçekten değiştiyse dokunur.
     - `updateSidebarRadarCells()`: Her `sym` için `#sb-badge-${sym}`, `hasPos` yoksa `#sb-score-${sym}`, ve yalnız `livePrices[sym]` henüz yoksa `#sb-price-${sym}` günceller.
   - `renderPositionsData(positions)` (`ui/index.html:1631`): `renderSidebarWatchlist()` yerine `updateSidebarPositionBadges()` çağır.
   - `loadRadarCards(scanNow = false)` (`ui/index.html:2426`): `renderSidebarWatchlist()` yerine `updateSidebarRadarCells()` çağır (eğer `#sidebar-symbol-cards` henüz kart içermiyorsa `renderSidebarWatchlist()`).
   - `ws.onmessage` içinde:
     - `ws.onopen`: yeniden bağlanmada tek seferlik `fetchPositions()` çağır.
     - `market_tick`:
       1. `const symKey = normalizeSidebarSymbol(d.symbol);`
       2. `livePrices[symKey] = Number(d.current_price);` (`d.symbol` ayrıysa ona da yaz)
       3. `#sb-price-${symKey}` `textContent !== nextStr` ise güncelle.
       4. `symKey === normalizeSidebarSymbol(currentSymbol)` ise `#live-price`, `#regime-badge`, `#header-spread-val` güncelle **ve** `candleSeries && lastChartBar && isChartInitialized` ise `candleSeries.update(...)` ile son mumu canlı oynat; eğer tick zamanı yeni `tfSeconds(currentTimeframe)` kovasına geçtiyse yeni geçici bar başlatıp `1.5 sn` debounced `fetchLiveMarketData(false)` tetikle!
     - `radar_tick`: `msg.data.candidates` ile `cachedRadarData` güncelleyip `updateSidebarRadarCells()` + `renderCockpitRadarAnalysis(currentSymbol)` çağır.
   - `startApp()` polling aralıkları (`ui/index.html:3778-3794`):
     - `setInterval(fetchPositions, 5000);` satırını kaldır.
     - `setInterval(loadRadarCards, 15000)` → `60000` (yalnız yedek, `radar_tick` zaten itiyor).
     - `fetchLiveMarketData(false)` aralığı `4000` → `30000` (canlı mum hareketi WS `market_tick`'ten gelir; FVG/OB/SMT/NewsGuard 30 sn'de + mum kapanışında tazelenir).
4. **Testleri çalıştır (GREEN):**
   ```bash
   env -u PYTHONHOME PYTHONPATH=. .venv/bin/pytest tests/test_ui_sidebar.py tests/test_ui_strategy_accordion.py tests/test_live_feed_ws.py -q
   ```
5. **Commit:** `fix(ui): preserve live sidebar prices, stream candle updates via WS, cut polling`

---

### Görev 7: Tam Doğrulama, Canlı Sunucu + Headless Tarayıcı Kontrolü ve Obsidian Vault Senkronu

1. **Tüm pytest paketini çalıştır:**
   ```bash
   env -u PYTHONHOME PYTHONPATH=. .venv/bin/pytest tests -q --tb=line
   ```
   Beklenen: tüm mevcut (`586`) + yeni testler `passed`, `0 failed`.
2. **Canlı servis yeniden başlatma & gerçek zamanlı ölçüm:**
   - Uvicorn sürecini yeniden başlatıp `/ws` üzerinden `market_tick` akışını (0,25–0,5 sn aralık), `positions_tick`'in açık pozisyon yokken tekrar basılmadığını, ve headless tarayıcıda `#sidebar-symbol-cards` kartlarının fiyatının donmadan aktığını doğrula.
   - `/api/v1/screener/radar` ile `H1` bar önbelleğinin aynı saat içinde dış REST çağrısı yapmadığını log/ölçümle doğrula.
3. **Obsidian Vault güncellemesi (`.hermes.md` protokolü):**
   - `vault/04_Gelisme_ve_Hafiza/` altına çözüm dökümü ekle, `vault/04_Gelisme_ve_Hafiza/Uygulama_Fazi_ve_Test_Raporu.md` test sayısını güncelle, `vault/00_Index.md` içine wikilink ekle.
4. **Commit:** `docs(vault): record sub-second sidebar WS fix and minimum-load optimizations`

---

## Riskler, Ödünleşimler ve Dikkat Noktaları

1. **Biquote Kaynak Hızı Sınırı:** Biquote `USTEC` için ~200 ms, `EURUSD`/`XAUUSD` için ~500 ms tick üretirken sakin saatte `USDJPY` 1–3 sn'de bir tick basabilir; yeni tick gelmediğinde aynı fiyat tekrar yayınlanmayacağından UI son gelen gerçek fiyatı gösterir.
2. **Mid vs Bid/Ask Çıkışı:** Mevcut backtest mutabakatı (`V1–V8`) gereği `manage_symbol_on_tick` ve `_manage_open_trades` `mid` fiyat kullanır (`tick.get("mid") or tick.get("bid")`). Gerçek broker geçişinde spread farkı ayrıca değerlendirilebilir.
3. **H1 Saat Başı Gecikmesi:** Biquote REST yeni kapanmış H1 barını `:00:01` anında birkaç saniye geç verebilir; `c_bars[-1].timestamp >= expected_closed_ts` koşulu sayesinde yeni bar henüz düşmediyse önbelleğe yazılmaz ve 18 sn sonraki döngüde tekrar denenir.
4. **Tarayıcı Arka Plan Sekmesi:** Bazı tarayıcılar arka plandaki sekmede JS timer'larını yavaşlatabilir; `visibilitychange` ile sekme tekrar öne geldiğinde tek seferlik `fetchLiveMarketData(false)` / `fetchPositions()` tetiklemek güvenlidir.
