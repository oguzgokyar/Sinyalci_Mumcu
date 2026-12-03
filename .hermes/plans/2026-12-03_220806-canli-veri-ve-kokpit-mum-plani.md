# Plan — Canlı Veri Akışı Düzeltmesi ve Kokpit Mum Sayısı (200 + Strateji Ayarı)

- **Durum:** Onay bekliyor (`"başla"` ile uygulamaya geçilir; bu turda kod/DB değiştirilmedi)
- **Hedef:** Biquote SignalR WebSocket kapsamını `NAS100`/`USTEC` ve dinamik izleme listesi sembollerine genişletmek, geçici REST `NO_DATA` kopmalarını ve bayat tick sızıntılarını kapatmak, yan çubuk çoklu sembol canlı yayını ile `NAS100` 2-ondalık gösterimini düzeltmek, Canlı Kokpit grafik mum sayısını varsayılan `200`'e çıkarıp Strateji sekmesinden (`50–500`) canlı ayarlanabilir hâle getirmek.
- **Karar zinciri etkisi:** Giriş/çıkış strateji kuralları (`sweep_reversal`, R bandı `1,0–4,5`, takvim kalkanı, Backtest Lab paritesi) değişmez.
- **Bağlam ve Doğrulama:**
  - `git log`: `bf9ca83` (03.12) → `fa7af5c` → `eff513d` (`02.12` puanlama denetimi canlıda PID `4122686` üzerinde çalışıyor, `ps -o lstart`: `2026-12-03 18:16:51`).
  - Plan kodu doğrulaması (`plan code`): **`586 passed in scratch; 12 of 12 new tests red on current code`** (mevcut temel: `574 passed`).

---

## 1. Mevcut Davranış ve Doğrulanmış Kök Nedenler (`file:line`)

1. **WebSocket `USTEC` eksikliği & dinamik abonelik yok (`src/ingestion/live_feed.py:154-157`, `src/ingestion/biquote_ws.py:17`):**
   - `biquote_ws.py:17` `DEFAULT_SYMBOLS` içinde `"USTEC"` var ve canlı SignalR probu (`wss://biquote.io/hubs/tick`) 8 saniyede `USTEC` için **25** alt-saniye tick verdiğini doğruladı.
   - Ancak `LiveMarketEngine.__init__` (`live_feed.py:155`) eski sabit 7 sembolü veriyor (`"USTEC"` yok). Sonuç: `#117 NAS100` açıkken `manage_positions()` her 2 sn'de senkron HTTP REST'e (`fetch_biquote_quote`) düşüyor. Ayrıca izleme listesine `USDCHF`/`AUDUSD` eklendiğinde (`routes.py:456, 469, 503, 515`) bağlı WS oturumuna `Subscribe` gönderilmiyor.
2. **Bayat WS tick & `NAS100` spread/kaynak uyumsuzluğu (`src/ingestion/live_feed.py:175-177, 329-361`):**
   - `get_market_state()` (`:329`) `get_latest_tick(self.primary_symbol)` çağrısında `max_age_seconds` vermiyor — kopma sonrası bayat tick `fast_current_price`'ı ezebilir.
   - `on_ws_tick` (`:176`) `symbol_spreads`'i yalnızca ham `USTEC` anahtarına yazdığından `NAS100` için `spread_pips=0.0` kalır. `feed.source` (`:355`) sembolün gerçekten taze tick alıp almadığına değil yalnızca global `is_connected` bayrağına bakar.
