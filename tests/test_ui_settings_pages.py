# tests/test_ui_settings_pages.py — Ayarlar: sol menü + Sistem / Kullanıcı / Admin alt sayfaları
import re
import subprocess
from pathlib import Path

HTML = Path("ui/index.html")
SHELL = Path("ui/settings/settings_shell.js")


def _h():
    return HTML.read_text(encoding="utf-8")


def _section(h, page):
    m = re.search(rf'<section id="settings-page-{page}"(.*?)</section><!-- /#settings-page-{page} -->', h, re.DOTALL)
    assert m, f"#settings-page-{page} eksik"
    return m.group(0)


def test_settings_nav_has_four_pages_in_order():
    h = _h()
    nav = re.search(r'<nav id="settings-nav".*?</nav>', h, re.DOTALL)
    assert nav, "#settings-nav eksik"
    ids = re.findall(r'id="settings-nav-(\w+)"', nav.group(0))
    assert ids == ["strategy", "system", "user", "admin"]
    labels = re.findall(r"<span>(Strateji|Sistem|Kullanıcı|Admin)</span>", nav.group(0))
    assert labels == ["Strateji", "Sistem", "Kullanıcı", "Admin"]
    for p in ids:
        assert f"switchSettingsPage('{p}')" in nav.group(0)


def test_system_page_contains_all_accordions_and_save():
    sys_html = _section(_h(), "system")
    for acc in ("acc-broker", "acc-feeds", "acc-llm", "acc-shields", "acc-chart"):
        assert f'id="{acc}-body"' in sys_html, acc
    assert "saveAllSettings()" in sys_html
    assert "toggleAllSettingsAccordions(true)" in sys_html


def test_default_page_is_strategy_and_others_hidden():
    h = _h()
    assert not re.search(r'<section id="settings-page-strategy"[^>]*class="[^"]*\bhidden\b', h)
    for p in ("system", "user", "admin"):
        assert re.search(rf'<section id="settings-page-{p}"[^>]*class="[^"]*\bhidden\b', h), p
    assert re.search(r'id="settings-nav-strategy"[^>]*aria-current="page"[^>]*bg-blue-600', h)
    assert not re.search(r'id="settings-nav-system"[^>]*aria-current="page"', h)


def test_settings_layout_responsive():
    h = _h()
    tab = h[h.index('<div id="tab-settings"'):h.index('<section id="settings-page-system"')]
    assert "flex flex-col md:flex-row" in tab
    assert 'id="settings-content" class="flex-1 min-w-0' in tab
    assert "flex flex-row md:flex-col" in tab and "overflow-x-auto" in tab
    assert h.count("<div") == h.count("</div>")
    assert h.count("<section") == h.count("</section>")


def test_unwired_fields_labeled_on_system_page():
    sys_html = _section(_h(), "system")
    for k in ("broker", "feeds", "llm", "telegram"):
        assert f'data-unwired="{k}"' in sys_html, k
    assert 'data-wired="news-blackout"' not in sys_html


def test_news_blackout_on_strategy_page_telegram_on_system():
    h = _h()
    strat, sys_html = _section(h, "strategy"), _section(h, "system")
    assert 'data-wired="news-blackout"' in strat and "saveNewsBlackout()" in strat
    for fid in ("set-news-before", "set-news-after"):
        assert f'id="{fid}"' in strat and f'id="{fid}"' not in sys_html
        lbl = re.search(rf'<label[^>]*>([^<]*)</label>\s*<input[^>]*id="{fid}"', strat)
        assert lbl and "bağlı değil" not in lbl.group(1)
    assert 'id="set-tg-token"' in sys_html and 'id="set-tg-chat"' in sys_html


def test_shell_script_wired_and_settings_tab_uses_it():
    h = _h()
    assert '<script src="/static/settings/settings_shell.js"></script>' in h
    m = re.search(r"function switchTab\(tab\) \{.*?\n    \}\n", h, re.DOTALL)
    assert m is not None, "switchTab bulunamadı"
    assert "onSettingsTabActivated()" in m.group(0)
    # Ayarlar da diğer sekmelerle aynı yerleşimi kullanır: sağ kenar çubuğu hiçbir sekmede gizlenmez
    assert "sidebar-watchlist" not in m.group(0)


