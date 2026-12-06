# tests/test_ui_strategy_page.py — Strateji sayfası: tek karar zinciri görünür, eski yapı yok
import re
from pathlib import Path

HTML = Path("ui/index.html")
JS = Path("ui/strategy.js")

NEW_IDS = ["strat-chain", "strat-chain-stages", "strat-chain-updated", "strat-symbols", "strat-funnel",
           "strat-recent", "strat-changes"]
REMOVED = ["strategy-steps-ribbon", "step-detail-card", "bt-run-btn", "bt-trades-table-body",
           "runBacktestSimulation", "/api/v1/backtest/run", "/api/v1/strategy/steps", "loadStrategySteps",
           "saveStrategySettings", "strat-acc-algo", "11 Adımlı", "Hızlı test", "CatBoost Onaylı", "/12 Skor",
           "prob-badge", "CatBoost Skorlayıcı"]


def _h():
    return HTML.read_text(encoding="utf-8")


def test_nav_label_is_only_strateji():
    assert re.search(r'id="nav-strategy"[^>]*>\s*Strateji\s*</button>', _h())


def test_new_sections_present():
    h = _h()
    for i in NEW_IDS:
        assert f'id="{i}"' in h, i


def test_old_structures_removed():
    h, j = _h(), JS.read_text(encoding="utf-8")
    for s in REMOVED:
        assert s not in h and s not in j, s


def test_script_and_tab_hook():
    h = _h()
    assert '<script src="/static/strategy.js"></script>' in h
    block = h.split("tab === 'strategy'", 1)[1][:300]
    assert "loadStrategyPipeline()" in block


def test_js_contract():
    j = JS.read_text(encoding="utf-8")
    assert "/api/v1/strategy/pipeline" in j
    for fn in ("function loadStrategyPipeline", "function updateChainBadge", "function esc"):
        assert fn in j, fn
    assert "innerHTML" in j and "esc(" in j   # sunucu metni kaçışlanmadan basılmaz


def test_cockpit_card_shows_chain_not_ai_score():
    h = _h()
    assert "Karar Zinciri" in h and 'id="score-badge"' in h and 'id="regime-badge"' in h
    assert "karara katılmaz" in h
    assert "setup_score" not in h and "setup_prob" not in h


def test_div_balance():
    h = _h()
    assert h.count("<div") == h.count("</div>")


def test_strategy_subtabs_and_guide_module():
    h = _h()
    for token in (
        'id="strategy-subtabs"',
        'id="strat-subtab-btn-summary"',
        'id="strat-subtab-btn-guide"',
        'id="strat-subtab-summary"',
        'id="strat-subtab-guide"',
        "switchStrategySubtab('summary')",
        "switchStrategySubtab('guide')",
        '<script src="/static/strategy_guide.js"></script>',
    ):
        assert token in h, token
    assert re.search(r'id="strat-subtab-btn-summary"[^>]*>\s*Özet\s*</button>', h)
    assert re.search(r'id="strat-subtab-btn-guide"[^>]*>\s*Grafik\s*</button>', h)
    assert h.index('id="strat-subtab-summary"') < h.index('id="strat-chain"') < h.index('id="strat-subtab-guide"')

    guide_js = Path("ui/strategy_guide.js")
    assert guide_js.exists(), "ui/strategy_guide.js oluşturulmalı"
    g = guide_js.read_text(encoding="utf-8")
    for fn in ("function switchStrategySubtab", "function renderStrategyGuide", "function esc", "renderBull", "renderBear"):
        assert fn in g, fn
    assert "esc(" in g
    assert "sweep_params" in g and "sweep_weights" in g and "shields" in g

    strat_js = JS.read_text(encoding="utf-8")
    assert "renderStrategyGuide" in strat_js
