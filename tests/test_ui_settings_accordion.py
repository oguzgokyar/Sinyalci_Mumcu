# tests/test_ui_settings_accordion.py
import re
from pathlib import Path

UI_INDEX_PATH = Path("ui/index.html")

REQUIRED_INPUT_IDS = [
    # Broker
    "set-broker-type",
    "set-account-mode",
    "set-server-host",
    "set-server-port",
    "set-login-id",
    "set-password",
    # Feeds
    "set-primary-feed",
    "set-twelvedata-key",
    "set-finnhub-key",
    # LLM
    "set-llm-provider",
    "set-llm-model",
    "set-llm-key",
    # Shields & Telegram
    "set-tg-token",
    "set-tg-chat",
    "set-news-before",
    "set-news-after",
]

ACCORDION_SECTIONS = [
    "acc-broker",
    "acc-feeds",
    "acc-llm",
    "acc-shields",
]


def test_ui_index_exists():
    assert UI_INDEX_PATH.exists(), "ui/index.html must exist"


def test_settings_accordion_elements_present_and_default_closed():
    content = UI_INDEX_PATH.read_text(encoding="utf-8")

    # Verify toggle function definition
    assert "function toggleSettingsAccordion" in content, (
        "toggleSettingsAccordion function must be defined in ui/index.html"
    )

    # Verify each accordion section body exists and has 'hidden' class by default
    for sec in ACCORDION_SECTIONS:
        body_id = f"{sec}-body"
        # Match id="acc-broker-body" class="... hidden ..."
        pattern = rf'id="{body_id}"[^>]*class="[^"]*\bhidden\b[^"]*"'
        match = re.search(pattern, content)
        assert match is not None, (
            f"Accordion section {body_id} must exist and have the 'hidden' class by default"
        )

        # Match chevron icon element
        icon_id = f"{sec}-chevron"
        assert f'id="{icon_id}"' in content, f"Chevron icon {icon_id} must exist"


def test_all_settings_input_ids_strictly_preserved():
    content = UI_INDEX_PATH.read_text(encoding="utf-8")
    for input_id in REQUIRED_INPUT_IDS:
        assert f'id="{input_id}"' in content, (
            f"Input ID '{input_id}' must remain preserved in ui/index.html"
        )


def test_test_target_buttons_prevent_event_propagation():
    content = UI_INDEX_PATH.read_text(encoding="utf-8")
    # Buttons calling testTarget must stop event propagation so the accordion does not toggle
    targets = ["broker", "biquote", "llm", "telegram"]
    for t in targets:
        pattern = rf'testTarget\([\'"]{t}[\'"]\)'
        assert re.search(pattern, content), f"testTarget('{t}') button must exist"
        stop_prop_pattern = rf'testTarget\([\'"]{t}[\'"]\);\s*event\.stopPropagation\(\)'
        alt_pattern = rf'event\.stopPropagation\(\);\s*testTarget\([\'"]{t}[\'"]\)'
        assert re.search(stop_prop_pattern, content) or re.search(alt_pattern, content), (
            f"testTarget('{t}') button must call event.stopPropagation() to prevent accordion toggle"
        )
