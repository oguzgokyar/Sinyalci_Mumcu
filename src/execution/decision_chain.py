"""Tek karar zinciri (INVARIANT 8): sabitler, adım adları, eleme nedenleri ve günlük huni.

Bu modül karar VERMEZ; otopilotun (canlı, elle uygulama ve Backtest Lab aynı motor) verdiği
kararı adım adım adlandırır. Zincirin sayısal kuralları da burada tek yerde durur.
"""
from __future__ import annotations

import gzip
import json
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

MAX_OPEN_POSITIONS = 5
TP_R_MULTIPLE = 2.0
TP2_R_MULTIPLE = 4.0

STAGES: List[Dict[str, str]] = [
    {"id": "data", "title": "Piyasa verisi",
     "plain": "Sembolün kapanmış saatlik (H1) ve dört saatlik (H4) mumları ve canlı fiyatı alınabildi mi?"},
    {"id": "bias", "title": "Yön (H4 yapı)",
     "plain": "Dört saatlik grafikte son yapı kırılımı (BOS/CHoCH) yukarı mı aşağı mı? Yön yoksa işlem aranmaz."},
    {"id": "zone", "title": "Bölge (Order Block + FVG)",
     "plain": "Saatlik grafikte aynı yönde yapı kırılımı, bu hareketin başladığı Order Block ve hareketin arkasında "
              "bıraktığı FVG (boşluk) var mı; bölge hâlâ taze mi?"},
    {"id": "entry", "title": "Giriş (fiyat FVG içinde)",
     "plain": "Fiyat FVG'ye ilk kez geri döndü mü ve stop mesafesi makul mü?"},
    {"id": "shields", "title": "Kalkanlar",
     "plain": "Yeni işlem için uygun an mı? Bekleme süresi, önemli haber, piyasa takvimi, aynı bölgede tekrar işlem ve canlı fiyat kontrol edilir."},
    {"id": "signal", "title": "Sinyal",
     "plain": "Giriş, zarar durdur (SL: Order Block'un ötesi) ve hedef (TP) yazılır; sinyal kaydedilir."},
    {"id": "risk", "title": "Risk kilitleri",
     "plain": "Otopilot açık mı, günlük zarar kilidi, aynı sembolde açık işlem ve açık işlem sınırı kontrol edilir."},
    {"id": "order", "title": "Emir",
     "plain": "Paper (kağıt üzerinde) işlem açılır; SL/TP her 2 saniyede canlı fiyatla izlenir."},
]
STAGE_INDEX = {s["id"]: i for i, s in enumerate(STAGES)}

# Bilinen eksikler: SMC v2 ile kapandıkça buradan silinir (sayfada ⚠ olarak görünür)
STAGE_NOTES: Dict[str, List[str]] = {
    "bias": ["Yön yalnızca son H4 kırılımından; günlük grafik ve premium/discount bakılmıyor."],
    "zone": ["Likidite süpürmesi (sweep) şartı yok."],
    "signal": ["Hedef sabit 2R; karşı likiditeye göre hedef yok.",
               "Lot sabit: stop mesafesi yapıya göre değiştiği için işlem başı $ risk de değişir (risk bazlı lot ayrı karar)."],
}

REASONS: Dict[str, Tuple[str, str]] = {
    "NO_DATA": ("data", "Veri yok ya da fiyat alınamadı"),
    "NO_BIAS": ("bias", "H4'te yön yok"),
    "NO_ZONE": ("zone", "Taze Order Block + FVG yok"),
    "WAIT_ZONE": ("entry", "Fiyat FVG'ye dönmedi"),
    "R_BAND": ("entry", "Stop mesafesi bant dışında"),
    "CIRCUIT_LOCKED": ("shields", "Günlük zarar kilidi: sinyal üretimi kapalı"),
    "COOLDOWN": ("shields", "Yeni kapanan işlem sonrası bekleme süresi"),
    "NEWS_BLACKOUT": ("shields", "Önemli haber saati"),
    "NEWS_FEED_STALE": ("shields", "Haber takvimi güncel değil"),
    "MARKET_CLOSED": ("shields", "Piyasa kapalı"),
    "HOLIDAY": ("shields", "Tatil"),
    "HOLIDAY_EARLY": ("shields", "Tatil (erken kapanış)"),
    "YEAR_END": ("shields", "Yıl sonu düşük likidite"),
    "ROLLOVER": ("shields", "Gün dönümü (rollover) saati"),
    "WEEKLY_OPEN": ("shields", "Haftalık açılış saati"),
    "ZONE_USED": ("shields", "Bu bölgede zaten işlem yapıldı"),
    "NO_LIVE_PRICE": ("shields", "Canlı fiyat alınamadı"),
    "FEED_STALE": ("shields", "Mum verisi bayat"),
    "FEED_DRIFT": ("shields", "Mum ile canlı fiyat uyuşmuyor"),
    "AUTOPILOT_OFF": ("risk", "Otopilot kapalı (sinyal elle uygulanabilir)"),
    "SYMBOL_OPEN": ("risk", "Bu sembolde zaten açık işlem var"),
    "CIRCUIT": ("risk", "Günlük zarar kilidi açık"),
    "MAX_POSITIONS": ("risk", f"En fazla {MAX_OPEN_POSITIONS} açık işlem sınırı dolu"),
    "OPENED": ("order", "İşlem açıldı"),
}


