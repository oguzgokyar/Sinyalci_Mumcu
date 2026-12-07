import asyncio
import time
from datetime import datetime, timezone, timedelta
from typing import List, Dict, Any, Optional, Tuple
import polars as pl
from pydantic import BaseModel, Field

from src.common.types import OHLCVBar, TimeFrame, Direction
from src.common.settings_schema import ChainExperimentConfig
from src.ingestion.live_feed import fetch_biquote_bars, fetch_biquote_quote, bars_to_polars
from src.smc.fvg_engine import detect_fvgs, calculate_displacement, calculate_atr
from src.smc.structure_engine import detect_swings, detect_structure_and_obs
from src.ml.setup_scorer import SetupFeatures


# Zincirin kurulum puanı ağırlıkları (Strateji sayfası buradan okur; tek kaynak)
SCORE_WEIGHTS = {"trend": 20, "pullback": 15, "rsi": 15, "order_block": 25, "fvg": 15, "displacement": 10}
DIRECTION_MIN_SCORE = 60  # bu puanın altında yön (BUY/SELL) verilmez
# Sweep+CHoCH çekirdeğinin aşama puanları (toplam 85 = giriş hazır; MIN_SIGNAL_SCORE 75)
SWEEP_WEIGHTS = {"sweep_choch": 40, "confirm": 20, "r_band": 25}


class ScreenerCandidate(BaseModel):
    ticker: str
    price: float
    setup: str  # BUY, SELL, NONE
    score: int  # 0-100
    reason: str
    rsi: float
    ema10: float
    sma50: float
    timeframe: str = "H1"
    fvgs_count: int = 0
    obs_count: int = 0
    updated_at: str
    # Veri kalitesi (A2): giriş kapısı canlı fiyatla karşılaştırır
    atr14: float = 0.0
    bar_time: Optional[str] = None
    drift_atr: Optional[float] = None
    feed_stale: bool = False
    # Temas edilen OB bölgesi (A7: bölge başına tek işlem)
    ob_top: Optional[float] = None
    ob_bottom: Optional[float] = None
    ob_created_at: Optional[str] = None
    # Bölüm bazlı canlı puan kırılımı (Kokpit Karar Zinciri kartı için)
    strategy_core: str = "legacy"
    score_breakdown: Dict[str, int] = Field(default_factory=dict)
    structural_sl: Optional[float] = None


def calculate_technicals(closes: List[float]) -> Dict[str, float]:
    """Calculates 10 EMA, 50 SMA, and 14-period RSI."""
    if not closes or len(closes) < 14:
        return {"rsi": 50.0, "ema10": closes[-1] if closes else 0.0, "sma50": closes[-1] if closes else 0.0}

    # 50 SMA
    sma_len = min(50, len(closes))
    sma50 = sum(closes[-sma_len:]) / sma_len

    # 10 EMA
    k = 2.0 / (10 + 1)
    ema10 = closes[0]
    for c in closes[1:]:
        ema10 = (c * k) + (ema10 * (1.0 - k))

    # 14 RSI
    deltas = [closes[i] - closes[i - 1] for i in range(1, len(closes))]
    recent_deltas = deltas[-14:]
    gains = [d for d in recent_deltas if d > 0]
    losses = [abs(d) for d in recent_deltas if d < 0]

    avg_gain = sum(gains) / 14.0 if gains else 0.0
    avg_loss = sum(losses) / 14.0 if losses else 0.0

    if avg_loss == 0.0:
        rsi = 100.0 if avg_gain > 0 else 50.0
    else:
        rs = avg_gain / avg_loss
        rsi = 100.0 - (100.0 / (1.0 + rs))

    return {"rsi": round(rsi, 2), "ema10": round(ema10, 4), "sma50": round(sma50, 4)}



