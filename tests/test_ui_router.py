"""Derin bağlantı (uniq URL) — ui/router.js davranış suite'i + index.html kablolama kontrolleri."""
import os
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HTML = ROOT / "ui" / "index.html"


def test_ui_router_runtime_suite():
    result = subprocess.run(
        ["node", "--test", "tests/ui_router.test.cjs"],
        cwd=ROOT, text=True, capture_output=True, timeout=30,
        env={**os.environ, "TZ": "UTC"},
    )
    assert result.returncode == 0, result.stdout + result.stderr
