import copy
import json
import pytest


def snapshot():
    return {'chain_experiment_config': json.dumps({'strategy_core':'sweep_reversal','closed_only':True,'sl_mode':'structural','lot_mode':'risk_pct','r_min_atr':1,'r_max_atr':4.5,'entry_mode':'confirm'}),
            'paper_risk_pct':'1', 'paper_initial_balance':'50000', 'reentry_cooldown_min':'15',
            'daily_drawdown_limit_pct':'3', 'market_calendar_guard':'{}', 'circuit_breaker_config':'{}', 'signal_lifecycle_config':'{}'}


def test_frozen_patch_keeps_full_control_and_has_unique_identity():
    from src.backtest.identity import prepare_pair, validate_pair, classify_run
    a,b,meta = prepare_pair('ATR_BAND', {'r_min_atr':3.5,'r_max_atr':5}, snapshot(),
                          symbols=['EURUSD'],start='2025-01-01',end='2025-02-01',cadence_min=5)
    assert a.name == b.name and a.name.startswith('ATR_BAND-')
    assert a.frozen_kv and b.frozen_kv and a.reference_id == b.reference_id
    assert json.loads(a.kv['trade_geometry_config']) == {'sl_distance_mult':1,'tp_r_multiple':2}
    assert json.loads(b.kv['chain_experiment_config'])['strategy_core']=='sweep_reversal'
    assert json.loads(a.kv['chain_experiment_config'])['r_min_atr']==1
    validate_pair(a,b)
    assert classify_run({'spec':a.model_dump()})['compatible']
    changed=b.model_copy(deep=True); changed.kv['paper_risk_pct']='0.2'
    with pytest.raises(ValueError): validate_pair(a,changed)
    assert not classify_run({'spec':{'kv':snapshot()}})['compatible']


def test_current_reference_checks_live_policy_not_just_core(monkeypatch):
    from src.backtest import identity
    a, _, _ = identity.prepare_pair('ATR_BAND', {'r_min_atr':3.5,'r_max_atr':5}, snapshot(),
        symbols=['EURUSD'],start='2025-01-01',end='2025-02-01',cadence_min=5)
    monkeypatch.setattr(identity, 'current_reference', lambda: a.reference_id)
    assert identity.is_current_run({'spec':a.model_dump()})
    monkeypatch.setattr(identity, 'current_reference', lambda: 'other')
    assert not identity.is_current_run({'spec':a.model_dump()})


def test_invalid_missing_snapshot_noop_and_legacy_rejected():
    from src.backtest.identity import prepare_pair
    kw=dict(symbols=['EURUSD'], start='2025-01-01',end='2025-02-01',cadence_min=5)
    for code,patch,kv in [('E01',{},snapshot()),('ATR_BAND',{'r_min_atr':1,'r_max_atr':4.5},snapshot()),('ATR_BAND',{'r_min_atr':6,'r_max_atr':5},snapshot()),('ATR_BAND',{'r_min_atr':3,'r_max_atr':5},{})]:
        with pytest.raises(ValueError): prepare_pair(code,patch,kv,**kw)


def test_runtime_state_excluded_and_geometry_risk_patch():
    from src.backtest.identity import prepare_pair
    kv=snapshot(); kv['circuit_breaker_config']=json.dumps({'override_day':'2026-12-03','enabled':True})
    before=copy.deepcopy(kv)
    a,b,_=prepare_pair('E08',{'trade_geometry_config':'{"tp_r_multiple":1.75}'},kv,
        symbols=['EURUSD'],start='2025-01-01',end='2025-02-01',cadence_min=5)
    assert 'override_day' not in json.loads(a.kv['circuit_breaker_config'])
    assert json.loads(b.kv['trade_geometry_config'])['tp_r_multiple']==1.75
    assert kv==before
