"""E02-E07, E11 ve P2 (zaman/sıklık) deney bayrakları; varsayılanlar eski davranışı korur."""
import asyncio
from datetime import datetime, timedelta, timezone

from helpers_ap import FakeScreener, cand
from src.common.clock import SimClock
from src.common.settings_schema import ChainExperimentConfig
from src.common.types import OHLCVBar, TimeFrame
from src.execution.autopilot_engine import AutopilotEngine
from src.execution.screener_engine import score_bars
from src.storage.db_manager import DatabaseManager

UTC = timezone.utc
T_WED = datetime(2026, 11, 25, 10, 5, tzinfo=UTC)  # Çarşamba 10:05 UTC
T_FRI = datetime(2026, 11, 27, 10, 5, tzinfo=UTC)  # Cuma 10:05 UTC
T_NYO = datetime(2026, 11, 25, 13, 5, tzinfo=UTC)  # Çarşamba 13:05 UTC (12-16)


def _eng(tmp_path, now, cfg: ChainExperimentConfig):
    clock = SimClock(now)
    db = DatabaseManager(sqlite_path=str(tmp_path / "s.db"), duckdb_path=str(tmp_path / "a.duckdb"), clock=clock)
    db.set_kv("chain_experiment_config", cfg.model_dump_json())
    px = {"XAUUSD": 3600.0, "GBPUSD": 1.3100}
    eng = AutopilotEngine(db=db, screener=FakeScreener(), clock=clock,
                          price_source=lambda s: px.get(s.upper()), rollover_fn=lambda dt: False)
    eng.news_service.blocks_new_trade = lambda *a, **k: None
    return eng, db


def _bars_with_bear_disp():
    bars = []
    p = 3500.0
    for i in range(45):
        o, c = p, p + 2.0
        bars.append(OHLCVBar(symbol="XAUUSD", timeframe=TimeFrame.H1, timestamp=T_WED - timedelta(hours=50 - i),
                             open=o, high=c + 0.5, low=o - 0.5, close=c, volume=100.0))
        p = c
    bars.append(OHLCVBar(symbol="XAUUSD", timeframe=TimeFrame.H1, timestamp=T_WED - timedelta(hours=1),
                         open=3590.0, high=3590.5, low=3574.5, close=3575.0, volume=100.0))
    return bars


def test_directional_disp_and_require_ob_flags():
    bars = _bars_with_bear_disp()
    c_legacy = score_bars("XAUUSD", bars, now=T_WED, exp_cfg=None)
    c_clean = score_bars("XAUUSD", bars, now=T_WED, exp_cfg=ChainExperimentConfig(require_ob=True, directional_disp=True))
    assert "Displacement" in c_legacy.reason
    assert "Displacement" not in c_clean.reason
    assert c_clean.score < 75


def test_fvg_in_zone_and_ema_atr_max():
    bars = _bars_with_bear_disp()
    c_far = score_bars("XAUUSD", bars, now=T_WED, exp_cfg=ChainExperimentConfig(fvg_in_zone=True, ema_atr_max=0.05))
    assert "FVG" not in c_far.reason
    assert "EMA" not in c_far.reason


def test_zone_overlap_blocks_shifted_ob(tmp_path):
    cfg = ChainExperimentConfig(zone_overlap_ratio=0.5)
    eng, _ = _eng(tmp_path, T_WED, cfg)
    c1 = cand("GBPUSD", price=1.3100, atr14=0.0020, bar_time=T_WED.replace(minute=0).isoformat(),
              ob_bottom=1.3080, ob_top=1.3100, ob_created_at="2026-11-25T08:00:00+00:00")
    eng.screener.next_candidates = [c1]
    assert asyncio.run(eng.run_cycle())["trades_opened"] == 1
    eng.db.close_trade(eng.db.get_open_trades()[0]["id"], exit_price=1.3080, pnl=-200.0, exit_reason="SL_HIT")
    eng.clear_symbol_cooldown()

    c2 = cand("GBPUSD", price=1.3100, atr14=0.0020, bar_time=T_WED.replace(minute=0).isoformat(),
              ob_bottom=1.3085, ob_top=1.3105, ob_created_at="2026-11-25T09:00:00+00:00")
    eng.screener.next_candidates = [c2]
    res = asyncio.run(eng.run_cycle())
    assert res["trades_opened"] == 0 and res["blocked"][0]["reason"] == "ZONE_USED"


