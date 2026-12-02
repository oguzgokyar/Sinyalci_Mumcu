import re
from pathlib import Path

UI_INDEX_PATH = Path("ui/index.html")


def test_operations_signals_card_has_logs_tab_and_toolbar():
    content = UI_INDEX_PATH.read_text(encoding="utf-8")
    op_match = re.search(r'<div\s+id="tab-operations"[^>]*>(.*?)<div\s+id="tab-strategy"', content, re.DOTALL)
    assert op_match is not None
    op = op_match.group(1)

    for elem_id in (
        "op-sigtab-active",
        "op-sigtab-closed",
        "op-sigtab-logs",
        "op-sig-logs-count",
        "op-logs-toolbar",
        "op-logs-cat",
        "op-logs-sym",
        "op-logs-search",
        "op-signals-container",
    ):
        assert f'id="{elem_id}"' in op, f"#{elem_id} #tab-operations içinde olmalıdır"

    assert "function loadOperationLogs" in content
    assert "function showSignalTimeline" in content
    assert "audit_event" in content
    assert "d.status === 'busy'" in content


def test_settings_form_binds_all_inputs_and_shows_status_badges():
    content = UI_INDEX_PATH.read_text(encoding="utf-8")
    for elem_id in ("set-twelvedata-key", "set-finnhub-key", "set-tg-chat", "set-tg-token"):
        assert f"getElementById('{elem_id}')" in content
