"""BT4 — V5 ileriye dönük parite: karar günlüğündeki mumlarla çekirdeği yeniden çalıştır, aynı aday çıkmalı."""
import gzip
import json
from datetime import datetime, timezone

from src.backtest.recorder import JournalWriter
from src.execution.screener_engine import score_bars

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "core"))
from test_score_bars import load_bars  # noqa: E402

NOW = datetime(2026, 11, 27, 10, tzinfo=timezone.utc)


def _write(tmp_path, monkeypatch, tamper=None):
    monkeypatch.setenv("SINYALCI_JOURNAL_DIR", str(tmp_path))
    jw = JournalWriter()
    for end in (60, 61):  # ikinci kayıtta kapanmış küme değişir; üçüncüde aynı kalır (yalnızca hash)
        for rep in range(2 if end == 61 else 1):
            bars = {}
            cands = []
            for sym in ("XAUUSD", "EURUSD"):
                bl = load_bars(sym)[end - 50:end]
                rows = [{"t": b.timestamp.isoformat(), "o": b.open, "h": b.high, "l": b.low, "c": b.close, "v": b.volume}
                        for b in bl]
                bars[sym] = jw.bars_entry(sym, rows[:-1], rows[-1])
                c = score_bars(sym, bl, now=NOW).model_dump()
                if tamper and sym == "EURUSD" and end == 61 and rep == 1:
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


# ---------- Sweep+CHoCH çekirdeği: kayıt kendi zincir ayarını taşır ----------

def _write_sweep(tmp_path, monkeypatch, with_state_cfg=True, tamper=False):
    from datetime import timedelta
    from src.common.settings_schema import ChainExperimentConfig
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from test_sweep_integration import _closed_bars

    monkeypatch.setenv("SINYALCI_JOURNAL_DIR", str(tmp_path))
    cfg = ChainExperimentConfig(strategy_core="sweep_reversal", entry_mode="confirm", sl_mode="structural",
                                lot_mode="risk_pct", closed_only=True, r_min_atr=0.5, r_max_atr=5.0)
    bars = _closed_bars()
    now = bars[-1].timestamp + timedelta(hours=1)
    c = score_bars("EURUSD", bars, now=now, exp_cfg=cfg, live_price=1.010).model_dump()
    assert c["setup"] == "BUY" and c["score"] == 85
    if tamper:
        c["structural_sl"] = 0.9
    rows = [{"t": b.timestamp.isoformat(), "o": b.open, "h": b.high, "l": b.low, "c": b.close, "v": b.volume}
            for b in bars]
    jw = JournalWriter()
    state = {"exp_cfg": cfg.model_dump()} if with_state_cfg else {}
    return jw.write({"ts": now.isoformat(), "candidates": [c], "bars": {"EURUSD": jw.bars_entry("EURUSD", rows[:-1], rows[-1])},
                     "prices": {}, "state": state, "result": {}}, now=now), cfg


def test_journal_replay_sweep_uses_record_cfg(tmp_path, monkeypatch):
    from src.backtest.journal_check import check_file
    path, _ = _write_sweep(tmp_path, monkeypatch)
    rep = check_file(path)
    assert rep["candidates"] == 1 and rep["mismatches"] == [] and rep["ok"]


def test_journal_replay_sweep_detects_divergence(tmp_path, monkeypatch):
    from src.backtest.journal_check import check_file
    path, _ = _write_sweep(tmp_path, monkeypatch, tamper=True)
    rep = check_file(path)
    assert not rep["ok"] and rep["mismatches"][0]["fields"] == ["structural_sl"]


def test_journal_replay_sweep_without_cfg_is_skipped_not_mismatched(tmp_path, monkeypatch):
    from src.backtest.journal_check import check_file
    path, cfg = _write_sweep(tmp_path, monkeypatch, with_state_cfg=False)
    rep = check_file(path)
    assert rep["skipped_no_cfg"] == 1 and rep["candidates"] == 0 and rep["mismatches"] == [] and not rep["ok"]
    rep2 = check_file(path, exp_cfg=cfg)          # eski günlük: canlı ayarla yeniden puanlanır
    assert rep2["ok"] and rep2["candidates"] == 1
