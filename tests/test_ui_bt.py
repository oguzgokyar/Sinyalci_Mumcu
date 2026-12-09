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


def test_test_info_card_present_before_result_cards():
    h = _html()
    assert 'id="btlab-test-info"' in h
    assert h.index('id="btlab-test-info"') < h.index('id="btlab-cards"')
    assert 'renderTestInfo(rv)' in JS.read_text()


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
               "/api/v1/bt/runs/", "/result-view", "/holdout", "/api/v1/bt/live-monitor",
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


def test_result_multi_symbol_filter_and_replay_arm_controls_present():
    h = _html()
    for i in (
        "btlab-result-symbols",
        "btlab-result-all",
        "btlab-result-clear",
        "btlab-result-apply",
        "btlab-result-filter-msg",
        "btlab-result-scope",
        "btlab-result-warnings",
        "btlab-replay-arms",
        "btlab-replay-arm-a",
        "btlab-replay-arm-b",
    ):
        assert f'id="{i}"' in h, i
    assert 'aria-live="polite"' in h
    js = JS.read_text(encoding="utf-8")
    for fn in (
        "btLabToggleResultSymbol",
        "btLabSelectAllSymbols",
        "btLabClearSymbols",
        "btLabApplyResultFilter",
        "btLabSetReplayArm",
    ):
        assert fn in js, fn


def test_hourly_card_and_e22_picker_present():
    h = _html()
    for i in ("btlab-hourly", "btlab-break-hour", "btlab-break-session", "btlab-break-weekday", "btlab-hour-scan",
              "btlab-hour-tz", "btlab-hour-msg", "btlab-hours-panel", "btlab-hours"):
        assert h.count(f'id="{i}"') == 1, i
    # saatlik kart sonuç bölümünün içinde, E22 paneli yeni deney formunun içinde
    assert h.index('id="btlab-result"') < h.index('id="btlab-hourly"') < h.index('id="btlab-replay"')
    assert h.index('id="btlab-new"') < h.index('id="btlab-hours-panel"') < h.index('id="btlab-run-btn"')
    assert h.index('<script src="/static/bt_hourly.js"></script>') < h.index('<script src="/static/bt.js"></script>')
    assert "/hourly" in Path("ui/bt_hourly.js").read_text(encoding="utf-8")
