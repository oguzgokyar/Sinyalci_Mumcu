import asyncio
import urllib.request
import json
from datetime import datetime, timezone
from typing import List, Dict, Any, Optional, Callable, Tuple
import polars as pl
from src.common.types import OHLCVBar, TimeFrame, Direction
from src.smc.fvg_engine import detect_fvgs, calculate_displacement
from src.smc.structure_engine import detect_swings, detect_structure_and_obs
from src.smc.smt_engine import detect_smt_divergence, fetch_yahoo_macro_bars
from src.ml.regime_hmm import MarketRegimeHMM, MarketRegime
from src.ml.setup_scorer import SetupScorer, SetupFeatures
from src.ml.news_guard import NewsGuard, EconomicEvent, ImpactLevel
from src.ingestion.biquote_ws import BiquoteWebSocketClient, DEFAULT_SYMBOLS
from src.ml.calendar_sync import CalendarSyncWorker


def check_ict_killzone(dt: Optional[datetime] = None) -> bool:
    """
    Checks if given UTC datetime falls within ICT trading killzones:
    - London Open Killzone: 07:00 - 10:00 UTC
    - New York Open Killzone: 12:00 - 15:00 UTC
    - London Close Killzone: 15:00 - 17:00 UTC
    """
    if dt is None:
        dt = datetime.now(timezone.utc)
    h = dt.hour
    return (7 <= h < 10) or (12 <= h < 15) or (15 <= h < 17)


def is_in_rollover_window(dt: Optional[datetime] = None) -> bool:
    """Günlük rollover penceresi (20:50–21:15 UTC). Tek tanım: market_calendar.in_rollover (utc_fixed)."""
    from src.common.market_calendar import in_rollover
    return in_rollover(dt or datetime.now(timezone.utc), "utc_fixed")


TF_MAP = {
    TimeFrame.M1: "1m",
    TimeFrame.M5: "5m",
    TimeFrame.M15: "15m",
    TimeFrame.H1: "1h",
    TimeFrame.H4: "4h",
    TimeFrame.D1: "1d",
}

SYMBOL_ALIAS_MAP = {
    "NAS100": "USTEC",
    "US100": "USTEC",
    "NDX": "USTEC"
}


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


_ARCHIVE_PREFIX_CACHE: Dict[Tuple[str, str, str, str, int], List[OHLCVBar]] = {}
_ARCHIVE_PREFIX_CACHE_MAX = 32


