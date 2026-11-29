"""BT4 — V5 ileriye dönük parite: karar günlüğündeki mumlarla çekirdeği yeniden çalıştır, aynı aday çıkmalı."""
import gzip
import json
from datetime import datetime, timezone

from src.backtest.recorder import JournalWriter
from src.execution.screener_engine import score_symbol

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "core"))
from test_score_symbol import load_bars  # noqa: E402

NOW = datetime(2026, 11, 27, 10, tzinfo=timezone.utc)


def _write(tmp_path, monkeypatch, tamper=None):
    monkeypatch.setenv("SINYALCI_JOURNAL_DIR", str(tmp_path))
    jw = JournalWriter()
    row = lambda b: {"t": b.timestamp.isoformat(), "o": b.open, "h": b.high, "l": b.low, "c": b.close, "v": b.volume}
    for end in (120, 121):  # ikinci kayıtta kapanmış küme değişir; üçüncüde aynı kalır (yalnızca hash)
        for rep in range(2 if end == 121 else 1):
            bars = {}
            cands = []
            for sym in ("XAUUSD", "EURUSD"):
                bl = load_bars(sym)[:end]
                h4 = [b for b in load_bars(sym, "h4") if b.timestamp.timestamp() + 4 * 3600 <= NOW.timestamp()]
                rows = [row(b) for b in bl]
                bars[sym] = jw.bars_entry(sym, rows[:-1], rows[-1])
                bars[f"{sym}|H4"] = jw.bars_entry(f"{sym}|H4", [row(b) for b in h4], None)
                c = score_symbol(sym, bl, h4, NOW).model_dump()
                if tamper and sym == "EURUSD" and end == 121 and rep == 1:
                    c["score"] += 5
                cands.append(c)
            jw.write({"ts": NOW.isoformat(), "candidates": cands, "bars": bars, "prices": {}, "state": {}, "result": {}},
                     now=NOW)
    return tmp_path / "2026-11-27.jsonl.gz"


def test_journal_replay_matches(tmp_path, monkeypatch):
    from src.backtest.journal_check import check_file
    rep = check_file(_write(tmp_path, monkeypatch))
    assert rep["records"] == 3 and rep["candidates"] == 6 and rep["mismatches"] == [] and rep["ok"]


def test_journal_replay_detects_divergence(tmp_path, monkeypatch):
    from src.backtest.journal_check import check_file
    rep = check_file(_write(tmp_path, monkeypatch, tamper=True))
    assert not rep["ok"] and rep["mismatches"][0]["symbol"] == "EURUSD" and "score" in rep["mismatches"][0]["fields"]


def test_entry_gate_runtime_fields_are_not_scoring_mismatches():
    """drift_atr / feed_stale giriş kapısında canlı fiyatla, puanlamadan SONRA yazılır; yeniden puanlama bunları üretmez.
    27.11: 391 'sapmanın' tamamı drift_atr idi (puan/yön/setup birebir aynıydı)."""
    from src.backtest.journal_check import _diff
    live = {"score": 80, "setup": "BUY", "drift_atr": 0.008, "feed_stale": True, "updated_at": "x"}
    replay = {"score": 80, "setup": "BUY", "drift_atr": None, "feed_stale": False, "updated_at": "y"}
    assert _diff(live, replay) == []
    assert _diff(dict(live, score=75), replay) == ["score"]


def test_v1_records_are_skipped(tmp_path):
    from src.backtest.journal_check import check_file
    p = tmp_path / "2026-11-26.jsonl.gz"
    with gzip.open(p, "wt", encoding="utf-8") as f:
        f.write(json.dumps({"v": 1, "ts": NOW.isoformat(), "candidates": [{"ticker": "EURUSD"}], "bars": {}}) + "\n")
    rep = check_file(p)
    assert rep["skipped_v1"] == 1 and rep["candidates"] == 0 and not rep["ok"]
