#!/usr/bin/env python
"""Saklı backtest koşusunun saatlik analizi (salt okunur).

Kullanım:
  env -u PYTHONHOME PYTHONPATH=. .venv/bin/python scripts/bt_hourly.py 53
  ... scripts/bt_hourly.py 53 --symbols XAUUSD GBPUSD NAS100 --tz tsi
Canlı DB kilidine dokunmamak için kopyaya yönlendirilebilir: SINYALCI_BT_DUCKDB=/opt/data/cache/scratch/bt.duckdb

Saat = giriş (karar) anı. Seans/gün/tarama UTC'dir. Sonradan seçilen saat bir hipotezdir (E22 + kilitli dönem).
"""
import argparse
import sys

from src.backtest.eval import hourly
from src.backtest.hourly_view import build_run_hourly
from src.backtest.registry import Registry
from src.backtest.result_view import ResultViewError


def f(x, d=3):
    return "   —  " if x is None else f"{x:+.{d}f}"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Saklı backtest koşusunun saatlik analizi (salt okunur).")
    ap.add_argument("run_id", type=int)
    ap.add_argument("--symbols", nargs="*", default=None)
    ap.add_argument("--tz", choices=sorted(hourly.TZ_OFFSETS), default="utc")
    a = ap.parse_args(argv)
    run = Registry().get_run(a.run_id, with_trades=True)
    if run is None:
        print(f"koşu yok: #{a.run_id}", file=sys.stderr)
        return 2
    try:
        d = build_run_hourly(run, symbols=a.symbols, tz=a.tz)
    except ResultViewError as e:
        print(str(e), file=sys.stderr)
        return 2
    rep = d["arms"]["A"]
    tzl = "TSİ" if a.tz == "tsi" else "UTC"
    print(f"Koşu #{a.run_id} {run.get('experiment')}/{run.get('arm')} · {d['selection']['label']} "
          f"({', '.join(d['selection']['selected_symbols'])}) · n={rep['n_total']} · bölme {rep['split']}")
    print(f"\n{'saat':8s} {'n':>4s} {'WR%':>5s} {'E[R]':>7s} {'%95 GA':>17s} {'keşif':>7s} {'doğ.':>7s} {'vs rnd':>7s}")
    for k, c in rep["hours"].items():
        if not c["n"]:
            continue
        ga = f"[{f(c['ci_lo'], 2)};{f(c['ci_hi'], 2)}]"
        print(f"{k} {tzl:4s} {c['n']:4d} {c['win_rate']:5.1f} {f(c['expectancy_r'])} {ga:>17s} "
              f"{f(c['e_discovery'])} {f(c['e_validation'])} {f(c['vs_random'])}")
    for title, tab in (("Seans (UTC)", rep["sessions"]), ("Gün (UTC)", rep["weekdays"])):
        print(f"\n{title}")
        for k, c in tab.items():
            print(f"  {k:16s} n={c['n']:4d} E[R]={f(c['expectancy_r'])} keşif {f(c['e_discovery'])} doğ. {f(c['e_validation'])}")
    sc = rep["scan"]
    print(f"\nZarar saati taraması: Bakılan blok: {sc['cells_tested']} · ≥{sc['min_n']} işlemli: {sc['cells_eligible']} · "
          f"BH sonrası anlamlı: {sc['bh_significant_count']}")
    for b in sc["blocks"][:10]:
        print(f"  {b['start']:02d}–{b['end']:02d} UTC n={b['n']:3d} E[R]={f(b['expectancy_r'])} keşif {f(b['e_discovery'])} "
              f"doğ. {f(b['e_validation'])} p={b['p_neg']:.2f} BH={'✓' if b['bh_significant'] else '✗'}")
    if not sc["blocks"]:
        print("  İki yarıda da negatif blok yok.")
    print("\nNot: sonradan seçilen saat hipotezdir; ön kayıtlı E22 ve kilitli dönem olmadan canlıya alınmaz.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
