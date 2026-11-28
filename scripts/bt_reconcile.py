"""V4 — canlı işlemlerle mutabakat.

Bugünkü kodun dağıtımından (varsayılan 2026-11-26 00:17 UTC) itibaren canlı paper işlemlerini, aynı pencerenin
Dukascopy verisiyle canlı motor koşusuyla karşılaştırır. Başlangıç durumu (açık işlemler, cooldown, kullanılan
bölgeler) canlı DB'den o ana göre kurulur; canlı ayarlar ve aynı haftanın haber takvimi kullanılır.

  PYTHONPATH=. .venv/bin/python scripts/bt_reconcile.py --since 2026-11-26T00:17 --until 2026-11-27T13:00 --cadence 1
"""
import argparse
import json
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.backtest.loader import load_market  # noqa: E402
from src.backtest.news import HistoricalNews, load_events  # noqa: E402
from src.backtest.reconcile import live_state_at, reconcile  # noqa: E402
from src.backtest.runner import BacktestRunner, RunConfig  # noqa: E402
from src.backtest.spec import WATCHLIST, live_kv_snapshot  # noqa: E402

LIVE_DB = str(ROOT / "data" / "sinyalci.db")
TSI = timezone.utc  # rapor saatleri UTC; tabloda TSİ de verilir


def _utc(s: str) -> datetime:
    d = datetime.fromisoformat(s)
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def _tsi(iso: str) -> str:
    from datetime import timedelta
    return (datetime.fromisoformat(iso) + timedelta(hours=3)).strftime("%d.%m %H:%M")


def apply_kv_overrides(kv: dict, items) -> dict:
    """Canlı KV bugünün ayarıdır; pencerede geçerli olan değer KEY=JSON ile geri yüklenir (girdi değişmez)."""
    out = dict(kv)
    for it in items or []:
        if "=" not in it:
            raise SystemExit(f"--kv KEY=DEĞER bekleniyor: {it}")
        k, v = it.split("=", 1)
        out[k.strip()] = v
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", default="2026-11-26T00:17")
    ap.add_argument("--until", default=None)
    ap.add_argument("--cadence", type=int, default=1)
    ap.add_argument("--tol", type=float, default=20.0)
    ap.add_argument("--report", action="store_true")
    ap.add_argument("--kv", action="append", default=[],
                    help='pencerede geçerli ayar, ör. --kv \'market_calendar_guard={"enabled": false}\'')
    a = ap.parse_args()
    since = _utc(a.since)
    until = _utc(a.until) if a.until else datetime.now(timezone.utc).replace(second=0, microsecond=0)

    kv = apply_kv_overrides(live_kv_snapshot(LIVE_DB), a.kv)
    if a.kv:
        print(f"KV geçersiz kılma (pencere ayarı): {a.kv}", flush=True)
    cooldown = float(kv.get("reentry_cooldown_min", "1.0"))
    state = live_state_at(LIVE_DB, since, cooldown)
    conn = sqlite3.connect(f"file:{LIVE_DB}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    live = [dict(r) for r in conn.execute("SELECT * FROM trades WHERE entry_time >= ? AND entry_time < ? ORDER BY id",
                                          (since.isoformat(), until.isoformat()))]
    conn.close()
    news = HistoricalNews(load_events([str(ROOT / "data" / "cache" / "economic_calendar.json")]))
    market = load_market(WATCHLIST, since, until)
    cov = {s: (market.s[s].ts.size if s in market.s else 0) for s in WATCHLIST}
    print(f"Pencere {since} → {until} · canlı işlem {len(live)} · M1 mum: {cov} · haber haftaları {news.weeks}", flush=True)
    res = BacktestRunner(market, RunConfig(symbols=WATCHLIST, start=since, end=until, cadence_min=a.cadence, kv=kv,
                                           news=news, initial_state=state["apply"])).run()
    bt = [t for t in res.trades if not (t.get("signal_uid") or "").startswith("SEED-")]
    rec = reconcile(live, bt, tol_min=a.tol, until=until)
    out = {"window": [since.isoformat(), until.isoformat()], "cadence": a.cadence, "live": len(live), "bt": len(bt),
           "entry_match_rate": rec["entry_match_rate"], "exit_match_rate": rec["exit_match_rate"],
           "passed": rec["passed"], "blocked": {}}
    for b in res.blocked:
        out["blocked"][b["reason"]] = out["blocked"].get(b["reason"], 0) + 1
    print(json.dumps(out, ensure_ascii=False, indent=1))
    if a.report:
        lines = ["---", f"title: BT Mutabakat {until.date()}", f"created: {datetime.now(timezone.utc).date()}",
                 "type: backtest_validation", "tags: [backtest, V4, mutabakat]", "---", "",
                 f"# V4 Canlı ↔ Backtest Mutabakatı ({_tsi(since.isoformat())} → {_tsi(until.isoformat())} TSİ)", "",
                 f"- sonuc:: {'GEÇTİ' if rec['passed'] else 'KALDI'}",
                 f"- giris_uyumu:: {rec['entry_match_rate']} (eşik 0,80; ±{a.tol:.0f} dk, aynı sembol + yön)",
                 f"- cikis_uyumu:: {rec['exit_match_rate']} (eşik 0,80)",
                 f"- kadans:: {a.cadence} dk · canlı işlem {len(live)} · BT işlem {len(bt)}",
                 f"- kv_gecersiz_kilma:: {a.kv or 'yok'}",
                 f"- baslangic_durumu:: açık {[t['id'] for t in state['open_trades']]}, cooldown {state['cooldowns']}, "
                 f"bölge {len(state['traded_zones'])}",
                 f"- engellemeler:: {out['blocked']}", "", "## Eşleşen işlemler", "",
                 "| Canlı | Sembol | Yön | Canlı giriş (TSİ) | BT giriş | Δ dk | Canlı çıkış | BT çıkış |",
                 "|---|---|---|---|---|---|---|---|"]
        for p in rec["pairs"]:
            l, b = p["live"], p["bt"]
            lines.append(f"| #{l['id']} | {l['symbol']} | {l['direction']} | {_tsi(l['entry_time'])} | {_tsi(b['entry_time'])} "
                         f"| {p['delta_min']} | {l.get('exit_reason')} | {b.get('exit_reason')} |")
        lines += ["", "## Yalnızca canlıda", ""]
        lines += [f"- #{t['id']} {t['symbol']} {t['direction']} {_tsi(t['entry_time'])} → {t.get('exit_reason')}"
                  for t in rec["live_only"]] or ["—"]
        lines += ["", "## Yalnızca backtestte", ""]
        lines += [f"- {t['symbol']} {t['direction']} {_tsi(t['entry_time'])} → {t.get('exit_reason')}"
                  for t in rec["bt_only"]] or ["—"]
        lines += ["", "## Açıklamalar", "", "_Her uyumsuzluk tek tek açıklanır (veri farkı / kadans / durum)._", ""]
        p = ROOT / "vault" / "04_Gelisme_ve_Hafiza" / f"BT_Mutabakat_{until:%Y-%m-%d_%H%M}.md"   # saatli: aynı günün önceki raporunu ezmez
        p.write_text("\n".join(lines), encoding="utf-8")
        print(f"Rapor: {p}")


if __name__ == "__main__":
    main()