def test_shell_js_syntax():
    r = subprocess.run(["node", "--check", str(SHELL)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


def test_account_pages_are_wired_and_placeholders_removed():
    html = _h()
    assert 'id="settings-user-root"' in html and 'id="settings-admin-root"' in html
    assert "settings-user-placeholder" not in html and "settings-admin-placeholder" not in html
    assert html.index('/static/settings/settings_shell.js') < html.index('/static/auth/session.js') \
        < html.index('/static/settings/account_pages.js')
    shell = SHELL.read_text(encoding="utf-8")
    assert "loadSettingsUserPage" in shell and "loadSettingsAdminPage" in shell and "SETTINGS_ALLOWED_PAGES" in shell


def test_expert_ui_hides_every_write_control():
    """Sunucu zaten 403 döner; arayüzde de uzmana yazma düğmesi gösterilmez."""
    js = Path("ui/auth/session.js").read_text(encoding="utf-8")
    for fn in ("askPanicClose", "togglePause", "toggleOpAutopilot", "triggerOpScanNow", "saveWalletConfig",
               "resetWalletBalance", "saveSignalLifecycleSettings", "saveChartDisplayConfig", "saveCircuitConfig",
               "addNewWatchlistSymbol", "removeWatchlistSymbol", "executeSignalManually", "dismissSignal",
               "closeSinglePosition", "SignalsPage.executeSelected", "SignalsPage.dismissSelected",
               "SignalsPage.closeTrade", "btLabSubmit", "btLabHoldout", "btLabBaseRun", "btLabToggleFlag",
               "saveNewsBlackout"):
        assert f'[onclick^="{fn}"]' in js, fn
    assert "#settings-nav-admin" in js and "#settings-nav-system" in js and "#settings-nav-strategy" in js
    assert "#strat-settings-link" in js


def test_symbol_switch_does_not_post_for_expert():
    html = _h()
    i = html.index("    async function selectSymbol(sym) {")
    body = html[i:html.index("    async function selectTimeframe(", i)]
    assert "SinyalciSession.isAdmin()" in body and "/api/v1/market/symbol" in body



def test_nav_label_is_ayarlar():
    assert re.search(r'id="nav-settings"[^>]*>\s*Ayarlar\s*</button>', _h())


STRAT_ACC_ORDER = ("strat-acc-wallet", "strat-acc-circuit", "strat-acc-lifecycle", "strat-acc-watchlist",
                   "strat-acc-mcal", "strat-acc-news")


def test_strategy_settings_page_holds_chain_accordions_in_order():
    from test_ui_strategy_accordion import REQUIRED_STRATEGY_IDS
    sec = _section(_h(), "strategy")
    pos = [sec.index(f'id="{a}-body"') for a in STRAT_ACC_ORDER]
    assert pos == sorted(pos)
    for i in REQUIRED_STRATEGY_IDS:
        assert f'id="{i}"' in sec, i
    assert 'id="strat-core-card"' in sec and "toggleAllStrategyAccordions(true)" in sec
    for n, title in enumerate(("Sanal Kasa", "Devre Kesici & Günlük Limit", "Sinyal Yaşam Döngüsü",
                               "Radar & Otopilot Pariteleri", "Piyasa Takvimi Kalkanı", "Haber Kalkanı"), 1):
        assert f">{n}. {title}" in sec, title


def test_strategy_tab_has_no_settings_accordions():
    h = _h()
    tab = h[h.index('<div id="tab-strategy"'):h.index('<div id="tab-settings"')]
    for bad in ("strat-acc-", "saveWalletConfig", "Zincir Ayarları", "chart-candle-count"):
        assert bad not in tab, bad
    assert 'id="strat-settings-link"' in tab and "goToStrategySettings()" in tab
    assert "&amp; ayarlar" not in tab
    sw = re.search(r"function switchTab\(tab\) \{.*?\n    \}\n", h, re.DOTALL).group(0)
    strat_branch = sw.split("tab === 'strategy'", 1)[1].split("} else if", 1)[0]
    for fn in ("loadMarketCalendar", "loadWatchlistCheckboxes", "loadSignalLifecycleSettings", "loadChartDisplayConfig"):
        assert fn not in strat_branch, fn


def test_strategy_settings_module_wired():
    h = _h()
    assert '<script src="/static/settings/strategy_settings.js"></script>' in h
    assert h.index('/static/settings/account_pages.js') < h.index('/static/settings/strategy_settings.js')
    r = subprocess.run(["node", "--check", "ui/settings/strategy_settings.js"], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