def score_bars(ticker: str, bars: List[OHLCVBar], timeframe: TimeFrame = TimeFrame.H1,
               now: Optional[datetime] = None, exp_cfg: Optional[ChainExperimentConfig] = None,
               live_price: Optional[float] = None) -> ScreenerCandidate:
    """Saf puanlama: verilen mumlardan aday üretir (ağ/DB/saat erişimi yok). Canlı ve backtest ortak kodu."""
    now_iso = (now or datetime.now(timezone.utc)).isoformat()

    if exp_cfg and exp_cfg.strategy_core == "sweep_reversal":
        from src.smc import sweep_reversal as sr
        c_bars = sr.closed_bars(bars, now) if now else [b for b in bars if not getattr(b, "is_open", False)]
        if not c_bars or len(c_bars) < 15:
            return ScreenerCandidate(
                ticker=ticker.upper(), price=0.0, setup="NONE", score=0,
                reason="NO_DATA: Yetersiz piyasa verisi", rsi=50.0, ema10=0.0, sma50=0.0,
                timeframe=timeframe.value, updated_at=now_iso,
            )
        px = float(live_price) if (live_price is not None and live_price > 0) else float(c_bars[-1].close)
        closes = [b.close for b in c_bars]
        techs = calculate_technicals(closes)
        p = sr.Params(r_min_atr=exp_cfg.r_min_atr, r_max_atr=exp_cfg.r_max_atr,
                      fvg_after_choch=bool(getattr(exp_cfg, "fvg_after_choch", False)))
        ev = sr.evaluate(c_bars, live_price=px, params=p, entry_mode=exp_cfg.entry_mode)
        ok = ev.code is None and ev.direction in ("BUY", "SELL")
        # Puan = kırılımın toplamı (tek kaynak): NO_DATA/NO_ZONE 0, WAIT_ZONE 40, R_BAND 60, hazır 85
        bd = {
            "sweep_choch": SWEEP_WEIGHTS["sweep_choch"] if ev.code in (None, "WAIT_ZONE", "R_BAND") else 0,
            "confirm": SWEEP_WEIGHTS["confirm"] if ev.code in (None, "R_BAND") else 0,
            "r_band": SWEEP_WEIGHTS["r_band"] if ev.code is None else 0,
        }
        score = sum(bd.values())
        dec = 2 if ("XAU" in ticker.upper() or "NAS" in ticker.upper() or "TEC" in ticker.upper()) else 5
        return ScreenerCandidate(
            ticker=ticker.upper(),
            price=round(px, dec),
            setup=str(ev.direction) if (ok and ev.direction) else "NONE",
            score=score,
            reason=ev.reason if ok else f"{ev.code}: {ev.reason}",
            rsi=techs["rsi"],
            ema10=techs["ema10"],
            sma50=techs["sma50"],
            timeframe=timeframe.value,
            fvgs_count=1 if ev.fvg_top is not None else 0,
            obs_count=0,
            updated_at=now_iso,
            atr14=ev.atr14,
            bar_time=c_bars[-1].timestamp.isoformat(),
            ob_top=ev.fvg_top,
            ob_bottom=ev.fvg_bottom,
            ob_created_at=ev.zone_time.isoformat() if ev.zone_time else None,
            strategy_core="sweep_reversal",
            score_breakdown=bd,
            structural_sl=ev.sl,
        )

    if not bars or len(bars) < 15:
        return ScreenerCandidate(
            ticker=ticker.upper(),
            price=0.0,
            setup="NONE",
            score=0,
            reason="Yetersiz piyasa verisi veya veri sağlayıcı yanıt vermedi",
            rsi=50.0,
            ema10=0.0,
            sma50=0.0,
            timeframe=timeframe.value,
            updated_at=now_iso,
            score_breakdown={k: 0 for k in SCORE_WEIGHTS},
        )

    closes = [b.close for b in bars]
    price = closes[-1]
    techs = calculate_technicals(closes)
    rsi = techs["rsi"]
    ema10 = techs["ema10"]
    sma50 = techs["sma50"]

    # Run SMC Engines on Polars DataFrame
    df = bars_to_polars(bars)
    swings = detect_swings(df, symbol=ticker, timeframe=timeframe, window=1)
    events, obs = detect_structure_and_obs(df, swings, symbol=ticker, timeframe=timeframe)
    fvgs = detect_fvgs(df, symbol=ticker, timeframe=timeframe)
    disp_df = calculate_displacement(df)
    atr_vals = calculate_atr(df, period=14).to_list()
    atr14 = float(atr_vals[-1]) if atr_vals and atr_vals[-1] is not None else 0.0

    score = 0
    breakdown = {k: 0 for k in SCORE_WEIGHTS}
    reasons = []
    setup = "NONE"

    # 1. Trend & Moving Average Check (30 Puan)
    dist_ema10 = (abs(price - ema10) / ema10 * 100.0) if ema10 > 0 else 999.0
    is_bullish = price >= sma50
    is_bearish = price < sma50

    if exp_cfg and exp_cfg.ema_atr_max is not None:
        ema_pullback_ok = atr14 > 0 and abs(price - ema10) <= exp_cfg.ema_atr_max * atr14
    else:
        ema_pullback_ok = dist_ema10 <= 0.8

    if exp_cfg and exp_cfg.directional_disp:
        if "is_displacement" in disp_df.columns:
            flags = disp_df["is_displacement"].to_list()[-3:]
            has_disp = any(
                bool(f) and ((b.close > b.open) if is_bullish else (b.close < b.open))
                for f, b in zip(flags, bars[-3:])
            )
        else:
            has_disp = False
    else:
        has_disp = bool(disp_df["is_displacement"].tail(3).any()) if "is_displacement" in disp_df.columns else False

    if is_bullish:
        score += SCORE_WEIGHTS["trend"]
        breakdown["trend"] = SCORE_WEIGHTS["trend"]
        reasons.append("Fiyat 50 SMA üstünde (Boğa Trendi)")
        if ema_pullback_ok:
            score += SCORE_WEIGHTS["pullback"]
            breakdown["pullback"] = SCORE_WEIGHTS["pullback"]
            reasons.append("10 EMA ortalamasına geri çekildi (Pullback Destek)")
        if 35.0 <= rsi <= 60.0:
            score += SCORE_WEIGHTS["rsi"]
            breakdown["rsi"] = SCORE_WEIGHTS["rsi"]
            reasons.append(f"RSI toparlanma bölgesinde ({rsi})")
        elif rsi > 70.0:
            reasons.append(f"RSI aşırı alımda ({rsi}) - Giriş temkinli")
            score = min(score, 45)
    elif is_bearish:
        score += SCORE_WEIGHTS["trend"]
        breakdown["trend"] = SCORE_WEIGHTS["trend"]
        reasons.append("Fiyat 50 SMA altında (Ayı Trendi)")
        if ema_pullback_ok:
            score += SCORE_WEIGHTS["pullback"]
            breakdown["pullback"] = SCORE_WEIGHTS["pullback"]
            reasons.append("10 EMA direncine tepki verdi (Pullback Direnç)")
        if 40.0 <= rsi <= 65.0:
            score += SCORE_WEIGHTS["rsi"]
            breakdown["rsi"] = SCORE_WEIGHTS["rsi"]
            reasons.append(f"RSI tepki/satış bölgesinde ({rsi})")
        elif rsi < 30.0:
            reasons.append(f"RSI aşırı satımda ({rsi}) - Düşüş tükenişi")
            score = min(score, 45)

    # 2. SMC Kurumsal Confluence Check (50 Puan)
    # A7: gövde kapanışıyla kırılmış (invalidated) bloklar puan almaz
    active_obs = [ob for ob in obs if not ob.mitigated and not ob.invalidated]
    active_fvgs = [f for f in fvgs if not f.mitigated]

    # Son OB teması kontrolü
    ob_tapped = False
    tapped_ob = None
    if active_obs:
        recent_ob = active_obs[-1]
        if recent_ob.direction == Direction.BULLISH and is_bullish:
            if bars[-1].low <= recent_ob.top and bars[-1].close >= recent_ob.bottom:
                ob_tapped = True
                tapped_ob = recent_ob
                score += SCORE_WEIGHTS["order_block"]
                breakdown["order_block"] = SCORE_WEIGHTS["order_block"]
                reasons.append(f"H1 Boğa Order Block ({recent_ob.bottom:.4f}-{recent_ob.top:.4f}) test edildi")
        elif recent_ob.direction == Direction.BEARISH and is_bearish:
            if bars[-1].high >= recent_ob.bottom and bars[-1].close <= recent_ob.top:
                ob_tapped = True
                tapped_ob = recent_ob
                score += SCORE_WEIGHTS["order_block"]
                breakdown["order_block"] = SCORE_WEIGHTS["order_block"]
                reasons.append(f"H1 Ayı Order Block ({recent_ob.bottom:.4f}-{recent_ob.top:.4f}) test edildi")

    # FVG Imbalance kontrolü
    if active_fvgs:
        recent_fvg = active_fvgs[-1]
        fvg_dir_ok = (recent_fvg.direction == Direction.BULLISH and is_bullish) or (
            recent_fvg.direction == Direction.BEARISH and is_bearish
        )
        if fvg_dir_ok and exp_cfg and exp_cfg.fvg_in_zone:
            pad = exp_cfg.fvg_pad_atr * atr14 if atr14 > 0 else 0.0
            fvg_dir_ok = (recent_fvg.bottom - pad) <= price <= (recent_fvg.top + pad)
        if fvg_dir_ok:
            score += SCORE_WEIGHTS["fvg"]
            breakdown["fvg"] = SCORE_WEIGHTS["fvg"]
            reasons.append("Boğa FVG Dengesizliği desteği mevcut" if is_bullish else "Ayı FVG Dengesizliği direnci mevcut")

    # Displacement (Kopuş) kontrolü
    if has_disp:
        score += SCORE_WEIGHTS["displacement"]
        breakdown["displacement"] = SCORE_WEIGHTS["displacement"]
        reasons.append("Güçlü Kurumsal Mum Kopuşu (Displacement) onaylandı")

    # Final Karar & Normalizasyon
    score = min(score, 100)
    if exp_cfg and exp_cfg.require_ob and not ob_tapped:
        score = min(score, 74)
        reasons.append("Order Block teması yok (OB zorunlu)")
    if score >= DIRECTION_MIN_SCORE:
        setup = "BUY" if is_bullish else "SELL"
    else:
        setup = "NONE"

    candidate = ScreenerCandidate(
        ticker=ticker.upper(),
        price=round(price, 5 if not "XAU" in ticker and not "NAS" in ticker else 2),
        setup=setup,
        score=score,
        reason="; ".join(reasons) if reasons else "Yatay piyasa konsolidasyonu",
        rsi=rsi,
        ema10=ema10,
        sma50=sma50,
        timeframe=timeframe.value,
        fvgs_count=len(active_fvgs),
        obs_count=len(active_obs),
        updated_at=now_iso,
        atr14=atr14,
        bar_time=bars[-1].timestamp.isoformat(),
        ob_top=tapped_ob.top if tapped_ob else None,
        ob_bottom=tapped_ob.bottom if tapped_ob else None,
        ob_created_at=tapped_ob.created_at.isoformat() if tapped_ob else None,
        score_breakdown=breakdown,
    )

    return candidate



