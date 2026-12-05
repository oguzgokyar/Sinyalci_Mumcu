# Sinyaller Sayfası Uygulama Planı (Rev 3 — Implementer-Grade)

> **Revizyon Geçmişi:**
> - **Rev 1 (05.12.2026):** İlk yapısal tasarım (Sol sidebar + sağ grafik & bilgi kartları, Sweep+CHoCH çizimleri).
> - **Rev 2 (05.12.2026):** Kullanıcı geri bildirimleri işlendi: `İşlemler & Sinyaller` → `İşlemler` olarak ayrıştırıldı (`D3`), izole modüler dosya mimarisi (`src/smc/sweep_anatomy.py`, `src/execution/signals_view_service.py`, `src/api/signals_routes.py`, `ui/signals/*.js`) tanımlandı, sıfır ek sistem yükü ve strateji hata teşhisi kuralları eklendi.
> - **Rev 3 (05.12.2026):** `D2` onaylandı (**68** anlamlı geçmiş: legacy `EXECUTED` [66] + SMC tümü [2]); tüm backend/frontend kodları ve testler scratch ortamında koşturularak doğrulandı (**plan code: 603 passed in scratch; 8 of 8 new tests red on current code**).

**Goal:** `İşlemler` ve `Sinyaller` sekmelerini ayırarak canlı açık emirleri, bekleyen sinyalleri, canlı 5 parite radarını ve anlamlı geçmiş sinyalleri (`68` kayıt) mevcut karar motoruna dokunmadan modüler grafik + hata teşhis çalışma alanında göstermek.

---

## 1. Current Context & Verified Facts

- **Scratch Doğrulama Özeti (`/opt/data/cache/scratch/sinyaller_plan_verify`):**
  - Tam test paketi: **603 passed in scratch** (`595` mevcut + `8` yeni test; `0` hata).
  - Mevcut kod üzerinde RED doğrulaması: **8 of 8 new tests red on current code** (`5 failed, 3 errors`).
  - JS sözdizimi (`node --check`): `ui/signals/*.js` içindeki 6 dosyanın tamamı `OK`.
  - Canlı DB anlık görüntü testi: `meaningful_history = 68` (`66` legacy `EXECUTED` + `2` SMC `EXECUTED` + `0` SMC `CANCELLED/EXPIRED`), `#1622 NAS100` (`106` mum, `3.98× ATR`, `WIDE_SL` + `FVG_CHASE`) ve `#1621 EURUSD` (`76` mum, `2.23× ATR`) Biquote arşivinden birebir yeniden kuruldu.
- **Eşzamanlı Oturumdan Kalan Kirli Çalışma Ağacı (`D0`):**
  - Depoda önceki oturumdan kalan `11` değişmiş dosya (`src/api/main.py`, `src/api/routes.py`, `src/api/websocket_hub.py`, `src/execution/autopilot_engine.py`, `src/execution/screener_engine.py`, `src/ingestion/live_feed.py`, `src/storage/db_manager.py`, `tests/test_ui_sidebar.py`, `ui/index.html`, `vault/00_Index.md`, `vault/04_Gelisme_ve_Hafiza/Uygulama_Fazi_ve_Test_Raporu.md`) ile `tests/test_fast_tick_and_cache.py` ve `vault/04_Gelisme_ve_Hafiza/Etkin_Pariteler_SubSecond_WS_ve_Minimum_Yuk_2026-12-04.md` bulunuyor (`595 passed`).
  - **Kural (`D0`):** Yeni işe başlamadan önce **Task 0** ile bu iş ayrı bir commit olarak sabitlenir; diğer izlenmeyen prototipler (`ui/sise.html`, `ui/uzay_*`, `ui/assets/`, `araştırma/`) stage edilmez.
- **UI & Test Kısıtları (Kodda Doğrulandı):**
  - `tests/test_ui_sidebar.py:32-47,222` `tab-cockpit → tab-operations → tab-strategy` DOM sırasını ve `"Sweep+CHoCH • 1:2R"` metnini kontrol eder; `#tab-signals` bölümü `tab-knowledge` sonrasına yerleştirilir ve `#tab-operations` sağ kart başlığında `"Sweep+CHoCH • 1:2R"` rozeti korunur.
  - `tests/test_ui_audit_panel.py` `#tab-operations` içinde `op-sigtab-active`/`closed` arıyordu; `İşlemler ↔ Sinyaller` ayrımı (`D3`) nedeniyle test `#op-positions-container` ve `#op-logs-toolbar` için güncellenir.
  - `ui/lightweight-charts.js` (v4.2.1) `attachPrimitive`, `useMediaCoordinateSpace`, `timeToCoordinate`, `priceToCoordinate` API'lerini destekler.

---

## 2. Architecture / Proposed Approach

Karar çekirdeğine (`src/smc/sweep_reversal.py`, `AutopilotEngine`) müdahale etmeden **3 izole backend modülü** (`src/smc/sweep_anatomy.py`, `src/execution/signals_view_service.py`, `src/api/signals_routes.py`) ve **`ui/signals/` altında 6 modüler JS bileşeni** eklenir. Sol sidebar `Canlı` (Açık Emirler + Aktif Sinyaller + 5 Parite Radar) ve `Geçmiş` (varsayılan `meaningful`: 68 sinyal) listesini taşırken, sağda açılıp kapatılabilen katman çipleri (`Yapı`, `FVG`, `R:R`, `TP2`, `Ön Likidite`) içeren Lightweight Charts v4.2.1 grafiği ve deterministik `MFE / MAE / FVG Retest / Hata Teşhisi` kartları yer alır. Ekstra arka plan döngüsü veya ek periyodik HTTP taraması açılmaz; veri yalnızca seçilen kayıt için on-demand ve bellek/LRU önbelleğiyle yüklenir.

---

## 3. Settled Decisions (`D0–D4`)

| # | Konu | Karar |
|---|------|-------|
| **D0** | Önceki oturumdan kalan `11` dosya | ✅ Task 0'da ayrı commit ile temiz taban hazırlanır |
| **D1** | Sol sidebar `Canlı Radar (5 Parite)` | ✅ Açık emir/sinyal yokken canlı strateji izleme için yer alır |
| **D2** | Geçmiş listesi varsayılan filtresi | ✅ `Anlamlı` (`legacy` yalnızca `EXECUTED` [66] + `SMC` tümü [2] = **68**); `Sadece SMC` ve `Tüm Geçmiş` (1.622) seçicisiyle |
| **D3** | Sayfa ayrımı | ✅ `İşlemler & Sinyaller` → `İşlemler`; yeni `Sinyaller` sayfası |
| **D4** | Grafik göstergeleri & `TP2` | ✅ Tüm katmanlar (`Yapı`, `FVG`, `R:R`, `TP2`, `Ön Likidite`) aç/kapa çipli |

---

## 4. Step-by-Step Tasks (Bite-Sized, TDD)

### Task 0: Önceki Oturum Çalışmasını Ayrı Commit'te Sabitle (`D0`)

**Files:** `src/api/main.py`, `src/api/routes.py`, `src/api/websocket_hub.py`, `src/execution/autopilot_engine.py`, `src/execution/screener_engine.py`, `src/ingestion/live_feed.py`, `src/storage/db_manager.py`, `tests/test_ui_sidebar.py`, `tests/test_fast_tick_and_cache.py`, `ui/index.html`, `vault/00_Index.md`, `vault/04_Gelisme_ve_Hafiza/Uygulama_Fazi_ve_Test_Raporu.md`, `vault/04_Gelisme_ve_Hafiza/Etkin_Pariteler_SubSecond_WS_ve_Minimum_Yuk_2026-12-04.md`

1. Mevcut suite doğrulaması:
   Run: `env -u PYTHONHOME PYTHONPATH=. .venv/bin/pytest tests -q --tb=line`
   Expected: `595 passed`
2. Yalnızca bu 13 dosyayı stage edip commit'le (untracked `ui/sise.html`, `ui/uzay_*`, `ui/assets/`, `araştırma/`, `.hermes/plans/` hariç):
   ```bash
   git add src/api/main.py src/api/routes.py src/api/websocket_hub.py \
     src/execution/autopilot_engine.py src/execution/screener_engine.py \
     src/ingestion/live_feed.py src/storage/db_manager.py \
     tests/test_ui_sidebar.py tests/test_fast_tick_and_cache.py ui/index.html \
     vault/00_Index.md vault/04_Gelisme_ve_Hafiza/Uygulama_Fazi_ve_Test_Raporu.md \
     vault/04_Gelisme_ve_Hafiza/Etkin_Pariteler_SubSecond_WS_ve_Minimum_Yuk_2026-12-04.md
   git commit -m "feat(ws,sidebar): sub-second watchlist ticks, <5ms exits, and H1/parquet caching"
   ```

---

### Task 1: Saf `Sweep+CHoCH` Anatomi & Teşhis Modülü (`src/smc/sweep_anatomy.py`)

**Files:**
- Create: `src/smc/sweep_anatomy.py`
- Create: `tests/test_signals_view.py` (ilk 3 birim testi)

