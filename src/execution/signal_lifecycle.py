"""
Sinyal Yaşam Döngüsü (TTL) Politikası — saf, I/O içermeyen değerlendirme kuralları.

Bir sinyal; süre, fiyat kayması (R cinsinden), SL/TP teması veya kurulumun bozulmasıyla
geçersizleşir. Öncelik sırası: SL/TP teması > fiyat kayması > süre > kurulum bozulması.
"""
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Optional

from src.common.settings_schema import SignalLifecycleConfig

TTL_EXPIRED = "TTL_EXPIRED"
PRICE_DRIFT = "PRICE_DRIFT"
SL_TOUCHED = "SL_TOUCHED"
TP_TOUCHED = "TP_TOUCHED"
SETUP_INVALIDATED = "SETUP_INVALIDATED"

REASON_LABELS_TR = {
    TTL_EXPIRED: "Süre doldu",
    PRICE_DRIFT: "Fiyat kaçtı",
    SL_TOUCHED: "Stop seviyesine değdi",
    TP_TOUCHED: "Hedefe girişsiz ulaşıldı",
    SETUP_INVALIDATED: "Kurulum bozuldu",
}


@dataclass(frozen=True)
class SignalVerdict:
    valid: bool
    reason: Optional[str]
    drift_r: float
    remaining_sec: int


def ttl_minutes(symbol: str, cfg: SignalLifecycleConfig) -> int:
    return cfg.ttl_min_by_symbol.get(symbol.strip().upper(), cfg.default_ttl_min)


def compute_expires_at(created_at: datetime, symbol: str, cfg: SignalLifecycleConfig) -> datetime:
    """min(oluşturma + sembol TTL'i, sinyal mumunu izleyen H1 mumunun kapanışı)."""
    expires = created_at + timedelta(minutes=ttl_minutes(symbol, cfg))
    if cfg.cap_at_next_h1_close:
        h1_open = created_at.replace(minute=0, second=0, microsecond=0)
        expires = min(expires, h1_open + timedelta(hours=2))
    return expires


def evaluate_signal(
    *,
    direction: str,
    entry: float,
    sl: float,
    tp1: float,
    expires_at: datetime,
    now: datetime,
    live_price: Optional[float],
    cfg: SignalLifecycleConfig,
    setup_lost: bool = False,
) -> SignalVerdict:
    """
    Sinyalin şu an hâlâ girilebilir olup olmadığını değerlendirir.
    Canlı fiyat yoksa sinyal öldürülmez; sadece süre kontrol edilir
    (bayat önbellek fiyatıyla karar verilmez).
    """
    remaining = max(0, int((expires_at - now).total_seconds()))
    risk = abs(entry - sl)

    if not live_price or live_price <= 0 or risk <= 0:
        if remaining > 0:
            return SignalVerdict(True, None, 0.0, remaining)
        return SignalVerdict(False, TTL_EXPIRED, 0.0, remaining)

    is_buy = direction.upper() in ("BUY", "BULLISH")
    signed = (live_price - entry) if is_buy else (entry - live_price)  # + = TP yönü
    drift_r = round(signed / risk, 3)

    if (is_buy and live_price <= sl) or (not is_buy and live_price >= sl):
        return SignalVerdict(False, SL_TOUCHED, drift_r, remaining)
    if (is_buy and live_price >= tp1) or (not is_buy and live_price <= tp1):
        return SignalVerdict(False, TP_TOUCHED, drift_r, remaining)

    measured = drift_r if cfg.drift_mode == "favorable_only" else abs(drift_r)
    if measured > cfg.max_drift_r:
        return SignalVerdict(False, PRICE_DRIFT, drift_r, remaining)
    if remaining <= 0:
        return SignalVerdict(False, TTL_EXPIRED, drift_r, remaining)
    if setup_lost:
        return SignalVerdict(False, SETUP_INVALIDATED, drift_r, remaining)
    return SignalVerdict(True, None, drift_r, remaining)


def rr_after_drift(drift_r: float, tp_rr: float = 2.0) -> float:
    """Fiyat TP yönünde drift_r kadar kaydıktan sonra kalan risk/ödül: (rr − x) / (1 + x)."""
    return round((tp_rr - drift_r) / (1.0 + drift_r), 2)


