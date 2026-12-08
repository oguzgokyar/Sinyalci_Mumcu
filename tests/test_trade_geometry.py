"""Shared live/backtest geometry; tests use only the temporary ap fixture."""
import asyncio
import json

import pytest
from pydantic import ValidationError
from helpers_ap import cand, open_trade


def test_geometry_defaults_and_validation():
    from src.common.settings_schema import TradeGeometryConfig
    assert TradeGeometryConfig().model_dump() == {'sl_distance_mult': 1.0, 'tp_r_multiple': 2.0}
    for value in (True, 0, -1, float('nan'), float('inf'), 11):
        with pytest.raises(ValidationError):
            TradeGeometryConfig(tp_r_multiple=value)
    with pytest.raises(ValidationError):
        TradeGeometryConfig(unknown=1)


def test_geometry_changes_new_signal_and_target_not_open_trade(ap):
    from src.common.settings_schema import TradeGeometryConfig
    eng, db, screener, prices = ap
    tid = open_trade(db, symbol='EURUSD')
    before = db.get_open_trades()[0].copy()
    eng.save_trade_geometry_config(TradeGeometryConfig(tp_r_multiple=1.75))
    prices['GBPUSD'] = 1.31
    screener.next_candidates = [cand()]
    asyncio.run(eng.run_cycle())
    sig = db.get_signals()[0]
    distance = abs(sig['entry_price'] - sig['stop_loss'])
    assert abs(sig['take_profit_1'] - sig['entry_price']) == pytest.approx(distance * 1.75, abs=1e-5)
    assert next(t for t in db.get_open_trades() if t['id'] == tid) == before
    summary = eng.get_operations_summary()
    assert summary.target_profit_usd == round(summary.risk_per_trade_usd * 1.75, 2)
    assert json.loads(db.get_kv('trade_geometry_config'))['tp_r_multiple'] == 1.75


def test_geometry_save_invalidates_pending_signals(ap):
    from src.common.settings_schema import TradeGeometryConfig
    eng, db, screener, prices = ap
    sid = db.record_signal(symbol='GBPUSD', direction='BUY', entry_price=1.31,
                           stop_loss=1.308, take_profit_1=1.314, take_profit_2=1.318,
                           score=80, reason='test', signal_uid='#OLD')
    eng.save_trade_geometry_config(TradeGeometryConfig(tp_r_multiple=1.75))
    assert db.get_signal(sid)['status'] == 'CANCELLED'
    assert db.get_signal(sid)['invalidation_reason'] == 'CONFIG_CHANGED'


@pytest.mark.parametrize('direction', ['BUY', 'SELL'])
def test_scaled_geometry_and_risk_lot(ap, direction):
    from src.common.settings_schema import ChainExperimentConfig, TradeGeometryConfig
    eng, db, screener, prices = ap
    eng.exp_cfg = ChainExperimentConfig(sl_mode='atr', sl_atr_mult=2, lot_mode='risk_pct')
    eng.save_trade_geometry_config(TradeGeometryConfig(sl_distance_mult=1.5, tp_r_multiple=3))
    eng.risk_pct = 0.5
    prices['GBPUSD'] = 1.31
    screener.next_candidates = [cand(setup=direction, atr14=0.001)]
    asyncio.run(eng.run_cycle())
    trade = db.get_open_trades()[0]
    assert abs(trade['entry_price'] - trade['stop_loss']) == pytest.approx(0.003)
    assert abs(trade['entry_price'] - trade['take_profit']) == pytest.approx(0.009)
    from src.execution import decision_chain as chain
    assert trade['lot_size'] == chain.risk_based_lot('GBPUSD', direction, 1.31, trade['stop_loss'], eng.initial_balance, 0.5)


def test_save_failure_keeps_runtime_and_pending_signals(ap, monkeypatch):
    from src.common.settings_schema import TradeGeometryConfig
    eng, db, _, _ = ap
    def fail(value):
        raise OSError('disk failure')
    monkeypatch.setattr(db, 'save_trade_geometry', fail)
    with pytest.raises(OSError):
        eng.save_trade_geometry_config(TradeGeometryConfig(tp_r_multiple=1.75))
    assert eng.geometry_cfg.tp_r_multiple == 2


def test_corrupt_geometry_blocks_new_entries(ap):
    eng, db, screener, prices = ap
    db.set_kv('trade_geometry_config', '{"tp_r_multiple":0}')
    eng._load_config()
    assert eng.entry_shield_block('GBPUSD', eng.clock.now())[0] == 'CONFIG_INVALID'


def test_geometry_api_readback_and_invalid_payload(ap, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from src.api import routes
    eng, db, _, _ = ap
    monkeypatch.setattr(routes, 'autopilot_engine', eng)
    app = FastAPI()
    app.include_router(routes.router)
    with TestClient(app) as client:
        url = '/api/v1/operations/trade-geometry'
        assert client.get(url).json()['config']['tp_r_multiple'] == 2
        assert client.put(url, json={'sl_distance_mult': 1, 'tp_r_multiple': 1.75}).status_code == 200
        assert client.get(url).json()['config']['tp_r_multiple'] == 1.75
        assert client.put(url, json={'tp_r_multiple': True}).status_code == 422
        assert client.get(url).json()['config']['tp_r_multiple'] == 1.75


def test_wallet_risk_rejects_invalid_without_change(ap, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from src.api import routes
    eng, db, _, _ = ap
    monkeypatch.setattr(routes, 'autopilot_engine', eng)
    monkeypatch.setattr(routes, 'db', db)
    app = FastAPI()
    app.include_router(routes.router)
    with TestClient(app) as client:
        for value in (0, 3, True):
            assert client.post('/api/v1/operations/wallet/config', json={'risk_pct': value}).status_code == 422
        assert eng.risk_pct == 1


def test_cli_spec_rejects_invalid_geometry_and_risk():
    from src.backtest.spec import RunSpec
    for kv in ({'trade_geometry_config': '{"tp_r_multiple":0}'}, {'paper_risk_pct':'nan'}):
        with pytest.raises(ValidationError):
            RunSpec(name='TEST', kv=kv)