**Step 1 (RED):** `tests/test_signals_view.py` içine fixture yardımcısı `_make_sweep_bars` ve 3 birim testi (`test_sweep_anatomy_reconstructs_exact_coordinates_without_modifying_core`, `test_diagnostics_detects_mfe_mae_retest_and_liquidity_barrier`, `test_live_radar_inspects_bsl_ssl_and_pending_sweep`) yaz ve koştur:
```python
"""Sinyaller sayfası backend modülleri ve API uç noktaları için TDD testleri."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

import polars as pl
import pytest
from fastapi.testclient import TestClient

import src.api.routes as routes
import src.ingestion.live_feed as live_feed
from src.api.main import create_app
from src.common.types import OHLCVBar, TimeFrame
from src.execution.autopilot_engine import AutopilotEngine
from src.smc import sweep_reversal as sr
from src.storage.db_manager import DatabaseManager


def _make_sweep_bars(symbol: str = "EURUSD", base_ts: Optional[datetime] = None):
    """Kapanmış H1 mumlarında geçerli bir BULL Sweep+CHoCH+FVG kurulumu üretir."""
    t0 = base_ts or datetime(2026, 12, 1, 0, 0, tzinfo=timezone.utc)
    bars = []
    for i in range(36):
        ts = t0 + timedelta(hours=i)
        o = h = l = c = 1.1000
        if i < 18:
            o, h, l, c = 1.1010, 1.1020, 1.1000, 1.1010
        elif i == 18:
            o, h, l, c = 1.1010, 1.1020, 1.0990, 1.1000
        elif i == 19:
            o, h, l, c = 1.1000, 1.1015, 1.0985, 1.0995
        elif i in (20, 21):
            o, h, l, c = 1.0995, 1.1025, 1.0990, 1.1020
        elif i == 25:
            o, h, l, c = 1.1015, 1.1040, 1.1010, 1.1020
        elif 26 <= i < 32:
            o, h, l, c = 1.1015, 1.1025, 1.1000, 1.1005
        elif i == 32:
            o, h, l, c = 1.1000, 1.1005, 1.0970, 1.0992
        elif i == 33:
            o, h, l, c = 1.0992, 1.1005, 1.0990, 1.1002
        elif i == 34:
            o, h, l, c = 1.1002, 1.1038, 1.1000, 1.1035
        elif i == 35:
            o, h, l, c = 1.1035, 1.1055, 1.1025, 1.1050
        bars.append(
            OHLCVBar(
                symbol=symbol, timeframe=TimeFrame.H1, timestamp=ts,
                open=o, high=h, low=l, close=c, volume=100.0, is_open=False,
            )
        )
    prefix = [
        OHLCVBar(
            symbol=symbol, timeframe=TimeFrame.H1, timestamp=t0 - timedelta(hours=8 - j),
            open=1.1010, high=1.1020, low=1.1000, close=1.1010, volume=100.0, is_open=False,
        )
        for j in range(8)
    ]
    return prefix + bars


def test_sweep_anatomy_reconstructs_exact_coordinates_without_modifying_core():
    from src.smc import sweep_anatomy as sa
    bars = _make_sweep_bars("EURUSD")
    p = sr.Params(r_min_atr=1.0, r_max_atr=6.0)
    setup = sr.find_setup(bars, p)
    assert setup is not None

    geom = sa.extract_sweep_geometry(bars, params=p, entry_mode="confirm", live_price=1.1050, symbol="EURUSD")
    assert geom is not None
    assert geom["strategy_core"] == "sweep_reversal"
    assert geom["direction"] == "BUY"
    assert geom["swept_level"] == pytest.approx(1.0985)
    assert geom["sweep_extreme"] == pytest.approx(1.0970)
    assert geom["choch_level"] == pytest.approx(1.1040)
    assert geom["fvg_bottom"] == pytest.approx(1.1005)
    assert geom["fvg_top"] == pytest.approx(1.1025)
    assert geom["swept_swing_time"] is not None
    assert geom["choch_ref_time"] is not None
    assert geom["choch_time"] is not None
    assert geom["fvg_start_time"] is not None
    assert geom["fvg_end_time"] is not None
    assert geom["structural_sl"] == pytest.approx(round(setup.sl, 5))


def test_diagnostics_detects_mfe_mae_retest_and_liquidity_barrier():
    from src.smc import sweep_anatomy as sa
    t0 = datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc)
    bars_after = [
        OHLCVBar(symbol="EURUSD", timeframe=TimeFrame.H1, timestamp=t0 + timedelta(hours=1),
                 open=1.1050, high=1.1085, low=1.1020, close=1.1070, volume=100.0),
        OHLCVBar(symbol="EURUSD", timeframe=TimeFrame.H1, timestamp=t0 + timedelta(hours=2),
                 open=1.1070, high=1.1072, low=1.1025, close=1.1028, volume=100.0),
    ]
    diag = sa.evaluate_signal_diagnostics(
        bars_after, direction="BUY", entry_price=1.1050, sl=1.1030, tp1=1.1090, atr14=0.0018,
        geometry={"fvg_bottom": 1.1005, "fvg_top": 1.1025},
        barrier={"kind": "BSL", "price": 1.1076},
        signal_status="EXECUTED", trade_status="CLOSED", pnl=-500.0,
    )
    assert diag["mfe_r"] == pytest.approx(1.75)
    assert diag["mae_r"] == pytest.approx(1.5)
    assert diag["fvg_retested"] is True
    assert diag["barrier_r"] == pytest.approx(1.3)
    codes = {t["code"] for t in diag["tags"]}
    assert "LIQUIDITY_BARRIER" in codes
    assert "MFE_REVERSAL" in codes


def test_live_radar_inspects_bsl_ssl_and_pending_sweep():
    from src.smc import sweep_anatomy as sa
    bars = _make_sweep_bars("EURUSD")
    pre_choch = bars[:-2]
    res = sa.inspect_live_radar_structure(pre_choch, live_price=1.1000, symbol="EURUSD")
    assert res["has_data"] is True
    assert res["nearest_bsl"] is not None
    assert res["pending_sweep"] is not None
    assert res["pending_sweep"]["direction"] == "BUY"
    assert res["pending_sweep"]["needed_choch_level"] == pytest.approx(1.1040)
```
Run: `env -u PYTHONHOME PYTHONPATH=. .venv/bin/pytest tests/test_signals_view.py -q --tb=line`
Expected: `3 failed` (`ImportError: cannot import name 'sweep_anatomy'`).

