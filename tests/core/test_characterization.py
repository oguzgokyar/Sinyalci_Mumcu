"""BT2.0 — Karakterizasyon (altın) testi.

Port/saat enjeksiyonu refaktöründen ÖNCE yazıldı; bugünkü otopilot davranışını sabitler:
açılışlar, engelleme nedenleri, cooldown, bölge hafızası, SL/TP çıkışları, sinyal durumları.
Zaman damgaları ve UID'ler hariç tutulur. Altın dosya yoksa ilk çalıştırma onu yazar.
"""
import asyncio
import json
from datetime import datetime, timezone
from pathlib import Path

from helpers_ap import cand

GOLDEN = Path(__file__).with_name("golden_cycle.json")


def _scenario(engine, db, screener, prices):
    engine.toggle_autopilot(True)
    hour = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0).isoformat()
    base = dict(atr14=None, bar_time=hour)
    c_eur = cand(ticker="EURUSD", setup="BUY", score=80, price=1.10000, **{**base, "atr14": 0.0010})
    c_xau = cand(ticker="XAUUSD", setup="SELL", score=76, price=3560.0,
                 **{**base, "atr14": 6.0, "ob_top": 3575.0, "ob_bottom": 3565.0, "ob_created_at": "2026-11-26T09:00:00+00:00"})
    c_gbp = cand(ticker="GBPUSD", setup="BUY", score=75, price=1.31, block="WAIT_ZONE", **{**base, "atr14": 0.001})
    c_jpy = cand(ticker="USDJPY", setup="BUY", score=90, price=159.00, **{**base, "atr14": 0.2})
    c_nas = cand(ticker="NAS100", setup="BUY", score=85, price=26000.0, **{**base, "atr14": 100.0})
    screener.next_candidates = [c_eur, c_xau, c_gbp, c_jpy, c_nas]
    prices.update({"EURUSD": 1.10000, "XAUUSD": 3560.0, "GBPUSD": 1.31, "USDJPY": 159.50})

    out = {}
    r1 = asyncio.run(engine.run_cycle())
    out["c1"] = {k: r1[k] for k in ("status", "signals_created", "trades_opened", "trades_blocked", "trades_closed")}
    out["c1_blocked"] = sorted((b["symbol"], b["reason"]) for b in r1["blocked"])
    out["open_after_c1"] = sorted((t["symbol"], t["direction"], t["entry_price"], t["stop_loss"], t["take_profit"],
                                   t["lot_size"]) for t in db.get_open_trades())

    prices["EURUSD"] = 1.09790  # SL altı
    out["exits_1"] = sorted((c["symbol"], c["reason"], c["pnl"]) for c in engine.manage_positions())
    out["cooldown_eur"] = engine.is_in_cooldown("EURUSD")

    r2 = asyncio.run(engine.run_cycle())
    out["c2"] = {k: r2[k] for k in ("status", "signals_created", "trades_opened", "trades_blocked", "trades_closed")}
    out["c2_blocked"] = sorted((b["symbol"], b["reason"]) for b in r2["blocked"])

    prices["XAUUSD"] = 3547.5  # TP altı (SELL)
    out["exits_2"] = sorted((c["symbol"], c["reason"], c["pnl"]) for c in engine.manage_positions())
    sigs = db.get_signals(limit=100)
    out["signals"] = sorted((s["symbol"], s["direction"], s["status"], s["entry_price"], s["stop_loss"],
                             s["take_profit_1"], s["score"]) for s in sigs)
    s = engine.get_operations_summary()
    out["summary"] = {"realized_pnl": s.realized_pnl, "daily_net_pnl": s.daily_net_pnl,
                      "winning": s.winning_trades_count, "losing": s.losing_trades_count,
                      "breaker": s.daily_circuit_breaker_active}
    return json.loads(json.dumps(out))


def test_autopilot_characterization(ap):
    engine, db, screener, prices = ap
    got = _scenario(engine, db, screener, prices)
    if not GOLDEN.exists():
        GOLDEN.write_text(json.dumps(got, indent=1, ensure_ascii=False))
    assert got == json.loads(GOLDEN.read_text())
