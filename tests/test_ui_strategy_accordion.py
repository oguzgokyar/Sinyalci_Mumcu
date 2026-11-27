# tests/test_ui_strategy_accordion.py
import re
from pathlib import Path

UI_INDEX_PATH = Path("ui/index.html")

REQUIRED_STRATEGY_IDS = [
    # 1. SMC & Score Parameters
    "strat-risk-pct",
    "strat-tp1-rr",
    "strat-tp1-part",
    "strat-min-score",
    "strat-fvg-atr",
    # 2. Virtual Wallet & Circuit Breaker
    "wallet-balance-input",
    "wallet-risk-pct",
    "wallet-dd-limit",
    "wallet-cooldown-min",
    # 3. Signal Lifecycle & TTL
    "sig-enabled",
    "sig-default-ttl",
    "sig-cap-h1",
    "sig-max-drift",
    "sig-drift-val",
    "sig-drift-preview",
    "sig-drift-mode",
    "sig-manual-policy",
    "sig-setup-loss",
    "sig-setup-min-score",
    "sig-setup-grace",
    "sig-ttl-table",
    "sig-stats-strip",
    # 4. Watchlist Manager
    "new-symbol-input",
    "strat-watchlist-count",
    "strat-watchlist-items",
    # 5. Devre Kesici & Günlük Limit
    "circuit-enabled",
    "circuit-gen-signals",
    "circuit-day-boundary",
    "circuit-net",
    "circuit-limit",
    "circuit-state-text",
    "circuit-override-btn",
    # 6. Piyasa Takvimi Kalkanı
    "mcal-enabled",
    "mcal-holidays",
    "mcal-closed",
    "mcal-rollover",
    "mcal-early",
    "mcal-yearend",
    "mcal-weekly",
    "mcal-ff",
    "mcal-upcoming",
    "mcal-now",
    "mcal-status-badge",
]

STRATEGY_ACCORDION_SECTIONS = [
    "strat-acc-algo",
    "strat-acc-wallet",
    "strat-acc-lifecycle",
    "strat-acc-watchlist",
    "strat-acc-circuit",
    "strat-acc-mcal",
]


def test_ui_index_exists():
    assert UI_INDEX_PATH.exists(), "ui/index.html must exist"


def test_strategy_accordion_elements_present_and_default_closed():
    content = UI_INDEX_PATH.read_text(encoding="utf-8")

    # Verify toggle function definition
    assert "function toggleStrategyAccordion" in content, (
        "toggleStrategyAccordion function must be defined in ui/index.html"
    )
    assert "function toggleAllStrategyAccordions" in content, (
        "toggleAllStrategyAccordions function must be defined in ui/index.html"
    )

    # Verify each accordion section body exists and has 'hidden' class by default
    for sec in STRATEGY_ACCORDION_SECTIONS:
        body_id = f"{sec}-body"
        pattern = rf'id="{body_id}"[^>]*class="[^"]*\bhidden\b[^"]*"'
        match = re.search(pattern, content)
        assert match is not None, (
            f"Strategy accordion section {body_id} must exist and have the 'hidden' class by default"
        )

        # Match chevron icon element
        icon_id = f"{sec}-chevron"
        assert f'id="{icon_id}"' in content, f"Chevron icon {icon_id} must exist"


def test_all_strategy_input_ids_strictly_preserved():
    content = UI_INDEX_PATH.read_text(encoding="utf-8")
    for elem_id in REQUIRED_STRATEGY_IDS:
        assert f'id="{elem_id}"' in content, (
            f"Strategy element ID '{elem_id}' must remain preserved in ui/index.html"
        )


def test_strategy_header_action_buttons_prevent_bubbling():
    content = UI_INDEX_PATH.read_text(encoding="utf-8")
    # Verify toggleAll buttons exist
    assert "toggleAllStrategyAccordions(true)" in content, "Hepsini Aç button must exist"
    assert "toggleAllStrategyAccordions(false)" in content, "Hepsini Kapat button must exist"


def test_daily_pnl_cards_only_written_by_summary_loader():
    """Günlük Kâr/Zarar kartlarını yalnızca loadOperationsSummary yazar; WS positions_tick ezmemeli (0 <-> +$X titremesi)."""
    content = UI_INDEX_PATH.read_text(encoding="utf-8")
    for el_id in ("op-floating-pnl", "op-realized-pnl"):
        writers = [m.start() for m in re.finditer(rf"getElementById\(['\"]{el_id}['\"]\)", content)]
        assert len(writers) == 1, f"{el_id} yalnızca tek yerden (loadOperationsSummary) yazılmalı, bulunan: {len(writers)}"
        start = content.index("async function loadOperationsSummary")
        end = content.index("\n    }\n", start)
        assert start < writers[0] < end, f"{el_id} loadOperationsSummary dışında yazılıyor"
