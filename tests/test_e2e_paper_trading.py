from datetime import datetime, timezone, timedelta
import pytest
import polars as pl
from src.common.types import TimeFrame, Direction, FSMState, OHLCVBar
from src.ingestion.bar_synthesizer import BarSynthesizer
from src.smc.fvg_engine import detect_fvgs
from src.smc.structure_engine import detect_swings, detect_structure_and_obs
from src.smc.cisd_trigger import detect_cisd_trigger
from src.ml.regime_hmm import MarketRegimeHMM, MarketRegime
from src.ml.news_guard import NewsGuard
from src.ml.setup_scorer import SetupScorer, SetupFeatures
from src.execution.state_machine import TradeStateMachine
from src.execution.risk_manager import RiskManager
from src.storage.db_manager import DatabaseManager


def test_full_e2e_swing_trade_execution(tmp_path):
    # Setup temporary databases
    sqlite_db = str(tmp_path / "e2e_sinyalci.db")
    duckdb_db = str(tmp_path / "e2e_analytics.duckdb")
    db = DatabaseManager(sqlite_path=sqlite_db, duckdb_path=duckdb_db)

    # Initialize Components
    fsm = TradeStateMachine(symbol="EURUSD")
    risk_mgr = RiskManager(account_balance=50000.0, risk_pct=0.01)
    news_guard = NewsGuard()
    setup_scorer = SetupScorer()

    # Step 1: Macro Bias (D1 / H4 Bullish BOS)
    fsm.on_bias_confirmed(Direction.BULLISH)
    assert fsm.state == FSMState.POI_MAPPING

    # Step 2: H1 POI Formation (Bullish FVG with CE at 1.0515)
    fsm.on_poi_mapped(poi_price=1.0515, is_extreme=True)
    assert fsm.state == FSMState.WAIT_POI_TAP

    # Step 3: Fiyat H1 POI'ye dokunur (1.0515)
    fsm.on_poi_tapped(current_price=1.0515)
    assert fsm.state == FSMState.LTF_CONFIRMATION

    # Step 4: M15 CISD Tetikleyicisi Gelir
    # Series of 3 red candles into POI, then a green candle closing above 1.0535 with protective wick at 1.0500
    fsm.on_cisd_confirmed(trigger_price=1.0540, protective_stop=1.0500)
    assert fsm.state == FSMState.AI_VALIDATION

    # Step 5: AI & Makro Kalkan Doğrulaması
    assert news_guard.is_in_blackout("EURUSD") is False
    score, prob, approved = setup_scorer.evaluate(SetupFeatures(
        htf_trend_aligned=True,
        liquidity_swept=True,
        is_displacement=True,
        has_fvg_confluence=True,
        has_smt_divergence=True,
        is_in_killzone=True
    ))
    assert approved is True
    fsm.on_ai_approved(score=score, prob=prob)
    assert fsm.state == FSMState.ORDER_DISPATCH

    # Step 6: Risk Hesabı ve Emir Gönderimi
    lot_size = risk_mgr.calculate_lot_size(
        symbol="EURUSD",
        entry_price=1.0540,
        stop_loss=1.0500,
        pip_size=0.0001,
        contract_size=100000
    )
    # 40 pips risk = $400 / lot. $500 risk budget -> 1.25 lots!
    assert lot_size == 1.25

    # TP1 (1:2.0R): Risk = 40 pips -> TP1 = 1.0540 + (2 * 40 pips) = 1.0620
    tp1_price = 1.0540 + 2 * (1.0540 - 1.0500)
    trade_id = db.record_trade(
        symbol="EURUSD",
        direction="BULLISH",
        entry_price=1.0540,
        stop_loss=1.0500,
        take_profit=tp1_price,
        lot_size=lot_size,
        fsm_state=fsm.state.value
    )
    assert trade_id > 0

    fsm.on_order_filled(fill_price=1.0540, entry_stop=1.0500, tp1=tp1_price, lot=lot_size)
    assert fsm.state == FSMState.IN_POSITION

    # Step 7: Fiyat 1:2.0R (1.0620) Seviyesine Ulaşır -> Kısmi Kâr ve Breakeven
    fsm.on_tp1_reached(current_price=1.0620)
    assert fsm.state == FSMState.RISK_FREE_SCALE
    assert fsm.current_stop_loss == 1.0540  # Breakeven active!

    # Step 8: Trade Tamamlanır ve Arşive Yazılır
    fsm.on_trade_closed(exit_price=1.0650, pnl=1250.0, reason="TP_REACHED")
    db.close_trade(trade_id=trade_id, exit_price=1.0650, pnl=1250.0, exit_reason="TP_REACHED")

    assert fsm.state == FSMState.POST_TRADE
    open_trades = db.get_open_trades()
    assert len(open_trades) == 0  # Successfully resolved and closed!
