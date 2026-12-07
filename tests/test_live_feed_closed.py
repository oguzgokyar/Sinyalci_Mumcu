"""Biquote isOpen oluşan mum ayrımı (closed_only)."""
import io
import json
from datetime import datetime, timedelta, timezone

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


def test_live_feed_smc_structures_ignore_forming_is_open_bar(monkeypatch):
    import asyncio
    from src.common.types import OHLCVBar
    t0 = datetime(2026, 11, 27, 0, 0, tzinfo=timezone.utc)
    # 11 closed flat bars + bar[11] closed rally + bar[12] forming (is_open=True) completing a huge FVG
    bars = [
        OHLCVBar(
            symbol="EURUSD", timeframe=TimeFrame.H1, timestamp=t0 + timedelta(hours=i),
            open=1.1000, high=1.1005, low=1.0995, close=1.1000, volume=100.0, is_open=False,
        )
        for i in range(11)
    ]
    bars.append(
        OHLCVBar(
            symbol="EURUSD", timeframe=TimeFrame.H1, timestamp=t0 + timedelta(hours=11),
            open=1.1000, high=1.1080, low=1.0998, close=1.1075, volume=100.0, is_open=False,
        )
    )
    bars.append(
        OHLCVBar(
            symbol="EURUSD", timeframe=TimeFrame.H1, timestamp=t0 + timedelta(hours=12),
            open=1.1075, high=1.1150, low=1.1060, close=1.1140, volume=100.0, is_open=True,
        )
    )
    monkeypatch.setattr(lf, "fetch_biquote_bars", lambda sym, tf, limit=50, closed_only=False: list(bars) if tf == TimeFrame.H1 else [])
    monkeypatch.setattr(lf, "_prepend_biquote_archive_bars", lambda sym, tf, bs, target: bs)
    eng = lf.LiveMarketEngine(primary_symbol="EURUSD")
    eng.hmm_model.fit = lambda *a, **k: None
    eng.hmm_model.predict_current_regime = lambda *a, **k: (lf.MarketRegime.TREND, False)
    asyncio.run(eng.update_all_timeframes())
    assert eng.latest_fvgs == []
