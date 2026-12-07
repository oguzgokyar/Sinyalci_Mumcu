"""Notlar sayfası UI kabuk, stil kapsamı, navigasyon ve yetki sözleşme testleri."""
import re
import subprocess
from pathlib import Path

UI_HTML = Path("ui/index.html")
SESSION_JS = Path("ui/auth/session.js")
NOTES_CSS = Path("ui/notes/notes.css")
NOTES_STATE_JS = Path("ui/notes/notes_state.js")
NOTES_PAGE_JS = Path("ui/notes/notes_page.js")


def _html() -> str:
    return UI_HTML.read_text(encoding="utf-8")


def test_notes_nav_and_tab_shell_present_with_single_watchlist():
    html = _html()
    nav = re.search(r'<button[^>]+id="nav-notes"[^>]*>(.*?)</button>', html, re.DOTALL)
    assert nav is not None, "#nav-notes menü düğmesi bulunmalıdır."
    assert "switchTab('notes')" in nav.group(0)
    assert "Notlar" in nav.group(1)

    assert html.count('id="sidebar-watchlist"') == 1, "Tek ortak #sidebar-watchlist korunmalıdır."
    assert 'id="tab-notes"' in html, "#tab-notes sekmesi bulunmalıdır."

    main_match = re.search(r"<main[^>]*>(.*?)</main>", html, re.DOTALL)
    assert main_match is not None
    main_html = main_match.group(1)
    assert 'id="tab-notes"' in main_html, "#tab-notes <main> içinde olmalıdır."
    assert 'id="sidebar-watchlist"' not in main_html, "Watchlist <main> içine kopyalanmamalıdır."

    tab_start = main_html.index('id="tab-notes"')
    tab_notes = main_html[tab_start:]
    for elem_id in (
        "notes-workspace",
        "notes-list-panel",
        "notes-detail-panel",
        "notes-mobile-back-btn",
        "notes-search-input",
        "notes-tag-filter",
        "notes-list-items",
        "notes-pagination",
        "notes-load-more-btn",
        "notes-refresh-btn",
        "notes-new-btn",
        "notes-total-badge",
        "notes-malformed-badge",
        "notes-banner",
        "notes-empty-state",
        "notes-read-view",
        "notes-read-title",
        "notes-read-meta",
        "notes-read-tags",
        "notes-read-content",
        "notes-edit-btn",
        "notes-delete-btn",
        "notes-edit-view",
        "notes-edit-mode-label",
        "notes-title-input",
        "notes-edit-tags-chips",
        "notes-tags-input",
        "notes-tag-add-btn",
        "notes-content-input",
        "notes-edit-counters",
        "notes-save-btn",
        "notes-cancel-btn",
    ):
        assert f'id="{elem_id}"' in tab_notes, f"#{elem_id} #tab-notes içinde olmalıdır."

    assert "md:w-60" in tab_notes, "Sol başlık listesi masaüstünde ~240px (md:w-60) olmalıdır."
    assert html.count("<div") == html.count("</div>")
    assert html.count("<section") == html.count("</section>")


def test_notes_write_controls_start_hidden_to_prevent_edit_flash():
    html = _html()
    for btn_id in ("notes-new-btn", "notes-edit-btn", "notes-delete-btn"):
        m = re.search(rf'<button[^>]+id="{btn_id}"[^>]*>', html)
        assert m is not None, f"#{btn_id} bulunamadı"
        assert "hidden" in m.group(0), f"#{btn_id} ilk yüklemede hidden olmalıdır (yetki beklenirken flash önlemi)."


def test_notes_assets_exist_and_loaded_after_runtime_and_session():
    html = _html()
    assert NOTES_CSS.exists(), "ui/notes/notes.css mevcut olmalıdır."
    assert NOTES_STATE_JS.exists(), "ui/notes/notes_state.js mevcut olmalıdır."
    assert NOTES_PAGE_JS.exists(), "ui/notes/notes_page.js mevcut olmalıdır."

    assert '<link rel="stylesheet" href="/static/notes/notes.css" />' in html
    assert '<script src="/static/notes/notes_state.js"></script>' in html
    assert '<script src="/static/notes/notes_page.js"></script>' in html

    assert html.index("/static/view_runtime.js") < html.index("/static/notes/notes_state.js")
    assert html.index("/static/auth/session.js") < html.index("/static/notes/notes_state.js")
    assert html.index("/static/notes/notes_state.js") < html.index("/static/notes/notes_page.js")

    for js_file in (NOTES_STATE_JS, NOTES_PAGE_JS, SESSION_JS):
        res = subprocess.run(["node", "--check", str(js_file)], capture_output=True, text=True)
        assert res.returncode == 0, f"{js_file} sözdizimi hatası: {res.stderr}"


def test_notes_css_is_strictly_scoped_to_tab_notes():
    css = NOTES_CSS.read_text(encoding="utf-8")
    stripped = re.sub(r"/\*.*?\*/", "", css, flags=re.DOTALL)
    # @media bloklarının içindeki ve dışındaki seçicileri denetle
    without_at_headers = re.sub(r"@media[^{]+\{", "", stripped)
    rules = re.findall(r"([^{}]+)\{[^{}]*\}", without_at_headers)
    assert rules, "notes.css içinde en az bir stil kuralı olmalıdır."
    for selector_group in rules:
        for sel in selector_group.split(","):
            s = sel.strip()
            if not s:
                continue
            assert s.startswith("#tab-notes"), f"Global CSS sızıntısı yasak: '{s}'"


def test_switch_tab_and_go_to_cockpit_symbol_protect_unsaved_notes():
    html = _html()
    sw_match = re.search(r"function switchTab\(tab\)\s*\{.*?\n    \}\n", html, re.DOTALL)
    assert sw_match is not None, "switchTab bulunamadı"
    sw_body = sw_match.group(0)

    assert "'notes'" in sw_body
    assert "NotesPage.beforeLeave()" in sw_body
    assert "NotesPage.onTabActivated()" in sw_body
    assert sw_body.index("NotesPage.beforeLeave()") < sw_body.index("activeTab = tab")
    assert "return false" in sw_body

    go_match = re.search(r"function goToCockpitSymbol\(symbol\)\s*\{.*?\n    \}\n", html, re.DOTALL)
    assert go_match is not None, "goToCockpitSymbol bulunamadı"
    go_body = go_match.group(0)
    assert "switchTab('cockpit')" in go_body
    assert go_body.index("switchTab('cockpit')") < go_body.index("selectSymbol(symbol)")


def test_session_js_maps_notes_permission_and_hides_expert_write_controls():
    js = SESSION_JS.read_text(encoding="utf-8")
    assert "notes: 'notes'" in js
    assert "'notes'" in js
    for selector in (
        "#notes-new-btn",
        "#notes-edit-btn",
        "#notes-delete-btn",
        "#notes-save-btn",
        "#notes-cancel-btn",
        "#notes-tag-add-btn",
    ):
        assert selector in js, f"{selector} EXPERT_HIDE içinde olmalıdır."
    assert "=== false" in js, "wrapSwitchTab iptal edilen switchTab dönüşünü (false) korumalıdır."
