from enum import Enum
from datetime import datetime, timedelta, timezone
from typing import List, Optional
from pydantic import BaseModel


class ImpactLevel(str, Enum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"


class EconomicEvent(BaseModel):
    title: str
    currency: str
    impact: ImpactLevel
    timestamp: datetime


class NewsGuard:
    """
    Suspends trading around High-Impact macroeconomic releases (CPI, NFP, FOMC, etc.).
    Protects 12-72h swing positions from spread blowouts and fakeout slippage.
    """

    def __init__(
        self,
        blackout_before_min: int = 45,
        blackout_after_min: int = 15
    ):
        self.blackout_before = timedelta(minutes=blackout_before_min)
        self.blackout_after = timedelta(minutes=blackout_after_min)
        self.events: List[EconomicEvent] = []

    def add_event(self, event: EconomicEvent):
        self.events.append(event)

    def is_in_blackout(
        self,
        symbol: str,
        current_time: Optional[datetime] = None
    ) -> bool:
        if current_time is None:
            current_time = datetime.now(timezone.utc)
        else:
            current_time = current_time.astimezone(timezone.utc)

        # Parse relevant currencies from symbol
        # e.g., EURUSD -> ["EUR", "USD"], XAUUSD -> ["XAU", "USD"]
        rel_currencies = []
        if len(symbol) == 6:
            rel_currencies = [symbol[:3], symbol[3:]]
        else:
            rel_currencies = [symbol]

        for event in self.events:
            if event.impact == ImpactLevel.HIGH and event.currency in rel_currencies:
                event_utc = event.timestamp.astimezone(timezone.utc)
                window_start = event_utc - self.blackout_before
                window_end = event_utc + self.blackout_after

                if window_start <= current_time <= window_end:
                    return True

        return False