**Step 2 (Implement):** `src/smc/sweep_anatomy.py` dosyasını oluştur:
```python
"""Saf Sweep+CHoCH grafik anatomisi ve strateji değerlendirme/hata teşhisi modülü.

Mevcut karar motorunu (src/smc/sweep_reversal.py) DEĞİŞTİRMEZ; yalnızca
primitiflerini okuyarak grafik koordinatları, ön likidite engelleri ve
işlem sonrası MFE/MAE/Retest teşhislerini üretir (I/O ve saat yok).
"""
from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Sequence

from src.smc import sweep_reversal as sr


def _iso(dt: Optional[datetime]) -> Optional[str]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat()


def _price_decimals(symbol: str) -> int:
    s = (symbol or "").upper()
    if "XAU" in s or "NAS" in s or "TEC" in s or "US30" in s or "SPX" in s:
        return 2
    if "JPY" in s:
        return 3
    return 5


def _find_leg_fvg_indices(
    bars: Sequence,
    atrs: Sequence[float],
    start_idx: int,
    end_idx: int,
    direction: str,
    min_gap_atr: float,
) -> Optional[tuple]:
    """sweep_reversal._find_leg_fvg ile birebir aynı mantık; ek olarak k indeksini döner."""
    lo_i = max(2, start_idx)
    for k in range(end_idx, lo_i - 1, -1):
        a = atrs[k] or (bars[k].high - bars[k].low)
        if direction == "BULL":
            if bars[k].low > bars[k - 2].high and bars[k - 1].close > bars[k - 2].high:
                gap = bars[k].low - bars[k - 2].high
                if gap >= min_gap_atr * a:
                    return (k - 2, k, bars[k - 2].high, bars[k].low, gap)
        else:
            if bars[k].high < bars[k - 2].low and bars[k - 1].close < bars[k - 2].low:
                gap = bars[k - 2].low - bars[k].high
                if gap >= min_gap_atr * a:
                    return (k - 2, k, bars[k].high, bars[k - 2].low, gap)
    return None


def intact_swings(bars: Sequence, sw_list: Sequence[sr.Swing], ref_price: float) -> Dict[str, List[sr.Swing]]:
    """Verilen son bar dizisinde henüz kırılmamış tepe (BSL) ve dip (SSL) swing'leri döner."""
    highs: List[sr.Swing] = []
    lows: List[sr.Swing] = []
    for sw in sw_list:
        after = bars[sw.idx + 1 :]
        if sw.kind == "H" and sw.price > ref_price:
            if not any(b.high > sw.price for b in after):
                highs.append(sw)
        elif sw.kind == "L" and sw.price < ref_price:
            if not any(b.low < sw.price for b in after):
                lows.append(sw)
    return {"BSL": highs, "SSL": lows}


def nearest_opposing_liquidity(
    bars: Sequence,
    direction: str,
    ref_price: float,
    atr_now: float,
    symbol: str = "",
) -> Optional[Dict[str, Any]]:
    """Giriş yönünün önündeki en yakın kırılmamış karşıt likiditeyi (BSL/SSL) bulur."""
    if not bars or ref_price <= 0:
        return None
    dec = _price_decimals(symbol)
    sw_list = sr.swings(bars, k=2)
    pools = intact_swings(bars, sw_list, ref_price)
    want_buy = direction.upper() in ("BUY", "BULL", "BULLISH")
    cands = pools["BSL"] if want_buy else pools["SSL"]
    if not cands:
        return None
    target = min(cands, key=lambda s: s.price - ref_price) if want_buy else max(cands, key=lambda s: s.price)
    dist = abs(target.price - ref_price)
    return {
        "kind": "BSL" if want_buy else "SSL",
        "price": round(float(target.price), dec),
        "timestamp": _iso(target.timestamp),
        "distance": round(dist, dec),
        "distance_atr": round(dist / atr_now, 2) if atr_now > 0 else None,
        "bars_ago": len(bars) - 1 - target.idx,
    }


def extract_sweep_geometry(
    bars: Sequence,
    params: sr.Params = sr.Params(),
    entry_mode: str = "confirm",
    live_price: Optional[float] = None,
    symbol: str = "",
) -> Optional[Dict[str, Any]]:
    """Verilen kapalı H1 mumlarından Sweep+CHoCH kurulumunun tam grafik geometrisini çıkarır."""
    setup = sr.find_setup(bars, params)
    if setup is None:
        return None

    dec = _price_decimals(symbol)
    atrs = sr.atr(bars, params.atr_period)
    sw_list = sr.swings(bars, params.swing_k)
    sweeps = sr.detect_sweeps(bars, sw_list, params.sweep_lookback_bars)
    swp = next((s for s in sweeps if s.idx == setup.sweep_idx), None)
    swept_sw = next((s for s in sw_list if swp is not None and s.idx == swp.sw_idx), None)

    opp_kind = "H" if setup.direction == "BULL" else "L"
    choch_cands = [
        s for s in sw_list
        if s.kind == opp_kind and s.confirmed_idx < setup.choch_idx and s.idx < setup.sweep_idx
    ]
    choch_ref = choch_cands[-1] if choch_cands else None

    fvg_info = _find_leg_fvg_indices(
        bars, atrs, setup.sweep_idx, setup.choch_idx, setup.direction, params.fvg_min_gap_atr
    )
    fvg_start_time = _iso(bars[fvg_info[0]].timestamp) if fvg_info else _iso(setup.sweep_time)
    fvg_end_time = _iso(bars[fvg_info[1]].timestamp) if fvg_info else _iso(bars[setup.choch_idx].timestamp)
    fvg_gap_atr = round(fvg_info[4] / setup.atr14, 2) if (fvg_info and setup.atr14 > 0) else None

    direction = "BUY" if setup.direction == "BULL" else "SELL"
    px = float(live_price) if (live_price is not None and live_price > 0) else float(bars[setup.choch_idx].close)
    sl_dist = abs(px - setup.sl)
    sl_atr_ratio = round(sl_dist / setup.atr14, 2) if setup.atr14 > 0 else None

    swept_level = float(swp.swept_level) if swp else float(setup.sweep_extreme)
    sweep_depth_atr = round(abs(setup.sweep_extreme - swept_level) / setup.atr14, 2) if setup.atr14 > 0 else None

    fvg_ce = round((setup.fvg_bottom + setup.fvg_top) / 2.0, dec)
    chase_atr = 0.0
    if setup.atr14 > 0:
        if direction == "BUY" and px > setup.fvg_top:
            chase_atr = round((px - setup.fvg_top) / setup.atr14, 2)
        elif direction == "SELL" and px < setup.fvg_bottom:
            chase_atr = round((setup.fvg_bottom - px) / setup.atr14, 2)

    barrier = nearest_opposing_liquidity(bars[: setup.choch_idx + 1], direction, px, setup.atr14, symbol=symbol)

    return {
        "strategy_core": "sweep_reversal",
        "entry_mode": entry_mode,
        "direction": direction,
        "swept_level": round(swept_level, dec),
        "swept_swing_time": _iso(swept_sw.timestamp) if swept_sw else _iso(setup.sweep_time),
        "sweep_time": _iso(setup.sweep_time),
        "sweep_extreme": round(float(setup.sweep_extreme), dec),
        "sweep_depth_atr": sweep_depth_atr,
        "choch_level": round(float(setup.choch_level), dec),
        "choch_ref_time": _iso(choch_ref.timestamp) if choch_ref else _iso(setup.sweep_time),
        "choch_time": _iso(bars[setup.choch_idx].timestamp),
        "bars_to_choch": int(setup.choch_idx - setup.sweep_idx),
        "fvg_bottom": round(float(setup.fvg_bottom), dec),
        "fvg_top": round(float(setup.fvg_top), dec),
        "fvg_ce": fvg_ce,
        "fvg_start_time": fvg_start_time,
        "fvg_end_time": fvg_end_time,
        "fvg_gap_atr": fvg_gap_atr,
        "atr14": round(float(setup.atr14), dec),
        "structural_sl": round(float(setup.sl), dec),
        "sl_atr_ratio": sl_atr_ratio,
        "chase_atr": chase_atr,
        "barrier": barrier,
    }


def inspect_live_radar_structure(
    bars: Sequence,
    live_price: float,
    params: sr.Params = sr.Params(),
    entry_mode: str = "confirm",
    symbol: str = "",
) -> Dict[str, Any]:
    """Canlı parite grafiği için BSL/SSL likidite havuzunu, aktif kurulumu veya gelişen Sweep'i döner."""
    dec = _price_decimals(symbol)
    if len(bars) < params.min_bars or live_price <= 0:
        return {
            "strategy_core": "sweep_reversal",
            "has_data": False,
            "code": "NO_DATA",
            "nearest_bsl": None,
            "nearest_ssl": None,
            "geometry": None,
            "pending_sweep": None,
        }

    atrs = sr.atr(bars, params.atr_period)
    atr_now = float(atrs[-1]) if atrs else 0.0
    sw_list = sr.swings(bars, params.swing_k)
    pools = intact_swings(bars, sw_list, live_price)

    nearest_bsl = None
    if pools["BSL"]:
        top_sw = min(pools["BSL"], key=lambda s: s.price - live_price)
        dist = top_sw.price - live_price
        nearest_bsl = {
            "kind": "BSL",
            "price": round(float(top_sw.price), dec),
            "timestamp": _iso(top_sw.timestamp),
            "distance": round(dist, dec),
            "distance_atr": round(dist / atr_now, 2) if atr_now > 0 else None,
            "bars_ago": len(bars) - 1 - top_sw.idx,
        }

    nearest_ssl = None
    if pools["SSL"]:
        bot_sw = max(pools["SSL"], key=lambda s: s.price)
        dist = live_price - bot_sw.price
        nearest_ssl = {
            "kind": "SSL",
            "price": round(float(bot_sw.price), dec),
            "timestamp": _iso(bot_sw.timestamp),
            "distance": round(dist, dec),
            "distance_atr": round(dist / atr_now, 2) if atr_now > 0 else None,
            "bars_ago": len(bars) - 1 - bot_sw.idx,
        }

    ev = sr.evaluate(bars, live_price, params=params, entry_mode=entry_mode)
    geom = extract_sweep_geometry(bars, params=params, entry_mode=entry_mode, live_price=live_price, symbol=symbol)

    pending_sweep = None
    if geom is None:
        sweeps = sr.detect_sweeps(bars, sw_list, params.sweep_lookback_bars)
        n = len(bars)
        recent = [s for s in sweeps if (n - 1 - s.idx) <= params.max_setup_age_h1]
        if recent:
            swp = recent[-1]
            swept_sw = next((s for s in sw_list if s.idx == swp.sw_idx), None)
            opp_kind = "H" if swp.direction == "BULL" else "L"
            opp_cands = [s for s in sw_list if s.kind == opp_kind and s.confirmed_idx < n and s.idx < swp.idx]
            opp_ref = opp_cands[-1] if opp_cands else None
            bars_used = (n - 1) - swp.idx
            bars_left = max(0, params.choch_window_bars - bars_used)
            pending_sweep = {
                "direction": "BUY" if swp.direction == "BULL" else "SELL",
                "swept_level": round(float(swp.swept_level), dec),
                "swept_swing_time": _iso(swept_sw.timestamp) if swept_sw else _iso(swp.timestamp),
                "sweep_time": _iso(swp.timestamp),
                "sweep_extreme": round(float(swp.extreme), dec),
                "needed_choch_level": round(float(opp_ref.price), dec) if opp_ref else None,
                "needed_choch_ref_time": _iso(opp_ref.timestamp) if opp_ref else None,
                "bars_left": bars_left,
            }

    return {
        "strategy_core": "sweep_reversal",
        "has_data": True,
        "code": ev.code or "READY",
        "reason": ev.reason,
        "atr14": round(atr_now, dec),
        "nearest_bsl": nearest_bsl,
        "nearest_ssl": nearest_ssl,
        "geometry": geom,
        "pending_sweep": pending_sweep,
    }


def parse_legacy_reason_zones(reason: str) -> Optional[Dict[str, Any]]:
    """Eski legacy sinyallerin metninden Order Block aralığını ayıklar."""
    if not reason:
        return None
    m = re.search(r"(Boğa|Ayı)\s+Order Block\s*\(([0-9.]+)-([0-9.]+)\)", reason)
    if not m:
        return None
    lo, hi = float(m.group(2)), float(m.group(3))
    return {
        "strategy_core": "legacy",
        "direction": "BUY" if m.group(1) == "Boğa" else "SELL",
        "ob_bottom": min(lo, hi),
        "ob_top": max(lo, hi),
        "ob_mt": (lo + hi) / 2.0,
    }


def evaluate_signal_diagnostics(
    bars_after: Sequence,
    *,
    direction: str,
    entry_price: float,
    sl: float,
    tp1: float,
    atr14: float = 0.0,
    geometry: Optional[Dict[str, Any]] = None,
    barrier: Optional[Dict[str, Any]] = None,
    signal_status: str = "ACTIVE",
    trade_status: Optional[str] = None,
    pnl: Optional[float] = None,
    r_min_atr: float = 1.0,
    r_max_atr: float = 4.5,
) -> Dict[str, Any]:
    """Stratejiyi yorumlamak ve hataları görmek için deterministik MFE/MAE/engel teşhisi."""
    is_buy = direction.upper() in ("BUY", "BULL", "BULLISH")
    risk = abs(float(entry_price) - float(sl))
    sl_atr_ratio = round(risk / atr14, 2) if atr14 and atr14 > 0 else (geometry or {}).get("sl_atr_ratio")

    chase_atr = (geometry or {}).get("chase_atr")
    fvg_bottom = (geometry or {}).get("fvg_bottom")
    fvg_top = (geometry or {}).get("fvg_top")
    if chase_atr is None and atr14 and atr14 > 0 and fvg_bottom is not None and fvg_top is not None:
        if is_buy and entry_price > fvg_top:
            chase_atr = round((entry_price - fvg_top) / atr14, 2)
        elif (not is_buy) and entry_price < fvg_bottom:
            chase_atr = round((fvg_bottom - entry_price) / atr14, 2)
        else:
            chase_atr = 0.0

    barrier_r = None
    eff_barrier = barrier or (geometry or {}).get("barrier")
    if eff_barrier and risk > 0:
        bp = float(eff_barrier["price"])
        if is_buy and entry_price < bp < tp1:
            barrier_r = round((bp - entry_price) / risk, 2)
        elif (not is_buy) and tp1 < bp < entry_price:
            barrier_r = round((entry_price - bp) / risk, 2)

    mfe_r = 0.0
    mae_r = 0.0
    fvg_retested = False if (fvg_bottom is not None and fvg_top is not None) else None
    counterfactual: Optional[str] = None

    if bars_after and risk > 0:
        for b in bars_after:
            fav = (b.high - entry_price) if is_buy else (entry_price - b.low)
            adv = (entry_price - b.low) if is_buy else (b.high - entry_price)
            mfe_r = max(mfe_r, fav / risk)
            mae_r = max(mae_r, adv / risk)
            if fvg_bottom is not None and fvg_top is not None:
                if b.low <= fvg_top and b.high >= fvg_bottom:
                    fvg_retested = True
            if counterfactual is None and signal_status in ("EXPIRED", "CANCELLED") and trade_status is None:
                sl_hit = (b.low <= sl) if is_buy else (b.high >= sl)
                tp_hit = (b.high >= tp1) if is_buy else (b.low <= tp1)
                if sl_hit:
                    counterfactual = "SL_WOULD_HIT"
                elif tp_hit:
                    counterfactual = "TP1_WOULD_HIT"
        if counterfactual is None and signal_status in ("EXPIRED", "CANCELLED") and trade_status is None:
            counterfactual = "NO_HIT_IN_WINDOW"

    mfe_r_val = round(mfe_r, 2) if bars_after and risk > 0 else None
    mae_r_val = round(mae_r, 2) if bars_after and risk > 0 else None

    tags: List[Dict[str, str]] = []
    if sl_atr_ratio is not None:
        if sl_atr_ratio >= max(3.5, r_max_atr * 0.78):
            tags.append({
                "tone": "warn",
                "code": "WIDE_SL",
                "text": f"Geniş Stop ({sl_atr_ratio}× ATR)",
                "detail": "Stop mesafesi R bandının üst ucuna yakın; giriş bacağı genişlemiş.",
            })
        elif sl_atr_ratio <= max(1.2, r_min_atr * 1.15):
            tags.append({
                "tone": "warn",
                "code": "TIGHT_SL",
                "text": f"Dar Stop ({sl_atr_ratio}× ATR)",
                "detail": "Yapısal stop normal gürültüye karşı görece dar kalmış.",
            })

    if chase_atr is not None and chase_atr >= 1.0:
        tags.append({
            "tone": "warn",
            "code": "FVG_CHASE",
            "text": f"FVG Dışı Giriş (+{chase_atr}× ATR)",
            "detail": "CHoCH kapanış girişi Bacak FVG bölgesinden uzaklaşmış.",
        })

    if barrier_r is not None and barrier_r < 1.9:
        tags.append({
            "tone": "warn",
            "code": "LIQUIDITY_BARRIER",
            "text": f"TP1 Önünde Likidite ({barrier_r}R)",
            "detail": f"2.0R hedefinden önce {barrier_r}R mesafede kırılmamış karşıt swing mevcut.",
        })

    if mfe_r_val is not None and mfe_r_val >= 1.0 and pnl is not None and pnl < 0:
        tags.insert(0, {
            "tone": "info",
            "code": "MFE_REVERSAL",
            "text": f"+{mfe_r_val}R Gördü → SL",
            "detail": "Fiyat hedef yönünde en az 1R ilerledikten sonra geri dönüp stoba çarptı.",
        })
    elif fvg_retested is True and pnl is not None and pnl > 0:
        tags.insert(0, {
            "tone": "ok",
            "code": "CLEAN_RETEST",
            "text": "Temiz FVG Retest",
            "detail": "Fiyat Bacak FVG bölgesini test edip TP1'e ulaştı.",
        })

    if counterfactual == "TP1_WOULD_HIT":
        tags.insert(0, {
            "tone": "info",
            "code": "MISSED_WINNER",
            "text": "Girseydi +2.0R (TP1)",
            "detail": "İşleme dönüşmedi; ancak sonraki pencerede TP1 seviyesine ulaştı.",
        })
    elif counterfactual == "SL_WOULD_HIT":
        tags.insert(0, {
            "tone": "ok",
            "code": "AVOIDED_LOSS",
            "text": "Korundu (-1.0R Önlenmiş)",
            "detail": "Sinyal kapandı/düştü; sonraki pencerede fiyat SL seviyesini kırdı.",
        })

    return {
        "sl_atr_ratio": sl_atr_ratio,
        "chase_atr": chase_atr,
        "barrier_r": barrier_r,
        "mfe_r": mfe_r_val,
        "mae_r": mae_r_val,
        "fvg_retested": fvg_retested,
        "counterfactual": counterfactual,
        "tags": tags[:4],
    }
```

