"""Risk bazlı lot (calculate_trade_metrics tek kaynağı), ATR SL ve bölge örtüşme yardımcıları."""
from src.common.settings_schema import ChainExperimentConfig
from src.execution import decision_chain as chain


def test_experiment_config_defaults_preserve_live():
    cfg = ChainExperimentConfig()
    assert cfg.strategy_core == "legacy"
    assert cfg.sl_mode == "fixed" and cfg.lot_mode == "fixed"
    assert cfg.require_ob is False and cfg.directional_disp is False and cfg.fvg_in_zone is False
    assert cfg.ema_atr_max is None and cfg.zone_overlap_ratio == 0.0
    assert cfg.block_friday_intraday is False and cfg.block_hours_utc == [] and cfg.max_trades_per_symbol_day is None


def test_risk_based_lot_matches_calculate_trade_metrics():
    assert chain.risk_based_lot("GBPUSD", "BUY", 1.3100, 1.3050, 50000.0, 1.0) == 1.00
    assert chain.risk_based_lot("XAUUSD", "BUY", 3600.0, 3588.0, 50000.0, 1.0) == 0.41
    assert chain.risk_based_lot("NAS100", "BUY", 26000.0, 25940.0, 50000.0, 1.0) == 8.33
    assert chain.risk_based_lot("USDJPY", "SELL", 150.0, 150.75, 50000.0, 1.0) == 1.00
    assert chain.risk_based_lot("GBPUSD", "BUY", 1.3100, 1.3100, 50000.0, 1.0) == 0.01


def test_atr_sl_distance_with_floor():
    assert chain.atr_sl_distance("XAUUSD", atr14=15.0, mult=2.0) == 30.0
    assert chain.atr_sl_distance("XAUUSD", atr14=0.0, mult=2.0) == 6.0


def test_zones_overlap_ratio():
    assert chain.zones_overlap((1.3000, 1.3010), (1.3003, 1.3012)) >= 0.50
    assert chain.zones_overlap((1.3000, 1.3010), (1.3020, 1.3030)) == 0.0