def stage_of(code: str) -> str:
    return REASONS.get(code, ("shields", code))[0]


def label(code: str) -> str:
    return REASONS.get(code, ("shields", code))[1]


def qualifies(cand) -> bool:
    return cand.price > 0 and cand.setup in ("BUY", "SELL") and cand.block is None and cand.sl is not None


def base_code(cand) -> str:
    """Veri/yön/bölge/giriş yüzünden elenen adayın nedeni (qualifies False iken)."""
    if not cand.price or cand.price <= 0:
        return "NO_DATA"
    return cand.block or "NO_ZONE"


def in_entry_zone(cand, price: float) -> bool:
    return cand.fvg_bottom is not None and cand.fvg_top is not None and cand.fvg_bottom <= price <= cand.fvg_top


def r_in_band(cand, price: float, params) -> bool:
    r = abs(price - cand.sl)
    return cand.atr14 > 0 and params.r_min_atr * cand.atr14 <= r <= params.r_max_atr * cand.atr14


def lot_size(symbol: str) -> float:
    """Sabit lot (risk bazlı lot ayrı karar; SMC v2'de $ risk SL mesafesiyle değişir)."""
    return 0.50 if "XAU" in symbol.upper() else 1.0


def trace_row(cand, code: str, detail: Optional[str] = None) -> Dict[str, Any]:
    row = {"symbol": cand.ticker, "bar_time": cand.bar_time, "score": cand.score, "setup": cand.setup,
           "stage": stage_of(code), "code": code,
           "reasons": [r for r in (cand.reason or "").split("; ") if r]}
    if detail:
        row["detail"] = detail
    return row


class PipelineStats:
    """Gün içinde her (sembol, H1 mumu) adayının zincirde ulaştığı en ileri adım + sembol başına son karar."""

    def __init__(self):
        self.day_key: Optional[str] = None
        self.bars: Dict[str, Dict[str, Any]] = {}
        self.last: Dict[str, Dict[str, Any]] = {}
        self.loaded = False

    def add(self, trace: List[Dict[str, Any]], ts: datetime, day_key: str) -> None:
        if day_key != self.day_key:
            self.day_key, self.bars = day_key, {}
        for row in trace:
            r = {**row, "ts": ts.isoformat()}
            prev_last = self.last.get(row["symbol"])
            if prev_last is None or prev_last["ts"] <= r["ts"]:
                self.last[row["symbol"]] = r
            key = f'{row["symbol"]}|{row.get("bar_time")}'
            prev = self.bars.get(key)
            if prev is None or STAGE_INDEX[r["stage"]] >= STAGE_INDEX[prev["stage"]]:
                self.bars[key] = r

    def funnel(self) -> Dict[str, Any]:
        rows = list(self.bars.values())
        stages = []
        for i, st in enumerate(STAGES):
            entered = [r for r in rows if STAGE_INDEX[r["stage"]] >= i]
            stopped = [r for r in entered if STAGE_INDEX[r["stage"]] == i and r["code"] != "OPENED"]
            reasons = Counter(r["code"] for r in stopped)
            stages.append({"id": st["id"], "entered": len(entered), "stopped": len(stopped),
                           "reasons": [{"code": c, "label": label(c), "count": n} for c, n in reasons.most_common()]})
        return {"day": self.day_key, "bars": len(rows), "stages": stages}

    def symbols(self) -> List[Dict[str, Any]]:
        return [{**r, "label": label(r["code"])} for _, r in sorted(self.last.items())]

    def load_from_journal(self, day_start: datetime, day_key: str, jdir: Path) -> None:
        """Yeniden başlatma sonrası bugünün hunisini karar günlüğünden kurar (UTC gün dosyaları).

        Bellekteki kayıtlarla birleştirir: add() mum başına en ileri adımı tuttuğu için tekrar okumak zararsızdır.
        """
        if day_key != self.day_key:
            self.day_key, self.bars = day_key, {}
        days = sorted({day_start.date(), (day_start + timedelta(days=1)).date()})
        for d in days:
            p = Path(jdir) / f"{d.isoformat()}.jsonl.gz"
            if not p.exists():
                continue
            try:
                with gzip.open(p, "rt", encoding="utf-8") as f:
                    for line in f:
                        if '"trace"' not in line:
                            continue
                        rec = json.loads(line)
                        ts = datetime.fromisoformat(rec["ts"])
                        if ts >= day_start:
                            self.add(rec.get("result", {}).get("trace") or [], ts, day_key)
            except (OSError, EOFError, ValueError):
                continue   # yarım yazılmış son satır/üye: okunabilen kısım yeter
        self.loaded = True