**Step 3 (GREEN + Commit):**
Run: `env -u PYTHONHOME PYTHONPATH=. .venv/bin/pytest tests/test_signals_view.py -v`
Expected: `3 passed`
```bash
git add src/smc/sweep_anatomy.py tests/test_signals_view.py
git commit -m "feat(smc): add read-only sweep_anatomy geometry and diagnostics module"
```

---

### Task 2: Sinyaller Veri Servisi (`src/execution/signals_view_service.py`)

**Files:**
- Create: `src/execution/signals_view_service.py`
- Modify: `tests/test_signals_view.py` (ek 3 API/servis testi eklenir; Task 3 ile birlikte yeşile döner veya servis fonksiyonları doğrudan test edilir)

**Step 1 (RED):** `tests/test_signals_view.py` sonuna `sig_api` fixture + `test_signals_feed_filters_meaningful_vs_all_and_merges_open_orders`, `test_signal_chart_detail_uses_biquote_without_cross_feed`, `test_live_chart_endpoint_prefers_memory_cache_and_zero_extra_fetch` testlerini ekle (kapsam: scratch `tests/test_signals_view.py:150-291`).
Run: `env -u PYTHONHOME PYTHONPATH=. .venv/bin/pytest tests/test_signals_view.py -k "feed or detail or live_chart" -q --tb=line`
Expected: `3 errors` (`ModuleNotFoundError: No module named 'src.execution.signals_view_service'`).

