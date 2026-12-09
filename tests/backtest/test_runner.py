"""BT3.2–3.3 — Geri oynatma motoru: canlı AutopilotEngine'i sim saat + geçmiş fiyatla çalıştırır."""
from datetime import datetime, timedelta, timezone

import numpy as np
import polars as pl
import pytest

from src.backtest.market import HistoricalMarket
from src.backtest.runner import BacktestRunner, RunConfig
from src.execution.screener_engine import ScreenerCandidate

UTC = timezone.utc
T0 = datetime(2026, 3, 2, 8, 0, tzinfo=UTC)  # Pazartesi


def flat_m1(path, start=T0, sym_spread=0.00007):
    """path: dakika başına (open, high, low, close)."""
    ts = [start + timedelta(minutes=i) for i in range(len(path))]
    o, h, l, c = zip(*path)
    return pl.DataFrame({"ts": ts, "open": o, "high": h, "low": l, "close": c, "volume": [1.0] * len(path),
                         "spread": [sym_spread] * len(path)}).with_columns(pl.col("ts").dt.cast_time_unit("ms"))


def const_path(n, p=1.1000):
    return [(p, p + 0.00005, p - 0.00005, p)] * n


def scripted_scorer(plan):
    """plan: {(sym, dakika_ofseti): (setup, score, extra)} — o dakikadan itibaren aday döner."""
    def scorer(sym, bars, now):
        minute = int((now - T0).total_seconds() // 60)
        setup, score, extra = "NONE", 0, {}
        for (s, m0, m1), v in plan.items():
            if s == sym and m0 <= minute < m1:
                setup, score, extra = v
        price = bars[-1].close if bars else 0.0
        data = dict(ticker=sym, price=price, setup=setup, score=score, reason="test", rsi=50, ema10=price,
                    sma50=price, updated_at=now.isoformat(), atr14=0.0010,
                    bar_time=bars[-1].timestamp.isoformat() if bars else None)
        data.update(extra)
        return ScreenerCandidate(**data)
    return scorer


def run(paths, plan, **kw):
    market = HistoricalMarket({s: flat_m1(p) for s, p in paths.items()})
    cfg = RunConfig(symbols=list(paths), start=T0 + timedelta(minutes=60), end=T0 + timedelta(minutes=len(next(iter(paths.values())))),
                    cadence_min=kw.pop("cadence_min", 5), kv=kw.pop("kv", {}), seed=1)
    return BacktestRunner(market, cfg, scorer=scripted_scorer(plan), **kw).run()


def test_runner_uses_shared_geometry_and_risk():
    import json
    path = const_path(70) + [(1.1000, 1.1036, 1.0999, 1.1035)] + const_path(20, 1.1035)
    plan = {('EURUSD', 60, 65): ('BUY', 80, {})}
    common = {'chain_experiment_config': json.dumps({'lot_mode': 'risk_pct'}), 'paper_risk_pct': '0.5'}
    control = run({'EURUSD': path}, plan, kv=common)
    candidate = run({'EURUSD': path}, plan, kv={**common, 'trade_geometry_config': '{"sl_distance_mult":1,"tp_r_multiple":1.75}'})
    assert control.trades[0]['take_profit'] == pytest.approx(1.104)
    assert candidate.trades[0]['take_profit'] == pytest.approx(1.1035)
    assert candidate.trades[0]['exit_reason'] == 'TP1_HIT'
    assert candidate.trades[0]['r_gross'] == pytest.approx(1.75)
    assert candidate.accounting['ok']
    from src.backtest.test_info import build_test_info
    info = build_test_info({'id': 1, 'spec': {'kv': common}},
                           {'id': 2, 'spec': {'kv': {**common, 'trade_geometry_config': '{"sl_distance_mult":1,"tp_r_multiple":1.75}'}}})
    assert any(r['path'].endswith('tp_r_multiple') for r in info['differences'])


def test_entry_at_decision_minute_close_and_sl_exit_at_level():
    path = const_path(120) + [(1.1000, 1.1001, 1.0975, 1.0978)] + const_path(60, 1.0978)
    res = run({"EURUSD": path}, {("EURUSD", 60, 70): ("BUY", 80, {})})
    t = res.trades[0]
    assert t["entry_time"].startswith("2026-03-02T09:00")
    assert t["entry_price"] == pytest.approx(1.1000)
    assert t["exit_reason"] == "SL_HIT" and t["exit_price"] == pytest.approx(1.0980)  # SL seviyesinden
    assert t["exit_time"].startswith("2026-03-02T10:01")  # SL mumunun kapanışı


def test_sl_first_when_same_bar_hits_both():
    path = const_path(70) + [(1.1000, 1.1050, 1.0970, 1.1000)] + const_path(30)
    res = run({"EURUSD": path}, {("EURUSD", 60, 65): ("BUY", 80, {})})
    assert res.trades[0]["exit_reason"] == "SL_HIT"


def test_gap_fill_at_open():
    path = const_path(70) + [(1.0970, 1.0975, 1.0960, 1.0965)] + const_path(30, 1.0965)
    res = run({"EURUSD": path}, {("EURUSD", 60, 65): ("BUY", 80, {})})
    assert res.trades[0]["exit_price"] == pytest.approx(1.0970)


def test_tp_fills_at_level():
    path = const_path(70) + [(1.1000, 1.1060, 1.0995, 1.1050)] + const_path(30, 1.105)
    res = run({"EURUSD": path}, {("EURUSD", 60, 65): ("BUY", 80, {})})
    t = res.trades[0]
    assert t["exit_reason"] == "TP1_HIT" and t["exit_price"] == pytest.approx(1.1040)


def test_cooldown_blocks_reentry_in_sim_time():
    path = const_path(65) + [(1.1000, 1.1001, 1.0975, 1.0978)] + const_path(120, 1.0978)
    res = run({"EURUSD": path}, {("EURUSD", 60, 185): ("BUY", 80, {})}, kv={"reentry_cooldown_min": "15.0"})
    entries = [t["entry_time"][11:16] for t in res.trades]
    assert entries[0] == "09:00"
    assert entries[1] >= "09:21"  # SL 09:06'da; 15 dk bekleme → en erken 09:25 kararı


def test_zone_once_sim():
    path = const_path(65) + [(1.1000, 1.1001, 1.0975, 1.0978)] + const_path(120, 1.0978)
    zone = {"ob_top": 1.0990, "ob_bottom": 1.0970, "ob_created_at": "2026-03-02T07:00:00+00:00"}
    res = run({"EURUSD": path}, {("EURUSD", 60, 185): ("BUY", 80, zone)}, kv={"reentry_cooldown_min": "1.0"})
    assert len(res.trades) == 1
    assert any(b["reason"] == "ZONE_USED" for b in res.blocked)


def test_max_open_counts_like_live():
    """Canlı davranışın aynısı: 5 pozisyon sınırı aynı döngüde açılanları da sayar (28.11'de düzeltildi,
    önceden yalnızca döngü başındaki açık işlemler sayılıyordu). Backtest bunu birebir taklit etmeli."""
    syms = ["EURUSD", "GBPUSD", "USDJPY", "XAUUSD", "NAS100", "AUDUSD"]
    plan = {(s, 60, 70): ("BUY", 80, {}) for s in syms}
    res = run({s: const_path(90) for s in syms}, plan)
    assert len(res.trades) == 5
    plan2 = {**{(s, 60, 61): ("BUY", 80, {}) for s in syms[:5]}, ("AUDUSD", 65, 70): ("BUY", 80, {})}
    assert len(run({s: const_path(90) for s in syms}, plan2).trades) == 5


def test_blocked_reasons_recorded_with_time():
    path = const_path(90)
    res = run({"EURUSD": path}, {("EURUSD", 60, 70): ("BUY", 80, {"bar_time": "2026-03-02T07:00:00+00:00"})})
    assert res.blocked and res.blocked[0]["reason"] == "FEED_STALE"
    assert res.blocked[0]["time"].startswith("2026-03-02T09:05") and res.blocked[0]["symbol"] == "EURUSD"


def test_runner_does_not_write_live_journal(tmp_path, monkeypatch):
    monkeypatch.setenv("SINYALCI_JOURNAL_DIR", str(tmp_path / "j"))
    run({"EURUSD": const_path(90)}, {("EURUSD", 60, 70): ("BUY", 80, {})})
    assert not (tmp_path / "j").exists()


def test_deterministic():
    path = const_path(65) + [(1.1000, 1.1001, 1.0975, 1.0978)] + const_path(120, 1.0978)
    plan = {("EURUSD", 60, 185): ("BUY", 80, {})}
    a, b = run({"EURUSD": path}, plan), run({"EURUSD": path}, plan)
    strip = lambda ts: [{k: v for k, v in t.items() if k != "id"} for t in ts]
    assert strip(a.trades) == strip(b.trades)


def test_spread_recorded_for_costs():
    path = const_path(65) + [(1.1000, 1.1001, 1.0975, 1.0978)] + const_path(30, 1.0978)
    res = run({"EURUSD": path}, {("EURUSD", 60, 65): ("BUY", 80, {})})
    t = res.trades[0]
    assert t["entry_spread"] == pytest.approx(0.00007) and t["exit_spread"] == pytest.approx(0.00007)
    assert t["r_gross"] == pytest.approx(-1.0)
    assert t["r_net"] == pytest.approx(-1.0 - 0.00007 / 0.0020)  # yarım+yarım spread / risk mesafesi


def test_chunked_run_equals_single_run():
    """Bellek için parça parça koşu: durum (açık pozisyon, cooldown) parçalar arasında korunur, sonuç aynı."""
    path = const_path(65) + [(1.1000, 1.1001, 1.0975, 1.0978)] + const_path(60, 1.0978) + \
        [(1.0978, 1.1030, 1.0977, 1.1025)] + const_path(60, 1.1025)
    plan = {("EURUSD", 60, 250): ("BUY", 80, {})}
    df = flat_m1(path)
    market = HistoricalMarket({"EURUSD": df})
    start, end = T0 + timedelta(minutes=60), T0 + timedelta(minutes=len(path))
    cfg = RunConfig(symbols=["EURUSD"], start=start, end=end, cadence_min=5, kv={"reentry_cooldown_min": "15.0"})
    single = BacktestRunner(market, cfg, scorer=scripted_scorer(plan)).run()
    mid = T0 + timedelta(minutes=100)  # pozisyon açıkken parça sınırı
    chunks = [(lambda: market, start, mid), (lambda: market, mid, end)]
    chunked = BacktestRunner(None, cfg, scorer=scripted_scorer(plan)).run(chunks=chunks)
    strip = lambda ts: [{k: v for k, v in t.items() if k != "id"} for t in ts]
    assert strip(chunked.trades) == strip(single.trades) and len(single.trades) >= 2


def test_market_calendar_guard_in_replay_via_kv():
    """E14: B kolu KV ile kalkanı açar; MLK (19.01.2026) gününde giriş HOLIDAY ile engellenir, A kolu açar."""
    mlk = datetime(2026, 1, 19, 8, 0, tzinfo=UTC)
    path = const_path(180)
    plan_start = int((mlk - T0).total_seconds() // 60)

    def scorer(sym, bars, now):
        p = bars[-1].close
        return ScreenerCandidate(ticker=sym, price=p, setup="BUY", score=80, reason="t", rsi=50, ema10=p, sma50=p,
                                 updated_at=now.isoformat(), atr14=0.0010, bar_time=bars[-1].timestamp.isoformat())
    market = HistoricalMarket({"EURUSD": flat_m1(path, start=mlk)})
    cfg = dict(symbols=["EURUSD"], start=mlk + timedelta(minutes=60), end=mlk + timedelta(minutes=120), cadence_min=5)
    ra = BacktestRunner(market, RunConfig(**cfg), scorer=scorer).run()
    from src.common.settings_schema import MarketCalendarGuardConfig
    b = BacktestRunner(market, RunConfig(**cfg, kv={"market_calendar_guard": MarketCalendarGuardConfig(enabled=True).model_dump_json()}),
                       scorer=scorer)
    rb = b.run()
    assert len(ra.trades) == 1 and not rb.trades
    assert rb.blocked[0]["reason"] == "HOLIDAY" and "Martin Luther King" in rb.blocked[0]["detail"]


def test_live_kv_keys_include_market_calendar():
    from src.backtest.runner import LIVE_KV_KEYS
    assert "market_calendar_guard" in LIVE_KV_KEYS


def test_catalog_calendar_candidates_carry_b_presets():
    import json
    from src.backtest.catalog import get
    for code in ("E14", "E17", "E18"):
        c = get(code)
        cfg = json.loads(c["b_kv"]["market_calendar_guard"])
        assert cfg["enabled"] is True
    assert json.loads(get("E14")["b_kv"]["market_calendar_guard"])["block_closed_sessions"] is False
    assert json.loads(get("E17")["b_kv"]["market_calendar_guard"])["block_holidays"] is False
    assert json.loads(get("E18")["b_kv"]["market_calendar_guard"])["rollover_mode"] == "ny"
    assert json.loads(get("E14")["b_kv"]["market_calendar_guard"])["rollover_mode"] == "utc_fixed"


def test_trades_include_signal_meta():
    """P0.3: işlem kaydı sinyalin skorunu ve gerekçesini taşır (bileşen/puan bandı analizi için)."""
    path = const_path(120) + [(1.1000, 1.1001, 1.0975, 1.0978)] + const_path(60, 1.0978)
    res = run({"EURUSD": path}, {("EURUSD", 60, 70): ("BUY", 82, {"reason": "A; B"})})
    t = res.trades[0]
    assert t["signal_score"] == 82 and t["signal_reason"] == "A; B"


# ---------- E22: saat penceresi yasağı Lab'da sim saatiyle uygulanır ----------

def _hours_kv(hours):
    import json
    return {"chain_experiment_config": json.dumps({"block_hours_utc": hours})}


def test_block_hours_utc_blocks_entry_and_logs_session_hour():
    path = const_path(65) + [(1.1000, 1.1001, 1.0975, 1.0978)] + const_path(60, 1.0978)
    plan = {("EURUSD", 60, 70): ("BUY", 80, {})}            # karar 09:00 UTC
    blocked = run({"EURUSD": path}, plan, kv=_hours_kv([9]))
    assert blocked.trades == []
    sh = [b for b in blocked.blocked if b["reason"] == "SESSION_HOUR"]
    assert sh and sh[0]["time"].startswith("2026-03-02T09:00") and sh[0]["symbol"] == "EURUSD"
    assert sh[0].get("detail") == "09:00 UTC"
    other = run({"EURUSD": path}, plan, kv=_hours_kv([8, 10]))   # komşu saatler engellemez
    assert len(other.trades) == 1 and not any(b["reason"] == "SESSION_HOUR" for b in other.blocked)


def test_block_hours_empty_is_parity():
    from src.backtest.pipeline import trades_hash
    path = const_path(65) + [(1.1000, 1.1001, 1.0975, 1.0978)] + const_path(60, 1.0978)
    plan = {("EURUSD", 60, 70): ("BUY", 80, {})}
    assert trades_hash(run({"EURUSD": path}, plan).trades) == \
        trades_hash(run({"EURUSD": path}, plan, kv=_hours_kv([])).trades)