class ScreenerEngine:
    """
    High-speed Multi-Symbol Market Screener.
    Combines Biquote Live Data + Technical Pullback Filters + SMC Confluence into 0-100 Score.
    """

    DEFAULT_WATCHLIST = ["XAUUSD", "EURUSD", "GBPUSD", "USDJPY", "NAS100"]

    def __init__(self, watchlist: Optional[List[str]] = None, ws_client: Optional[Any] = None):
        self.watchlist = watchlist or list(self.DEFAULT_WATCHLIST)
        self.cached_radar: Dict[str, ScreenerCandidate] = {}
        self.last_scan_time: Optional[datetime] = None
        self.last_bars: Dict[str, List[OHLCVBar]] = {}
        self._h1_bar_cache: Dict[str, Tuple[Tuple[int, bool], datetime, List[OHLCVBar]]] = {}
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

    def calculate_technicals(self, closes: List[float]) -> Dict[str, float]:
        """Calculates 10 EMA, 50 SMA, and 14-period RSI."""
        return calculate_technicals(closes)

    def analyze_symbol(self, ticker: str, timeframe: TimeFrame = TimeFrame.H1, force_refresh: bool = False) -> ScreenerCandidate:
        """Analyzes a single symbol using live Biquote bars (fetch + saf score_bars)."""
        cfg = getattr(self, "exp_cfg", None)
        lim = 100 if (cfg and cfg.strategy_core == "sweep_reversal") else 50
        now_utc = datetime.now(timezone.utc)
        expected_closed_ts = now_utc.replace(minute=0, second=0, microsecond=0) - timedelta(hours=1)
        can_cache_h1 = (
            not force_refresh
            and timeframe == TimeFrame.H1
            and cfg is not None
            and cfg.strategy_core == "sweep_reversal"
        )
        sym_u = ticker.upper()
        bars: Optional[List[OHLCVBar]] = None
        if can_cache_h1 and cfg is not None:
            entry = self._h1_bar_cache.get(sym_u)
            if entry and entry[0] == (lim, bool(cfg.closed_only)) and entry[1] >= expected_closed_ts:
                bars = entry[2]

        if bars is None:
            if cfg and cfg.closed_only:
                bars = fetch_biquote_bars(ticker, timeframe, limit=lim, closed_only=True)
            else:
                bars = fetch_biquote_bars(ticker, timeframe, limit=lim)
            if bars:
                self.last_bars[sym_u] = bars  # BT0.3: geçici boş dönüşte sağlam mumları silme
                if can_cache_h1 and cfg is not None:
                    from src.smc import sweep_reversal as sr
                    c_bars = sr.closed_bars(bars, now_utc)
                    if len(c_bars) >= 15:
                        last_closed_ts = c_bars[-1].timestamp.astimezone(timezone.utc)
                        if last_closed_ts >= expected_closed_ts:
                            self._h1_bar_cache[sym_u] = ((lim, bool(cfg.closed_only)), last_closed_ts, bars)
        else:
            self.last_bars[sym_u] = bars

        live_px = None
        if cfg and cfg.strategy_core == "sweep_reversal":
            live_px = self._fresh_ws_price(ticker)
            if live_px is None:
                live_px = fetch_biquote_quote(ticker)
        if cfg:
            candidate = score_bars(ticker, bars, timeframe, now=now_utc, exp_cfg=cfg, live_price=live_px)
        else:
            candidate = score_bars(ticker, bars, timeframe, now=now_utc)
        if bars and len(bars) >= 15:
            self.cached_radar[sym_u] = candidate
        return candidate

    async def scan_all(self, timeframe: TimeFrame = TimeFrame.H1, force_refresh: bool = False) -> List[ScreenerCandidate]:
        """Scans all configured symbols in parallel using asyncio."""
        tasks = [
            asyncio.to_thread(self.analyze_symbol, sym, timeframe, force_refresh)
            for sym in self.watchlist
        ]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        candidates = []
        for r in results:
            if isinstance(r, ScreenerCandidate):
                candidates.append(r)
            else:
                print(f"Error scanning candidate: {r}")

        # Skora göre büyükten küçüğe sırala
        candidates.sort(key=lambda x: x.score, reverse=True)
        self.last_scan_time = datetime.now(timezone.utc)
        return candidates

    def get_cached_radar(self) -> List[ScreenerCandidate]:
        """Returns the latest cached radar scan sorted by score."""
        res = list(self.cached_radar.values())
        res.sort(key=lambda x: x.score, reverse=True)
        return res
