from enum import Enum
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
import json
import logging
from typing import List, Optional, Dict, Any, Tuple
from pydantic import BaseModel

logger = logging.getLogger(__name__)


class ImpactLevel(str, Enum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"


class EconomicEvent(BaseModel):
    title: str
    currency: str
    impact: ImpactLevel
    timestamp: datetime
    forecast: Optional[str] = None
    previous: Optional[str] = None


# ABD endeksleri USD haberlerinden etkilenir (takvimde ayrı para birimi yok)
USD_INDICES = {"NAS100", "US100", "USTEC", "NDX", "US30", "DJ30", "DJI", "SPX", "SPX500", "US500"}


def symbol_currencies(symbol: str) -> List[str]:
    """Sembolün haber takvimindeki ilgili para birimleri: EURUSD → [EUR, USD]; XAUUSD → [XAU, USD]; NAS100 → [USD]."""
    s = symbol.upper().strip()
    if s in USD_INDICES:
        return ["USD"]
    if s.startswith(("XAU", "XAG")):
        return [s[:3], "USD"]
    if len(s) == 6 and s.isalpha():
        return [s[:3], s[3:]]
    return [s]


class NewsGuard:
    """
    Suspends trading around High-Impact macroeconomic releases (CPI, NFP, FOMC, etc.).
    Protects 12-72h swing positions from spread blowouts and fakeout slippage.
    Supports live automatic ingestion from FairEconomy / ForexFactory JSON feeds.
    """

    def __init__(
        self,
        blackout_before_min: int = 45,
        blackout_after_min: int = 15
    ):
        self.blackout_before = timedelta(minutes=blackout_before_min)
        self.blackout_after = timedelta(minutes=blackout_after_min)
        self.events: List[EconomicEvent] = []
        # FF "Holiday" olayları: {(para birimi, yerel tarih): ad} — piyasa takvimi kapısına eklenir
        self.holidays: Dict[Tuple[str, date], str] = {}

    def add_event(self, event: EconomicEvent):
        self.events.append(event)

    def load_from_calendar_events(self, raw_events: List[Dict[str, Any]]):
        """Parses raw items from FairEconomy (ForexFactory) JSON calendar feed."""
        parsed: List[EconomicEvent] = []
        for item in raw_events:
            try:
                raw_impact = str(item.get("impact", "")).upper()
                if raw_impact == "HOLIDAY":
                    # tarih FF'nin yerel gününden alınır (UTC'ye çevirmek günü kaydırabilir)
                    day = date.fromisoformat(str(item.get("date", ""))[:10])
                    self.holidays[(str(item.get("country", "")).upper(), day)] = f"FF: {item.get('title', 'Holiday')}"
                    continue
                if raw_impact == "HIGH":
                    impact = ImpactLevel.HIGH
                elif raw_impact == "MEDIUM":
                    impact = ImpactLevel.MEDIUM
                else:
                    impact = ImpactLevel.LOW

                raw_date = item.get("date")
                if not raw_date:
                    continue

                # Parse ISO-8601 timestamp (e.g. 2026-11-24T19:30:00-05:00)
                dt = datetime.fromisoformat(raw_date).astimezone(timezone.utc)

                parsed.append(EconomicEvent(
                    title=item.get("title", "Economic Event"),
                    currency=item.get("country", "").upper(),
                    impact=impact,
                    timestamp=dt,
                    forecast=item.get("forecast"),
                    previous=item.get("previous")
                ))
            except Exception as e:
                logger.debug(f"Skipping malformed calendar item {item}: {e}")

        # Keep existing custom added events and merge unique by title+timestamp+currency
        existing_keys = {(e.title, e.timestamp, e.currency) for e in self.events}
        for p in parsed:
            key = (p.title, p.timestamp, p.currency)
            if key not in existing_keys:
                self.events.append(p)
                existing_keys.add(key)

        # Sort chronologically
        self.events.sort(key=lambda e: e.timestamp)
        logger.info(f"NewsGuard updated: {len(self.events)} total economic events tracked.")

    def load_from_cache_file(self, path: Optional[Path | str] = None) -> bool:
        if path is None:
            from src.ml.calendar_sync import CACHE_FILE
            path = CACHE_FILE
        cache_path = Path(path)
        if not cache_path.exists():
            return False
        try:
            with open(cache_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, list):
                self.load_from_calendar_events(data)
                return True
        except Exception as e:
            logger.warning(f"Could not load calendar cache from {cache_path}: {e}")
        return False

    def is_in_blackout(
        self,
        symbol: str,
        current_time: Optional[datetime] = None
    ) -> bool:
        if current_time is None:
            current_time = datetime.now(timezone.utc)
        else:
            current_time = current_time.astimezone(timezone.utc)

        rel_currencies = symbol_currencies(symbol)

        for event in self.events:
            if event.impact == ImpactLevel.HIGH and event.currency in rel_currencies:
                event_utc = event.timestamp.astimezone(timezone.utc)
                window_start = event_utc - self.blackout_before
                window_end = event_utc + self.blackout_after

                if window_start <= current_time <= window_end:
                    return True

        return False

    def get_upcoming_events(
        self,
        symbol: Optional[str] = None,
        hours_ahead: int = 24,
        current_time: Optional[datetime] = None
    ) -> List[Dict[str, Any]]:
        """Returns sorted upcoming high/medium events with minutes until release."""
        if current_time is None:
            current_time = datetime.now(timezone.utc)
        else:
            current_time = current_time.astimezone(timezone.utc)

        cutoff = current_time + timedelta(hours=hours_ahead)

        rel_currencies = set(symbol_currencies(symbol)) if symbol else None

        results = []
        for event in self.events:
            if rel_currencies and event.currency not in rel_currencies:
                continue

            event_utc = event.timestamp.astimezone(timezone.utc)
            window_start = event_utc - self.blackout_before
            window_end = event_utc + self.blackout_after

            # Check if event is within the window or upcoming
            if (current_time <= window_end) and (event_utc <= cutoff):
                mins_diff = int((event_utc - current_time).total_seconds() / 60)
                is_active = (window_start <= current_time <= window_end)

                results.append({
                    "title": event.title,
                    "currency": event.currency,
                    "impact": event.impact.value,
                    "time": event_utc.isoformat(),
                    "minutes_remaining": mins_diff,
                    "is_blackout_active": is_active,
                    "forecast": event.forecast,
                    "previous": event.previous
                })

        return results
