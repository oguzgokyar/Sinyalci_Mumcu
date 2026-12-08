import copy
import json


def run(rid=1, **overrides):
    out = {'id': rid, 'arm': 'A', 'git_commit': 'abc', 'spec_hash': 'hash',
           'spec': {'description': 'Kontrol', 'symbols': ['XAUUSD'], 'start': '2025-01-01',
                    'end': '2025-02-01', 'cadence_min': 5, 'cost_mult': 1,
                    'kv': {'chain_experiment_config': json.dumps({'r_min_atr': 1.0, 'r_max_atr': 4.5})}},
           'extra': {'kv': {'paper_risk_pct': '1'}}}
    out.update(overrides)
    return out


def test_single_run_purpose_and_missing_description():
    from src.backtest.test_info import build_test_info
    a = run()
    snapshot = copy.deepcopy(a)
    info = build_test_info(a)
    assert info['purpose']['text'] == 'Kontrol'
    assert info['mode'] == 'run'
    assert info['arms'][0]['run_id'] == 1
    assert a == snapshot
    a['spec']['description'] = ''
    assert not build_test_info(a)['purpose']['available']


def test_frozen_nested_differences_and_shared_conditions():
    from src.backtest.test_info import build_test_info
    a, b = run(), run(2, arm='B')
    b['spec']['description'] = 'Daha geniş stop bandını denemek'
    b['spec']['kv']['chain_experiment_config'] = json.dumps({'r_max_atr': 5, 'r_min_atr': 3})
    info = build_test_info(a, b)
    diff = {d['path']: d for d in info['differences']}
    assert set(diff) == {'kv.chain_experiment_config.r_min_atr', 'kv.chain_experiment_config.r_max_atr'}
    assert diff['kv.chain_experiment_config.r_min_atr']['a'] == 1
    assert diff['kv.chain_experiment_config.r_min_atr']['b'] == 3
    assert any(d['path'] == 'cadence_min' for d in info['shared_conditions'])
    assert info['purpose']['text'] == b['spec']['description']


def test_missing_invalid_and_secret_values_are_not_exposed():
    from src.backtest.test_info import build_test_info
    a, b = run(), run(2, arm='B', git_commit='def+dirty')
    a['extra']['kv']['api_token'] = 'SECRET_A'
    b['extra']['kv']['api_token'] = 'SECRET_B'
    b['spec']['kv']['chain_experiment_config'] = '{bad SECRET_C'
    info = build_test_info(a, b)
    serialized = json.dumps(info)
    assert 'SECRET_' not in serialized
    assert any('JSON' in w for w in info['warnings'])
    assert any('Kod sürümü' in w for w in info['warnings'])
    assert any('sabitlenmemiş' in w for w in info['warnings'])
    assert any('gösterilmeyen' in w for w in info['warnings'])


def test_missing_is_not_false_and_identity_fields_are_not_variables():
    from src.backtest.test_info import build_test_info
    a, b = run(), run(2, arm='B')
    b['spec']['include_forming'] = False
    b['spec']['seed'] = 7
    info = build_test_info(a, b)
    d = next(d for d in info['differences'] if d['path'] == 'include_forming')
    assert not d['a_available'] and d['b_available'] and d['b'] is False
    assert not any(d['path'] in ('arm', 'seed', 'description') for d in info['differences'])
    assert any('Seed' in w for w in info['warnings'])
