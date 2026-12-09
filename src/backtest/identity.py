"""Frozen current-strategy references and allowlisted candidate patches."""
import hashlib
import json
import math
import uuid
from functools import lru_cache
from pathlib import Path

VERSION = 1
ROOT = Path(__file__).resolve().parents[2]
SOURCES = ('src/smc/sweep_reversal.py', 'src/execution/screener_engine.py',
           'src/execution/autopilot_engine.py', 'src/execution/decision_chain.py',
           'src/execution/signal_lifecycle.py', 'src/common/settings_schema.py',
           'src/common/market_calendar.py', 'src/common/circuit_breaker.py',
           'src/backtest/runner.py', 'src/backtest/pipeline.py', 'src/backtest/spec.py',
           'src/backtest/eval/baselines.py', 'src/backtest/identity.py', 'src/backtest/catalog.py')
REQUIRED = ('chain_experiment_config', 'paper_risk_pct', 'paper_initial_balance',
            'reentry_cooldown_min', 'daily_drawdown_limit_pct', 'market_calendar_guard',
            'circuit_breaker_config', 'signal_lifecycle_config')


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False)


def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


@lru_cache(maxsize=8)
def _source_digest(stamps):
    return digest([(p, hashlib.sha256((ROOT / p).read_bytes()).hexdigest()) for p, _, _ in stamps])


def behavior_digest():
    paths = [p for p in SOURCES if (ROOT / p).is_file()]
    return _source_digest(tuple((p, (ROOT / p).stat().st_mtime_ns, (ROOT / p).stat().st_size) for p in paths))


def normalize_snapshot(kv):
    from src.common.settings_schema import (ChainExperimentConfig, TradeGeometryConfig,
                                            MarketCalendarGuardConfig, CircuitBreakerConfig,
                                            SignalLifecycleConfig)
    missing = set(REQUIRED) - set(kv)
    if missing:
        raise ValueError('Eksik canlı referans: ' + ', '.join(sorted(missing)))
    out = {k: str(kv[k]) for k in REQUIRED}
    chain = ChainExperimentConfig.model_validate_json(out['chain_experiment_config'])
    if chain.strategy_core != 'sweep_reversal' or not chain.closed_only:
        raise ValueError('Yalnız güncel Sweep+CHoCH kapalı mum stratejisi desteklenir')
    out['chain_experiment_config'] = chain.model_dump_json()
    for key, model in [('market_calendar_guard', MarketCalendarGuardConfig),
                       ('circuit_breaker_config', CircuitBreakerConfig),
                       ('signal_lifecycle_config', SignalLifecycleConfig)]:
        data = model.model_validate_json(out[key]).model_dump()
        if key == 'circuit_breaker_config':
            data.pop('override_day', None)
        out[key] = canonical(data)
    out['trade_geometry_config'] = TradeGeometryConfig.model_validate_json(kv.get('trade_geometry_config', '{}')).model_dump_json()
    for key in ('paper_risk_pct','paper_initial_balance','reentry_cooldown_min','daily_drawdown_limit_pct'):
        value = float(out[key])
        if not math.isfinite(value) or value <= 0:
            raise ValueError('Geçersiz referans: ' + key)
        out[key] = str(value)
    return out