def test_friday_hour_and_daily_symbol_cap(tmp_path):
    eng_f, _ = _eng(tmp_path / "f", T_FRI, ChainExperimentConfig(block_friday_intraday=True))
    eng_f.screener.next_candidates = [cand("GBPUSD", price=1.3100, atr14=0.0020, bar_time=T_FRI.replace(minute=0).isoformat())]
    res_f = asyncio.run(eng_f.run_cycle())
    assert res_f["trades_opened"] == 0 and res_f["blocked"][0]["reason"] == "FRIDAY_BLOCK"

    eng_h, _ = _eng(tmp_path / "h", T_NYO, ChainExperimentConfig(block_hours_utc=[12, 13, 14, 15]))
    eng_h.screener.next_candidates = [cand("GBPUSD", price=1.3100, atr14=0.0020, bar_time=T_NYO.replace(minute=0).isoformat())]
    res_h = asyncio.run(eng_h.run_cycle())
    assert res_h["trades_opened"] == 0 and res_h["blocked"][0]["reason"] == "SESSION_HOUR"

    eng_c, _ = _eng(tmp_path / "c", T_WED, ChainExperimentConfig(max_trades_per_symbol_day=2))
    for i in range(3):
        c_i = cand("GBPUSD", price=1.3100, atr14=0.0020, bar_time=T_WED.replace(minute=0).isoformat(),
                   ob_bottom=1.30 + i * 0.01, ob_top=1.301 + i * 0.01, ob_created_at=f"2026-11-25T0{i}:00:00+00:00")
        eng_c.screener.next_candidates = [c_i]
        r = asyncio.run(eng_c.run_cycle())
        if i < 2:
            assert r["trades_opened"] == 1
            eng_c.db.close_trade(eng_c.db.get_open_trades()[0]["id"], exit_price=1.314, pnl=400.0, exit_reason="TP1_HIT")
            eng_c.clear_symbol_cooldown()
        else:
            assert r["trades_opened"] == 0 and r["blocked"][0]["reason"] == "DAILY_SYM_CAP"


def test_atr_sl_and_risk_based_lot_applied_in_cycle(tmp_path):
    cfg = ChainExperimentConfig(sl_mode="atr", sl_atr_mult=2.0, lot_mode="risk_pct")
    eng, db = _eng(tmp_path, T_WED, cfg)
    eng.screener.next_candidates = [cand("XAUUSD", price=3600.0, atr14=6.0, bar_time=T_WED.replace(minute=0).isoformat())]
    res = asyncio.run(eng.run_cycle())
    assert res["trades_opened"] == 1
    t = db.get_open_trades()[0]
    assert t["stop_loss"] == 3600.0 - 12.0  # 2 * ATR(6.0)
    assert t["lot_size"] == 0.41  # $500 / ($12 * 100) = 0.416 -> 0.41


def test_fallback_zone_key_blocks_no_ob_reentry(tmp_path):
    cfg = ChainExperimentConfig(fallback_zone_key=True)
    eng, _ = _eng(tmp_path, T_WED, cfg)
    c1 = cand("GBPUSD", price=1.3100, atr14=0.0020, bar_time=T_WED.replace(minute=0).isoformat(),
              ob_bottom=None, ob_top=None, ob_created_at=None)
    eng.screener.next_candidates = [c1]
    assert asyncio.run(eng.run_cycle())["trades_opened"] == 1
    eng.db.close_trade(eng.db.get_open_trades()[0]["id"], exit_price=1.3080, pnl=-200.0, exit_reason="SL_HIT")
    eng.clear_symbol_cooldown()

    eng.screener.next_candidates = [c1]
    res = asyncio.run(eng.run_cycle())
    assert res["trades_opened"] == 0 and res["blocked"][0]["reason"] == "ZONE_USED"


def test_backtest_runner_reads_chain_experiment_config():
    import json
    import polars as pl
    from src.backtest.market import HistoricalMarket
    from src.backtest.runner import BacktestRunner, RunConfig

    n = 120
    ts = [T_WED - timedelta(hours=3) + timedelta(minutes=i) for i in range(n)]
    p = 1.1000
    df = pl.DataFrame({
        "ts": ts, "open": [p] * n, "high": [p + 0.0001] * n, "low": [p - 0.0001] * n, "close": [p] * n,
        "volume": [1.0] * n, "spread": [0.00007] * n,
    }).with_columns(pl.col("ts").dt.cast_time_unit("ms"))
    seen = []

    def fake_scorer(sym, bars, now):
        seen.append(len(bars))
        return cand(sym, price=p, atr14=0.001, bar_time=(now.replace(minute=0)).isoformat())

    market = HistoricalMarket({"EURUSD": df})
    cfg = RunConfig(symbols=["EURUSD"], start=ts[60], end=ts[80], cadence_min=5,
                    kv={"chain_experiment_config": json.dumps({"closed_only": True, "block_friday_intraday": True})})
    runner = BacktestRunner(market, cfg, scorer=fake_scorer)
    res = runner.run()
    assert runner.exp_cfg.closed_only is True and runner.exp_cfg.block_friday_intraday is True
    assert runner.screener.closed_only is True and seen
    assert len(res.trades) == 1

