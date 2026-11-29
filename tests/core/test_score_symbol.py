"""Canlı ve Lab aynı saf `score_symbol` fonksiyonunu kullanır (INVARIANT 8); G/Ç yok; yalnızca kapanmış mumlar."""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from src.common.types import OHLCVBar, TimeFrame
import src.execution.screener_engine as se

FIX = Path(__file__).resolve().parents[1] / "fixtures"


def load_bars(sym, tf="h1"):
    raw = json.loads((FIX / f"{sym.lower()}_{tf}_biquote.json").read_text())
    rows = [OHLCVBar(symbol=sym, timeframe=TimeFrame.H1 if tf == "h1" else TimeFrame.H4,
                     timestamp=datetime.fromisoformat(b["openTime"].replace("Z", "+00:00")),
                     open=b["open"], high=b["high"], low=b["low"], close=b["close"],
                     volume=float(b.get("tickVolume") or 100.0)) for b in raw]
    return sorted(rows, key=lambda b: b.timestamp)


@pytest.mark.parametrize("sym", ["XAUUSD", "EURUSD", "NAS100"])
def test_score_symbol_equals_analyze_symbol(sym, monkeypatch):
    h1, h4 = load_bars(sym), load_bars(sym, "h4")
    now = h1[-1].timestamp + timedelta(minutes=30)
    monkeypatch.setattr(se, "fetch_biquote_bars", lambda s, tf, limit=50: h1 if tf == TimeFrame.H1 else h4)
    monkeypatch.setattr(se, "_utcnow", lambda: now)
    eng = se.ScreenerEngine([sym])
    got = eng.analyze_symbol(sym).model_dump()
    exp = se.score_symbol(sym, h1, h4, now).model_dump()
    assert {k: v for k, v in got.items() if k != "updated_at"} == {k: v for k, v in exp.items() if k != "updated_at"}


def test_score_symbol_ignores_forming_bar_in_structure():
    h1, h4 = load_bars("EURUSD"), load_bars("EURUSD", "h4")
    now = h1[-1].timestamp + timedelta(minutes=30)                 # son H1 mumu oluşuyor
    a = se.score_symbol("EURUSD", h1, h4, now)
    spike = h1[:-1] + [h1[-1].model_copy(update={"high": h1[-1].high * 1.05})]
    b = se.score_symbol("EURUSD", spike, h4, now)
    assert (a.block, a.ob_top, a.fvg_top, a.sl) == (b.block, b.ob_top, b.fvg_top, b.sl)


def test_score_symbol_no_io(monkeypatch):
    monkeypatch.setattr(se, "fetch_biquote_bars", lambda *a, **k: pytest.fail("score_symbol ağa çıkmamalı"))
    h1, h4 = load_bars("XAUUSD"), load_bars("XAUUSD", "h4")
    se.score_symbol("XAUUSD", h1, h4, h1[-1].timestamp + timedelta(hours=1))


def test_insufficient_data():
    c = se.score_symbol("EURUSD", [], [], datetime(2026, 3, 2, tzinfo=timezone.utc))
    assert c.price == 0.0 and c.block == "NO_DATA" and c.setup == "NONE"