**Step 2 (Implement):** `src/execution/signals_view_service.py` dosyasını oluştur:
```python
"""Sinyaller sayfası veri ve grafik servisi (mevcut motorlardan izole, sıfır ek döngü).

Sol sidebar listesi (/feed), tekil sinyal grafik detayı (/signal/{id}),
açık/kapalı işlem grafik detayı (/trade/{id}) ve canlı parite yapısı (/live/{symbol})
tek yerden ve RAM/parquet LRU önbelleğiyle sunulur.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

import polars as pl

from src.backtest.paths import market_dir
from src.common.types import OHLCVBar, TimeFrame
from src.execution.signal_lifecycle import REASON_LABELS_TR
from src.ingestion.live_feed import SYMBOL_ALIAS_MAP, fetch_biquote_bars
from src.smc import sweep_anatomy as sa
from src.smc import sweep_reversal as sr


_BIQUOTE_DF_CACHE: Dict[Tuple[str, str, str, float], pl.DataFrame] = {}
_BIQUOTE_CACHE_MAX = 16

_TF_ENUM = {"M15": TimeFrame.M15, "H1": TimeFrame.H1, "H4": TimeFrame.H4}
_TF_SECONDS = {"M15": 900, "H1": 3600, "H4": 14400}


def normalize_symbol(symbol: Optional[str]) -> str:
    s = (symbol or "").strip().upper()
    if s in ("USTEC", "US100", "NDX"):
        return "NAS100"
    return s


def _symbol_match(a: Optional[str], b: Optional[str]) -> bool:
    return normalize_symbol(a) == normalize_symbol(b)


def _parse_dt(val: Optional[str]) -> Optional[datetime]:
    if not val:
        return None
    dt = datetime.fromisoformat(val)
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _is_smc_signal(sig: Dict[str, Any]) -> bool:
    reason = str(sig.get("reason") or "")
    return reason.startswith("Sweep+CHoCH") or bool(sig.get("zone_key"))


def _price_decimals(symbol: str) -> int:
    s = normalize_symbol(symbol)
    if "XAU" in s or "NAS" in s or "US30" in s or "SPX" in s:
        return 2
    if "JPY" in s:
        return 3
    return 5


def _load_parquet_series(symbol: str, src_iv: str) -> pl.DataFrame:
    bdir = market_dir() / "biquote"
    if not bdir.exists():
        return pl.DataFrame()
    sym_u = normalize_symbol(symbol)
    candidates = [sym_u]
    alias = SYMBOL_ALIAS_MAP.get(sym_u)
    if alias and alias not in candidates:
        candidates.append(alias)

    files = []
    for c in candidates:
        iv_dir = bdir / c / src_iv
        if iv_dir.exists():
            files = sorted(iv_dir.glob("*.parquet"))
            if files:
                break
    if not files:
        return pl.DataFrame()

    max_mtime = max(f.stat().st_mtime for f in files)
    cache_key = (str(bdir), sym_u, src_iv, max_mtime)
    cached = _BIQUOTE_DF_CACHE.get(cache_key)
    if cached is not None:
        return cached

    df = pl.concat([pl.read_parquet(f) for f in files]).unique(subset="ts", keep="last").sort("ts")
    if len(_BIQUOTE_DF_CACHE) >= _BIQUOTE_CACHE_MAX:
        _BIQUOTE_DF_CACHE.pop(next(iter(_BIQUOTE_DF_CACHE)))
    _BIQUOTE_DF_CACHE[cache_key] = df
    return df


def _df_to_bars(df: pl.DataFrame, symbol: str, tf: TimeFrame) -> List[OHLCVBar]:
    if df.is_empty():
        return []
    out: List[OHLCVBar] = []
    for r in df.iter_rows(named=True):
        ts = r["ts"]
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=timezone.utc)
        else:
            ts = ts.astimezone(timezone.utc)
        out.append(
            OHLCVBar(
                symbol=symbol,
                timeframe=tf,
                timestamp=ts,
                open=float(r["open"]),
                high=float(r["high"]),
                low=float(r["low"]),
                close=float(r["close"]),
                volume=float(r.get("volume") or 100.0),
                is_open=False,
            )
        )
    return out


def load_biquote_window_bars(
    symbol: str,
    tf_str: str,
    start_dt: datetime,
    end_dt: datetime,
    *,
    now_dt: Optional[datetime] = None,
    live_bars: Optional[List[OHLCVBar]] = None,
) -> Tuple[List[OHLCVBar], str]:
    """Biquote arşivinden (ve çok tazeyse Biquote canlısından) belirtilen penceredeki mumları döner.

    Dukascopy/Yahoo verisi ASLA karıştırılmaz. Arşiv pencereyi kapsamıyorsa dürüstçe boş döner.
    """
    tf = _TF_ENUM.get(tf_str.upper(), TimeFrame.H1)
    src_iv = "5m" if tf == TimeFrame.M15 else "1h"
    df = _load_parquet_series(symbol, src_iv)
    if df.is_empty() and tf != TimeFrame.M15:
        df = _load_parquet_series(symbol, "5m")
        src_iv = "5m"

    bars_map: Dict[datetime, OHLCVBar] = {}
    if not df.is_empty():
        target_iv = "15m" if tf == TimeFrame.M15 else ("4h" if tf == TimeFrame.H4 else "1h")
        if src_iv != target_iv:
            df = (
                df.sort("ts")
                .group_by(pl.col("ts").dt.truncate(target_iv).alias("ts"), maintain_order=True)
                .agg([
                    pl.col("open").first().alias("open"),
                    pl.col("high").max().alias("high"),
                    pl.col("low").min().alias("low"),
                    pl.col("close").last().alias("close"),
                    pl.col("volume").sum().alias("volume"),
                ])
                .sort("ts")
            )
        sub = df.filter((pl.col("ts") >= start_dt) & (pl.col("ts") <= end_dt))
        for b in _df_to_bars(sub, normalize_symbol(symbol), tf):
            bars_map[b.timestamp] = b

    ref_now = now_dt or datetime.now(timezone.utc)
    if end_dt >= ref_now - timedelta(days=7):
        extra = live_bars
        if extra is None and not bars_map:
            extra = fetch_biquote_bars(normalize_symbol(symbol), tf, limit=200)
        elif extra is None and bars_map:
            newest = max(bars_map.keys())
            if end_dt - newest > timedelta(seconds=_TF_SECONDS.get(tf.value, 3600)):
                extra = fetch_biquote_bars(normalize_symbol(symbol), tf, limit=200)
        for b in extra or []:
            ts = b.timestamp if b.timestamp.tzinfo else b.timestamp.replace(tzinfo=timezone.utc)
            ts = ts.astimezone(timezone.utc)
            if start_dt <= ts <= end_dt:
                bars_map[ts] = b

    if not bars_map:
        return [], "no_biquote_archive"

    ordered = [bars_map[k] for k in sorted(bars_map.keys())]
    return ordered, "biquote"


def _candles_payload(bars: List[OHLCVBar]) -> List[Dict[str, Any]]:
    return [
        {
            "time": int(b.timestamp.timestamp()),
            "open": b.open,
            "high": b.high,
            "low": b.low,
            "close": b.close,
            "volume": b.volume,
        }
        for b in bars
    ]


def _trade_r(trade: Optional[Dict[str, Any]]) -> Optional[float]:
    if not trade or trade.get("pnl") is None:
        return None
    from src.execution.autopilot_engine import calculate_trade_metrics
    try:
        _, _, risk_usd, _, _, _ = calculate_trade_metrics(
            trade["symbol"],
            trade["direction"],
            float(trade["entry_price"]),
            float(trade["stop_loss"]),
            float(trade["stop_loss"]),
            float(trade["take_profit"]),
            float(trade["lot_size"]),
        )
        if risk_usd > 0:
            return round(float(trade["pnl"]) / risk_usd, 2)
    except Exception:
        return None
    return None


def _all_trades_by_uid(db: Any) -> Dict[str, Dict[str, Any]]:
    by_uid: Dict[str, Dict[str, Any]] = {}
    for t in db.get_closed_trades(limit=500):
        uid = t.get("signal_uid")
        if uid and uid not in by_uid:
            by_uid[uid] = t
    for t in db.get_open_trades():
        uid = t.get("signal_uid")
        if uid:
            by_uid[uid] = t
    return by_uid


def build_signals_feed(
    db: Any,
    autopilot: Any,
    *,
    filter_mode: str = "meaningful",
    symbol: str = "ALL",
    limit: int = 120,
) -> Dict[str, Any]:
    """Sol sidebar için Canlı (Açık Emirler + Aktif Sinyaller + Radar) ve Geçmiş listesi."""
    sym_filter = normalize_symbol(symbol) if symbol and symbol.upper() != "ALL" else "ALL"
    all_sigs = db.get_signals(limit=2000)
    trades_by_uid = _all_trades_by_uid(db)
    sig_by_uid = {s["signal_uid"]: s for s in all_sigs if s.get("signal_uid")}

    live_positions = autopilot.get_live_positions()
    open_orders: List[Dict[str, Any]] = []
    open_uids = set()
    for p in live_positions:
        sym_u = normalize_symbol(p.symbol)
        if sym_filter != "ALL" and sym_u != sym_filter:
            continue
        linked_sig = sig_by_uid.get(p.signal_uid) if p.signal_uid else None
        if p.signal_uid:
            open_uids.add(p.signal_uid)
        r_live = round(float(p.pnl) / float(p.max_risk_usd), 2) if p.max_risk_usd > 0 else 0.0
        open_orders.append({
            "kind": "open_order",
            "trade_id": p.id,
            "signal_id": linked_sig["id"] if linked_sig else None,
            "signal_uid": p.signal_uid,
            "symbol": sym_u,
            "direction": p.direction,
            "status": "OPEN",
            "fsm_state": p.fsm_state,
            "strategy_core": "sweep_reversal" if (linked_sig and _is_smc_signal(linked_sig)) else "legacy",
            "entry_price": p.entry_price,
            "current_price": p.current_price,
            "sl": p.sl,
            "tp1": p.tp1,
            "tp2": p.tp2,
            "lot_size": p.lot_size,
            "pnl": p.pnl,
            "pnl_pct": p.pnl_pct,
            "r_live": r_live,
            "holding_minutes": p.holding_minutes,
            "distance_to_sl_pips": p.distance_to_sl_pips,
            "distance_to_tp_pips": p.distance_to_tp_pips,
            "created_at": p.entry_time,
        })

    active_signals: List[Dict[str, Any]] = []
    history_all: List[Dict[str, Any]] = []
    counts = {
        "open_orders": len(open_orders),
        "active_signals": 0,
        "meaningful_history": 0,
        "smc_total": 0,
        "legacy_executed": 0,
        "all_history": 0,
    }

    price_cache: Dict[str, Optional[float]] = {}
    for s in all_sigs:
        sym_u = normalize_symbol(s["symbol"])
        uid = s.get("signal_uid")
        is_smc = _is_smc_signal(s)
        st = (s.get("status") or "").upper()
        linked_trade = trades_by_uid.get(uid) if uid else None

        if st == "ACTIVE":
            if uid and uid in open_uids:
                continue
            if sym_filter != "ALL" and sym_u != sym_filter:
                continue
            if sym_u not in price_cache:
                p_val = autopilot.get_realtime_price(sym_u, fallback_price=None, allow_cache=False)
                price_cache[sym_u] = p_val if p_val and p_val > 0 else None
            verdict, live_px = autopilot.evaluate_signal_now(s, live_price=price_cache[sym_u])
            active_signals.append({
                "kind": "active_signal",
                "signal_id": s["id"],
                "signal_uid": uid,
                "symbol": sym_u,
                "direction": s["direction"],
                "status": "ACTIVE",
                "score": s["score"],
                "strategy_core": "sweep_reversal" if is_smc else "legacy",
                "entry_price": s["entry_price"],
                "sl": s["stop_loss"],
                "tp1": s["take_profit_1"],
                "tp2": s["take_profit_2"],
                "created_at": s["created_at"],
                "expires_at": s.get("expires_at"),
                "valid": verdict.valid,
                "remaining_sec": verdict.remaining_sec,
                "drift_r": verdict.drift_r,
                "live_price": live_px,
                "pending_label": REASON_LABELS_TR.get(verdict.reason) if verdict.reason else None,
            })
            continue

        if linked_trade and linked_trade.get("status") == "OPEN":
            continue
        if sym_filter != "ALL" and sym_u != sym_filter:
            continue

        counts["all_history"] += 1
        if is_smc:
            counts["smc_total"] += 1
        elif st == "EXECUTED":
            counts["legacy_executed"] += 1

        is_meaningful = is_smc or (st == "EXECUTED")
        if is_meaningful:
            counts["meaningful_history"] += 1

        if filter_mode == "smc" and not is_smc:
            continue
        if filter_mode == "meaningful" and not is_meaningful:
            continue

        inv_reason = s.get("invalidation_reason")
        history_all.append({
            "kind": "history_signal",
            "signal_id": s["id"],
            "signal_uid": uid,
            "symbol": sym_u,
            "direction": s["direction"],
            "status": st,
            "score": s["score"],
            "strategy_core": "sweep_reversal" if is_smc else "legacy",
            "entry_price": s["entry_price"],
            "sl": s["stop_loss"],
            "tp1": s["take_profit_1"],
            "tp2": s["take_profit_2"],
            "created_at": s["created_at"],
            "closed_at": s.get("closed_at"),
            "invalidation_reason": inv_reason,
            "invalidation_label": REASON_LABELS_TR.get(inv_reason, inv_reason) if inv_reason else None,
            "trade": None
            if not linked_trade
            else {
                "id": linked_trade["id"],
                "status": linked_trade["status"],
                "entry_price": linked_trade["entry_price"],
                "exit_price": linked_trade.get("exit_price"),
                "pnl": linked_trade.get("pnl"),
                "r_multiple": _trade_r(linked_trade),
                "exit_reason": linked_trade.get("exit_reason"),
                "exit_time": linked_trade.get("exit_time"),
            },
        })

    counts["active_signals"] = len(active_signals)
    counts["live_total"] = counts["open_orders"] + counts["active_signals"]

    cached_radar = getattr(getattr(autopilot, "screener", None), "cached_radar", {}) or {}
    open_syms = {o["symbol"] for o in open_orders}
    radar_pairs: List[Dict[str, Any]] = []
    for raw_sym in autopilot.get_watchlist():
        sym_u = normalize_symbol(raw_sym)
        if sym_filter != "ALL" and sym_u != sym_filter:
            continue
        cand = cached_radar.get(sym_u) or cached_radar.get(SYMBOL_ALIAS_MAP.get(sym_u, sym_u))
        live_px = autopilot.get_realtime_price(sym_u, fallback_price=(cand.price if cand else None), allow_cache=True)
        radar_pairs.append({
            "kind": "live_radar",
            "symbol": sym_u,
            "price": round(float(live_px), _price_decimals(sym_u)) if live_px else None,
            "setup": cand.setup if cand else "NONE",
            "score": cand.score if cand else 0,
            "reason": cand.reason if cand else "Tarama bekleniyor",
            "strategy_core": cand.strategy_core if cand else getattr(autopilot.exp_cfg, "strategy_core", "sweep_reversal"),
            "has_open_position": sym_u in open_syms,
        })

    return {
        "counts": counts,
        "open_orders": open_orders,
        "active_signals": active_signals,
        "history_signals": history_all[: max(1, min(limit, 300))],
        "radar_pairs": radar_pairs,
        "filter_mode": filter_mode,
        "symbol": sym_filter,
    }


def _reconstruct_signal_view(
    db: Any,
    autopilot: Any,
    live_engine: Any,
    sig: Dict[str, Any],
    trade: Optional[Dict[str, Any]],
    tf: str = "H1",
) -> Dict[str, Any]:
    sym_u = normalize_symbol(sig["symbol"])
    tf_u = tf.upper()
    if tf_u not in _TF_ENUM:
        raise ValueError(f"Desteklenmeyen zaman dilimi: {tf}")

    now_dt = autopilot.clock.now().astimezone(timezone.utc)
    created_dt = _parse_dt(sig["created_at"]) or now_dt
    exit_dt = _parse_dt(trade.get("exit_time")) if (trade and trade.get("exit_time")) else None
    is_open_trade = bool(trade and trade.get("status") == "OPEN")
    is_live_item = (sig.get("status") == "ACTIVE") or is_open_trade

    tf_sec = _TF_SECONDS[tf_u]
    start_dt = created_dt - timedelta(seconds=tf_sec * 85)
    if is_live_item:
        end_dt = now_dt + timedelta(hours=1)
    elif exit_dt is not None:
        end_dt = exit_dt + timedelta(seconds=tf_sec * 12)
    else:
        end_dt = min(now_dt + timedelta(hours=1), created_dt + timedelta(hours=48))

    mem_bars = None
    if is_live_item and live_engine is not None and _symbol_match(getattr(live_engine, "primary_symbol", None), sym_u):
        mem_bars = (getattr(live_engine, "cached_bars", {}) or {}).get(_TF_ENUM[tf_u])
    if mem_bars is None and is_live_item and tf_u == "H1":
        sc = getattr(autopilot, "screener", None)
        last_bars = getattr(sc, "last_bars", {}) or {}
        mem_bars = last_bars.get(sym_u) or last_bars.get(SYMBOL_ALIAS_MAP.get(sym_u, sym_u))

    display_bars, source_lbl = load_biquote_window_bars(
        sym_u, tf_u, start_dt, end_dt, now_dt=now_dt, live_bars=mem_bars
    )

    h1_bars_all = display_bars
    if tf_u != "H1":
        h1_mem = None
        sc = getattr(autopilot, "screener", None)
        if is_live_item and sc is not None:
            last_bars = getattr(sc, "last_bars", {}) or {}
            h1_mem = last_bars.get(sym_u) or last_bars.get(SYMBOL_ALIAS_MAP.get(sym_u, sym_u))
        h1_bars_all, _ = load_biquote_window_bars(
            sym_u, "H1", created_dt - timedelta(hours=110), end_dt, now_dt=now_dt, live_bars=h1_mem
        )

    is_smc = _is_smc_signal(sig)
    entry_ref = float((trade or {}).get("entry_price") or sig["entry_price"])
    sl_ref = float((trade or {}).get("stop_loss") or sig["stop_loss"])
    tp1_ref = float((trade or {}).get("take_profit") or sig["take_profit_1"])
    tp2_ref = float(sig.get("take_profit_2") or (entry_ref + 2 * (tp1_ref - entry_ref)))

    geometry: Optional[Dict[str, Any]] = None
    barrier: Optional[Dict[str, Any]] = None
    atr14 = 0.0

    h1_until_signal = sr.closed_bars(h1_bars_all, created_dt, tf_hours=1) if h1_bars_all else []
    if is_smc and len(h1_until_signal) >= 40:
        exp = getattr(autopilot, "exp_cfg", None)
        r_min = exp.r_min_atr if exp else 1.0
        r_max = max(exp.r_max_atr if exp else 4.5, 4.5)
        params = sr.Params(r_min_atr=r_min, r_max_atr=r_max)
        geometry = sa.extract_sweep_geometry(
            h1_until_signal[-100:],
            params=params,
            entry_mode=exp.entry_mode if exp else "confirm",
            live_price=entry_ref,
            symbol=sym_u,
        )
        if geometry:
            atr14 = float(geometry.get("atr14") or 0.0)
            barrier = geometry.get("barrier")
    elif not is_smc:
        geometry = sa.parse_legacy_reason_zones(str(sig.get("reason") or ""))
        if len(h1_until_signal) >= 15:
            atr_vals = sr.atr(h1_until_signal, 14)
            atr14 = float(atr_vals[-1]) if atr_vals else 0.0
            barrier = sa.nearest_opposing_liquidity(h1_until_signal, sig["direction"], entry_ref, atr14, symbol=sym_u)

    eval_end = exit_dt or min(now_dt, created_dt + timedelta(hours=48))
    bars_after_5m, _ = load_biquote_window_bars(sym_u, "M15", created_dt, eval_end, now_dt=now_dt, live_bars=[])
    bars_after = bars_after_5m or [
        b for b in (h1_bars_all or display_bars)
        if b.timestamp >= created_dt.replace(minute=0, second=0, microsecond=0) and b.timestamp <= eval_end
    ]

    diagnostics = sa.evaluate_signal_diagnostics(
        bars_after,
        direction=sig["direction"],
        entry_price=entry_ref,
        sl=sl_ref,
        tp1=tp1_ref,
        atr14=atr14,
        geometry=geometry,
        barrier=barrier,
        signal_status=sig.get("status") or "ACTIVE",
        trade_status=trade.get("status") if trade else None,
        pnl=trade.get("pnl") if trade else None,
    )

    live_pos_dump = None
    if is_open_trade and trade:
        live_match = next((p for p in autopilot.get_live_positions() if p.id == trade["id"]), None)
        if live_match:
            live_pos_dump = live_match.model_dump()

    sig_out = dict(sig)
    sig_out["symbol"] = sym_u
    sig_out["strategy_core"] = "sweep_reversal" if is_smc else "legacy"
    sig_out["invalidation_label"] = (
        REASON_LABELS_TR.get(sig.get("invalidation_reason"), sig.get("invalidation_reason"))
        if sig.get("invalidation_reason")
        else None
    )
    if sig.get("status") == "ACTIVE":
        verdict, live_px = autopilot.evaluate_signal_now(sig)
        sig_out["valid"] = verdict.valid
        sig_out["remaining_sec"] = verdict.remaining_sec
        sig_out["drift_r"] = verdict.drift_r
        sig_out["live_price"] = live_px
        sig_out["pending_label"] = REASON_LABELS_TR.get(verdict.reason) if verdict.reason else None

    timeline = db.get_signal_timeline(sig["signal_uid"]) if sig.get("signal_uid") else []
    trade_out = None
    if trade:
        trade_out = dict(trade)
        trade_out["r_multiple"] = _trade_r(trade)
        if live_pos_dump:
            trade_out["live"] = live_pos_dump

    notice = None
    if not display_bars:
        notice = "Bu kayıt Biquote arşiv başlangıcından (25.11.2026) öncesine ait olduğu için mum grafiği bulunamadı."

    return {
        "kind": "open_order" if is_open_trade else ("active_signal" if sig.get("status") == "ACTIVE" else "history_signal"),
        "symbol": sym_u,
        "timeframe": tf_u,
        "is_live": is_live_item,
        "has_candles": len(display_bars) > 0,
        "candle_source": source_lbl,
        "candle_notice": notice,
        "candles": _candles_payload(display_bars),
        "signal": sig_out,
        "trade": trade_out,
        "structure": geometry,
        "barrier": barrier,
        "diagnostics": diagnostics,
        "timeline": timeline[-12:],
        "levels": {
            "entry": entry_ref,
            "sl": sl_ref,
            "tp1": tp1_ref,
            "tp2": tp2_ref,
            "decimals": _price_decimals(sym_u),
        },
    }


def build_signal_chart_detail(
    db: Any,
    autopilot: Any,
    live_engine: Any,
    signal_id: int,
    tf: str = "H1",
) -> Optional[Dict[str, Any]]:
    sig = db.get_signal(signal_id)
    if not sig:
        return None
    trades_by_uid = _all_trades_by_uid(db)
    trade = trades_by_uid.get(sig.get("signal_uid")) if sig.get("signal_uid") else None
    return _reconstruct_signal_view(db, autopilot, live_engine, sig, trade, tf=tf)


def build_trade_chart_detail(
    db: Any,
    autopilot: Any,
    live_engine: Any,
    trade_id: int,
    tf: str = "H1",
) -> Optional[Dict[str, Any]]:
    all_trades = db.get_open_trades() + db.get_closed_trades(limit=500)
    trade = next((t for t in all_trades if t["id"] == trade_id), None)
    if not trade:
        return None
    sig = None
    if trade.get("signal_uid"):
        sig = next((s for s in db.get_signals(limit=2000) if s.get("signal_uid") == trade["signal_uid"]), None)
    if sig is not None:
        return _reconstruct_signal_view(db, autopilot, live_engine, sig, trade, tf=tf)
    synth_sig = {
        "id": None,
        "signal_uid": trade.get("signal_uid"),
        "symbol": trade["symbol"],
        "timeframe": "H1",
        "direction": trade["direction"],
        "entry_price": trade["entry_price"],
        "stop_loss": trade["stop_loss"],
        "take_profit_1": trade["take_profit"],
        "take_profit_2": trade["entry_price"] + 2.0 * (trade["take_profit"] - trade["entry_price"]),
        "score": 85,
        "reason": "Açık / Kayıtlı İşlem",
        "status": "EXECUTED",
        "created_at": trade["entry_time"],
        "closed_at": trade.get("exit_time"),
    }
    return _reconstruct_signal_view(db, autopilot, live_engine, synth_sig, trade, tf=tf)


def build_live_symbol_chart_detail(
    db: Any,
    autopilot: Any,
    live_engine: Any,
    symbol: str,
    tf: str = "H1",
) -> Dict[str, Any]:
    sym_u = normalize_symbol(symbol)
    tf_u = tf.upper()
    if tf_u not in _TF_ENUM:
        raise ValueError(f"Desteklenmeyen zaman dilimi: {tf}")
    tf_enum = _TF_ENUM[tf_u]
    now_dt = autopilot.clock.now().astimezone(timezone.utc)

    open_match = next((t for t in db.get_open_trades() if _symbol_match(t["symbol"], sym_u)), None)
    if open_match:
        res = build_trade_chart_detail(db, autopilot, live_engine, open_match["id"], tf=tf_u)
        if res is not None:
            return res

    active_match = next((s for s in db.get_signals(status="ACTIVE", limit=50) if _symbol_match(s["symbol"], sym_u)), None)
    if active_match:
        res = build_signal_chart_detail(db, autopilot, live_engine, active_match["id"], tf=tf_u)
        if res is not None:
            return res

    display_bars: List[OHLCVBar] = []
    if live_engine is not None and _symbol_match(getattr(live_engine, "primary_symbol", None), sym_u):
        display_bars = list((getattr(live_engine, "cached_bars", {}) or {}).get(tf_enum) or [])

    sc = getattr(autopilot, "screener", None)
    h1_bars: List[OHLCVBar] = []
    if sc is not None:
        last_bars = getattr(sc, "last_bars", {}) or {}
        h1_bars = list(last_bars.get(sym_u) or last_bars.get(SYMBOL_ALIAS_MAP.get(sym_u, sym_u)) or [])
    if tf_u == "H1" and not display_bars and h1_bars:
        display_bars = list(h1_bars)

    if not display_bars:
        start_dt = now_dt - timedelta(seconds=_TF_SECONDS[tf_u] * 120)
        display_bars, _ = load_biquote_window_bars(sym_u, tf_u, start_dt, now_dt + timedelta(hours=1), now_dt=now_dt)
    if not h1_bars:
        if tf_u == "H1":
            h1_bars = list(display_bars)
        else:
            h1_bars, _ = load_biquote_window_bars(
                sym_u, "H1", now_dt - timedelta(hours=120), now_dt + timedelta(hours=1), now_dt=now_dt
            )

    live_px = autopilot.get_realtime_price(sym_u, fallback_price=(display_bars[-1].close if display_bars else None), allow_cache=True)
    closed_h1 = sr.closed_bars(h1_bars, now_dt, tf_hours=1) if h1_bars else []
    exp = getattr(autopilot, "exp_cfg", None)
    params = sr.Params(
        r_min_atr=exp.r_min_atr if exp else 1.0,
        r_max_atr=exp.r_max_atr if exp else 4.5,
    )
    radar = sa.inspect_live_radar_structure(
        closed_h1[-100:],
        live_price=float(live_px or 0.0),
        params=params,
        entry_mode=exp.entry_mode if exp else "confirm",
        symbol=sym_u,
    )

    return {
        "kind": "live_radar",
        "symbol": sym_u,
        "timeframe": tf_u,
        "is_live": True,
        "has_candles": len(display_bars) > 0,
        "candle_source": "memory_or_biquote",
        "candle_notice": None if display_bars else "Bu parite için mum verisi bekleniyor.",
        "candles": _candles_payload(display_bars),
        "live_price": round(float(live_px), _price_decimals(sym_u)) if live_px else None,
        "signal": None,
        "trade": None,
        "structure": radar.get("geometry"),
        "radar": radar,
        "barrier": (radar.get("geometry") or {}).get("barrier"),
        "diagnostics": None,
        "timeline": [],
        "levels": {"decimals": _price_decimals(sym_u)},
    }
```