def patch_snapshot(base, candidate, patch):
    from src.common.settings_schema import ChainExperimentConfig, TradeGeometryConfig, WalletConfigUpdate
    out = dict(base)
    if candidate == 'ATR_BAND':
        if not patch or set(patch) - {'r_min_atr','r_max_atr'}:
            raise ValueError('ATR alt/üst sınırı gerekli')
        data = json.loads(base['chain_experiment_config'])
        for k,v in patch.items():
            if isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) or v <= 0:
                raise ValueError('ATR sınırı pozitif sonlu sayı olmalı')
            data[k]=v
        if data['r_min_atr'] >= data['r_max_atr']:
            raise ValueError('ATR alt sınırı üst sınırdan küçük olmalı')
        out['chain_experiment_config']=ChainExperimentConfig(**data).model_dump_json()
    elif candidate == 'ENTRY_MODE':
        if set(patch) != {'entry_mode'} or patch['entry_mode'] not in ('confirm','retest'):
            raise ValueError('Giriş confirm/retest olmalı')
        data=json.loads(base['chain_experiment_config']); data.update(patch)
        out['chain_experiment_config']=ChainExperimentConfig(**data).model_dump_json()
    elif candidate == 'COOLDOWN':
        if set(patch) != {'reentry_cooldown_min'}:
            raise ValueError('Bekleme süresi gerekli')
        WalletConfigUpdate(reentry_cooldown_min=patch['reentry_cooldown_min'])
        out['reentry_cooldown_min']=str(float(patch['reentry_cooldown_min']))
    elif candidate == 'E08':
        if not patch or set(patch)-{'trade_geometry_config','paper_risk_pct'}:
            raise ValueError('Yalnız SL/TP ve risk farkı desteklenir')
        if 'trade_geometry_config' in patch:
            diff=patch['trade_geometry_config']
            if isinstance(diff,str): diff=json.loads(diff)
            if not isinstance(diff,dict): raise ValueError('Geometri nesnesi gerekli')
            data={**json.loads(base['trade_geometry_config']),**diff}
            out['trade_geometry_config']=TradeGeometryConfig(**data).model_dump_json()
        if 'paper_risk_pct' in patch:
            risk=float(patch['paper_risk_pct']); WalletConfigUpdate(risk_pct=risk)
            out['paper_risk_pct']=str(risk)
    elif candidate != 'CONTROL' or patch:
        raise ValueError('Bu aday güncel strateji için desteklenmiyor')
    if candidate != 'CONTROL' and out == base:
        raise ValueError('B kolu A ile aynı; etkin değişiklik yok')
    return out


def reference_id(kv, source):
    return digest({'version':VERSION,'source':source,'kv':kv})


def prepare_pair(candidate, patch, kv, **common):
    from src.backtest.spec import RunSpec
    base=normalize_snapshot(kv); source=behavior_digest(); ref=reference_id(base,source)
    changed=patch_snapshot(base,candidate,patch)
    code=f'{candidate}-{uuid.uuid4().hex[:12].upper()}'
    shared=dict(name=code,frozen_kv=True,reference_id=ref,source_digest=source,
                reference_version=VERSION,candidate_id=candidate,reference_kv=base,**common)
    a=RunSpec.model_validate({**shared,'arm':'A','description':'Kayıtlı canlı strateji kontrolü','kv':base})
    b=RunSpec.model_validate({**shared,'arm':'B','kv':changed,'candidate_patch':patch})
    a.check_holdout(); b.check_holdout()
    return a,b,{'reference_id':ref,'candidate_id':candidate,'source_digest':source,
               'execution_profile':'m1_adverse_news_off','news_mode':'off; canlıyla birebir yürütme değildir'}


def classify_run(run):
    spec=run.get('spec') or {}
    try:
        if spec.get('reference_version') != VERSION or not spec.get('frozen_kv'):
            raise ValueError('Eski veya kimliği eksik koşu')
        base=spec['reference_kv']; source=spec['source_digest']
        if source != behavior_digest() or spec['reference_id'] != reference_id(base,source):
            raise ValueError('Çekirdek/referans sürümü uyumsuz')
        normalize_snapshot(base)
        expected=patch_snapshot(base,spec['candidate_id'],spec.get('candidate_patch') or {}) if spec.get('arm')=='B' else base
        if expected != spec.get('kv'): raise ValueError('Kayıtlı aday farkı referansla eşleşmiyor')
        return {'compatible':True,'reference_id':spec['reference_id'],'reason':'Doğrulanmış kayıtlı referans'}
    except (ValueError,TypeError,KeyError) as e:
        return {'compatible':False,'reason':str(e)}


def current_reference():
    from src.backtest.spec import live_kv_snapshot
    from src.common.config import load_app_config
    kv = normalize_snapshot(live_kv_snapshot(load_app_config().storage.sqlite_path))
    return reference_id(kv, behavior_digest())


def is_current_run(run):
    if not classify_run(run)['compatible']:
        return False
    try:
        return run['spec']['reference_id'] == current_reference()
    except (ValueError, KeyError, OSError):
        return False


def validate_pair(a,b):
    for spec in (a,b):
        status=classify_run({'spec':spec.model_dump()})
        if not status['compatible']: raise ValueError(status['reason'])
    for key in ('name','reference_id','source_digest','reference_kv','symbols','start','end','cadence_min','cost_mult','seed','include_forming','execution_profile'):
        if getattr(a,key)!=getattr(b,key): raise ValueError('A/B ortak koşulu farklı: '+key)
    if a.arm!='A' or b.arm!='B': raise ValueError('A/B kol kimliği yanlış')
