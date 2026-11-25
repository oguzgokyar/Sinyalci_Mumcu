"""SL/TP çıkış kararı saf fonksiyonu testleri."""
import pytest
from src.execution.autopilot_engine import evaluate_exit


@pytest.mark.parametrize("direction,sl,tp,price,fsm,expected", [
    # BUY
    ("BUY", 1.0980, 1.1040, 1.1000, "IN_POSITION", None),
    ("BUY", 1.0980, 1.1040, 1.1040, "IN_POSITION", ("TP1_HIT", 1.1040)),
    ("BUY", 1.0980, 1.1040, 1.1055, "IN_POSITION", ("TP1_HIT", 1.1040)),   # seviyeden dolar
    ("BUY", 1.0980, 1.1040, 1.0975, "IN_POSITION", ("SL_HIT", 1.0975)),    # SL anlık fiyattan
    ("BUY", 1.1001, 1.1040, 1.1000, "RISK_FREE", ("BE_EXIT", 1.1000)),     # eski kayıt
    # SELL
    ("SELL", 1.1020, 1.0960, 1.1000, "IN_POSITION", None),
    ("SELL", 1.1020, 1.0960, 1.0960, "IN_POSITION", ("TP1_HIT", 1.0960)),
    ("SELL", 1.1020, 1.0960, 1.0945, "IN_POSITION", ("TP1_HIT", 1.0960)),
    ("SELL", 1.1020, 1.0960, 1.1025, "IN_POSITION", ("SL_HIT", 1.1025)),
    ("SELL", 1.0999, 1.0960, 1.1000, "RISK_FREE", ("BE_EXIT", 1.1000)),
])
def test_evaluate_exit(direction, sl, tp, price, fsm, expected):
    assert evaluate_exit(direction, sl, tp, price, fsm) == expected


def test_bullish_alias_treated_as_buy():
    assert evaluate_exit("BULLISH", 1.0, 2.0, 2.5, "IN_POSITION") == ("TP1_HIT", 2.0)