CHANGELOG_PATH = Path(__file__).with_name("strategy_changelog.json")
REQUIRED_CHANGE_KEYS = ("date", "kind", "title", "what", "why")


def load_changelog(path: Path = CHANGELOG_PATH) -> List[Dict[str, Any]]:
    try:
        items = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return sorted(items, key=lambda c: c["date"], reverse=True)


def stages_with_rules(p: Dict[str, Any]) -> List[Dict[str, Any]]:
    m = p["smc"]
    rules = {
        "data": (f"Kapanmış H1 ≥ {m['min_h1_bars']} ve H4 ≥ {m['min_h4_bars']} mum · otopilot her taramada "
                 f"izleme listesindeki tüm sembollere bakar"),
        "bias": f"Son H4 yapı kırılımı (gövde kapanışı, swing {m['swing_k_h4']}+{m['swing_k_h4']} mum)",
        "zone": (f"Order Block zorunlu · FVG ≥ {m['fvg_min_gap_atr']:g} ATR · kırılım en fazla "
                 f"{m['max_setup_age_h1']} H1 mumu önce · yalnızca ilk dönüş"),
        "entry": (f"Canlı fiyat FVG içinde · SL: OB uzak kenarı ± {m['sl_buffer_atr']:g} ATR · "
                  f"stop mesafesi {m['r_min_atr']:g}–{m['r_max_atr']:g} ATR"),
        "shields": (f"Bekleme {p['cooldown_min']:g} dk · haber karartması · piyasa takvimi · "
                    f"bölge başına tek işlem · canlı fiyat"),
        "signal": (f"Hedef {p['tp_r']:g}R · lot sabit (XAU 0,5, diğerleri 1,0) · "
                   f"sinyal ömrü {p['signal_ttl_min']} dk"),
        "risk": (f"İşlem başı risk %{p['risk_pct']:g} · günlük zarar kilidi %{p['daily_dd_limit_pct']:g} · "
                 f"sembol başına 1 işlem · en fazla {p['max_open_positions']} açık işlem"),
        "order": "Paper işlem (gerçek hesap bağlı değil)",
    }
    return [{**s, "rule": rules[s["id"]], "notes": STAGE_NOTES.get(s["id"], [])} for s in STAGES]


def recent_decisions(signals: List[Dict[str, Any]], trades: List[Dict[str, Any]],
                     labels: Dict[str, str], limit: int = 20) -> List[Dict[str, Any]]:
    by_uid = {t["signal_uid"]: t for t in trades if t.get("signal_uid")}
    out = []
    for s in signals[:limit]:
        t = by_uid.get(s.get("signal_uid"))
        inv = s.get("invalidation_reason")
        out.append({
            "time": s["created_at"], "symbol": s["symbol"], "direction": s["direction"], "score": s["score"],
            "reasons": [r for r in (s.get("reason") or "").split("; ") if r],
            "entry": s["entry_price"], "sl": s["stop_loss"], "tp": s["take_profit_1"], "status": s["status"],
            "invalidation_label": labels.get(inv, inv) if inv else None,
            "trade": None if not t else {"id": t["id"], "status": t["status"],
                                         "exit_reason": t.get("exit_reason"), "pnl": t.get("pnl")},
        })
    return out
