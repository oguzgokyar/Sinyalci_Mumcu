import pytest
from datetime import datetime, timezone, timedelta
from pydantic import ValidationError

from src.common.settings_schema import SignalLifecycleConfig
from src.execution.signal_lifecycle import (
    ttl_minutes,
    compute_expires_at,
    evaluate_signal,
    TTL_EXPIRED,
    PRICE_DRIFT,
    SL_TOUCHED,
    TP_TOUCHED,
    SETUP_INVALIDATED,
)


def _dt(h, m):
    return datetime(2026, 11, 24, h, m, tzinfo=timezone.utc)


# ---------- Ayar modeli ----------

def test_default_ttl_table_matches_measurement():
    cfg = SignalLifecycleConfig()
    assert cfg.ttl_min_by_symbol["XAUUSD"] == 15
    assert cfg.ttl_min_by_symbol["NAS100"] == 15
    assert cfg.ttl_min_by_symbol["EURUSD"] == 60
    assert cfg.ttl_min_by_symbol["USDJPY"] == 90
    assert cfg.max_drift_r == 0.25
    assert cfg.drift_mode == "both"
    assert cfg.manual_execute_policy == "reject"


def test_signal_ttl_validator_rejects_out_of_range():
    with pytest.raises(ValidationError):
        SignalLifecycleConfig(ttl_min_by_symbol={"XAUUSD": 1})
    with pytest.raises(ValidationError):
        SignalLifecycleConfig(ttl_min_by_symbol={"XAUUSD": 999})


def test_signal_ttl_validator_uppercases_symbols():
    cfg = SignalLifecycleConfig(ttl_min_by_symbol={"xauusd": 20})
    assert cfg.ttl_min_by_symbol == {"XAUUSD": 20}


# ---------- TTL hesabı ----------

def test_ttl_per_symbol():
    cfg = SignalLifecycleConfig()
    assert ttl_minutes("xauusd", cfg) == 15
    assert ttl_minutes("EURUSD", cfg) == 60


def test_unknown_symbol_uses_default():
    cfg = SignalLifecycleConfig(default_ttl_min=45)
    assert ttl_minutes("USDCHF", cfg) == 45


def test_ttl_capped_at_next_h1_close():
    cfg = SignalLifecycleConfig()
    # 10:50 EURUSD (60dk) -> 11:50 (tavan 12:00, etkisiz)
    assert compute_expires_at(_dt(10, 50), "EURUSD", cfg) == _dt(11, 50)
    # 10:05 USDJPY (90dk) -> 11:35
    assert compute_expires_at(_dt(10, 5), "USDJPY", cfg) == _dt(11, 35)
    # 10:59 USDJPY (90dk) -> 12:29 olurdu, tavan 12:00
    assert compute_expires_at(_dt(10, 59), "USDJPY", cfg) == _dt(12, 0)


def test_cap_disabled_uses_full_ttl():
    cfg = SignalLifecycleConfig(cap_at_next_h1_close=False)
    assert compute_expires_at(_dt(10, 59), "USDJPY", cfg) == _dt(12, 29)


# ---------- Geçerlilik değerlendirmesi ----------
# GBPUSD BUY: giriş 1.3100, SL 1.3080 (R = 20 pip), TP1 1.3140 (2R)
NOW = _dt(10, 10)
LATER = _dt(10, 40)


def _eval(live, direction="BUY", entry=1.3100, sl=1.3080, tp1=1.3140,
          expires_at=LATER, now=NOW, cfg=None, setup_lost=False):
    return evaluate_signal(
        direction=direction, entry=entry, sl=sl, tp1=tp1,
        expires_at=expires_at, now=now, live_price=live,
        cfg=cfg or SignalLifecycleConfig(), setup_lost=setup_lost,
    )


def test_fresh_signal_is_valid():
    v = _eval(1.3102)
    assert v.valid is True
    assert v.reason is None
    assert v.drift_r == pytest.approx(0.1)
    assert v.remaining_sec == 30 * 60


def test_drift_beyond_limit_invalidates():
    v = _eval(1.3106)  # +0.30R
    assert v.valid is False
    assert v.reason == PRICE_DRIFT


def test_adverse_drift_both_mode():
    v = _eval(1.3094)  # -0.30R
    assert v.valid is False
    assert v.reason == PRICE_DRIFT


def test_adverse_drift_ignored_in_favorable_only():
    v = _eval(1.3094, cfg=SignalLifecycleConfig(drift_mode="favorable_only"))
    assert v.valid is True


def test_sl_touch_precedence():
    v = _eval(1.3080, expires_at=_dt(10, 0))  # süre de dolmuş, ama SL önce gelir
    assert v.reason == SL_TOUCHED


def test_tp_touch_invalidates():
    v = _eval(1.3141)
    assert v.reason == TP_TOUCHED


def test_ttl_expired_when_price_still_good():
    v = _eval(1.3101, expires_at=_dt(10, 0))
    assert v.valid is False
    assert v.reason == TTL_EXPIRED
    assert v.remaining_sec == 0


def test_setup_lost_invalidates_last():
    v = _eval(1.3101, setup_lost=True)
    assert v.reason == SETUP_INVALIDATED


def test_sell_side_mirror():
    # SELL: giriş 1.3100, SL 1.3120, TP1 1.3060
    ok = _eval(1.3097, direction="SELL", sl=1.3120, tp1=1.3060)
    assert ok.valid is True
    assert ok.drift_r == pytest.approx(0.15)
    drift = _eval(1.3094, direction="SELL", sl=1.3120, tp1=1.3060)  # +0.30R lehe
    assert drift.reason == PRICE_DRIFT
    sl_hit = _eval(1.3121, direction="SELL", sl=1.3120, tp1=1.3060)
    assert sl_hit.reason == SL_TOUCHED


def test_no_live_price_does_not_kill_signal():
    v = _eval(None)
    assert v.valid is True
    assert v.reason is None
    expired = _eval(None, expires_at=_dt(10, 0))
    assert expired.reason == TTL_EXPIRED
