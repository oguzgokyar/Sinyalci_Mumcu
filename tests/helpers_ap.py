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


def cand(ticker="GBPUSD", setup="BUY", score=80, price=1.3100, **extra):
    data = dict(
        ticker=ticker, price=price, setup=setup, score=score, reason="test",
        rsi=50.0, ema10=price, sma50=price, updated_at=datetime.now(timezone.utc).isoformat(),
    )
    data.update(extra)
    return ScreenerCandidate(**data)


def open_trade(db, symbol="GBPUSD", direction="BUY", entry=1.3100, sl=1.3080, tp=1.3140,
               lot=1.0, fsm="IN_POSITION") -> int:
    return db.record_trade(symbol=symbol, direction=direction, entry_price=entry,
                           stop_loss=sl, take_profit=tp, lot_size=lot, fsm_state=fsm)
