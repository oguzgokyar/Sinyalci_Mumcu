"""Sinyaller sayfası modüler UI sözleşme ve DOM izolasyon testleri."""
import re
from pathlib import Path

UI_HTML = Path("ui/index.html")
SIGNALS_DIR = Path("ui/signals")

SIGNAL_MODULES = [
    "signals_state.js",
    "signals_chart_overlays.js",
    "signals_event_context.js",
    "signals_sidebar.js",
    "signals_bt_panel.js",
    "signals_chart.js",
    "signals_inspector.js",
    "signals_page.js",
]


def test_modular_signal_scripts_exist_and_loaded():
    html = UI_HTML.read_text(encoding="utf-8")
    for mod in SIGNAL_MODULES:
        assert (SIGNALS_DIR / mod).exists(), f"ui/signals/{mod} dosyası bulunmalıdır"
        assert f'<script src="/static/signals/{mod}"></script>' in html


def test_operations_renamed_and_signals_tab_isolated():
    html = UI_HTML.read_text(encoding="utf-8")
    nav_op = re.search(r'<button\s+id="nav-operations"[^>]*>(.*?)</button>', html, re.DOTALL)
    assert nav_op is not None
    assert "İşlemler" in nav_op.group(1)
    assert "İşlemler & Sinyaller" not in nav_op.group(1)

    nav_sig = re.search(r'<button\s+id="nav-signals"[^>]*>(.*?)</button>', html, re.DOTALL)
    assert nav_sig is not None
    assert "Sinyaller" in nav_sig.group(1)
    assert 'id="nav-signals-badge"' in nav_sig.group(1)

    for elem_id in (
        "tab-signals",
        "sig-sidebar",
        "sig-tab-live",
        "sig-tab-history",
        "sig-tab-bt",
        "sig-bt-controls",
        "sig-bt-run-select",
        "sig-bt-outcome-filter",
        "sig-bt-sort",
        "sig-bt-run-summary",
        "sig-sym-filter",
        "sig-hist-filter",
        "sig-list-container",
        "sig-workspace",
        "sig-chart-container",
        "sig-layer-structure",
        "sig-layer-fvg",
        "sig-layer-rr",
        "sig-layer-tp2",
        "sig-layer-liquidity",
        "sig-layer-news",
        "sig-layer-sessions",
        "sig-bt-context-bar",
        "sig-structure-card",
        "sig-metrics-card",
    ):
        assert f'id="{elem_id}"' in html, f"#{elem_id} eksik"

    assert html.count("<div") == html.count("</div>")


def test_setup_focus_toggle_wired():
    """R3: kurulum odağı düğmesi var, varsayılan açık ve grafiğe bağlı."""
    html = UI_HTML.read_text(encoding="utf-8")
    btn = re.search(r'<button id="sig-layer-focus"[^>]*>(.*?)</button>', html, re.DOTALL)
    assert btn is not None, "#sig-layer-focus eksik"
    assert "SignalsPage.toggleLayer('focus')" in btn.group(0)
    assert "Odak" in btn.group(1)
    state = (SIGNALS_DIR / "signals_state.js").read_text(encoding="utf-8")
    assert re.search(r"focus:\s*true", state)
    chart = (SIGNALS_DIR / "signals_chart.js").read_text(encoding="utf-8")
    assert "setVisibleLogicalRange" in chart and "focusRange" in chart
