"""Tek haber kaynağı (A5).

Kokpit (LiveMarketEngine) ve otopilot (AutopilotEngine) aynı NewsService örneğini kullanır:
bir CalendarSyncWorker (ForexFactory/FairEconomy haftalık JSON) + bir NewsGuard.
Her başarılı senkron, olayları otomatik olarak bekçiye yükler.
"""
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from src.ml.calendar_sync import CalendarSyncWorker
from src.ml.news_guard import ImpactLevel, NewsGuard
from src.backtest.recorder import archive_news

SOURCE_NAME = "ForexFactory (FairEconomy) haftalık ekonomik takvim"
STALE_AFTER = timedelta(hours=26)
SYNC_INTERVAL_HOURS = 1


class NewsService:
    def __init__(self, worker: Optional[CalendarSyncWorker] = None, guard: Optional[NewsGuard] = None):
        self.worker = worker or CalendarSyncWorker(sync_interval_hours=SYNC_INTERVAL_HOURS)
        self.worker.sync_interval = timedelta(hours=SYNC_INTERVAL_HOURS)
        self.guard = guard or NewsGuard()
        self.worker.on_events = self._on_events
        if self.worker.cached_events:
            self.guard.load_from_calendar_events(self.worker.cached_events)

    def apply_blackout_minutes(self, before_min: int, after_min: int) -> None:
        """Ayarlar → Kalkanlar: haber öncesi/sonrası karartma dakikaları tek bekçiye anında uygulanır."""
        self.guard.blackout_before = timedelta(minutes=int(before_min))
        self.guard.blackout_after = timedelta(minutes=int(after_min))

    def _on_events(self, events):
        """Senkron sonrası: bekçiyi yükle, ardından haftalık arşive yaz (BT0; hata bekçiyi etkilemez)."""
        self.guard.load_from_calendar_events(events)
        try:
            archive_news(events)
        except Exception as e:
            print(f"Haber arşivi yazılamadı: {e}")

    async def start(self):
        await self.worker.sync_now()
        await self.worker.start()

    async def stop(self):
        await self.worker.stop()

    async def sync(self, force: bool = False):
        return await self.worker.sync_now(force=force)

    def is_stale(self, now: Optional[datetime] = None) -> bool:
        now = now or datetime.now(timezone.utc)
        last = self.worker.last_sync_time
        return last is None or (now - last) > STALE_AFTER

    def holidays(self):
        """FF 'Holiday' olayları {(para birimi, tarih): ad} — piyasa takvimi kapısına ek kaynak."""
        return dict(getattr(self.guard, "holidays", {}) or {})

    def blocks_new_trade(self, symbol: str, now: Optional[datetime] = None) -> Optional[str]:
        """Yeni işlem açılmasını engelleyen haber nedeni (yoksa None)."""
        if self.is_stale(now):
            return "NEWS_FEED_STALE"
        if self.guard.is_in_blackout(symbol, now):
            return "NEWS_BLACKOUT"
        return None

    def status(self, symbols: List[str], now: Optional[datetime] = None) -> Dict[str, Any]:
        now = now or datetime.now(timezone.utc)
        events = self.guard.events
        times = [e.timestamp.astimezone(timezone.utc) for e in events]
        nxt = None
        for e in events:
            t = e.timestamp.astimezone(timezone.utc)
            if e.impact == ImpactLevel.HIGH and t >= now - self.guard.blackout_after:
                nxt = {"title": e.title, "currency": e.currency, "time": t.isoformat(),
                       "minutes_remaining": int((t - now).total_seconds() // 60)}
                break
        last = self.worker.last_sync_time
        return {
            "source": SOURCE_NAME,
            "url": self.worker.feed_url,
            "last_sync": last.isoformat() if last else None,
            "last_error": self.worker.last_error,
            "sync_interval_hours": self.worker.sync_interval.total_seconds() / 3600,
            "stale_after_hours": STALE_AFTER.total_seconds() / 3600,
            "stale": self.is_stale(now),
            "events_count": len(events),
            "high_impact_count": sum(1 for e in events if e.impact == ImpactLevel.HIGH),
            "coverage_from": min(times).isoformat() if times else None,
            "coverage_to": max(times).isoformat() if times else None,
            "blackout_before_min": int(self.guard.blackout_before.total_seconds() // 60),
            "blackout_after_min": int(self.guard.blackout_after.total_seconds() // 60),
            "next_high_impact": nxt,
            "blackouts": {s: self.guard.is_in_blackout(s, now) for s in symbols},
        }
