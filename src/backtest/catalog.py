"""Ölçülebilecek aday değişiklikler kataloğu. Hiçbiri karar değildir; ölçüm sonrası kullanıcı seçer.

`flag`: çekirdekte bu değişikliği açan config anahtarı (None = henüz eklenmedi; deney istendiğinde
kapalı bayrak olarak eklenir, varsayılan bugünkü davranıştır).
"""
import json


def _mcal(**kw) -> dict:
    """B kolu ön ayarı: yalnızca adı geçen takvim kuralı açık (diğerleri kapalı) — tek değişken ölçülür."""
    base = {"enabled": True, "block_holidays": False, "block_closed_sessions": False, "rollover_mode": "utc_fixed",
            "block_early_close": False, "block_year_end": False, "block_weekly_open": False}
    base.update(kw)
    return {"market_calendar_guard": json.dumps(base)}


def _exp(**kw) -> dict:
    return {"chain_experiment_config": json.dumps(kw)}


CATALOG = [
    {"code": "E01", "title": "Kararı yalnızca kapanmış mumla vermek", "kind": "correctness", "flag": "include_forming=false"},
    {"code": "E02", "title": "OB temasını zorunlu kapı yapmak", "kind": "correctness",
     "flag": "chain_experiment_config", "b_kv": _exp(require_ob=True)},
    {"code": "E03", "title": "Displacement'a yön şartı", "kind": "correctness",
     "flag": "chain_experiment_config", "b_kv": _exp(directional_disp=True)},
    {"code": "E04", "title": "FVG puanına konum şartı", "kind": "correctness",
     "flag": "chain_experiment_config", "b_kv": _exp(fvg_in_zone=True)},
    {"code": "E05", "title": "EMA10 mesafesini ATR'ye bağlamak", "kind": "correctness",
     "flag": "chain_experiment_config", "b_kv": _exp(ema_atr_max=0.5)},
    {"code": "E06", "title": "RSI tavanını SMC puanlarından sonra uygulamak", "kind": "correctness", "flag": None},
    {"code": "E07", "title": "SL yöntemi (sabit / bölgeye dayalı / ATR) × lot yöntemi", "kind": "risk",
     "flag": "chain_experiment_config", "b_kv": _exp(sl_mode="atr", sl_atr_mult=2.0, lot_mode="risk_pct")},
    {"code": "E08", "title": "Canlı strateji — Risk / SL / TP testi", "kind": "performance", "flag": "trade_geometry_config"},
    {"code": "E09", "title": "Seans penceresi", "kind": "performance", "flag": None},
    {"code": "E10", "title": "Bölge yakınlığı eşiği", "kind": "performance", "flag": None},
    {"code": "E11", "title": "Örtüşmeye dayalı bölge tekilliği", "kind": "correctness",
     "flag": "chain_experiment_config", "b_kv": _exp(zone_overlap_ratio=0.5, fallback_zone_key=True)},
    {"code": "E12", "title": "Açık riski sayan devre kesici", "kind": "risk",
     "flag": "circuit_breaker_config", "b_kv": {"circuit_breaker_config": json.dumps({"include_open_stop_risk": True})}},
    {"code": "E13", "title": "Üst zaman dilimi yön filtresi", "kind": "performance", "flag": None},
    {"code": "E14", "title": "Tatil kalkanı: ilgili piyasanın tam tatilinde yeni işlem yok", "kind": "risk",
     "flag": "market_calendar_guard", "b_kv": _mcal(block_holidays=True)},
    {"code": "E14b", "title": "Tatil kalkanı + ABD erken kapanış günleri", "kind": "risk",
     "flag": "market_calendar_guard", "b_kv": _mcal(block_holidays=True, block_early_close=True)},
    {"code": "E14c", "title": "Tatil kalkanı + yıl sonu penceresi (24.12–02.01)", "kind": "risk",
     "flag": "market_calendar_guard", "b_kv": _mcal(block_holidays=True, block_year_end=True)},
    {"code": "E14d", "title": "Haftalık açılışta (Paz 17–19 NY) yeni işlem yok", "kind": "risk",
     "flag": "market_calendar_guard", "b_kv": _mcal(block_weekly_open=True)},
    {"code": "E15", "title": "Kurulum tersine dönünce çıkış", "kind": "performance", "flag": None},
    {"code": "E16", "title": "5 pozisyon sınırında aynı döngüde açılanları saymak (28.11 çekirdekte uygulandı; deney gerekmez)", "kind": "risk", "flag": None},
    {"code": "E17", "title": "Kapalı seansta yeni işlem yok (hafta sonu, CME arası, CME tatil kapanışı)", "kind": "correctness",
     "flag": "market_calendar_guard", "b_kv": _mcal(block_closed_sessions=True)},
    {"code": "E18", "title": "Rollover yasağı New York saatine göre (16:50–17:15 NY, yaz saati uyumlu)", "kind": "correctness",
     "flag": "market_calendar_guard", "b_kv": _mcal(rollover_mode="ny")},
    {"code": "P2", "title": "Zaman + sıklık süzgeci (Cuma + 12–16 UTC + sembol/gün ≤ 2)", "kind": "performance",
     "flag": "chain_experiment_config", "b_kv": _exp(block_friday_intraday=True, block_hours_utc=[12, 13, 14, 15], max_trades_per_symbol_day=2)},
    {"code": "P3A", "title": "Sweep + CHoCH dönüşü (CHoCH kapanış teyidi)", "kind": "performance",
     "flag": "chain_experiment_config", "b_kv": _exp(strategy_core="sweep_reversal", entry_mode="confirm", sl_mode="structural", lot_mode="risk_pct", closed_only=True)},
    {"code": "P3B", "title": "Sweep + CHoCH dönüşü (FVG geri çekilme)", "kind": "performance",
     "flag": "chain_experiment_config", "b_kv": _exp(strategy_core="sweep_reversal", entry_mode="retest", sl_mode="structural", lot_mode="risk_pct", closed_only=True)},
    {"code": "E19", "title": "Sweep+CHoCH R bandı 3,0–5,0 ATR (canlı 1,0–4,5)", "kind": "performance",
     "flag": "chain_experiment_config", "b_kv": _exp(strategy_core="sweep_reversal", entry_mode="confirm", sl_mode="structural", lot_mode="risk_pct", closed_only=True, r_min_atr=3.0, r_max_atr=5.0)},
    # Saatler formdan gelir (hazır b_kv yok); kısmi zincir ayarı ön kayıtta canlı zincirin üstüne birleştirilir.
    {"code": "E22", "title": "Saat penceresi yasağı (giriş saati, UTC)", "kind": "performance",
     "flag": "chain_experiment_config", "requires": "block_hours_utc"},
]


def get(code: str):
    if code.startswith("E08-"):
        code = "E08"
    return next((c for c in CATALOG if c["code"] == code), None)
