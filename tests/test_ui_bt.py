# tests/test_ui_bt.py — BT7 Backtest Lab arayüzü
import re
from pathlib import Path

HTML = Path("ui/index.html")
JS = Path("ui/bt.js")

SECTIONS = ["btlab-status", "btlab-ledger", "btlab-new", "btlab-result", "btlab-replay", "btlab-holdout", "btlab-live"]
INPUTS = ["btlab-code", "btlab-start", "btlab-end", "btlab-cadence", "btlab-forming", "btlab-kv", "btlab-hypothesis",
          "btlab-run-btn", "btlab-progress", "btlab-holdout-confirm", "btlab-holdout-btn", "btlab-equity",
          "btlab-replay-chart"]


def _html():
    return HTML.read_text(encoding="utf-8")


def test_tab_and_nav_exist():
    h = _html()
    assert 'id="nav-btlab"' in h and 'id="tab-btlab"' in h
    assert "switchTab('btlab')" in h
    m = re.search(r"\[(['\"]cockpit['\"][^\]]*)\]\.forEach", h)
    assert m and "'btlab'" in m.group(1)


def test_sections_and_inputs_present():
    h = _html()
    for i in SECTIONS + INPUTS:
        assert f'id="{i}"' in h, i


def test_script_loaded_and_ws_hook():
    h = _html()
    assert '<script src="/static/bt.js"></script>' in h
    assert "bt_job_progress" in h and "btLabOnProgress" in h


def test_js_uses_api_and_guards():
    j = JS.read_text(encoding="utf-8")
    for ep in ["/api/v1/bt/status", "/api/v1/bt/catalog", "/api/v1/bt/experiments", "/api/v1/bt/jobs/",
               "/api/v1/bt/runs/", "/equity", "/trades", "/blocked", "/holdout", "/api/v1/bt/live-monitor",
               "/api/v1/bt/live-flags", "/api/v1/bt/bars"]:
        assert ep in j, ep
    assert "confirm(" in j  # canlı bayrak ve kilitli dönem onayı
    assert "HOLDOUT" in j  # kilitli dönemin seçilememesi
    assert "function loadBtLab" in j and "function btLabOnProgress" in j


def test_html_div_balance():
    h = _html()
    assert h.count("<div") == h.count("</div>")


def test_base_run_controls_present():
    h = _html()
    for i in ("btlab-base", "btlab-base-mode", "btlab-base-btn", "btlab-base-msg"):
        assert f'id="{i}"' in h, i
    js = JS.read_text(encoding="utf-8")
    assert "/api/v1/bt/base-run" in js and "btLabBaseRun" in js


def test_equity_symbol_filter_controls_present():
    h = _html()
    assert 'id="btlab-equity-symbol"' in h
    assert 'id="btlab-equity-scope"' in h
    assert 'aria-live="polite"' in h
    assert 'for="btlab-equity-symbol"' in h
    assert 'onchange="btLabSetEquitySymbol(this.value)"' in h
    js = JS.read_text(encoding="utf-8")
    assert "btLabSetEquitySymbol" in js
