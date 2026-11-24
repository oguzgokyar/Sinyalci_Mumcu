import pytest
from src.common.types import FSMState, Direction
from src.execution.state_machine import TradeStateMachine


def test_state_machine_happy_path_lifecycle():
    fsm = TradeStateMachine(symbol="EURUSD")
    assert fsm.state == FSMState.BOOT

    # 1. Bias scan
    fsm.on_bias_confirmed(direction=Direction.BULLISH)
    assert fsm.state == FSMState.POI_MAPPING

    # 2. POI found
    fsm.on_poi_mapped(poi_price=1.0515, is_extreme=True)
    assert fsm.state == FSMState.WAIT_POI_TAP

    # 3. Price taps POI
    fsm.on_poi_tapped(current_price=1.0515)
    assert fsm.state == FSMState.LTF_CONFIRMATION

    # 4. M15 CISD trigger detected
    fsm.on_cisd_confirmed(trigger_price=1.0540, protective_stop=1.0505)
    assert fsm.state == FSMState.AI_VALIDATION

    # 5. AI validates setup
    fsm.on_ai_approved(score=10, prob=0.78)
    assert fsm.state == FSMState.ORDER_DISPATCH

    # 6. Order filled
    fsm.on_order_filled(fill_price=1.0540, entry_stop=1.0505, tp1=1.0610, lot=0.5)
    assert fsm.state == FSMState.IN_POSITION

    # 7. Price reaches 1:2.0R (1.0610) -> Partial TP + Breakeven
    fsm.on_tp1_reached(current_price=1.0610)
    assert fsm.state == FSMState.RISK_FREE_SCALE
    assert fsm.current_stop_loss >= 1.0540  # Breakeven active!

    # 8. Close runner at 72h or target
    fsm.on_trade_closed(exit_price=1.0650, pnl=750.0, reason="RUNNER_TARGET")
    assert fsm.state == FSMState.POST_TRADE