def _prepend_biquote_archive_bars(
    symbol: str, timeframe: TimeFrame, live_bars: List[OHLCVBar], target_count: int
) -> List[OHLCVBar]:
    """Biquote REST üst sınırının ötesindeki eksik geçmiş mumları yerel Biquote parquet arşivinden tamamlar."""
    if not live_bars or target_count <= 0:
        return live_bars
    if len(live_bars) >= target_count:
        return live_bars[-target_count:]
    try:
        from src.backtest.paths import market_dir

        bdir = market_dir() / "biquote"
        if not bdir.exists():
            return live_bars
        sym_u = symbol.upper()
        oldest_live = live_bars[0].timestamp.astimezone(timezone.utc)
        need = target_count - len(live_bars)
        cache_key = (str(bdir), sym_u, timeframe.value, oldest_live.isoformat(), need)
        cached_prefix = _ARCHIVE_PREFIX_CACHE.get(cache_key)
        if cached_prefix is not None:
            return (cached_prefix + live_bars)[-target_count:]

        candidates = [sym_u]
        if sym_u in ("USTEC", "US100", "NDX") and "NAS100" not in candidates:
            candidates.append("NAS100")
        alias = SYMBOL_ALIAS_MAP.get(sym_u)
        if alias and alias not in candidates:
            candidates.append(alias)

        src_iv = "1h" if timeframe in (TimeFrame.H1, TimeFrame.H4) else ("5m" if timeframe == TimeFrame.M15 else None)
        if src_iv is None:
            return live_bars

        files = []
        for c in candidates:
            iv_dir = bdir / c / src_iv
            if iv_dir.exists():
                files = sorted(iv_dir.glob("*.parquet"))
                if files:
                    break
        if not files and timeframe in (TimeFrame.H1, TimeFrame.H4):
            for c in candidates:
                iv_dir = bdir / c / "5m"
                if iv_dir.exists():
                    files = sorted(iv_dir.glob("*.parquet"))
                    if files:
                        src_iv = "5m"
                        break
        if not files:
            return live_bars

        df = pl.concat([pl.read_parquet(f) for f in files]).unique(subset="ts", keep="last").sort("ts")
        if df.is_empty():
            return live_bars

        target_iv = TF_MAP.get(timeframe, "1h")
        if src_iv != target_iv:
            trunc_unit = "15m" if timeframe == TimeFrame.M15 else ("1h" if timeframe == TimeFrame.H1 else "4h")
            df = (
                df.sort("ts")
                .group_by(pl.col("ts").dt.truncate(trunc_unit).alias("ts"), maintain_order=True)
                .agg([
                    pl.col("open").first().alias("open"),
                    pl.col("high").max().alias("high"),
                    pl.col("low").min().alias("low"),
                    pl.col("close").last().alias("close"),
                    pl.col("volume").sum().alias("volume"),
                ])
                .sort("ts")
            )

        older = df.filter(pl.col("ts") < oldest_live).tail(need)
        if older.is_empty():
            _ARCHIVE_PREFIX_CACHE[cache_key] = []
            return live_bars

        prefix: List[OHLCVBar] = []
        for row in older.iter_rows(named=True):
            ts = row["ts"]
            if ts.tzinfo is None:
                ts = ts.replace(tzinfo=timezone.utc)
            else:
                ts = ts.astimezone(timezone.utc)
            prefix.append(
                OHLCVBar(
                    symbol=symbol,
                    timeframe=timeframe,
                    timestamp=ts,
                    open=float(row["open"]),
                    high=float(row["high"]),
                    low=float(row["low"]),
                    close=float(row["close"]),
                    volume=float(row.get("volume") or 100.0),
                    is_open=False,
                )
            )
        if len(_ARCHIVE_PREFIX_CACHE) >= _ARCHIVE_PREFIX_CACHE_MAX:
            _ARCHIVE_PREFIX_CACHE.pop(next(iter(_ARCHIVE_PREFIX_CACHE)))
        _ARCHIVE_PREFIX_CACHE[cache_key] = prefix
        return (prefix + live_bars)[-target_count:]
    except Exception:
        return live_bars


def bars_to_polars(bars: List[OHLCVBar]) -> pl.DataFrame:
    if not bars:
        return pl.DataFrame()
    return pl.DataFrame({
        "timestamp": [b.timestamp for b in bars],
        "open": [b.open for b in bars],
        "high": [b.high for b in bars],
        "low": [b.low for b in bars],
        "close": [b.close for b in bars],
        "volume": [b.volume for b in bars]
    })