---

### Task 3: İzole Sinyaller API Rotaları (`src/api/signals_routes.py` + `src/api/main.py`)

**Files:**
- Create: `src/api/signals_routes.py`
- Modify: `src/api/main.py` (`app.include_router(bt_router)` altına `signals_router` ekle)
- Test: `tests/test_signals_view.py` (tüm 6 test)

**Step 1:** `src/api/signals_routes.py` dosyasını oluştur:
```python
"""Sinyaller sayfası API rotaları (/api/v1/signals-view) — mevcut rotalardan izole."""
from fastapi import APIRouter, HTTPException, Query

from src.execution import signals_view_service as svc

signals_router = APIRouter(prefix="/api/v1/signals-view", tags=["signals-view"])


@signals_router.get("/feed")
def get_signals_feed(
    filter_mode: str = Query("meaningful", pattern="^(meaningful|smc|all)$"),
    symbol: str = Query("ALL"),
    limit: int = Query(120, ge=1, le=300),
):
    from src.api.routes import autopilot_engine, db

    return svc.build_signals_feed(
        db, autopilot_engine, filter_mode=filter_mode, symbol=symbol, limit=limit
    )


@signals_router.get("/signal/{signal_id}")
def get_signal_chart_detail(signal_id: int, tf: str = Query("H1")):
    from src.api.routes import autopilot_engine, db, live_engine

    try:
        res = svc.build_signal_chart_detail(db, autopilot_engine, live_engine, signal_id, tf=tf)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    if res is None:
        raise HTTPException(status_code=404, detail=f"Sinyal #{signal_id} bulunamadı.")
    return res


@signals_router.get("/trade/{trade_id}")
def get_trade_chart_detail(trade_id: int, tf: str = Query("H1")):
    from src.api.routes import autopilot_engine, db, live_engine

    try:
        res = svc.build_trade_chart_detail(db, autopilot_engine, live_engine, trade_id, tf=tf)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    if res is None:
        raise HTTPException(status_code=404, detail=f"İşlem #{trade_id} bulunamadı.")
    return res


@signals_router.get("/live/{symbol}")
def get_live_symbol_chart_detail(symbol: str, tf: str = Query("H1")):
    from src.api.routes import autopilot_engine, db, live_engine

    try:
        return svc.build_live_symbol_chart_detail(db, autopilot_engine, live_engine, symbol, tf=tf)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
```

