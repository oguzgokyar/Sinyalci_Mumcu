import asyncio
from datetime import datetime, timezone
from typing import List, Dict, Optional, Tuple

from pydantic import BaseModel

from src.common.types import OHLCVBar, TimeFrame
from src.ingestion.live_feed import fetch_biquote_bars
from src.smc import v2 as smc


class ScreenerCandidate(BaseModel):
    ticker: str
    price: float
    setup: str  # BUY | SELL (geçerli OB+FVG kurulumu var) | NONE
    score: int  # 0-100, yalnızca gösterim: yön 25 + bölge 50 + giriş 25
    reason: str
    timeframe: str = "H1"
    updated_at: str
    block: Optional[str] = None      # NO_DATA | NO_BIAS | NO_ZONE | WAIT_ZONE | R_BAND | None (giriş hazır)
    htf_bias: Optional[str] = None   # BULL | BEAR (H4 yapı yönü)
    # Veri kalitesi (A2): giriş kapısı canlı fiyatla karşılaştırır
    atr14: float = 0.0
    bar_time: Optional[str] = None
    drift_atr: Optional[float] = None
    feed_stale: bool = False
    # Kurulum bölgesi (A7: bölge başına tek işlem; SMC v2: giriş FVG içinde, SL OB ötesinde)
    ob_top: Optional[float] = None
    ob_bottom: Optional[float] = None
    ob_created_at: Optional[str] = None
    fvg_top: Optional[float] = None
    fvg_bottom: Optional[float] = None
    sl: Optional[float] = None


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


_SETUP_CACHE: Dict[tuple, Tuple[Optional[str], Optional[smc.Setup], float]] = {}


def _structure(sym: str, h1c: List[OHLCVBar], h4c: List[OHLCVBar], p: smc.Params):
    """Yön + kurulum + ATR yalnızca kapanmış mumlara bağlıdır: aynı kapanmış pencere için bir kez hesaplanır."""
    def tip(bars):
        b = bars[-1]
        return (len(bars), b.timestamp, b.open, b.high, b.low, b.close, bars[0].timestamp)
    key = (sym, p, tip(h1c), tip(h4c))
    hit = _SETUP_CACHE.get(key)
    if hit is None:
        d = smc.bias(h4c, p)
        s = smc.find_setup(h1c, d, p) if d else None
        hit = (d, s, smc.atr(h1c, p.atr_period)[-1])
        if len(_SETUP_CACHE) > 512:
            _SETUP_CACHE.clear()
        _SETUP_CACHE[key] = hit
    return hit


def score_symbol(ticker: str, h1: List[OHLCVBar], h4: List[OHLCVBar], now: datetime,
                 p: smc.Params = smc.DEFAULT) -> ScreenerCandidate:
    """Saf SMC v2 adayı (canlı ve Lab ortak). Yapı yalnızca kapanmış mumlardan; fiyat = en son mumun kapanışı."""
    sym = ticker.upper()
    h1c, h4c = smc.closed_bars(h1, now, 1), smc.closed_bars(h4, now, 4)
    price = h1[-1].close if h1 else 0.0
    if len(h1c) < p.min_h1_bars or len(h4c) < p.min_h4_bars or not price or price <= 0:
        d = smc.evaluate(h1c, h4c, price, p)
    else:
        d = smc.evaluate_with(*_structure(sym, h1c, h4c, p), price, p)
    s = d.setup
    digits = 2 if ("XAU" in sym or "NAS" in sym or "TEC" in sym) else 5
    return ScreenerCandidate(
        ticker=sym, price=round(price, digits) if price else 0.0,
        setup={"BULL": "BUY", "BEAR": "SELL"}[s.direction] if s is not None else "NONE",
        score=d.score, reason="; ".join(d.reasons), timeframe="H1", updated_at=now.isoformat(),
        block=d.code, htf_bias=d.bias, atr14=d.atr, bar_time=h1[-1].timestamp.isoformat() if h1 else None,
        ob_top=s.ob_top if s else None, ob_bottom=s.ob_bottom if s else None,
        ob_created_at=s.ob_time.isoformat() if s else None,
        fvg_top=s.fvg_top if s else None, fvg_bottom=s.fvg_bottom if s else None, sl=s.sl if s else None,
    )


class ScreenerEngine:
    """Çok sembollü tarayıcı: Biquote H1 + H4 mumları → SMC v2 adayı (score_symbol)."""

    DEFAULT_WATCHLIST = ["XAUUSD", "EURUSD", "GBPUSD", "USDJPY", "NAS100"]

    H1_LIMIT, H4_LIMIT = 170, 120

    def __init__(self, watchlist: Optional[List[str]] = None):
        self.watchlist = watchlist or list(self.DEFAULT_WATCHLIST)
        self.cached_radar: Dict[str, ScreenerCandidate] = {}
        self.last_scan_time: Optional[datetime] = None
        self.last_bars: Dict[str, List[OHLCVBar]] = {}
        self.last_bars_h4: Dict[str, List[OHLCVBar]] = {}
        self._h4_cache: Dict[str, tuple] = {}

    def _h4(self, sym: str, now: datetime) -> List[OHLCVBar]:
        """H4 yalnızca yeni H4 kovası başladığında yeniden çekilir."""
        bucket = int(now.timestamp() // 14400)
        hit = self._h4_cache.get(sym)
        if hit and hit[0] == bucket and hit[1]:
            return hit[1]
        bars = fetch_biquote_bars(sym, TimeFrame.H4, limit=self.H4_LIMIT)
        self._h4_cache[sym] = (bucket, bars)
        return bars

    def analyze_symbol(self, ticker: str, timeframe: TimeFrame = TimeFrame.H1) -> ScreenerCandidate:
        """Canlı Biquote H1 + H4 mumları → saf score_symbol."""
        sym = ticker.upper()
        now = _utcnow()
        h1 = fetch_biquote_bars(sym, TimeFrame.H1, limit=self.H1_LIMIT)
        h4 = self._h4(sym, now)
        self.last_bars[sym] = h1          # BT0.3: karar günlüğü girdileri
        self.last_bars_h4[sym] = h4
        candidate = score_symbol(sym, h1, h4, now)
        if candidate.price > 0:
            self.cached_radar[sym] = candidate
        return candidate

    async def scan_all(self, timeframe: TimeFrame = TimeFrame.H1) -> List[ScreenerCandidate]:
        """Scans all configured symbols in parallel using asyncio."""
        tasks = [
            asyncio.to_thread(self.analyze_symbol, sym, timeframe)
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
