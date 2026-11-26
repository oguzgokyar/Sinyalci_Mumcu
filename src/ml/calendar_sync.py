import asyncio
import json
import logging
import os
import urllib.request
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import List, Dict, Any, Optional, Callable

logger = logging.getLogger(__name__)

CALENDAR_FEED_URL = "https://nfs.faireconomy.media/ff_calendar_thisweek.json"
CACHE_FILE = Path(os.environ.get("SINYALCI_CALENDAR_CACHE", "data/cache/economic_calendar.json"))
CACHE_DIR = CACHE_FILE.parent


class CalendarSyncWorker:
    """
    Background worker that syncs high-impact macroeconomic calendar events
    from FairEconomy (ForexFactory JSON feed) to a local cache.
    
    Guarantees:
    - Cache-First: Always falls back to local cache on network error or HTTP 429.
    - Rate Limit Shield: Maximum 1 network fetch every 6 hours (or explicit manual trigger).
    - Zero Event Loop Blocking: Performs network I/O in thread pool.
    """

    def __init__(
        self,
        feed_url: str = CALENDAR_FEED_URL,
        cache_path: Path = CACHE_FILE,
        sync_interval_hours: int = 6
    ):
        self.feed_url = feed_url
        self.cache_path = cache_path
        self.sync_interval = timedelta(hours=sync_interval_hours)
        self.last_sync_time: Optional[datetime] = None
        self.last_error: Optional[str] = None
        self.cached_events: List[Dict[str, Any]] = []
        # Başarılı her senkrondan sonra çağrılır (NewsService bekçiye yükler)
        self.on_events: Optional[Callable[[List[Dict[str, Any]]], Any]] = None
        self.is_running = False
        self.task: Optional[asyncio.Task] = None

        # Ensure directory exists
        self.cache_path.parent.mkdir(parents=True, exist_ok=True)
        # Pre-load existing cache on init
        self.load_cache_from_disk()

    def load_cache_from_disk(self) -> List[Dict[str, Any]]:
        """Reads stored events from disk cache."""
        if not self.cache_path.exists():
            return []
        try:
            with open(self.cache_path, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, list):
                    self.cached_events = data
                    # Önbellek dosyası yalnızca başarılı senkronda yazılır: mtime = son başarılı senkron
                    self.last_sync_time = datetime.fromtimestamp(self.cache_path.stat().st_mtime, tz=timezone.utc)
                    logger.info(f"Loaded {len(data)} events from calendar cache ({self.cache_path})")
                    return data
        except Exception as e:
            logger.warning(f"Failed to read calendar cache from {self.cache_path}: {e}")
        return []

    def _save_cache_to_disk(self, raw_events: List[Dict[str, Any]]):
        """Atomically saves events to disk."""
        tmp_path = self.cache_path.with_suffix(".tmp")
        try:
            with open(tmp_path, "w", encoding="utf-8") as f:
                json.dump(raw_events, f, ensure_ascii=False, indent=2)
            tmp_path.replace(self.cache_path)
            self.cached_events = raw_events
            self.last_sync_time = datetime.now(timezone.utc)
            self.last_error = None
            logger.info(f"Successfully cached {len(raw_events)} economic events to {self.cache_path}")
        except Exception as e:
            logger.error(f"Failed to save calendar cache to disk: {e}")
            if tmp_path.exists():
                tmp_path.unlink()

    def _fetch_from_network(self) -> List[Dict[str, Any]]:
        """Synchronous fetch wrapped for thread execution."""
        req = urllib.request.Request(
            self.feed_url,
            headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) SinyalciMumcu/1.0"}
        )
        with urllib.request.urlopen(req, timeout=8) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        if not isinstance(data, list):
            raise ValueError("Expected JSON array of economic events")
        return data

    async def sync_now(self, force: bool = False) -> List[Dict[str, Any]]:
        """
        Fetches latest calendar. If called within sync_interval and not forced,
        returns cached data directly.
        """
        now = datetime.now(timezone.utc)
        if not force and self.last_sync_time and (now - self.last_sync_time) < self.sync_interval:
            return self.cached_events

        try:
            events = await asyncio.to_thread(self._fetch_from_network)
            if events:
                self._save_cache_to_disk(events)
                if self.on_events:
                    self.on_events(events)
                return events
        except Exception as e:
            self.last_error = str(e)
            logger.warning(f"Network sync failed for calendar ({e}). Falling back to cached data.")
            # Fallback to disk cache
            if not self.cached_events:
                self.load_cache_from_disk()

        return self.cached_events

    async def start(self):
        """Starts the periodic background sync worker."""
        if self.is_running:
            return
        self.is_running = True
        self.task = asyncio.create_task(self._run_loop())
        logger.info("CalendarSyncWorker started.")

    async def stop(self):
        """Stops the worker cleanly."""
        self.is_running = False
        if self.task:
            self.task.cancel()
            try:
                await self.task
            except asyncio.CancelledError:
                pass
            self.task = None
        logger.info("CalendarSyncWorker stopped.")

    async def _run_loop(self):
        # Initial sync on boot
        await self.sync_now()
        while self.is_running:
            try:
                await asyncio.sleep(self.sync_interval.total_seconds())
                await self.sync_now()
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Error in calendar sync loop: {e}")
                await asyncio.sleep(60)

    def get_status(self) -> Dict[str, Any]:
        return {
            "cached_events_count": len(self.cached_events),
            "last_sync_time": self.last_sync_time.isoformat() if self.last_sync_time else None,
            "last_error": self.last_error,
            "cache_file": str(self.cache_path),
            "sync_interval_hours": self.sync_interval.total_seconds() / 3600
        }
