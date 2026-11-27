"""Besleme paritesi: Biquote (canlı) ile Dukascopy mid H1 mumlarının farkı."""
import polars as pl

UNITS = {"EURUSD": ("pip", 1e4), "GBPUSD": ("pip", 1e4), "USDJPY": ("pip", 1e2),
         "XAUUSD": ("$", 1.0), "NAS100": ("puan", 1.0)}
THRESHOLD = {"pip": 0.5, "$": 0.3, "puan": 2.0}


def report(symbol: str, biquote: pl.DataFrame, dukascopy: pl.DataFrame) -> dict:
    unit, mult = UNITS.get(symbol.upper(), ("fiyat", 1.0))
    cols = ("open", "high", "low", "close")
    j = biquote.select("ts", *[pl.col(c).alias(f"q_{c}") for c in cols]).join(
        dukascopy.select("ts", *[pl.col(c).alias(f"d_{c}") for c in cols]), on="ts")
    if j.is_empty():
        return {"symbol": symbol, "n": 0, "unit": unit, "ok": None, "mean": {}, "mean_abs": {}}
    mean, mean_abs = {}, {}
    for c in cols:
        d = (j[f"q_{c}"] - j[f"d_{c}"]) * mult
        mean[c] = round(float(d.mean()), 4)
        mean_abs[c] = round(float(d.abs().mean()), 4)
    ok = max(mean_abs.values()) <= THRESHOLD.get(unit, float("inf"))
    return {"symbol": symbol, "n": j.height, "unit": unit, "threshold": THRESHOLD.get(unit),
            "mean": mean, "mean_abs": mean_abs, "ok": bool(ok),
            "from": j["ts"].min().isoformat(), "to": j["ts"].max().isoformat()}
