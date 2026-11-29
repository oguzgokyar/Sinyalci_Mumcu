"""Otopilot testleri için ortak yardımcılar (ağ erişimi yok, geçici DB)."""
from datetime import datetime, timezone
from typing import Optional

from src.execution.screener_engine import ScreenerCandidate


class FakeScreener:
    DEFAULT_WATCHLIST = ["GBPUSD"]

    def __init__(self):
        self.watchlist = list(self.DEFAULT_WATCHLIST)
        self.cached_radar = {}
        self.last_scan_time = None
        self.next_candidates = []
        self.scan_hook = None  # tarama sırasında çalıştırılacak yan etki (ör. zarar yazmak)
        self.scan_delay = 0.0  # eşzamanlılık testleri için yapay gecikme (sn)

    async def scan_all(self, timeframe=None):
        if self.scan_hook:
            self.scan_hook()
        if self.scan_delay:
            import asyncio
            await asyncio.sleep(self.scan_delay)
        self.last_scan_time = datetime.now(timezone.utc)
        return list(self.next_candidates)


def legacy_dist(ticker: str) -> float:
    """Testlerde hazır SMC v2 adayı kurmak için eski sabit stop mesafeleri (FX 20 pip, JPY 35, XAU 6 $, NAS 50)."""
    t = ticker.upper()
    return 6.0 if "XAU" in t else 50.0 if ("NAS" in t or "TEC" in t) else 0.35 if "JPY" in t else 0.0020


def cand(ticker="GBPUSD", setup="BUY", score=80, price=1.3100, **extra):
    """Giriş hazır SMC v2 adayı: fiyat FVG içinde, SL eski sabit mesafede (yapı), R = 2 ATR."""
    d = legacy_dist(ticker)
    sign = 1 if setup == "BUY" else -1
    ready = setup in ("BUY", "SELL")
    data = dict(
        ticker=ticker, price=price, setup=setup, score=score, reason="test",
        updated_at=datetime.now(timezone.utc).isoformat(),
        block=None if ready else "NO_ZONE", atr14=d / 2,
        sl=(price - sign * d) if ready else None,
        fvg_bottom=(price - d / 2) if ready else None, fvg_top=(price + d / 2) if ready else None,
    )
    data.update(extra)
    return ScreenerCandidate(**data)


def open_trade(db, symbol="GBPUSD", direction="BUY", entry=1.3100, sl=1.3080, tp=1.3140,
               lot=1.0, fsm="IN_POSITION") -> int:
    return db.record_trade(symbol=symbol, direction=direction, entry_price=entry,
                           stop_loss=sl, take_profit=tp, lot_size=lot, fsm_state=fsm)
