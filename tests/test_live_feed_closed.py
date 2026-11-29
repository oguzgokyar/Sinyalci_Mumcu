"""Biquote isOpen oluşan mum ayrımı (closed_only)."""
import io
import json
from datetime import datetime, timezone

import src.ingestion.live_feed as lf
from src.common.types import TimeFrame


class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_fetch_biquote_bars_marks_and_drops_is_open(monkeypatch):
    payload = {
        "symbol": "XAUUSD",
        "interval": "1h",
        "bars": [
            {"openTime": "2026-11-27T19:00:00Z", "open": 3641.0, "high": 3655.0, "low": 3639.0, "close": 3654.0, "tickVolume": 100, "isOpen": True},
            {"openTime": "2026-11-27T18:00:00Z", "open": 3647.0, "high": 3656.0, "low": 3637.0, "close": 3641.0, "tickVolume": 200, "isOpen": False},
            {"openTime": "2026-11-27T17:00:00Z", "open": 3634.0, "high": 3649.0, "low": 3628.0, "close": 3648.0, "tickVolume": 300, "isOpen": False},
        ],
    }
    monkeypatch.setattr(lf.urllib.request, "urlopen", lambda req, timeout=6: _Resp(json.dumps(payload).encode()))
    all_bars = lf.fetch_biquote_bars("XAUUSD", TimeFrame.H1, limit=3, closed_only=False)
    assert len(all_bars) == 3
    assert [b.timestamp for b in all_bars] == sorted(b.timestamp for b in all_bars)
    assert all_bars[-1].is_open is True and all_bars[0].is_open is False

    closed = lf.fetch_biquote_bars("XAUUSD", TimeFrame.H1, limit=3, closed_only=True)
    assert len(closed) == 2
    assert all(not b.is_open for b in closed)
    assert closed[-1].timestamp == datetime(2026, 11, 27, 18, 0, tzinfo=timezone.utc)