**Step 2:** `src/api/main.py` içinde `app.include_router(bt_router)` altına ekle:
```python
    from src.api.signals_routes import signals_router
    app.include_router(signals_router)
```

**Step 3 (GREEN + Commit):**
Run: `env -u PYTHONHOME PYTHONPATH=. .venv/bin/pytest tests/test_signals_view.py -v`
Expected: `6 passed`
```bash
git add src/execution/signals_view_service.py src/api/signals_routes.py src/api/main.py tests/test_signals_view.py
git commit -m "feat(api): add isolated signals-view service and endpoints"
```

---

### Task 4: Modüler Frontend Sinyal Bileşenleri (`ui/signals/*.js`)

**Files:**
- Create: `ui/signals/signals_state.js`
- Create: `ui/signals/signals_chart_overlays.js`
- Create: `ui/signals/signals_sidebar.js`
- Create: `ui/signals/signals_chart.js`
- Create: `ui/signals/signals_inspector.js`
- Create: `ui/signals/signals_page.js`
- Create: `tests/test_ui_signals_page.py`

**Step 1 (RED):** `tests/test_ui_signals_page.py` dosyasını oluştur:
```python
"""Sinyaller sayfası modüler UI sözleşme ve DOM izolasyon testleri."""
import re
from pathlib import Path

UI_HTML = Path("ui/index.html")
SIGNALS_DIR = Path("ui/signals")

SIGNAL_MODULES = [
    "signals_state.js",
    "signals_chart_overlays.js",
    "signals_sidebar.js",
    "signals_chart.js",
    "signals_inspector.js",
    "signals_page.js",
]


def test_modular_signal_scripts_exist_and_loaded():
    html = UI_HTML.read_text(encoding="utf-8")
    for mod in SIGNAL_MODULES:
        assert (SIGNALS_DIR / mod).exists(), f"ui/signals/{mod} dosyası bulunmalıdır"
        assert f'<script src="/static/signals/{mod}"></script>' in html


def test_operations_renamed_and_signals_tab_isolated():
    html = UI_HTML.read_text(encoding="utf-8")
    nav_op = re.search(r'<button\s+id="nav-operations"[^>]*>(.*?)</button>', html, re.DOTALL)
    assert nav_op is not None
    assert "İşlemler" in nav_op.group(1)
    assert "İşlemler & Sinyaller" not in nav_op.group(1)

    nav_sig = re.search(r'<button\s+id="nav-signals"[^>]*>(.*?)</button>', html, re.DOTALL)
    assert nav_sig is not None
    assert "Sinyaller" in nav_sig.group(1)
    assert 'id="nav-signals-badge"' in nav_sig.group(1)

    for elem_id in (
        "tab-signals", "sig-sidebar", "sig-tab-live", "sig-tab-history",
        "sig-sym-filter", "sig-hist-filter", "sig-list-container",
        "sig-workspace", "sig-chart-container",
        "sig-layer-structure", "sig-layer-fvg", "sig-layer-rr",
        "sig-layer-tp2", "sig-layer-liquidity",
        "sig-structure-card", "sig-metrics-card",
    ):
        assert f'id="{elem_id}"' in html, f"#{elem_id} eksik"

    assert html.count("<div") == html.count("</div>")
```
Run: `env -u PYTHONHOME PYTHONPATH=. .venv/bin/pytest tests/test_ui_signals_page.py -q --tb=line`
Expected: `2 failed`

