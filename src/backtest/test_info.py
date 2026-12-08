"""Deterministic explanations from frozen run metadata; never from live defaults."""
import json
import math

SPEC_LABELS = {
    'symbols': 'Test pariteleri', 'start': 'Başlangıç', 'end': 'Bitiş (hariç)',
    'cadence_min': 'Karar sıklığı (dk; 0 = H1 kapanışı)',
    'include_forming': 'Oluşan mum kullanımı', 'cost_mult': 'Maliyet çarpanı',
}
KV_LABELS = {
    'paper_initial_balance': 'Başlangıç bakiyesi', 'paper_risk_pct': 'İşlem riski (%)',
    'reentry_cooldown_min': 'Tekrar giriş bekleme (dk)',
    'daily_drawdown_limit_pct': 'Günlük düşüş sınırı',
}
JSON_FIELDS = {
    'trade_geometry_config': {'sl_distance_mult': 'SL mesafe çarpanı', 'tp_r_multiple': 'TP hedefi (R)'},
    'chain_experiment_config': {
        'strategy_core': 'Strateji çekirdeği', 'entry_mode': 'Giriş yöntemi',
        'sl_mode': 'Stop yöntemi', 'lot_mode': 'Lot yöntemi', 'closed_only': 'Yalnız kapanmış mum',
        'r_min_atr': 'Stop uzaklığı alt sınırı (ATR)', 'r_max_atr': 'Stop uzaklığı üst sınırı (ATR)',
        'sl_atr_mult': 'Stop ATR çarpanı', 'require_ob': 'Order Block şartı',
        'directional_disp': 'Yönlü displacement', 'fvg_in_zone': 'FVG bölge şartı',
    },
    'market_calendar_guard': {k: label for k, label in [
        ('enabled', 'Takvim kalkanı'), ('block_holidays', 'Tatil engeli'),
        ('block_closed_sessions', 'Kapalı piyasa engeli'), ('block_early_close', 'Erken kapanış engeli'),
        ('block_year_end', 'Yıl sonu engeli'), ('block_weekly_open', 'Haftalık açılış engeli'),
        ('rollover_mode', 'Rollover yöntemi')]},
    'circuit_breaker_config': {'include_open_stop_risk': 'Açık stop riskini say'},
    'signal_lifecycle_config': {'default_ttl_min': 'Sinyal süresi (dk)', 'ttl_min_by_symbol': 'Parite sinyal süreleri'},
}


def _safe(value):
    if value is None or isinstance(value, (str, bool, int)):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, list):
        return [_safe(v) for v in value if isinstance(v, (str, bool, int, float))]
    return None


def _fields(run, warnings):
    spec = run.get('spec') or {}
    fields = {k: (_safe(spec[k]), label) for k, label in SPEC_LABELS.items() if k in spec}
    kv = {**((run.get('extra') or {}).get('kv') or {}), **(spec.get('kv') or {})}
    hidden = len(set(kv) - set(KV_LABELS) - set(JSON_FIELDS))
    for key, label in KV_LABELS.items():
        if key in kv:
            fields['kv.' + key] = (_safe(kv[key]), label)
    for key, labels in JSON_FIELDS.items():
        if key not in kv:
            continue
        raw = kv[key]
        try:
            data = json.loads(raw) if isinstance(raw, str) else raw
            if not isinstance(data, dict):
                raise ValueError('object required')
        except (ValueError, TypeError):
            warnings.append(f"Koşu #{run.get('id')}: {key} JSON kaydı çözülemedi; değer gösterilmedi.")
            continue
        hidden += len(set(data) - set(labels))
        for field, label in labels.items():
            if field in data:
                value = data[field]
                # No arbitrary nested maps: only known primitive configuration values.
                if isinstance(value, dict):
                    hidden += 1
                    continue
                fields[f'kv.{key}.{field}'] = (_safe(value), label)
    if hidden:
        warnings.append(f"Koşu #{run.get('id')}: ayrıntısı gösterilmeyen {hidden} kayıt alanı var.")
    return fields


def build_test_info(run_a, run_b=None):
    runs = [run_a] + ([run_b] if run_b is not None else [])
    warnings, arms = [], []
    for run in runs:
        spec = run.get('spec') or {}
        description = str(spec.get('description') or '').strip()
        arms.append({
            'run_id': run.get('id'), 'arm': run.get('arm') or 'A',
            'description': description or 'Açıklama kaydedilmemiş.',
            'git_commit': run.get('git_commit') or 'Kaydedilmemiş',
            'spec_hash': run.get('spec_hash') or 'Kaydedilmemiş',
        })
        if not (run.get('extra') or {}).get('kv'):
            warnings.append(f"Koşu #{run.get('id')}: etkin ayar snapshot'ı eksik; eksik değerler varsayılanla doldurulmadı.")
        if '+dirty' in str(run.get('git_commit') or ''):
            warnings.append(f"Koşu #{run.get('id')}: kod çalışma ağacı tam sabitlenmemiş (+dirty).")
    purpose_run = run_b if run_b is not None else run_a
    purpose = str((purpose_run.get('spec') or {}).get('description') or '').strip()
    a = _fields(run_a, warnings)
    b = _fields(run_b, warnings) if run_b is not None else {}
    differences, shared = [], []
    for path in sorted(set(a) | set(b)):
        av, label = a.get(path, (None, b.get(path, (None, path))[1]))
        bv = b.get(path, (None, label))[0]
        row = {'path': path, 'label': label, 'a': av, 'b': bv,
               'a_available': path in a, 'b_available': path in b}
        if run_b is None or (path in a and path in b and av == bv):
            shared.append(row)
        else:
            differences.append(row)
    if run_b is not None:
        if run_a.get('git_commit') != run_b.get('git_commit'):
            warnings.append('Kod sürümü farklı; parametre farkları tüm kod değişikliğini açıklamaz.')
        if (run_a.get('spec') or {}).get('seed') != (run_b.get('spec') or {}).get('seed'):
            warnings.append('Seed kaydı farklı; tekrarlanabilirlik koşulları aynı değil.')
        if len(differences) > 1:
            warnings.append('Birden fazla kayıtlı alan farklı; tek değişkenli test olarak yorumlamayın.')
        if not differences:
            warnings.append('Kaydedilmiş ayar farkı bulunamadı; bu, kod davranışının aynı olduğunu kanıtlamaz.')
    else:
        warnings.append('Tek koşu; bu görünüm bir A/B karşılaştırması değildir.')
    return {
        'mode': 'experiment' if run_b is not None else 'run',
        'purpose': {'text': purpose or 'Bu kayıt için test amacı belirtilmemiş.',
                    'available': bool(purpose), 'source': 'Kayıtlı koşu açıklaması'},
        'arms': arms, 'differences': differences, 'shared_conditions': shared,
        'warnings': warnings, 'provenance': 'Kayıtlı koşu spec + extra.kv; bugünkü canlı ayarlar kullanılmadı.',
    }
