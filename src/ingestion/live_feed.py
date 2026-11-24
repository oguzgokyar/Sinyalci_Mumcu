import asyncio
import urllib.request
import json
from datetime import datetime, timezone
from typing import List, Dict, Any, Optional
import polars as pl
from src.common.types import OHLCVBar, TimeFrame, Direction
from src.smc.fvg_engine import detect_fvgs, calculate_displacement
from src.smc.structure_engine import detect_swings, detect_structure_and_obs
from src.smc.smt_engine import detect_smt_divergence
from src.ml.regime_hmm import MarketRegimeHMM, MarketRegime
from src.ml.setup_scorer import SetupScorer, SetupFeatures


TF_MAP = {
    TimeFrame.M1: "1m",
    TimeFrame.M5: "5m",
    TimeFrame.M15: "15m",
    TimeFrame.H1: "1h",
    TimeFrame.H4: "4h",
    TimeFrame.D1: "1d",
}


def fetch_biquote_bars(symbol: str, timeframe: TimeFrame, limit: int = 50) -> List[OHLCVBar]:
    tf_str = TF_MAP.get(timeframe, "1h")
    url = f"https://biquote.io/api/{symbol}/ohlc?interval={tf_str}&limit={limit}"
    req = urllib.request.Request(url, headers={"User-Agent": "SinyalciMumcu/1.0"})
    
    try:
        with urllib.request.urlopen(req, timeout=6) as resp:
            data = json.loads(resp.read().decode())
        raw_bars = data.get("bars", [])
        
        # Biquote returns newest first; reverse so oldest is first
        raw_bars = list(reversed(raw_bars))
        parsed_bars: List[OHLCVBar] = []
        for b in raw_bars:
            dt = datetime.fromisoformat(b["openTime"].replace("Z", "+00:00"))
            parsed_bars.append(OHLCVBar(
                symbol=symbol,
                timeframe=timeframe,
                timestamp=dt,
                open=float(b["open"]),
                high=float(b["high"]),
                low=float(b["low"]),
                close=float(b["close"]),
                volume=float(b.get("tickVolume") or b.get("volume") or 100.0)
            ))
        return parsed_bars
    except Exception as e:
        print(f"Error fetching {symbol} {timeframe}: {e}")
        return []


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
    Background engine continuously pulling live real-time bars from Biquote,
    computing real SMC structures, FVG/OB pools, HMM regimes and broadcasting them.
    """

    def __init__(self, primary_symbol: str = "EURUSD", benchmark_symbol: str = "DXY"):
        self.primary_symbol = primary_symbol
        self.benchmark_symbol = benchmark_symbol
        self.is_running = False
        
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

    async def update_all_timeframes(self):
        # 1. Fetch live bars for EURUSD across H4, H1, M15
        for tf in [TimeFrame.H4, TimeFrame.H1, TimeFrame.M15]:
            bars = await asyncio.to_thread(fetch_biquote_bars, self.primary_symbol, tf, 50)
            if bars:
                self.cached_bars[tf] = bars

        # 2. Fetch live DXY bars for SMT
        dxy_bars = await asyncio.to_thread(fetch_biquote_bars, self.benchmark_symbol, TimeFrame.H1, 30)

        # 3. Compute Real SMC structures on H1 bars
        h1_bars = self.cached_bars.get(TimeFrame.H1, [])
        if len(h1_bars) >= 10:
            df_h1 = bars_to_polars(h1_bars)
            self.latest_fvgs = detect_fvgs(df_h1, symbol=self.primary_symbol, timeframe=TimeFrame.H1)
            self.latest_swings = detect_swings(df_h1, symbol=self.primary_symbol, timeframe=TimeFrame.H1, window=1)
            _, self.latest_obs = detect_structure_and_obs(df_h1, self.latest_swings, symbol=self.primary_symbol, timeframe=TimeFrame.H1)
            
            # HMM Regime
            try:
                self.hmm_model.fit(df_h1)
                self.latest_regime, _ = self.hmm_model.predict_current_regime(df_h1)
            except Exception:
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

            # Setup Score
            has_fvg = len(self.latest_fvgs) > 0
            has_smt = self.latest_smt is not None and self.latest_smt.get("has_divergence", False)
            self.latest_setup_score, self.latest_setup_prob, _ = self.scorer.evaluate(SetupFeatures(
                htf_trend_aligned=True,
                liquidity_swept=True,
                is_displacement=True,
                has_fvg_confluence=has_fvg,
                has_smt_divergence=has_smt,
                is_in_killzone=True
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
        
        current_price = bars[-1].close if bars else 0.0
        
        return {
            "symbol": self.primary_symbol,
            "timeframe": timeframe.value,
            "current_price": current_price,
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
            "updated_at": self.last_update_time.isoformat() if self.last_update_time else None
        }
