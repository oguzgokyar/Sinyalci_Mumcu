# tests/test_ui_cockpit_single_view.py — Kokpit tek görünüm: Analizler alt sekmesi kaldırıldı
import re
from pathlib import Path

from fastapi.testclient import TestClient

HTML = Path("ui/index.html")
FORBIDDEN_TOKENS = (
    "cockpit_analytics",
    "activeCockpitSubtab",
    "loadCockpitAnalytics",
    "switchCockpitSubtab",
    "isCockpitAnalyticsViewingToday",
    "/cockpit/analytics",
)


def test_cockpit_has_no_analytics_subtab():
    h = HTML.read_text(encoding="utf-8")
    for token in (
        'id="cockpit-subtabs"',
        'id="ck-subtab-btn-live"',
        'id="ck-subtab-btn-analytics"',
        'id="cockpit-subtab-live"',
        'id="cockpit-subtab-analytics"',
        'id="ck-an-',
    ):
        assert token not in h, token
    # Canlı kokpit içeriği yerinde kalır
    for keep in ('id="chart-container"', 'id="cockpit-radar-card"', 'id="cockpit-chain-card"',
                 'id="cockpit-poi-card"', 'id="cockpit-logs-card"', 'id="cockpit-positions-panel"'):
        assert keep in h, keep
    assert h.count("<div") == h.count("</div>")


def test_no_reference_to_cockpit_analytics_anywhere():
    assert not Path("ui/cockpit_analytics.js").exists()
    assert not Path("src/execution/cockpit_analytics.py").exists()
    files = [p for p in Path("ui").rglob("*") if p.suffix in (".js", ".html")]
    files += [p for p in Path("src").rglob("*.py")]
    hits = []
    for p in files:
        text = p.read_text(encoding="utf-8", errors="ignore")
        for token in FORBIDDEN_TOKENS:
            if token in text:
                hits.append(f"{p}: {token}")
    assert hits == [], hits


def test_cockpit_analytics_route_removed():
    from src.api.main import app
    paths = {getattr(r, "path", "") for r in app.routes}
    assert "/api/v1/cockpit/analytics" not in paths
    with TestClient(app) as client:
        assert client.get("/api/v1/cockpit/analytics").status_code == 404


def test_switch_tab_cockpit_resize_has_no_subtab_condition():
    h = HTML.read_text(encoding="utf-8")
    m = re.search(r"function switchTab\(tab\) \{.*?\n    \}\n", h, re.DOTALL)
    assert m, "switchTab bulunamadı"
    assert "tab === 'cockpit' && chart)" in m.group(0)
