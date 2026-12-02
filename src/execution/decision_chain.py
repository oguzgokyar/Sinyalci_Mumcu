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

MIN_SIGNAL_SCORE = 75
MAX_OPEN_POSITIONS = 5
TP_R_MULTIPLE = 2.0
TP2_R_MULTIPLE = 4.0

STAGES: List[Dict[str, str]] = [
    {"id": "data", "title": "Piyasa verisi",
     "plain": "Sembolün son saatlik (H1) mumları ve fiyatı alınabildi mi?"},
    {"id": "setup", "title": "Kurulum puanı",
     "plain": "Trend, geri çekilme, RSI, Order Block teması, FVG ve güçlü kopuş puanlanır. Net yön ve yeterli puan gerekir."},
    {"id": "shields", "title": "Kalkanlar",
     "plain": "Yeni işlem için uygun an mı? Bekleme süresi, önemli haber, piyasa takvimi, aynı bölgede tekrar işlem ve canlı fiyat kontrol edilir."},
    {"id": "signal", "title": "Sinyal",
     "plain": "Giriş fiyatı, zarar durdur (SL) ve hedef (TP) hesaplanır; sinyal kaydedilir."},
    {"id": "risk", "title": "Risk kilitleri",
     "plain": "Otopilot açık mı, günlük zarar kilidi, aynı sembolde açık işlem ve açık işlem sınırı kontrol edilir."},
    {"id": "order", "title": "Emir",
     "plain": "Paper (kağıt üzerinde) işlem açılır; SL/TP her 2 saniyede canlı fiyatla izlenir."},
]
STAGE_INDEX = {s["id"]: i for i, s in enumerate(STAGES)}

# Bilinen eksikler: SMC v2 ile kapandıkça buradan silinir (sayfada ⚠ olarak görünür)
STAGE_NOTES: Dict[str, List[str]] = {
    "setup": ["Order Block şu an zorunlu değil: OB teması olmadan da 75 puana ulaşılabiliyor.",
              "FVG yalnızca 'var mı' diye bakılıyor; fiyatın FVG içinde olması aranmıyor.",
              "Yön 50 SMA'ya göre; yapı kırılımı (BOS/CHoCH) yönü belirlemiyor."],
    "signal": ["SL yapıya göre değil, sabit mesafede; giriş bölgeye temasla değil, anlık fiyattan."],
}