**Step 2 (Implement):** `ui/signals/` altına scratch ortamında sözdizimi ve headless Chromium akışı doğrulanmış 6 modüler JS dosyasını oluştur (`signals_state.js`, `signals_chart_overlays.js`, `signals_sidebar.js`, `signals_chart.js`, `signals_inspector.js`, `signals_page.js`).
Doğrula:
`for f in ui/signals/*.js; do node --check "$f" && echo "OK $f"; done`
Expected: 6/6 `OK`

```bash
git add ui/signals/
git commit -m "feat(ui): add modular Sinyaller page components under ui/signals/"
```

---

### Task 5: `ui/index.html` Sekme Ayrımı (`İşlemler` & `Sinyaller`) + UI Sözleşme Testleri

**Files:**
- Modify: `ui/index.html` (metin çapalarıyla patch)
- Modify: `tests/test_ui_audit_panel.py` (`test_operations_panel_has_logs_toolbar_after_signals_split`)
- Test: `tests/test_ui_signals_page.py`, `tests/test_ui_sidebar.py`, `tests/test_ui_audit_panel.py`

**`ui/index.html` Patch Çapaları (9 hedefli yama):**
1. `#nav-operations` metni `İşlemler`, hemen altına `#nav-signals` (`Sinyaller` + `#nav-signals-badge`).
2. `#tab-operations` başlığı: `"Sinyalci Mumcu • SMC & FSM İşlemler Masası"`, alt yazı `"Açık Sanal İşlemler, Sanal Kasa ve Denetim Logları"`.
3. `#tab-operations` sağ sütun: `📜 İşlem & Denetim Logları`, `"Sweep+CHoCH • 1:2R"` rozeti + `"Sinyallere Git ↗"` butonu, `#op-logs-toolbar` üzerinden `hidden` kaldırılır.
4. `#tab-knowledge` sonuna (`</main>` öncesine) `#tab-signals` kapsayıcısı eklenir.
5. `switchTab(tab)` listesine `'signals'` ve `SignalsPage.onTabActivated()` eklenir.
6. Açık işlem kartlarına (`renderPositionsData` ve `renderOperationsPositionsData`) `"Yapı ↗"` butonu (`SignalsPage.openTrade(...)`) eklenir.
7. `connectWS()` içinde `market_tick`, `radar_tick`, `positions_tick`, `signals_tick` olayları `SignalsPage`'e bağlanır; `operations` sekmesinde `loadOperationLogs()` doğrudan çağrılır.
8. `loadOperationsData()` ve `loadSignals()` içine `currentOpSignalTab = 'logs'` ve null-guard'lar eklenir.
9. `startApp()` içine `SignalsPage.refreshBadge()` ve `</body>` önüne `/static/signals/*.js` `<script>` etiketleri eklenir.

**Step 1 (GREEN + Commit):**
Run: `env -u PYTHONHOME PYTHONPATH=. .venv/bin/pytest tests -q --tb=line`
Expected: `603 passed`
```bash
git add ui/index.html tests/test_ui_signals_page.py tests/test_ui_audit_panel.py
git commit -m "feat(ui): split Işlemler and Sinyaller tabs with modular workspace"
```

---

### Task 6: Canlı Sunucu Deploy, Headless Chromium CDP & Obsidian Vault Senkronizasyonu

1. Uvicorn PID'yi bulup kapat (`ps aux | grep [u]vicorn` → `kill <pid>`; `run_server.sh` yeniden başlatır), `/api/v1/operations/summary` ve `/api/v1/signals-view/feed` HTTP 200 dönene kadar bekle.
2. Headless Chromium CDP ile masaüstü (`1440×900`) ve mobil (`390×844`) görünümlerde `#nav-signals` tıklama, `#1622 NAS100` grafik + katman çipleri (`TP2` aç/kapa), canlı radar görünümü, `scrollWidth <= clientWidth` ve `Runtime.exceptionThrown == []` kontrolü yap.
3. Obsidian Vault güncelle: `vault/04_Gelisme_ve_Hafiza/Sinyaller_Sayfasi_Ve_Moduler_Yapi_2026-12-05.md` oluştur, `vault/00_Index.md` ve `vault/04_Gelisme_ve_Hafiza/Uygulama_Fazi_ve_Test_Raporu.md` (`toplam_test:: 603_passed`) güncelle ve commit'le.

---

## 5. Risks, Tradeoffs & Mitigations

- **25.11.2026 öncesi legacy sinyaller:** Biquote mum arşivi `2026-11-25`'te başladığı için `24.11` kayıtlarında cross-feed Dukascopy/Yahoo karıştırılmaz; `has_candles=False` ve net Türkçe bilgi gösterilir.
- **Monolitik `ui/index.html` sürtünmesi:** Yeni tüm sinyal arayüzü `ui/signals/*.js` altında tutulup `ui/index.html`'e yalnızca kabuk ve çapa bağlantıları eklendi; eşzamanlı oturum çakışma riski en aza indirildi.
- **Sistem yükü:** Ekstra arka plan polling/döngüsü yok; mumlar yalnızca tıklandığında LRU/RAM önbelleğinden okunuyor.