def build_knowledge_section(cfg: SignalLifecycleConfig, tp_rr: float = 2.0) -> dict:
    """Bilgi Bankası 'Sinyal Yaşam Döngüsü (TTL)' bölümü — metinler güncel ayarlardan üretilir."""
    ttl_list = ", ".join(f"{s} {m} dk" for s, m in sorted(cfg.ttl_min_by_symbol.items(), key=lambda kv: kv[1]))
    cap_txt = "AÇIK" if cfg.cap_at_next_h1_close else "KAPALI"
    mode_txt = "iki yönde (lehe ve aleyhe)" if cfg.drift_mode == "both" else "sadece TP (lehe) yönünde"
    policy_txt = "reddedilir ve sinyal EXPIRED olur" if cfg.manual_execute_policy == "reject" else "onay sorulur (uyar modu)"
    state_txt = "AÇIK" if cfg.enabled else "KAPALI (sinyaller elle kapatılana kadar ACTIVE kalır)"
    d = cfg.max_drift_r
    labels = ", ".join(f"{k} → {v}" for k, v in REASON_LABELS_TR.items())

    return {
        "id": "signal_lifecycle",
        "category": "Sinyal Yaşam Döngüsü (TTL)",
        "items": [
            {
                "term": "Sinyal Yaşam Süresi (TTL)",
                "definition": "Her sinyal yalnızca sınırlı bir süre girilebilir. Skorun dayandığı Order Block teması son H1 mumuna, "
                              "displacement son 3 muma bağlıdır; bu koşullar kısa sürede ortadan kalkar. Süresi dolan sinyal otomatik EXPIRED olur.",
                "rule": f"Özellik {state_txt}. Sembol süreleri: {ttl_list}. Tabloda olmayan semboller: {cfg.default_ttl_min} dk.",
                "tunable": True,
            },
            {
                "term": "H1 Kapanış Tavanı",
                "definition": "Sinyalin ömrü, süre ne olursa olsun en geç sinyal mumunu izleyen H1 mumunun kapanışında biter (en fazla ~2 saat).",
                "rule": f"Tavan şu an {cap_txt}. Örn. 10:59'da üretilen 90 dk'lık sinyal 12:29 yerine 12:00'de düşer.",
                "tunable": True,
            },
            {
                "term": "Fiyat Kayması (R)",
                "definition": "Fiyat girişten R (stop mesafesi) cinsinden ne kadar uzaklaştı? Lehe x R kayma, kalan R:R oranını "
                              f"(rr − x) / (1 + x) formülüyle düşürür: 1:{tp_rr:g} hedefte 0.25R kaymada 1:{rr_after_drift(0.25, tp_rr):g}, "
                              f"0.5R kaymada 1:{rr_after_drift(0.5, tp_rr):g}.",
                "rule": f"Sınır {d:g}R, {mode_txt} ölçülür. Bu sınırı aşan sinyal 'Fiyat kaçtı' nedeniyle düşer "
                        f"(sınırda kalan R:R ≈ 1:{rr_after_drift(d, tp_rr):g}).",
                "tunable": True,
            },
            {
                "term": "SL / TP Teması",
                "definition": "Giriş yapılmadan fiyat stop seviyesine ya da TP1 hedefine değdiyse kurulum ya bozulmuş ya da kaçırılmıştır.",
                "rule": "Bu durumdaki sinyal süreden bağımsız, anında düşer. En yüksek öncelikli nedendir.",
                "tunable": False,
            },
            {
                "term": "Kurulum Bozulması",
                "definition": "Tarayıcı her 18 saniyede yeniden skor üretir. Aynı sembolde aynı yön ve yeterli skor artık üretilmiyorsa kurulum zayıflamıştır.",
                "rule": ("AÇIK: " if cfg.invalidate_on_setup_loss else "KAPALI: ")
                        + f"skor {cfg.setup_loss_min_score} altına düşer veya yön değişirse, art arda {cfg.setup_loss_grace_scans} tarama "
                          f"(≈ {cfg.setup_loss_grace_scans * 18} sn) sonunda sinyal düşer. Veri alınamayan taramalar sayılmaz.",
                "tunable": True,
            },
            {
                "term": "Sinyal Durumları",
                "definition": "ACTIVE (girilebilir) → EXECUTED (işleme dönüştü) / EXPIRED (otomatik düştü) / CANCELLED (elle pas geçildi).",
                "rule": f"Düşme nedenleri: {labels}. Öncelik: SL/TP teması > fiyat kayması > süre > kurulum.",
                "tunable": False,
            },
            {
                "term": "Sabit SL ve Ölçüm Gerçeği",
                "definition": "24.11.2026 Biquote ölçümü: sabit SL altında XAUUSD 6 $ ≈ 0.32 H1 ATR, NAS100 50 puan ≈ 0.22 H1 ATR. "
                              "Bu yüzden 2 saat sonra hâlâ girilebilir olma oranı altın ve NAS100'de %0, forex'te %31-48.",
                "rule": "Altın ve NAS100 sinyalleri pratikte 'hemen gir ya da hiç girme' niteliğindedir. Kalıcı çözüm SL'nin ATR'ye bağlanmasıdır (ayrı karar).",
                "tunable": False,
            },
            {
                "term": "Nasıl Ayarlanır?",
                "definition": "Strateji › Sinyal Yaşam Döngüsü bölümünden süreler, kayma sınırı, kurulum toleransı ve elle uygulama politikası değiştirilir; "
                              "kaydedildiği anda çalışan motora uygulanır.",
                "rule": f"Geçersiz sinyal elle uygulanmak istenirse {policy_txt}. Ayar yaparken 'Son 7 gün' şeridindeki düşme nedenlerine bakın: "
                        "çoğu 'Süre doldu' ise süreyi uzatmak, çoğu 'Fiyat kaçtı' ise süreyi kısaltmak daha doğrudur.",
                "tunable": True,
            },
        ],
    }
