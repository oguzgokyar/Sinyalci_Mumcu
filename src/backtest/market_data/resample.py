"""M1 → üst zaman dilimi (UTC hizalı, Biquote ile aynı) ve BID/ASK → mid dönüşümü."""
from typing import Dict, Optional

import polars as pl

# ASK verisi yoksa kullanılan varsayılan spread (fiyat biriminde). Canlı Biquote ortalamasına yakın tutuldu.
DEFAULT_SPREAD = {"EURUSD": 0.00007, "GBPUSD": 0.00009, "USDJPY": 0.009, "XAUUSD": 0.30, "NAS100": 1.5}
PRICE_COLS = ("open", "high", "low", "close")


def resample(df: pl.DataFrame, minutes: int) -> pl.DataFrame:
    """UTC saat hizalı mumlar. `ts` = mum açılışı, `close_ts` = mum kapanışı (karar zamanı)."""
    if df.is_empty():
        return df.with_columns(pl.lit(None).cast(pl.Datetime("ms", "UTC")).alias("close_ts"),
                               pl.lit(0).alias("n_minutes"))
    every = f"{minutes}m"
    aggs = [pl.col("open").first(), pl.col("high").max(), pl.col("low").min(), pl.col("close").last(),
            pl.col("volume").sum(), pl.len().alias("n_minutes")]
    if "spread" in df.columns:
        aggs.append(pl.col("spread").mean())
    out = (df.sort("ts").group_by_dynamic("ts", every=every, closed="left", label="left").agg(aggs))
    return out.with_columns((pl.col("ts") + pl.duration(minutes=minutes)).alias("close_ts"))


def spread_model(bid: pl.DataFrame, ask: pl.DataFrame, symbol: str) -> Dict[int, float]:
    """Saat (UTC) başına medyan spread; verisi olmayan saatler varsayılan değeri alır."""
    j = bid.select("ts", pl.col("close").alias("b")).join(ask.select("ts", pl.col("close").alias("a")), on="ts")
    med = (j.with_columns((pl.col("a") - pl.col("b")).alias("s"), pl.col("ts").dt.hour().alias("h"))
             .group_by("h").agg(pl.col("s").median()))
    default = DEFAULT_SPREAD.get(symbol.upper(), 0.0)
    model = {h: default for h in range(24)}
    for h, s in med.iter_rows():
        if s is not None and s > 0:
            model[int(h)] = float(s)
    return model


def to_mid(bid: pl.DataFrame, ask: Optional[pl.DataFrame], symbol: str,
           spread_by_hour: Optional[Dict[int, float]] = None) -> pl.DataFrame:
    """Mid OHLC + spread. ASK olan dakikalar gerçek spread, olmayanlar saatlik spread modeli ile."""
    model = spread_by_hour or {h: DEFAULT_SPREAD.get(symbol.upper(), 0.0) for h in range(24)}
    base = bid.select("ts", *[pl.col(c).alias(f"b_{c}") for c in PRICE_COLS], "volume")
    if ask is not None and not ask.is_empty():
        base = base.join(ask.select("ts", *[pl.col(c).alias(f"a_{c}") for c in PRICE_COLS]), on="ts", how="left")
    else:
        base = base.with_columns([pl.lit(None, dtype=pl.Float64).alias(f"a_{c}") for c in PRICE_COLS])
    model_s = pl.col("ts").dt.hour().replace_strict(model, default=DEFAULT_SPREAD.get(symbol.upper(), 0.0),
                                                     return_dtype=pl.Float64)
    has_ask = pl.col("a_close").is_not_null()
    spread = pl.when(has_ask).then(pl.col("a_close") - pl.col("b_close")).otherwise(model_s)
    out = base.with_columns(spread.alias("spread"),
                            pl.when(has_ask).then(pl.lit("ask")).otherwise(pl.lit("model")).alias("spread_source"))
    out = out.with_columns([
        pl.when(has_ask).then((pl.col(f"b_{c}") + pl.col(f"a_{c}")) / 2)
          .otherwise(pl.col(f"b_{c}") + pl.col("spread") / 2).alias(c) for c in PRICE_COLS])
    return out.select("ts", *PRICE_COLS, "volume", "spread", "spread_source").sort("ts")
