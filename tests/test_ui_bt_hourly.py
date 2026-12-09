import os
import subprocess
from pathlib import Path


def test_ui_bt_hourly_runtime():
    root = Path(__file__).resolve().parents[1]
    result = subprocess.run(
        ["node", "--test", "tests/ui_bt_hourly.test.cjs"],
        cwd=root,
        text=True,
        capture_output=True,
        timeout=30,
        env={**os.environ, "TZ": "UTC"},
    )
    assert result.returncode == 0, result.stdout + result.stderr