REASONS: Dict[str, Tuple[str, str]] = {
    "NO_DATA": ("data", "Veri yok ya da fiyat alınamadı"),
    "NO_DIRECTION": ("setup", "Net yön yok (puan 60'ın altında)"),
    "LOW_SCORE": ("setup", f"Puan {MIN_SIGNAL_SCORE}'in altında"),
    "NO_OB": ("setup", "Order Block teması yok"),
    "NO_ZONE": ("setup", "Geçerli kurulum bölgesi yok"),
    "WAIT_ZONE": ("setup", "Fiyat giriş bölgesini bekliyor"),
    "R_BAND": ("setup", "Stop mesafesi izin verilen ATR bandı dışında"),
    "CIRCUIT_LOCKED": ("shields", "Günlük zarar kilidi: sinyal üretimi kapalı"),
    "CONFIG_INVALID": ("shields", "Strateji ayarı okunamadı: yeni işlem kapalı"),
    "COOLDOWN": ("shields", "Yeni kapanan işlem sonrası bekleme süresi"),
    "FRIDAY_BLOCK": ("shields", "Cuma gün içi filtresi"),
    "SESSION_HOUR": ("shields", "Seans saat filtresi"),
    "DAILY_SYM_CAP": ("shields", "Sembol günlük işlem sınırı"),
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

# Sweep+CHoCH çekirdeğinin kurulum adımı kodları (sweep_reversal.evaluate → reason başı)
SWEEP_SETUP_CODES = ("NO_DATA", "NO_ZONE", "WAIT_ZONE", "R_BAND")

SWEEP_SETUP_PLAIN = ("Fiyatın önceki bir dip/tepedeki stopları süpürüp geri kapanması (Sweep) ve ardından "
                     "ters yöndeki son yapının kapanışla kırılması (CHoCH) aranır. Kurulum hazırsa puan 85 olur; "
                     "75'in altı işlem açmaz.")


def stage_of(code: str) -> str:
    return REASONS.get(code, ("shields", code))[0]


def label(code: str) -> str:
    return REASONS.get(code, ("shields", code))[1]


def qualifies(cand) -> bool:
    return cand.score >= MIN_SIGNAL_SCORE and cand.setup in ("BUY", "SELL") and cand.price > 0


def base_code(cand) -> str:
    """Puan/yön/veri yüzünden elenen adayın nedeni (qualifies False iken).

    Sweep+CHoCH çekirdeği nedenini `reason` başına yazar ("NO_ZONE: ..."); o kod aynen kullanılır.
    """
    if not cand.price or cand.price <= 0:
        return "NO_DATA"
    if getattr(cand, "strategy_core", "legacy") == "sweep_reversal":
        head = (cand.reason or "").split(":", 1)[0].strip()
        if head in SWEEP_SETUP_CODES:
            return head
    if cand.setup not in ("BUY", "SELL"):
        return "NO_DIRECTION"
    return "LOW_SCORE"


def fixed_sl_distance(symbol: str) -> float:
    s = symbol.upper()
    if "XAU" in s:
        return 6.0
    if "NAS" in s or "TEC" in s:
        return 50.0
    if "JPY" in s:
        return 0.35
    return 0.0020


def lot_size(symbol: str) -> float:
    return 0.50 if "XAU" in symbol.upper() else 1.0


def atr_sl_distance(symbol: str, atr14: float, mult: float = 2.0) -> float:
    if atr14 and atr14 > 0 and mult > 0:
        return round(float(atr14) * float(mult), 5)
    return fixed_sl_distance(symbol)


def risk_based_lot(symbol: str, direction: str, entry: float, sl: float, equity: float, risk_pct: float) -> float:
    import math
    from src.execution.autopilot_engine import calculate_trade_metrics
    if equity <= 0 or risk_pct <= 0 or abs(entry - sl) <= 0:
        return 0.01
    risk_budget = float(equity) * (float(risk_pct) / 100.0)
    _, _, risk_1_lot, _, _, _ = calculate_trade_metrics(symbol, direction, entry, entry, sl, entry, 1.0)
    if risk_1_lot <= 0:
        return 0.01
    return max(0.01, math.floor((risk_budget / risk_1_lot) * 100.0 + 1e-9) / 100.0)


def zones_overlap(a: Tuple[float, float], b: Tuple[float, float]) -> float:
    """İki [bottom, top] fiyat aralığının kesişim / min(uzunluk) oranı (0..1)."""
    lo_a, hi_a = min(a), max(a)
    lo_b, hi_b = min(b), max(b)
    inter = max(0.0, min(hi_a, hi_b) - max(lo_a, lo_b))
    if inter <= 0:
        return 0.0
    min_len = min(hi_a - lo_a, hi_b - lo_b)
    return 1.0 if min_len <= 0 else round(inter / min_len, 4)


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
    w = p["score_weights"]
    sl = p["fixed_sl"]
    is_sweep = p.get("strategy_core") == "sweep_reversal"
    is_struct_sl = p.get("sl_mode") == "structural"
    is_risk_lot = p.get("lot_mode") == "risk_pct"

    setup_rule = (
        (f"Likidite Süpürme (Sweep) + Yapı Kırılımı (CHoCH) + bacak FVG (≥0,3 ATR) + "
         f"{'kapanmış H1 mumları' if p.get('closed_only') else 'H1 mumları'} · "
         f"giriş için ≥ {p['min_signal_score']}/100")
        if is_sweep else
        (f"Trend {w['trend']} + geri çekilme {w['pullback']} + RSI {w['rsi']} + Order Block teması "
         f"{w['order_block']} + FVG {w['fvg']} + güçlü kopuş {w['displacement']} · yön için ≥ "
         f"{p['direction_min_score']}, sinyal için ≥ {p['min_signal_score']}/100")
    )
    signal_rule = (
        (f"SL yapısal (sweep fitili + 0,25 ATR arkası, R bandı {p.get('r_min_atr', 1.0):g}–{p.get('r_max_atr', 4.5):g} ATR) · "
         f"hedef {p['tp_r']:g}R · sinyal ömrü {_ttl_text(p)}")
        if is_struct_sl else
        (f"SL sabit: FX {round(sl['FX'] * 10000, 1):g} pip, JPY {round(sl['JPY'] * 100, 1):g} pip, "
         f"XAU {sl['XAU']:g} $, NAS {sl['NAS']:g} puan · hedef {p['tp_r']:g}R · "
         f"sinyal ömrü {_ttl_text(p)}")
    )
    lot_txt = f"Lot dinamik (işlem başı %{p['risk_pct']:g} risk / SL)" if is_risk_lot else f"İşlem başı risk %{p['risk_pct']:g}"

    rules = {
        "data": f"Zaman dilimi {p['timeframe']} · otopilot her taramada izleme listesindeki tüm sembollere bakar",
        "setup": setup_rule,
        "shields": (f"Bekleme {p['cooldown_min']:g} dk · haber karartması · piyasa takvimi · "
                    f"bölge başına tek işlem · canlı fiyat"),
        "signal": signal_rule,
        "risk": (f"{lot_txt} · günlük zarar kilidi %{p['daily_dd_limit_pct']:g} · "
                 f"sembol başına 1 işlem · en fazla {p['max_open_positions']} açık işlem"),
        "order": "Paper işlem (gerçek hesap bağlı değil)",
    }
    return [{**s, "rule": rules[s["id"]],
             "plain": SWEEP_SETUP_PLAIN if (is_sweep and s["id"] == "setup") else s["plain"],
             "notes": [] if (is_sweep and is_struct_sl) else STAGE_NOTES.get(s["id"], [])}
            for s in STAGES]


def _ttl_text(p: Dict[str, Any]) -> str:
    """Varsayılan sinyal ömrü + ondan farklı sembol ömürleri: '60 dk (NAS100 15 dk, XAUUSD 15 dk, ...)'."""
    base = p["signal_ttl_min"]
    by = {k: v for k, v in sorted((p.get("signal_ttl_by_symbol") or {}).items()) if v != base}
    extra = ", ".join(f"{k} {v:g} dk" for k, v in by.items())
    return f"{base:g} dk" + (f" ({extra})" if extra else "")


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
