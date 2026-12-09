"""bt_hourly CLI: saklı koşudan saatlik rapor (geçici DuckDB ile)."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_cli_prints_table_for_tmp_registry(tmp_path, monkeypatch):
    import os
    db = tmp_path / "bt.duckdb"
    monkeypatch.setenv("SINYALCI_BT_DUCKDB", str(db))
    from src.backtest.registry import Registry
    from src.backtest.spec import RunSpec
    trades = [{"symbol": "XAUUSD", "direction": "BUY", "status": "CLOSED", "entry_time": f"202{y}-01-0{d}T07:10:00+00:00",
               "exit_time": f"202{y}-01-0{d}T09:00:00+00:00", "r_net": -1.0, "r_gross": -0.95, "pnl": -100}
              for y in (4, 5) for d in range(1, 9)]
    trades += [{**trades[0], "symbol": "GBPUSD", "entry_time": "2024-02-01T13:00:00+00:00", "r_net": 2.0, "r_gross": 2.05}]
    rid = Registry().save_run(RunSpec(name="T", symbols=["XAUUSD", "GBPUSD"]), {"net": {}}, trades, [],
                              git_commit="x", data_hash="y")
    env = {**os.environ, "SINYALCI_BT_DUCKDB": str(db), "PYTHONPATH": str(ROOT)}
    env.pop("PYTHONHOME", None)
    out = subprocess.run([sys.executable, "scripts/bt_hourly.py", str(rid), "--symbols", "XAUUSD", "--tz", "tsi"],
                         cwd=ROOT, env=env, capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr
    s = out.stdout
    assert f"Koşu #{rid}" in s and "XAUUSD" in s and "n=16" in s
    assert "10 TSİ" in s                           # 07 UTC → 10 TSİ
    assert "Bakılan blok: 144" in s
    bad = subprocess.run([sys.executable, "scripts/bt_hourly.py", "99999"], cwd=ROOT, env=env, capture_output=True,
                         text=True, timeout=60)
    assert bad.returncode == 2 and "koşu yok" in bad.stderr
