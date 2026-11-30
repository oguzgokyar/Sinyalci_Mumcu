"""BT2.2 — Puanlama saf fonksiyonu: aynı mumlarla canlı analyze_symbol ile birebir aynı aday."""
import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from src.common.types import OHLCVBar, TimeFrame
import src.execution.screener_engine as se

FIX = Path(__file__).resolve().parents[1] / "fixtures"


def load_bars(sym):
    raw = json.loads((FIX / f"{sym.lower()}_h1_biquote.json").read_text())
    return [OHLCVBar(symbol=sym, timeframe=TimeFrame.H1,
                     timestamp=datetime.fromisoformat(b["openTime"].replace("Z", "+00:00")),
                     open=b["open"], high=b["high"], low=b["low"], close=b["close"],
                     volume=float(b.get("tickVolume") or 100.0)) for b in raw]


@pytest.mark.parametrize("sym", ["XAUUSD", "EURUSD", "NAS100"])
@pytest.mark.parametrize("end", [60, 90, 120, 160])
def test_score_bars_equals_analyze_symbol(sym, end, monkeypatch):
    bars = load_bars(sym)[end - 50:end]
    monkeypatch.setattr(se, "fetch_biquote_bars", lambda t, tf, limit=50: list(bars))
    live = se.ScreenerEngine().analyze_symbol(sym).model_dump()
    pure = se.score_bars(sym, list(bars), TimeFrame.H1, now=datetime(2026, 11, 27, tzinfo=timezone.utc)).model_dump()
    live.pop("updated_at")
    pure.pop("updated_at")
    assert pure == live


def test_score_bars_no_io(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("ağ çağrısı yapılmamalı")
    monkeypatch.setattr(se, "fetch_biquote_bars", boom)
    c = se.score_bars("XAUUSD", load_bars("XAUUSD")[:50], TimeFrame.H1, now=datetime(2026, 11, 27, tzinfo=timezone.utc))
    assert c.ticker == "XAUUSD" and c.updated_at.startswith("2026-11-27")


def test_score_bars_insufficient_data():
    c = se.score_bars("XAUUSD", load_bars("XAUUSD")[:10], TimeFrame.H1, now=datetime(2026, 11, 27, tzinfo=timezone.utc))
    assert c.score == 0 and c.setup == "NONE"


def test_score_bars_populates_score_breakdown():
    c = se.score_bars(
        "XAUUSD",
        load_bars("XAUUSD")[:50],
        TimeFrame.H1,
        now=datetime(2026, 11, 27, tzinfo=timezone.utc),
    )
    assert set(c.score_breakdown.keys()) == set(se.SCORE_WEIGHTS.keys())
    for k, max_w in se.SCORE_WEIGHTS.items():
        assert 0 <= c.score_breakdown[k] <= max_w