3. **`ScreenerEngine` her 18 sn'de gereksiz REST + `08:32Z` `NO_DATA` hassasiyeti (`src/execution/screener_engine.py:325-341`, `src/ingestion/live_feed.py:53-100`):**
   - `analyze_symbol` (`:334`) taze WS tick'i varken bile her taramada 5 sembol için `fetch_biquote_quote` REST isteği atar.
   - `fetch_biquote_quote` (`:53`) ve `fetch_biquote_bars` (`:67`) tek geçici ağ/timeout hatasında yeniden deneme yapmaz (`03.12 08:32:05 UTC`'de tüm 5 sembol 1 döngü `NO_DATA` oldu). `fetch_biquote_quote` Biquote yanıtındaki `"stale": true` alanını kontrol etmez. `analyze_symbol` (`:333`) boş bar dönüşünde `self.last_bars[sym] = []` yazarak Kokpit Analizler teşhisinin bir önceki sağlam mumlarını siler.
4. **Çoklu sembol WS yayını eksik & Kokpit `NAS100` ondalık hatası (`src/api/main.py:35-44`, `ui/index.html:1337, 1388, 1805`):**
   - `background_market_ticker` (`main.py:35`) her 2 sn'de yalnız `primary_symbol` için `market_tick` yollar; yan çubuktaki diğer 4 parite WS tick'lerini almaz.
   - `ui/index.html:1337, 1388, 1805` yalnızca `XAU` için `2` ondalık uygular; `NAS100`/`USTEC` seçiliyken grafik ve canlı fiyat `5` ondalıklı görünür.
5. **Kokpit mum sayısı sabit `50` & Biquote REST tavanı (`src/ingestion/live_feed.py:228-229`):**
   - `update_all_timeframes()` `limit=50` sabit değerini çeker ve Strateji sekmesinde ayarlanabilir bir alan yoktur.
   - **Ölçülen Biquote REST üst sınırı:** Canlı Biquote `/ohlc` uç noktası `limit=200/300` istendiğinde bile **`M15: 193`**, **`H1: 169`**, **`H4: 181`** bar ile sınırlıdır. Buna karşın `record_biquote` (`src/backtest/recorder.py`) her 30 dk'da yerel `data/market/biquote/<SYM>/{1h,5m}/*.parquet` arşivine kapalı Biquote mumlarını biriktirir (`5m` arşivinde şimdiden `1.437–1.529` bar → `~480+ M15` bar mevcuttur).

---

## 2. Karar Tablosu

| # | Karar | Seçenekler | Önerilen Varsayılan | Gerekçe |
|---|---|---|---|---|
| **D1** | `fetch_biquote_quote` bayatlık filtresi | (a) Yalnız `stale: true` ise `None` dön · (b) `marketState != "open"` da reddet | **(a) Yalnız `stale is True`** | Mock/test JSON'larını ve hafta sonu/seans arası fiyat görünümünü bozmadan Biquote'un açıkça bayat işaretlediği fiyatı engeller. |
| **D2** | `200` mumun Biquote REST tavanını aşması (`H1: 169`, `H4: 181`, `M15: 193`) | (a) Biquote canlı + kendi yerel `data/market/biquote/` parquet arşivi tamamlaması · (b) Dukascopy/Yahoo ile karıştırma | **(a) Yalnız Biquote arşivi ile tamamlama** | `NAS100` Dukascopy↔Biquote arasında `16–65` puan fiyat farkı taşır; başka kaynak eklemek grafikte yapay boşluk üretir. `M15` bugün doğrudan `200` olur; `H1`/`H4` `record_biquote` biriktikçe (~2 gün içinde) `200+` olur. |
| **D3** | Kokpit mum sayısı ayarı kapsamı | (a) Ayrı KV modeli `ChartDisplayConfig` (`chart_display_config`, `50–500`, varsayılan `200`) · (b) `ChainExperimentConfig` içine koyma | **(a) Ayrı `ChartDisplayConfig` + `GET/PUT /api/v1/market/chart-config`** | Görsel gösterim ayarını strateji deney konfigürasyonundan ayrı tutar (`INVARIANT 8` ve V5 journal kontrolü etkilenmez). |
| **D4** | Strateji sayfası yerleşimi | (a) 6. akordiyon (`6. Kokpit Grafik & Mum Sayısı`, varsayılan `hidden`) · (b) Bölüm 1 içine ekleme | **(a) 6. akordiyon (`strat-acc-chart`)** | Mevcut akordiyon düzeniyle ve `test_ui_strategy_accordion.py` kalkanıyla tam uyumludur. |

---

## 3. Görevler, Kod Değişiklikleri ve TDD Testleri

### Görev 1 — WS Kapsamı (`USTEC` + Dinamik Abonelik), Bayat Tick Süzgeci ve `NAS100` Spread/Kaynak Düzeltmesi
- **Selector:** `pytest tests/test_live_feed_ws.py -k "test_live_market_engine_subscribes_ustec_and_default_symbols or test_biquote_ws_ensure_subscribed_adds_and_sends_when_connected or test_get_market_state_resolves_nas100_alias_and_rejects_stale_ws_tick or test_routes_watchlist_and_symbol_change_trigger_ws_subscribe"`
- **Beklenen sonuç:** Önce **`4 failed, 8 deselected`** → Sonra **`4 passed, 8 deselected`**.

**1A. `src/ingestion/biquote_ws.py` (`__init__` ve `_run_loop`):**
```python
        self._ws: Optional[Any] = None
        self._loop: Optional[asyncio.AbstractEventLoop] = None

    def add_symbols(self, symbols: List[str]) -> List[str]:
        """Yeni sembolleri abonelik listesine ekler; WS bağlıysa anında Subscribe gönderir."""
        added: List[str] = []
        for raw in symbols or []:
            s = str(raw).strip().upper()
            if not s:
                continue
            target = SYMBOL_ALIAS_MAP.get(s, s)
            if target not in self.symbols:
                self.symbols.append(target)
                added.append(target)
        if added and self.is_connected and self._ws is not None:
            try:
                loop = asyncio.get_running_loop()
                loop.create_task(self._send_subscribe(added))
            except RuntimeError:
                if self._loop and self._loop.is_running():
                    asyncio.run_coroutine_threadsafe(self._send_subscribe(added), self._loop)
        return added

    async def ensure_subscribed(self, symbols: List[str]) -> List[str]:
        """Async bağlamda yeni sembolleri abonelik listesine ekler ve bağlıysa Subscribe gönderir."""
        added: List[str] = []
        for raw in symbols or []:
            s = str(raw).strip().upper()
            if not s:
                continue
            target = SYMBOL_ALIAS_MAP.get(s, s)
            if target not in self.symbols:
                self.symbols.append(target)
                added.append(target)
        if added and self.is_connected and self._ws is not None:
            await self._send_subscribe(added)
        return added

    async def _send_subscribe(self, symbols: List[str]) -> None:
        if not symbols or not self.is_connected or self._ws is None:
            return
        unique_syms = list(dict.fromkeys(symbols))
        payload = {
            "type": 1,
            "target": "Subscribe",
            "arguments": [unique_syms],
        }
        try:
            await self._ws.send(json.dumps(payload) + "\x1e")
        except Exception as e:
            logger.warning(f"Dynamic WS subscribe failed for {unique_syms}: {e}")
```
*(Ayrıca `_run_loop` `async with websockets.connect(...) as ws:` bloğunda `self._ws = ws; self._loop = asyncio.get_running_loop()`, `finally:` bloğunda `self._ws = None; self.is_connected = False`.)*

**1B. `src/ingestion/live_feed.py` (`LiveMarketEngine.__init__`, `on_ws_tick`, `get_market_state`):**
```python
from src.ingestion.biquote_ws import BiquoteWebSocketClient, DEFAULT_SYMBOLS
```
```python
        init_symbols = list(DEFAULT_SYMBOLS)
        prim_api = SYMBOL_ALIAS_MAP.get(primary_symbol.upper(), primary_symbol.upper())
        if prim_api and prim_api not in init_symbols:
            init_symbols.append(prim_api)
        self.ws_client = BiquoteWebSocketClient(
            symbols=init_symbols,
            on_tick=self.on_ws_tick
        )
```
```python
        sym = tick.get("symbol", "").upper()
        spread_pips = tick.get("spread_pips", 0.0)
        self.symbol_spreads[sym] = spread_pips
        for alias_k, alias_v in SYMBOL_ALIAS_MAP.items():
            if sym == alias_v:
                self.symbol_spreads[alias_k] = spread_pips
            elif sym == alias_k:
                self.symbol_spreads[alias_v] = spread_pips
```
```python
        latest_tick = self.ws_client.get_latest_tick(self.primary_symbol, max_age_seconds=15.0) or {}
        has_fresh_ws = bool(latest_tick)
        tick_price = latest_tick.get("mid") or latest_tick.get("bid")
        current_price = tick_price or self.fast_current_price or (bars[-1].close if bars else 0.0)
        ...
        prim_u = self.primary_symbol.upper()
        prim_api = SYMBOL_ALIAS_MAP.get(prim_u, prim_u)
        spread_pips = (
            latest_tick.get("spread_pips")
            if latest_tick.get("spread_pips") is not None
            else self.symbol_spreads.get(prim_u, self.symbol_spreads.get(prim_api, 0.0))
        )
        ...
            "feed": {
                "source": "Biquote SignalR WS" if has_fresh_ws else "Biquote REST",
                "is_ws_connected": self.ws_client.is_connected,
                "has_fresh_tick": has_fresh_ws,
                "spread_pips": spread_pips,
                "bid": latest_tick.get("bid", current_price),
                "ask": latest_tick.get("ask", current_price),
                "total_ticks": self.ws_client.total_ticks_received
            },
```

**1C. `src/api/routes.py` (`set_strategy_watchlist`, `add_symbol_to_watchlist`, `get_market_state`, `change_symbol`) + `src/api/main.py` (`lifespan`):**
- `routes.py`: `live_engine.ws_client.add_symbols(updated)` (`set_strategy_watchlist`), `live_engine.ws_client.add_symbols([symbol])` (`add_symbol_to_watchlist`), `await live_engine.ws_client.ensure_subscribed([sym])` (`get_market_state` ve `change_symbol`).
- `main.py` (`lifespan`): `await live_engine.start()` öncesinde `live_engine.ws_client.add_symbols(autopilot_engine.get_watchlist())`.

---

### Görev 2 — REST Retry/Bayatlık Kalkanı ve `ScreenerEngine` WS-Öncelikli Fiyat + `last_bars` Koruması
- **Selector:** `pytest tests/test_live_feed_ws.py -k "test_fetch_biquote_quote_rejects_stale_flag_and_retries_once or test_fetch_biquote_bars_retries_once_on_transient_error or test_screener_prefers_fresh_ws_tick_and_preserves_last_bars_on_empty_fetch"`
- **Beklenen sonuç:** Önce **`3 failed, 9 deselected`** → Sonra **`3 passed, 9 deselected`**.

**2A. `src/ingestion/live_feed.py` (`fetch_biquote_quote`, `fetch_biquote_bars`):**
```python
def fetch_biquote_quote(symbol: str, retries: int = 1) -> Optional[float]:
    """Fast snapshot lookup for current price (sub-second)."""
    import time
    api_symbol = SYMBOL_ALIAS_MAP.get(symbol.upper(), symbol.upper())
    url = f"https://biquote.io/api/{api_symbol}"
    for attempt in range(max(1, retries + 1)):
        req = urllib.request.Request(url, headers={"User-Agent": "SinyalciMumcu/1.0"})
        try:
            with urllib.request.urlopen(req, timeout=2.5) as resp:
                data = json.loads(resp.read().decode())
            if data.get("stale") is True:
                return None
            price = float(data.get("mid") or data.get("bid") or 0.0)
            return price if price > 0 else None
        except Exception:
            if attempt < retries:
                time.sleep(0.15)
                continue
            return None
    return None


def fetch_biquote_bars(
    symbol: str, timeframe: TimeFrame, limit: int = 50, closed_only: bool = False, retries: int = 1
) -> List[OHLCVBar]:
    import time
    tf_str = TF_MAP.get(timeframe, "1h")
    api_symbol = SYMBOL_ALIAS_MAP.get(symbol.upper(), symbol.upper())
    url = f"https://biquote.io/api/{api_symbol}/ohlc?interval={tf_str}&limit={limit}"
    last_err: Optional[Exception] = None
    for attempt in range(max(1, retries + 1)):
        req = urllib.request.Request(url, headers={"User-Agent": "SinyalciMumcu/1.0"})
        try:
            with urllib.request.urlopen(req, timeout=6) as resp:
                data = json.loads(resp.read().decode())
            raw_bars = data.get("bars", [])
            if not raw_bars and attempt < retries:
                time.sleep(0.2)
                continue

            # Biquote returns newest first; reverse so oldest is first
            raw_bars = list(reversed(raw_bars))
            parsed_bars: List[OHLCVBar] = []
            for b in raw_bars:
                is_open = bool(b.get("isOpen", False))
                if closed_only and is_open:
                    continue
                dt = datetime.fromisoformat(b["openTime"].replace("Z", "+00:00"))
                parsed_bars.append(OHLCVBar(
                    symbol=symbol,
                    timeframe=timeframe,
                    timestamp=dt,
                    open=float(b["open"]),
                    high=float(b["high"]),
                    low=float(b["low"]),
                    close=float(b["close"]),
                    volume=float(b.get("tickVolume") or b.get("volume") or 100.0),
                    is_open=is_open,
                ))
            return parsed_bars
        except Exception as e:
            last_err = e
            if attempt < retries:
                time.sleep(0.2)
                continue
    if last_err is not None:
        print(f"Error fetching {symbol} {timeframe}: {last_err}")
    return []
```

**2B. `src/execution/screener_engine.py` + `src/api/routes.py:42`:**
```python
    def __init__(self, watchlist: Optional[List[str]] = None, ws_client: Optional[Any] = None):
        self.watchlist = watchlist or list(self.DEFAULT_WATCHLIST)
        self.cached_radar: Dict[str, ScreenerCandidate] = {}
        self.last_scan_time: Optional[datetime] = None
        self.last_bars: Dict[str, List[OHLCVBar]] = {}
        self.exp_cfg: Optional[ChainExperimentConfig] = None
        self.ws_client = ws_client

    def _fresh_ws_price(self, ticker: str) -> Optional[float]:
        ws = getattr(self, "ws_client", None)
        if not ws:
            return None
        tick = ws.get_latest_tick(ticker, max_age_seconds=15.0)
        if not tick:
            return None
        p = tick.get("mid") or tick.get("bid")
        return float(p) if p and float(p) > 0 else None
```
`analyze_symbol` içinde:
```python
        if bars:
            self.last_bars[ticker.upper()] = bars  # BT0.3: geçici boş dönüşte sağlam mumları silme
        live_px = None
        if cfg and cfg.strategy_core == "sweep_reversal":
            live_px = self._fresh_ws_price(ticker)
            if live_px is None:
                live_px = fetch_biquote_quote(ticker)
```
`routes.py:42`: `screener_engine = ScreenerEngine(ws_client=live_engine.ws_client)`

---

### Görev 3 — Çoklu Sembol WS Yayını (`market_tick`) ve Kokpit `NAS100` 2-Ondalık Düzeltmesi
- **Selector:** `pytest tests/test_live_feed_ws.py -k "test_multi_symbol_ws_ticks_and_ui_nas100_precision"`
- **Beklenen sonuç:** Önce **`1 failed, 11 deselected`** → Sonra **`1 passed, 11 deselected`**.

**3A. `src/api/main.py` (`collect_watchlist_ticks` ve `background_market_ticker`):**
```python
def collect_watchlist_ticks(engine, watchlist, max_age_seconds: float = 15.0):
    """Primary dışındaki izleme listesi sembolleri için taze WS tick özetlerini toplar."""
    ws = getattr(engine, "ws_client", None)
    if not ws:
        return []
    prim = (getattr(engine, "primary_symbol", "") or "").upper()
    out = []
    for raw_sym in watchlist or []:
        sym = str(raw_sym).strip().upper()
        if not sym or sym == prim:
            continue
        tick = ws.get_latest_tick(sym, max_age_seconds=max_age_seconds)
        if not tick:
            continue
        px = tick.get("mid") or tick.get("bid")
        if px and float(px) > 0:
            out.append({
                "symbol": sym,
                "current_price": float(px),
                "spread_pips": tick.get("spread_pips", 0.0),
                "updated_at": tick.get("timestamp"),
            })
    return out
```
`background_market_ticker` içinde `ws_hub.broadcast("market_tick", {...})` ardından:
```python
            for wt in collect_watchlist_ticks(live_engine, autopilot_engine.get_watchlist()):
                await ws_hub.broadcast("market_tick", wt)
```

**3B. `ui/index.html` (`initChart`, `fetchLiveMarketData`, `market_tick`):**
```javascript
    function isTwoDecSymbol(sym) {
      const s = String(sym || '').toUpperCase();
      return s.includes('XAU') || s.includes('NAS') || s.includes('USTEC') || s.includes('US30');
    }
```
- `initChart()`: `const precision = isTwoDecSymbol(currentSymbol) ? 2 : 5;` ve `const minMove = isTwoDecSymbol(currentSymbol) ? 0.01 : 0.00001;`
- `fetchLiveMarketData()`: `const precision = isTwoDecSymbol(currentSymbol) ? 2 : 5;` + uzunluk >2 değiştiğinde `chart.timeScale().fitContent()`
- `ws.onmessage` (`market_tick`): `const precision = isTwoDecSymbol(currentSymbol) ? 2 : 5;`

---

### Görev 4 — Kokpit Mum Sayısı Varsayılan `200`, Biquote Arşiv Tamamlama ve Strateji Sayfasından Ayarlama
- **Selector:** `pytest tests/test_live_feed_ws.py -k "test_chart_display_config_defaults_200_and_corrupt_kv_fallback or test_update_all_timeframes_fetches_200_and_prepends_biquote_archive or test_chart_config_api_updates_live_engine_and_persists or test_strategy_page_has_chart_candle_count_accordion"`
- **Beklenen sonuç:** Önce **`4 failed, 8 deselected`** → Sonra **`4 passed, 8 deselected`**.

**4A. `src/common/settings_schema.py`:**
```python
class ChartDisplayConfig(BaseModel):
    """Canlı kokpit grafik mum sayısı ayarı — DB KV 'chart_display_config' içinde saklanır."""
    candle_count: int = Field(default=200, ge=50, le=500, description="Canlı kokpit grafiğinde gösterilecek mum sayısı")
```

**4B. `src/execution/autopilot_engine.py` (`_load_config`, `save_chart_display_config`):**
- `CHART_DISPLAY_KV_KEY = "chart_display_config"`
- `_load_config()` içinde:
```python
        raw_chart = self.db.get_kv(CHART_DISPLAY_KV_KEY, "")
        try:
            self.chart_cfg = ChartDisplayConfig.model_validate_json(raw_chart) if raw_chart else ChartDisplayConfig()
        except Exception:
            self.chart_cfg = ChartDisplayConfig()
        if getattr(self, "live_engine", None) is not None and hasattr(self.live_engine, "chart_candle_limit"):
            self.live_engine.chart_candle_limit = self.chart_cfg.candle_count
```
- `save_chart_display_config()`:
```python
    def save_chart_display_config(self, cfg: ChartDisplayConfig) -> ChartDisplayConfig:
        """Kokpit grafik mum sayısını kalıcı yazar ve canlı motora uygular."""
        self.db.set_kv(CHART_DISPLAY_KV_KEY, cfg.model_dump_json())
        self.chart_cfg = cfg
        if getattr(self, "live_engine", None) is not None and hasattr(self.live_engine, "chart_candle_limit"):
            self.live_engine.chart_candle_limit = cfg.candle_count
        return cfg
```

**4C. `src/ingestion/live_feed.py` (`_prepend_biquote_archive_bars`, `chart_candle_limit`, `update_all_timeframes`):**
- `LiveMarketEngine.__init__` içine `self.chart_candle_limit: int = 200`
- `update_all_timeframes()`:
```python
    async def update_all_timeframes(self):
        target_count = max(50, min(500, int(getattr(self, "chart_candle_limit", 200) or 200)))
        # 1. Fetch live bars for primary symbol across H4, H1, M15
        for tf in [TimeFrame.H4, TimeFrame.H1, TimeFrame.M15]:
            bars = await asyncio.to_thread(fetch_biquote_bars, self.primary_symbol, tf, target_count)
            if bars:
                bars = await asyncio.to_thread(_prepend_biquote_archive_bars, self.primary_symbol, tf, bars, target_count)
                self.cached_bars[tf] = bars
```
- `_prepend_biquote_archive_bars`: `market_dir() / "biquote"` altındaki yerel parquet (`1h` / `5m`) dosyalarından `oldest_live`'dan eski barları Biquote kaynaklı olarak (`15m`/`1h`/`4h` UTC dilimleyerek) öne ekler ve son `target_count` mumu döner.

**4D. `src/api/routes.py` (`/market/chart-config` GET/PUT + başlangıç bağlantısı):**
- `routes.py:46`: `live_engine.chart_candle_limit = autopilot_engine.chart_cfg.candle_count`
```python
@router.get("/market/chart-config")
def get_chart_display_config():
    """Canlı kokpit grafiğinde gösterilen mum sayısı ayarı."""
    return autopilot_engine.chart_cfg.model_dump()


@router.put("/market/chart-config")
async def update_chart_display_config(body: Dict[str, Any] = Body(...)):
    """Kokpit mum sayısını kaydeder ve canlı motor mum önbelleğini anında yeniler."""
    from fastapi import HTTPException
    from pydantic import ValidationError
    try:
        cfg = ChartDisplayConfig.model_validate({**autopilot_engine.chart_cfg.model_dump(), **body})
    except ValidationError as e:
        raise HTTPException(422, e.errors(include_url=False, include_context=False))
    saved = autopilot_engine.save_chart_display_config(cfg)
    await live_engine.update_all_timeframes()
    autopilot_engine.audit_logger.log(
        "SYSTEM", "CHART_CONFIG_UPDATED",
        f"Kokpit grafik mum sayısı {saved.candle_count} olarak güncellendi",
        source="api", details=saved.model_dump(),
    )
    return {"status": "ok", "message": f"Grafik mum sayısı {saved.candle_count} olarak kaydedildi.",
            "config": saved.model_dump()}
```

**4E. `ui/index.html` (`6. Kokpit Grafik & Mum Sayısı` akordiyonu):**
- `#tab-strategy` içinde `strat-acc-mcal` altına `<!-- Accordion 6: Kokpit Grafik & Mum Sayısı -->` (`strat-acc-chart-body` varsayılan `hidden`, `#chart-candle-count` input `50–500`, `100/200/350/500` hızlı seçim düğmeleri, `#chart-cfg-badge` rozeti, `saveChartDisplayConfig()`).
- `switchTab('strategy')` içine `loadChartDisplayConfig();` ve `STRATEGY_SECTIONS` listesine `'strat-acc-chart'` eklenir.

### Yeni Test Dosyası (`tests/test_live_feed_ws.py`)
```python
"""Canlı veri akışı, WS sembol kapsamı, bayat tick süzgeci, REST retry ve kokpit mum sayısı testleri."""
import asyncio
import io
import json
import re
import time
import urllib.error
from datetime import datetime, timedelta, timezone
from pathlib import Path

import polars as pl

from src.common.settings_schema import ChainExperimentConfig
from src.common.types import OHLCVBar, TimeFrame


class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class _FakeWS:
    def __init__(self):
        self.sent = []

    async def send(self, msg: str):
        self.sent.append(msg)


def test_live_market_engine_subscribes_ustec_and_default_symbols():
    from src.ingestion.biquote_ws import DEFAULT_SYMBOLS
    from src.ingestion.live_feed import LiveMarketEngine

    engine = LiveMarketEngine(primary_symbol="NAS100", benchmark_symbol="DXY")
    for sym in DEFAULT_SYMBOLS:
        assert sym in engine.ws_client.symbols
    assert "USTEC" in engine.ws_client.symbols


def test_biquote_ws_ensure_subscribed_adds_and_sends_when_connected():
    from src.ingestion.biquote_ws import BiquoteWebSocketClient

    client = BiquoteWebSocketClient(symbols=["EURUSD"])
    fake_ws = _FakeWS()
    client._ws = fake_ws
    client.is_connected = True

    added = asyncio.run(client.ensure_subscribed(["NAS100", "USDCHF", "EURUSD"]))
    assert added == ["USTEC", "USDCHF"]
    assert "USTEC" in client.symbols
    assert "USDCHF" in client.symbols
    assert len(fake_ws.sent) == 1
    payload = json.loads(fake_ws.sent[0].rstrip("\x1e"))
    assert payload["target"] == "Subscribe"
    assert payload["arguments"] == [["USTEC", "USDCHF"]]


def test_get_market_state_resolves_nas100_alias_and_rejects_stale_ws_tick():
    from src.ingestion.live_feed import LiveMarketEngine

    engine = LiveMarketEngine(primary_symbol="NAS100", benchmark_symbol="DXY")
    now_iso = datetime.now(timezone.utc).isoformat()
    tick = {
        "symbol": "USTEC",
        "bid": 27649.5,
        "ask": 27650.5,
        "mid": 27650.0,
        "spread": 1.0,
        "timestamp": now_iso,
    }
    engine.ws_client._handle_tick(tick)
    state = engine.get_market_state(TimeFrame.H1)
    assert state["current_price"] == 27650.0
    assert state["feed"]["spread_pips"] == 1.0
    assert state["feed"]["source"] == "Biquote SignalR WS"

    engine.ws_client.latest_ticks["USTEC"]["epoch"] = time.time() - 60.0
    engine.ws_client.latest_ticks["NAS100"]["epoch"] = time.time() - 60.0
    engine.fast_current_price = 27660.0
    stale_state = engine.get_market_state(TimeFrame.H1)
    assert stale_state["current_price"] == 27660.0
    assert stale_state["feed"]["source"] == "Biquote REST"


def test_routes_watchlist_and_symbol_change_trigger_ws_subscribe(monkeypatch):
    from fastapi.testclient import TestClient
    from src.api import routes
    from src.api.main import app

    monkeypatch.setattr(routes.live_engine, "update_all_timeframes", lambda: asyncio.sleep(0))
    client = TestClient(app)

    res = client.post("/api/v1/strategy/watchlist/add", json={"symbol": "USDCHF"})
    assert res.status_code == 200
    assert "USDCHF" in routes.live_engine.ws_client.symbols

    res_ms = client.get("/api/v1/market/state?symbol=AUDUSD&timeframe=H1")
    assert res_ms.status_code == 200
    assert "AUDUSD" in routes.live_engine.ws_client.symbols


def test_fetch_biquote_quote_rejects_stale_flag_and_retries_once(monkeypatch):
    import src.ingestion.live_feed as lf

    calls = {"n": 0}

    def flaky_open(req, timeout=2.5):
        calls["n"] += 1
        if calls["n"] == 1:
            raise urllib.error.URLError("transient")
        return _Resp(json.dumps({"mid": 27610.5, "stale": False}).encode())

    monkeypatch.setattr(lf.urllib.request, "urlopen", flaky_open)
    assert lf.fetch_biquote_quote("NAS100") == 27610.5
    assert calls["n"] == 2

    monkeypatch.setattr(
        lf.urllib.request,
        "urlopen",
        lambda req, timeout=2.5: _Resp(json.dumps({"mid": 27610.5, "stale": True}).encode()),
    )
    assert lf.fetch_biquote_quote("NAS100") is None


def test_fetch_biquote_bars_retries_once_on_transient_error(monkeypatch):
    import src.ingestion.live_feed as lf

    calls = {"n": 0}
    payload = {
        "bars": [
            {"openTime": "2026-12-03T15:00:00Z", "open": 27500.0, "high": 27600.0, "low": 27480.0, "close": 27595.0, "isOpen": False},
            {"openTime": "2026-12-03T14:00:00Z", "open": 27400.0, "high": 27510.0, "low": 27390.0, "close": 27500.0, "isOpen": False},
        ]
    }

    def flaky_bars(req, timeout=6):
        calls["n"] += 1
        if calls["n"] == 1:
            raise urllib.error.URLError("timeout")
        return _Resp(json.dumps(payload).encode())

    monkeypatch.setattr(lf.urllib.request, "urlopen", flaky_bars)
    bars = lf.fetch_biquote_bars("NAS100", TimeFrame.H1, limit=2, closed_only=True)
    assert calls["n"] == 2
    assert len(bars) == 2


def test_screener_prefers_fresh_ws_tick_and_preserves_last_bars_on_empty_fetch(monkeypatch):
    from src.execution import screener_engine as se
    from src.ingestion.biquote_ws import BiquoteWebSocketClient

    ws = BiquoteWebSocketClient(symbols=["USTEC"])
    ws._handle_tick({
        "symbol": "USTEC",
        "bid": 27639.5,
        "ask": 27640.5,
        "mid": 27640.0,
        "spread": 1.0,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    })

    eng = se.ScreenerEngine(watchlist=["NAS100"], ws_client=ws)
    eng.exp_cfg = ChainExperimentConfig(strategy_core="sweep_reversal", closed_only=True)

    bars = [
        OHLCVBar(
            symbol="NAS100",
            timeframe=TimeFrame.H1,
            timestamp=datetime(2026, 12, 3, i % 24, 0, tzinfo=timezone.utc),
            open=27500.0 + i,
            high=27510.0 + i,
            low=27490.0 + i,
            close=27505.0 + i,
            volume=100.0,
            is_open=False,
        )
        for i in range(20)
    ]
    monkeypatch.setattr(se, "fetch_biquote_bars", lambda *a, **k: list(bars))
    monkeypatch.setattr(se, "fetch_biquote_quote", lambda *a, **k: (_ for _ in ()).throw(AssertionError("REST çağrılmamalı")))

    cand = eng.analyze_symbol("NAS100", TimeFrame.H1)
    assert cand.price == 27640.0
    assert len(eng.last_bars["NAS100"]) == 20

    monkeypatch.setattr(se, "fetch_biquote_bars", lambda *a, **k: [])
    cand_empty = eng.analyze_symbol("NAS100", TimeFrame.H1)
    assert cand_empty.score == 0
    assert "NO_DATA" in cand_empty.reason
    assert len(eng.last_bars["NAS100"]) == 20


def test_multi_symbol_ws_ticks_and_ui_nas100_precision():
    from src.api.main import collect_watchlist_ticks
    from src.ingestion.live_feed import LiveMarketEngine

    engine = LiveMarketEngine(primary_symbol="XAUUSD")
    now_iso = datetime.now(timezone.utc).isoformat()
    engine.ws_client._handle_tick({
        "symbol": "USTEC",
        "bid": 27649.5,
        "ask": 27650.5,
        "mid": 27650.0,
        "spread": 1.0,
        "timestamp": now_iso,
    })
    engine.ws_client._handle_tick({
        "symbol": "XAUUSD",
        "bid": 3734.0,
        "ask": 3734.2,
        "mid": 3734.1,
        "spread": 0.2,
        "timestamp": now_iso,
    })
    ticks = collect_watchlist_ticks(engine, ["XAUUSD", "NAS100"])
    assert len(ticks) == 1
    assert ticks[0]["symbol"] == "NAS100"
    assert ticks[0]["current_price"] == 27650.0

    html = Path("ui/index.html").read_text(encoding="utf-8")
    assert "currentSymbol.includes('XAU') ? 2 : 5" not in html
    assert "(currentSymbol && currentSymbol.includes('XAU')) ? 2 : 5" not in html


def test_chart_display_config_defaults_200_and_corrupt_kv_fallback(ap):
    engine, db, _, _ = ap
    assert engine.chart_cfg.candle_count == 200

    db.set_kv("chart_display_config", "{bozuk json")
    engine._load_config()
    assert engine.chart_cfg.candle_count == 200


def test_update_all_timeframes_fetches_200_and_prepends_biquote_archive(monkeypatch, tmp_path):
    import src.ingestion.live_feed as lf

    monkeypatch.setenv("SINYALCI_MARKET_DIR", str(tmp_path))
    arch_dir = tmp_path / "biquote" / "EURUSD" / "5m"
    arch_dir.mkdir(parents=True)

    base = datetime(2026, 12, 1, 0, 0, tzinfo=timezone.utc)
    rows = [
        {
            "ts": base + timedelta(minutes=5 * i),
            "open": 1.08 + i * 0.0001,
            "high": 1.0805 + i * 0.0001,
            "low": 1.0795 + i * 0.0001,
            "close": 1.0802 + i * 0.0001,
            "volume": 50.0,
        }
        for i in range(120)
    ]
    pl.DataFrame(rows).with_columns(pl.col("ts").dt.cast_time_unit("ms")).write_parquet(arch_dir / "2026-12.parquet")

    live_start = base + timedelta(hours=10)
    seen_limits = []

    def fake_fetch_bars(sym, tf, limit=50, closed_only=False):
        seen_limits.append((sym, tf, limit))
        if tf == TimeFrame.M15:
            return [
                OHLCVBar(
                    symbol=sym, timeframe=tf, timestamp=live_start + timedelta(minutes=15 * j),
                    open=1.09, high=1.091, low=1.089, close=1.0905, volume=100.0, is_open=(j == 192),
                )
                for j in range(193)
            ]
        return [
            OHLCVBar(
                symbol=sym, timeframe=tf, timestamp=live_start + timedelta(hours=j),
                open=1.09, high=1.091, low=1.089, close=1.0905, volume=100.0, is_open=False,
            )
            for j in range(30)
        ]

    monkeypatch.setattr(lf, "fetch_biquote_bars", fake_fetch_bars)
    engine = lf.LiveMarketEngine(primary_symbol="EURUSD")
    assert engine.chart_candle_limit == 200
    asyncio.run(engine.update_all_timeframes())

    eur_limits = [lim for sym, _, lim in seen_limits if sym == "EURUSD"]
    assert eur_limits == [200, 200, 200]
    assert len(engine.cached_bars[TimeFrame.M15]) == 200
    assert engine.cached_bars[TimeFrame.M15][0].timestamp < live_start


def test_chart_config_api_updates_live_engine_and_persists(monkeypatch):
    from fastapi.testclient import TestClient
    from src.api import routes
    from src.api.main import app

    called = []

    async def fake_update():
        called.append(routes.live_engine.chart_candle_limit)

    monkeypatch.setattr(routes.live_engine, "update_all_timeframes", fake_update)
    client = TestClient(app)

    r0 = client.get("/api/v1/market/chart-config")
    assert r0.status_code == 200
    assert r0.json()["candle_count"] == 200

    r_bad = client.put("/api/v1/market/chart-config", json={"candle_count": 10})
    assert r_bad.status_code == 422

    r_ok = client.put("/api/v1/market/chart-config", json={"candle_count": 320})
    assert r_ok.status_code == 200
    assert r_ok.json()["config"]["candle_count"] == 320
    assert routes.live_engine.chart_candle_limit == 320
    assert called == [320]

    routes.autopilot_engine._load_config()
    assert routes.autopilot_engine.chart_cfg.candle_count == 320


def test_strategy_page_has_chart_candle_count_accordion():
    html = Path("ui/index.html").read_text(encoding="utf-8")
    assert 'id="strat-acc-chart"' not in html
    assert re.search(r'id="strat-acc-chart-body"[^>]*class="[^"]*\bhidden\b[^"]*"', html)
    assert 'id="strat-acc-chart-chevron"' in html
    assert 'id="chart-candle-count"' in html
    assert 'id="chart-cfg-badge"' in html
    assert "function loadChartDisplayConfig" in html
    assert "function saveChartDisplayConfig" in html
    assert "'strat-acc-chart'" in html
    assert html.count("<div") == html.count("</div>")
```

---

## 4. Kabul Kriterleri
1. `env -u PYTHONHOME PYTHONPATH=. .venv/bin/pytest tests -q` → **586 passed** (0 fail, önceki 574 testin tamamı yeşil).
2. `GET /api/v1/market/state?symbol=NAS100&timeframe=H1` yanıtında `feed.source == "Biquote SignalR WS"`, `feed.has_fresh_tick == True`, `feed.spread_pips > 0`.
3. `GET /api/v1/market/chart-config` varsayılan `{"candle_count": 200}`, `PUT /api/v1/market/chart-config` sonrası kokpit `M15` mum sayısı `200`, `H1` canlı Biquote tavanı `169` (yerel Biquote arşivi 200'ü aştıkça otomatik `200`'e tamamlanır).
4. `ui/index.html` içinde `#chart-candle-count` (`50–500`), `#strat-acc-chart-body` (varsayılan `hidden`), ve `NAS100`/`USTEC` için `2` ondalık gösterim; `<div` == `</div>` dengeli.
5. Canlı sunucu deploy doğrulamasında headless Chromium DOM + WS akışı kontrol edilmiş, `vault/01_Mimari/Veri_Akisi_Gelistirme_Plani.md` / `vault/04_Gelisme_ve_Hafiza/` / `Uygulama_Fazi_ve_Test_Raporu.md` / `vault/00_Index.md` güncellenmiş olacak.

---

## 5. Uygulama Sırası ve Deploy / Doğrulama Adımları
1. **Görev 1 (TDD Red → Green → Commit 1):** `tests/test_live_feed_ws.py` Görev 1 testlerini ekle → `biquote_ws.py` + `live_feed.py` + `routes.py` + `main.py` uygula → selector yeşil.
2. **Görev 2 (TDD Red → Green → Commit 2):** Görev 2 testlerini ekle → `live_feed.py` retry/stale + `screener_engine.py` WS önceliği & `last_bars` koruması → selector yeşil.
3. **Görev 3 (TDD Red → Green → Commit 3):** Görev 3 testini ekle → `main.py` çoklu sembol `market_tick` + `ui/index.html` `isTwoDecSymbol` → selector yeşil.
4. **Görev 4 (TDD Red → Green → Commit 4):** Görev 4 testlerini ekle → `settings_schema.py` + `autopilot_engine.py` + `live_feed.py` (`200` + arşiv tamamlama) + `routes.py` + `ui/index.html` (`6. Kokpit Grafik & Mum Sayısı`) → tam `586 passed`.
5. **Canlı Deploy & Doğrulama:**
   - Uvicorn PID'yi bulup kapat (`run_server.sh` ~10 sn içinde yeniden başlatır) → `/api/v1/operations/summary` HTTP 200 bekle.
   - `curl http://127.0.0.1:8000/api/v1/market/chart-config` ve `curl "http://127.0.0.1:8000/api/v1/market/state?symbol=NAS100&timeframe=M15"` (`candles` 200, `feed.source: "Biquote SignalR WS"`, `spread_pips > 0`).
   - Headless Chromium (`--dump-dom http://127.0.0.1:8000/`) ile `#chart-candle-count`, `#candle-count`, `NAS100` 2-ondalık DOM doğrulaması.
   - Vault senkronizasyonu (`toplam_test:: 586_passed`, mimari notu, `00_Index.md`).
