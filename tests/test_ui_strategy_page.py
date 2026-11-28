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
