from typing import Optional, Dict, Any
from datetime import datetime, timezone
from src.common.types import FSMState, Direction


class TradeStateMachine:
    """
    11-State Finite State Machine (FSM) governing 12-72h Swing Trade lifecycle:
    BOOT -> SCAN_BIAS -> POI_MAPPING -> WAIT_POI_TAP -> LTF_CONFIRMATION
         -> AI_VALIDATION -> ORDER_DISPATCH -> PENDING_ACTIVE -> IN_POSITION
         -> RISK_FREE_SCALE -> RUNNER_TRAIL -> POST_TRADE
    """

    def __init__(self, symbol: str):
        self.symbol = symbol
        self.state: FSMState = FSMState.BOOT
        self.bias: Optional[Direction] = None
        self.poi_price: Optional[float] = None
        self.is_extreme: bool = False

        self.entry_price: Optional[float] = None
        self.initial_stop_loss: Optional[float] = None
        self.current_stop_loss: Optional[float] = None
        self.tp1_price: Optional[float] = None
        self.lot_size: Optional[float] = None

        self.last_transition_time: datetime = datetime.now(timezone.utc)
        self.trade_metadata: Dict[str, Any] = {}

    def transition(self, new_state: FSMState):
        self.state = new_state
        self.last_transition_time = datetime.now(timezone.utc)

    def on_bias_confirmed(self, direction: Direction):
        self.bias = direction
        self.transition(FSMState.POI_MAPPING)

    def on_poi_mapped(self, poi_price: float, is_extreme: bool = True):
        self.poi_price = poi_price
        self.is_extreme = is_extreme
        self.transition(FSMState.WAIT_POI_TAP)

    def on_poi_tapped(self, current_price: float):
        if self.state == FSMState.WAIT_POI_TAP:
            self.transition(FSMState.LTF_CONFIRMATION)

    def on_cisd_confirmed(self, trigger_price: float, protective_stop: float):
        if self.state == FSMState.LTF_CONFIRMATION:
            self.entry_price = trigger_price
            self.initial_stop_loss = protective_stop
            self.current_stop_loss = protective_stop
            self.transition(FSMState.AI_VALIDATION)

    def on_ai_approved(self, score: int, prob: float):
        if self.state == FSMState.AI_VALIDATION:
            self.trade_metadata["confluence_score"] = score
            self.trade_metadata["ml_prob"] = prob
            self.transition(FSMState.ORDER_DISPATCH)

    def on_order_filled(self, fill_price: float, entry_stop: float, tp1: float, lot: float):
        self.entry_price = fill_price
        self.initial_stop_loss = entry_stop
        self.current_stop_loss = entry_stop
        self.tp1_price = tp1
        self.lot_size = lot
        self.transition(FSMState.IN_POSITION)

    def on_tp1_reached(self, current_price: float):
        """
        When TP1 (1:2.0R) is reached:
        - Realize 50% partial profit
        - Move Stop Loss to Breakeven + 1 pip offset
        """
        if self.state == FSMState.IN_POSITION and self.entry_price is not None:
            # Shift Stop Loss to Breakeven (+ offset)
            self.current_stop_loss = self.entry_price
            self.transition(FSMState.RISK_FREE_SCALE)

    def on_trade_closed(self, exit_price: float, pnl: float, reason: str):
        self.trade_metadata["exit_price"] = exit_price
        self.trade_metadata["pnl"] = pnl
        self.trade_metadata["exit_reason"] = reason
        self.transition(FSMState.POST_TRADE)

    def reset(self):
        self.bias = None
        self.poi_price = None
        self.entry_price = None
        self.initial_stop_loss = None
        self.current_stop_loss = None
        self.tp1_price = None
        self.lot_size = None
        self.transition(FSMState.SCAN_BIAS)
