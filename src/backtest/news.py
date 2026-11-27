"""Geçmiş haber takvimi: canlıdaki NewsGuard ile aynı kara pencere kuralı, arşivlenmiş haftalık FF takviminden."""
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

from src.backtest.paths import news_archive_dir
from src.ml.news_guard import NewsGuard


class HistoricalNews:
    """AutopilotEngine'in beklediği arayüz: blocks_new_trade, is_stale, guard."""

    def __init__(self, raw_events: List[Dict[str, Any]]):
        self.guard = NewsGuard()
        self.guard.load_from_calendar_events(raw_events)
        self.weeks = sorted({e.timestamp.astimezone(timezone.utc).isocalendar()[:2] for e in self.guard.events})

    def covered(self, now: datetime) -> bool:
        return tuple(now.astimezone(timezone.utc).isocalendar()[:2]) in set(self.weeks)

    def is_stale(self, now: Optional[datetime] = None) -> bool:
        return False

    def blocks_new_trade(self, symbol: str, now: Optional[datetime] = None) -> Optional[str]:
        return "NEWS_BLACKOUT" if self.guard.is_in_blackout(symbol, now) else None


def load_events(extra_files: Iterable[str] = ()) -> List[Dict[str, Any]]:
    """Arşiv (data/news_archive/YYYY-Www.json) + ek dosyalar (ör. canlı takvim önbelleği); tekrarlar elenir."""
    seen, out = set(), []
    files = sorted(Path(news_archive_dir()).glob("*.json")) if Path(news_archive_dir()).exists() else []
    for p in list(files) + [Path(f) for f in extra_files]:
        if not p.exists():
            continue
        try:
            data = json.loads(p.read_text())
        except ValueError:
            continue
        events = data.get("events", []) if isinstance(data, dict) else data
        for e in events:
            k = (e.get("title"), e.get("country"), e.get("date"))
            if k not in seen:
                seen.add(k)
                out.append(e)
    return out
