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


def _fn(h: str, start: str, end: str) -> str:
    a = h.index(start)
    return h[a:h.index(end, a)]


def test_router_script_loads_before_app_script_and_session():
    h = HTML.read_text(encoding="utf-8")
    r = h.index('<script src="/static/router.js"></script>')
    assert r < h.index("let currentSymbol =")            # ana script'ten önce (window.AppRouter hazır)
    assert r < h.index('<script src="/static/auth/session.js"></script>')
    assert h.count('<script src="/static/router.js"></script>') == 1


def test_switch_tab_reports_tab_to_router_only_on_success():
    h = HTML.read_text(encoding="utf-8")
    body = _fn(h, "    function switchTab(tab) {", "    function isTwoDecSymbol(")
    hook = "if (window.AppRouter) AppRouter.setTab(tab);"
    assert hook in body
    assert body.index("if (!window.NotesPage.beforeLeave()) return false;") < body.index(hook)
    assert body.rstrip().endswith("return true;\n    }") or body.index(hook) < body.rindex("return true;")


def test_cockpit_symbol_and_tf_changes_update_address():
    h = HTML.read_text(encoding="utf-8")
    assert "AppRouter.update({ symbol: sym })" in _fn(h, "    async function selectSymbol(sym) {", "    async function selectTimeframe(")
    assert "AppRouter.update({ tf })" in _fn(h, "    async function selectTimeframe(tf) {", "    function connectWS(")
    assert "AppRouter.setWatchlist(currentWatchlist)" in _fn(h, "    function renderSidebarWatchlist() {", "\n    }\n")


def test_start_app_gates_router_until_initial_symbol_is_known():
    h = HTML.read_text(encoding="utf-8")
    body = _fn(h, "    async function startApp() {", "    startApp();")
    gate = body.index("window.AppRouterGate = new Promise")
    init = body.index("AppRouter.initialCockpit(currentWatchlist, currentSymbol, currentTimeframe)")
    release = body.index("releaseRouter();")
    first_fetch = body.index("fetchLiveMarketData(true);")
    assert gate < body.index("await loadWatchlistCheckboxes();") < init < release < first_fetch
    # açılışta ek POST /market/symbol yok: sembol ilk GET /market/state?symbol= ile seçilir
    assert "/api/v1/market/symbol" not in body


def test_router_has_no_server_side_footprint():
    src = (ROOT / "ui" / "router.js").read_text(encoding="utf-8")
    assert "fetch(" not in src and "setInterval" not in src and "WebSocket" not in src