class LiveMarketEngine:
    """
    Background engine continuously pulling live real-time bars and WebSocket ticks from Biquote,
    computing real SMC structures, FVG/OB pools, HMM regimes and broadcasting them.
    Includes automated NewsGuard economic calendar sync and SMT intermarket correlation.
    """

    def __init__(self, primary_symbol: str = "EURUSD", benchmark_symbol: str = "DXY", news_service=None,
                 on_fast_tick: Optional[Callable[[Dict[str, Any]], None]] = None):
        self.primary_symbol = primary_symbol
        self.benchmark_symbol = benchmark_symbol
        self.is_running = False
        self.on_fast_tick = on_fast_tick
        
        self.cached_bars: Dict[TimeFrame, List[OHLCVBar]] = {}
        self.latest_fvgs = []
        self.latest_obs = []
        self.latest_swings = []
        self.latest_smt: Optional[Dict[str, Any]] = None
        self.latest_regime: MarketRegime = MarketRegime.TREND
        self.latest_setup_score: int = 8
        self.latest_setup_prob: float = 0.70
        self.last_update_time: Optional[datetime] = None

        self.hmm_model = MarketRegimeHMM(n_regimes=3)
        self.scorer = SetupScorer()
        # Tek haber kaynağı (A5): otopilotla paylaşılan NewsService (takvim + bekçi)
        from src.ml.news_service import NewsService
        self.news_service = news_service or NewsService()
        self.news_guard = self.news_service.guard
        self.calendar_worker = self.news_service.worker
        
        self.last_hmm_fit_bar_time: Optional[datetime] = None
        self.is_hmm_fitted: bool = False
        self.fast_current_price: Optional[float] = None
        # fast_current_price'ın ait olduğu sembol (Faz A): yalnız eşleşen sembol için fiyat kaynağıdır
        self.fast_price_symbol: Optional[str] = None
        self.chart_candle_limit: int = 200
        # Takvim kararı (tatil/kapalı seans/rollover) otopilottan gelir: calendar_block(sym, now), calendar_cfg
        self.calendar_source = None

        # Real-time WebSocket Client for tick push
        self.symbol_spreads: Dict[str, float] = {}
        init_symbols = list(DEFAULT_SYMBOLS)
        prim_api = SYMBOL_ALIAS_MAP.get(primary_symbol.upper(), primary_symbol.upper())
        if prim_api and prim_api not in init_symbols:
            init_symbols.append(prim_api)
        self.ws_client = BiquoteWebSocketClient(
            symbols=init_symbols,
            on_tick=self.on_ws_tick
        )

    async def start(self):
        """Starts WebSocket streaming and calendar sync worker."""
        self.is_running = True
        await self.ws_client.start()
        # İlk takvim senkronu + saatlik periyodik senkron (her senkron bekçiye yüklenir)
        await self.news_service.start()

    async def stop(self):
        """Stops WebSocket and background tasks cleanly."""
        self.is_running = False
        await self.ws_client.stop()
        await self.news_service.stop()

    def on_ws_tick(self, tick: Dict[str, Any]):
        """Callback invoked immediately when a real-time tick pushes from Biquote."""
        sym = tick.get("symbol", "").upper()
        spread_pips = tick.get("spread_pips", 0.0)
        self.symbol_spreads[sym] = spread_pips
        for alias_k, alias_v in SYMBOL_ALIAS_MAP.items():
            if sym == alias_v:
                self.symbol_spreads[alias_k] = spread_pips
            elif sym == alias_k:
                self.symbol_spreads[alias_v] = spread_pips

        norm_sym = SYMBOL_ALIAS_MAP.get(sym, sym)
        norm_prim = SYMBOL_ALIAS_MAP.get(self.primary_symbol.upper(), self.primary_symbol.upper())

        if norm_sym == norm_prim:
            p = tick.get("mid") or tick.get("bid")
            if p and p > 0:
                self._apply_primary_price(self.primary_symbol, p)

        if self.on_fast_tick is not None:
            try:
                self.on_fast_tick(tick)
            except Exception:
                pass

    @staticmethod
    def _norm(sym: Optional[str]) -> str:
        u = str(sym or "").strip().upper()
        return SYMBOL_ALIAS_MAP.get(u, u)

    def set_primary_symbol(self, symbol: str, benchmark: Optional[str] = None) -> str:
        """Kokpit sembolünü değiştirir; eski sembolün fiyatı, etiketi ve mumları temizlenir."""
        sym = str(symbol).strip().upper()
        self.primary_symbol = sym
        self.fast_current_price = None
        self.fast_price_symbol = None
        self.cached_bars.clear()
        if benchmark:
            self.benchmark_symbol = benchmark
        return sym

    def _apply_primary_price(self, symbol: str, p: float) -> bool:
        """Fiyatı yalnız hâlâ birincil sembolse yazar (await sırasında sembol değişmiş olabilir)."""
        if self._norm(symbol) != self._norm(self.primary_symbol):
            return False
        self.fast_current_price = p
        self.fast_price_symbol = self.primary_symbol
        # Update the latest candle's close/high/low in real-time
        for tf_bars in self.cached_bars.values():
            if tf_bars:
                tf_bars[-1].close = p
                if p > tf_bars[-1].high:
                    tf_bars[-1].high = p
                elif p < tf_bars[-1].low:
                    tf_bars[-1].low = p
        self.last_update_time = datetime.now(timezone.utc)
        return True

    async def update_fast_quote(self) -> Optional[float]:
        """Ultra-fast quote lookup (uses fresh cached WS tick first, falls back to REST)."""
        sym = self.primary_symbol
        ws_tick = self.ws_client.get_latest_tick(sym, max_age_seconds=10.0)
        if ws_tick:
            p = ws_tick.get("mid") or ws_tick.get("bid")
            if p and p > 0:
                self._apply_primary_price(sym, p)
                return p

        # Fallback to REST — beklerken sembol değişirse sonuç atılır (Faz A)
        p = await asyncio.to_thread(fetch_biquote_quote, sym)
        if p and p > 0:
            self._apply_primary_price(sym, p)
        return self.fast_current_price if self._norm(self.fast_price_symbol) == self._norm(self.primary_symbol) else None

    async def update_all_timeframes(self):
        target_count = max(50, min(500, int(getattr(self, "chart_candle_limit", 200) or 200)))
        sym = self.primary_symbol
        # 1. Fetch live bars for primary symbol across H4, H1, M15
        for tf in [TimeFrame.H4, TimeFrame.H1, TimeFrame.M15]:
            bars = await asyncio.to_thread(fetch_biquote_bars, sym, tf, target_count)
            if bars:
                bars = await asyncio.to_thread(_prepend_biquote_archive_bars, sym, tf, bars, target_count)
                if self.primary_symbol != sym:
                    return   # Faz A: beklerken Kokpit sembolü değişti; eski sembolün barları yazılmaz
                self.cached_bars[tf] = bars

        # 2. Fetch live DXY bars for SMT
        dxy_bars = await asyncio.to_thread(fetch_biquote_bars, self.benchmark_symbol, TimeFrame.H1, 30)
        if self.primary_symbol != sym:
            return   # Faz A: yapı/rejim hesabı yeni sembolün kendi yenilemesinde yapılır

        # 3. Compute Real SMC structures on CLOSED H1 bars only (no forming-bar repaint)
        h1_bars = self.cached_bars.get(TimeFrame.H1, [])
        h1_closed = [b for b in h1_bars if not getattr(b, "is_open", False)]
        if len(h1_closed) >= 10:
            df_h1 = bars_to_polars(h1_closed)
            self.latest_fvgs = detect_fvgs(df_h1, symbol=self.primary_symbol, timeframe=TimeFrame.H1)
            self.latest_swings = detect_swings(df_h1, symbol=self.primary_symbol, timeframe=TimeFrame.H1, window=1)
            _, self.latest_obs = detect_structure_and_obs(df_h1, self.latest_swings, symbol=self.primary_symbol, timeframe=TimeFrame.H1)
            
            # HMM Regime: Fit only when a new H1 bar appears (or on initial start)
            latest_bar_time = df_h1["timestamp"][-1]
            if not self.is_hmm_fitted or self.last_hmm_fit_bar_time != latest_bar_time:
                try:
                    self.hmm_model.fit(df_h1)
                    self.is_hmm_fitted = True
                    self.last_hmm_fit_bar_time = latest_bar_time
                except Exception as e:
                    print(f"HMM fitting error: {e}")

            # Predict regime instantly on current bars (sub-millisecond)
            if self.is_hmm_fitted:
                try:
                    self.latest_regime, _ = self.hmm_model.predict_current_regime(df_h1)
                except Exception:
                    self.latest_regime = MarketRegime.TREND
            else:
                self.latest_regime = MarketRegime.TREND

            # SMT Divergence
            if dxy_bars and len(dxy_bars) >= 10:
                df_dxy = bars_to_polars(dxy_bars)
                self.latest_smt = detect_smt_divergence(
                    primary_df=df_h1,
                    benchmark_df=df_dxy,
                    primary_symbol=self.primary_symbol,
                    benchmark_symbol=self.benchmark_symbol,
                    is_inverse=True
                )

            # Setup Score: Real Feature Confluence Calculations
            in_killzone = check_ict_killzone(datetime.now(timezone.utc))

            disp_df = calculate_displacement(df_h1)
            is_disp = bool(disp_df["is_displacement"].tail(3).any()) if "is_displacement" in disp_df.columns else False

            recent_swept = any(s.is_swept for s in self.latest_swings[-5:]) if self.latest_swings else False
            if not recent_swept and self.latest_obs:
                recent_swept = any(ob.has_swept_liquidity for ob in self.latest_obs[-3:])

            h4_bars = [b for b in self.cached_bars.get(TimeFrame.H4, []) if not getattr(b, "is_open", False)]
            htf_trend_aligned = False
            if len(h4_bars) >= 10:
                df_h4 = bars_to_polars(h4_bars)
                h4_swings = detect_swings(df_h4, symbol=self.primary_symbol, timeframe=TimeFrame.H4, window=1)
                h4_events, _ = detect_structure_and_obs(df_h4, h4_swings, symbol=self.primary_symbol, timeframe=TimeFrame.H4)
                h1_dir = Direction.BULLISH if df_h1["close"][-1] >= df_h1["open"][-1] else Direction.BEARISH
                if h4_events:
                    htf_trend_aligned = (h4_events[-1]["direction"] == h1_dir)
                else:
                    h4_close = df_h4["close"][-1]
                    h4_sma = df_h4["close"].tail(min(20, len(df_h4))).mean()
                    htf_trend_aligned = (h4_close >= h4_sma and h1_dir == Direction.BULLISH) or (h4_close < h4_sma and h1_dir == Direction.BEARISH)
            else:
                htf_trend_aligned = True

            active_fvgs = [f for f in self.latest_fvgs if not f.mitigated]
            has_fvg = len(active_fvgs) > 0
            has_smt = self.latest_smt is not None and self.latest_smt.get("has_divergence", False)

            self.latest_setup_score, self.latest_setup_prob, _ = self.scorer.evaluate(SetupFeatures(
                htf_trend_aligned=htf_trend_aligned,
                liquidity_swept=recent_swept,
                is_displacement=is_disp,
                has_fvg_confluence=has_fvg,
                has_smt_divergence=has_smt,
                is_in_killzone=in_killzone
            ))

        self.last_update_time = datetime.now(timezone.utc)

    def get_market_state(self, timeframe: TimeFrame = TimeFrame.H1) -> Dict[str, Any]:
        bars = self.cached_bars.get(timeframe, [])
        candlesticks = [
            {
                "time": int(b.timestamp.timestamp()),
                "open": b.open,
                "high": b.high,
                "low": b.low,
                "close": b.close,
                "volume": b.volume
            }
            for b in bars
        ]
        
        latest_tick = self.ws_client.get_latest_tick(self.primary_symbol, max_age_seconds=15.0) or {}
        has_fresh_ws = bool(latest_tick)
        tick_price = latest_tick.get("mid") or latest_tick.get("bid")
        current_price = tick_price or self.fast_current_price or (bars[-1].close if bars else 0.0)
        in_news_blackout = self.news_guard.is_in_blackout(self.primary_symbol)
        from src.common import market_calendar
        now_utc = datetime.now(timezone.utc)
        src_cal = self.calendar_source
        roll_mode = src_cal.calendar_cfg.rollover_mode if src_cal is not None else "utc_fixed"
        in_rollover = market_calendar.in_rollover(now_utc, roll_mode)
        cal_block = None
        if src_cal is not None:
            try:
                b = src_cal.calendar_block(self.primary_symbol, now_utc)
                if b is not None and b.code != "ROLLOVER":
                    cal_block = {"code": b.code, "detail": b.detail}
            except Exception:
                cal_block = None
        prim_u = self.primary_symbol.upper()
        prim_api = SYMBOL_ALIAS_MAP.get(prim_u, prim_u)
        spread_pips = (
            latest_tick.get("spread_pips")
            if latest_tick.get("spread_pips") is not None
            else self.symbol_spreads.get(prim_u, self.symbol_spreads.get(prim_api, 0.0))
        )

        upcoming_news = self.news_guard.get_upcoming_events(self.primary_symbol, hours_ahead=12)

        return {
            "symbol": self.primary_symbol,
            "timeframe": timeframe.value,
            "current_price": current_price,
            "feed": {
                "source": "Biquote SignalR WS" if has_fresh_ws else "Biquote REST",
                "is_ws_connected": self.ws_client.is_connected,
                "has_fresh_tick": has_fresh_ws,
                "spread_pips": spread_pips,
                "bid": latest_tick.get("bid", current_price),
                "ask": latest_tick.get("ask", current_price),
                "total_ticks": self.ws_client.total_ticks_received
            },
            "candles": candlesticks,
            "fvgs": [
                {
                    "top": f.top,
                    "bottom": f.bottom,
                    "ce": f.consequent_encroachment,
                    "direction": f.direction.value,
                    "mitigated": f.mitigated
                }
                for f in self.latest_fvgs[-6:]  # Last 6 FVGs
            ],
            "obs": [
                {
                    "top": ob.top,
                    "bottom": ob.bottom,
                    "mt": ob.mean_threshold,
                    "direction": ob.direction.value,
                    "is_extreme": ob.is_extreme
                }
                for ob in self.latest_obs[-4:]  # Last 4 OBs
            ],
            "smt": self.latest_smt or {"has_divergence": False, "reason": "No divergence"},
            "regime": self.latest_regime.value,
            "setup_score": self.latest_setup_score,
            "setup_prob": self.latest_setup_prob,
            "guards": {
                "news_blackout": in_news_blackout,
                "swap_rollover": in_rollover,
                "calendar_block": cal_block,
                "next_rollover_utc": market_calendar.next_rollover(now_utc, roll_mode).isoformat(),
                "trading_allowed": not (in_news_blackout or in_rollover or cal_block),
                "upcoming_news": upcoming_news[:3]
            },
            "updated_at": self.last_update_time.isoformat() if self.last_update_time else None
        }
