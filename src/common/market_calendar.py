"""Piyasa takvimi — saf, deterministik, ağ yok. Canlı motor ve backtest aynı modülü kullanır.

- Tam tatiller (closed): US (NYSE/CME: USD, XAU, ABD endeksleri), UK (GBP), TARGET2 (EUR), Japonya (JPY)
- Erken kapanışlar (early): US (3 Tem, Kara Cuma, 24 Ara)
- Plansız kapanışlar: AD_HOC tablosu (ör. 9 Oca 2025 Carter yası) + canlıda FF "Holiday" olayları
"""
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from functools import lru_cache
from typing import Callable, Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo

from src.ml.news_guard import USD_INDICES, symbol_currencies

# Plansız/tek seferlik kapanışlar (resmî duyurularla)
AD_HOC: Dict[str, Dict[date, str]] = {
    "USD": {date(2025, 1, 9): "Ulusal yas (Carter)"},
    "GBP": {date(2022, 6, 2): "Jübile", date(2022, 6, 3): "Jübile", date(2022, 9, 19): "Kraliçe cenazesi",
            date(2023, 5, 8): "Taç giyme"},
}


def _nth_weekday(y: int, m: int, weekday: int, n: int) -> date:
    """n. haftanın günü (weekday 0=Pzt); n=-1 → ayın son o günü."""
    if n > 0:
        d = date(y, m, 1)
        d += timedelta(days=(weekday - d.weekday()) % 7)
        return d + timedelta(weeks=n - 1)
    d = date(y + (m == 12), m % 12 + 1, 1) - timedelta(days=1)
    return d - timedelta(days=(d.weekday() - weekday) % 7)


def easter(y: int) -> date:
    """Paskalya Pazarı (Anonymous Gregorian algoritması)."""
    a, b, c = y % 19, y // 100, y % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    return date(y, (h + l - 7 * m + 114) // 31, ((h + l - 7 * m + 114) % 31) + 1)


def _us_observed(d: date) -> date:
    return d - timedelta(days=1) if d.weekday() == 5 else d + timedelta(days=1) if d.weekday() == 6 else d


def _us(y: int) -> Dict[date, str]:
    out: Dict[date, str] = {}
    ny = date(y, 1, 1)
    if ny.weekday() != 5:  # NYSE: Cumartesiye denk gelen yılbaşı Cuma'ya kaydırılmaz
        out[_us_observed(ny)] = "Yılbaşı"
    out[_nth_weekday(y, 1, 0, 3)] = "Martin Luther King"
    out[_nth_weekday(y, 2, 0, 3)] = "Başkanlar Günü"
    out[easter(y) - timedelta(days=2)] = "Kutsal Cuma"
    out[_nth_weekday(y, 5, 0, -1)] = "Anma Günü"
    if y >= 2022:
        out[_us_observed(date(y, 6, 19))] = "Juneteenth"
    out[_us_observed(date(y, 7, 4))] = "Bağımsızlık Günü"
    out[_nth_weekday(y, 9, 0, 1)] = "İşçi Bayramı"
    out[_nth_weekday(y, 11, 3, 4)] = "Şükran Günü"
    out[_us_observed(date(y, 12, 25))] = "Noel"
    return out


def _uk(y: int) -> Dict[date, str]:
    out: Dict[date, str] = {}
    ny = date(y, 1, 1)
    out[ny + timedelta(days=(7 - ny.weekday()) % 7) if ny.weekday() >= 5 else ny] = "Yılbaşı"
    e = easter(y)
    out[e - timedelta(days=2)] = "Kutsal Cuma"
    out[e + timedelta(days=1)] = "Paskalya Pazartesi"
    if y not in (2020,):
        out[_nth_weekday(y, 5, 0, 1)] = "Erken Mayıs"
    out[_nth_weekday(y, 5, 0, -1)] = "Bahar"
    out[_nth_weekday(y, 8, 0, -1)] = "Yaz"
    c = date(y, 12, 25)
    if c.weekday() == 5:      # Cmt → Noel 27 Pzt, Boxing 28 Sal
        out[date(y, 12, 27)], out[date(y, 12, 28)] = "Noel", "Boxing Day"
    elif c.weekday() == 6:    # Paz → Boxing 26 Pzt, Noel 27 Sal
        out[date(y, 12, 26)], out[date(y, 12, 27)] = "Boxing Day", "Noel"
    elif c.weekday() == 4:    # Cum → Boxing 28 Pzt
        out[c], out[date(y, 12, 28)] = "Noel", "Boxing Day"
    else:
        out[c], out[date(y, 12, 26)] = "Noel", "Boxing Day"
    return out


def _target2(y: int) -> Dict[date, str]:
    e = easter(y)
    return {date(y, 1, 1): "Yılbaşı", e - timedelta(days=2): "Kutsal Cuma", e + timedelta(days=1): "Paskalya Pazartesi",
            date(y, 5, 1): "İşçi Bayramı", date(y, 12, 25): "Noel", date(y, 12, 26): "Noel 2. gün"}


def _jp_equinox(y: int, base: float) -> int:
    return int(base + 0.242194 * (y - 1980) - int((y - 1980) / 4))


def _jp(y: int) -> Dict[date, str]:
    h: Dict[date, str] = {date(y, 1, 1): "Yılbaşı", _nth_weekday(y, 1, 0, 2): "Reşit Olma Günü",
                          date(y, 2, 11): "Ulusal Kuruluş", date(y, 3, _jp_equinox(y, 20.8431)): "İlkbahar ekinoksu",
                          date(y, 4, 29): "Showa Günü", date(y, 5, 3): "Anayasa Günü", date(y, 5, 4): "Yeşil Gün",
                          date(y, 5, 5): "Çocuk Günü", _nth_weekday(y, 9, 0, 3): "Yaşlılara Saygı",
                          date(y, 9, _jp_equinox(y, 23.2488)): "Sonbahar ekinoksu", date(y, 11, 3): "Kültür Günü",
                          date(y, 11, 23): "Emeğe Şükran"}
    if y >= 2020:
        h[date(y, 2, 23)] = "İmparatorun doğum günü"
    elif y <= 2018:
        h[date(y, 12, 23)] = "İmparatorun doğum günü"
    olympic = {2020: (date(2020, 7, 23), date(2020, 8, 10), date(2020, 7, 24)),
               2021: (date(2021, 7, 22), date(2021, 8, 8), date(2021, 7, 23))}
    marine, mountain, sports = olympic.get(y, (_nth_weekday(y, 7, 0, 3), date(y, 8, 11), _nth_weekday(y, 10, 0, 2)))
    h[marine], h[mountain], h[sports] = "Deniz Günü", "Dağ Günü", "Spor Günü"
    for d in sorted(list(h)):  # ikame tatil: Pazar → sonraki tatil olmayan gün
        if d.weekday() == 6:
            n = d + timedelta(days=1)
            while n in h:
                n += timedelta(days=1)
            h[n] = "İkame tatil"
    for d in sorted(list(h)):  # vatandaş tatili: iki tatil arasında kalan gün
        mid, nxt = d + timedelta(days=1), d + timedelta(days=2)
        if nxt in h and mid not in h and mid.weekday() != 6:
            h[mid] = "Vatandaş tatili"
    h[date(y, 1, 2)] = h.get(date(y, 1, 2), "Banka tatili")
    h[date(y, 1, 3)] = h.get(date(y, 1, 3), "Banka tatili")
    h[date(y, 12, 31)] = "Banka tatili"
    return h


@lru_cache(maxsize=None)
def _closed(ccy: str, y: int) -> Dict[date, str]:
    base = {"USD": _us, "GBP": _uk, "EUR": _target2, "JPY": _jp}.get(ccy)
    out = dict(base(y)) if base else {}
    out.update({d: n for d, n in AD_HOC.get(ccy, {}).items() if d.year == y})
    return {d: n for d, n in out.items() if d.weekday() < 5 and d.year == y}


def holidays(ccy: str, year: int) -> Dict[date, str]:
    """{tarih: ad} — ilgili piyasanın tam tatilleri (hafta sonuna düşen, gözlenmeyen günler hariç)."""
    return dict(_closed(ccy.upper(), year))


def early_closes(ccy: str, year: int) -> Dict[date, str]:
    if ccy.upper() != "USD":
        return {}
    closed = _closed("USD", year)
    out = {}
    for d, n in ((date(year, 7, 3), "Bağımsızlık arifesi"),
                 (_nth_weekday(year, 11, 3, 4) + timedelta(days=1), "Kara Cuma"),
                 (date(year, 12, 24), "Noel arifesi")):
        if d.weekday() < 5 and d not in closed:
            out[d] = n
    return out


# ---------------------------------------------------------------- sembol → piyasa, seanslar, kapı

NY = ZoneInfo("America/New_York")
CME_HALT_ON_US_HOLIDAY = time(13, 0)   # ABD tatili ve erken kapanış günlerinde CME (metal, endeks) 13:00 NY'de durur, 18:00'de yeni gün


@dataclass(frozen=True)
class HolidayInfo:
    kind: str      # closed | early | year_end
    name: str
    ccy: str


@dataclass(frozen=True)
class Block:
    code: str      # MARKET_CLOSED | HOLIDAY | HOLIDAY_EARLY | YEAR_END | ROLLOVER | WEEKLY_OPEN
    detail: str


def _is_index(sym: str) -> bool:
    return sym in USD_INDICES or sym.startswith(("NAS", "US1", "USTEC"))


def _is_cme(sym: str) -> bool:
    return _is_index(sym) or sym.startswith(("XAU", "XAG"))


def markets_for(symbol: str) -> List[str]:
    """Tatil takvimi açısından ilgili piyasalar: XAU/XAG ve ABD endeksleri → USD (CME)."""
    out = []
    for c in symbol_currencies(symbol):
        c = "USD" if c in ("XAU", "XAG") else c
        if c not in out:
            out.append(c)
    return out


def holiday_info(symbol: str, dt: datetime, extra: Optional[Dict[Tuple[str, date], str]] = None,
                 markets: Optional[List[str]] = None) -> Optional[HolidayInfo]:
    """dt'nin UTC takvim günü sembolün ilgili piyasalarından birinde tatil mi? (öncelik: closed > early > year_end)"""
    d = dt.astimezone(timezone.utc).date()
    ms = [m for m in markets_for(symbol.upper()) if markets is None or m in markets]
    for m in ms:
        name = _closed(m, d.year).get(d) or (extra or {}).get((m, d))
        if name:
            return HolidayInfo("closed", name, m)
    for m in ms:
        name = early_closes(m, d.year).get(d)
        if name:
            return HolidayInfo("early", name, m)
    if (d.month == 12 and d.day >= 24) or (d.month == 1 and d.day <= 2):
        return HolidayInfo("year_end", "Yıl sonu (24.12–02.01)", ms[0] if ms else "")
    return None


def market_closed(symbol: str, dt: datetime) -> Optional[str]:
    """Planlı seans kapanışı: hafta sonu, CME günlük arası, CME/FX tatil kapanışları. Açıksa None."""
    sym = symbol.upper()
    t = dt.astimezone(NY)
    wd, hm = t.weekday(), t.time()
    cme = _is_cme(sym)
    open_t = time(18, 0) if cme else time(17, 0)
    if wd == 5 or (wd == 6 and hm < open_t) or (wd == 4 and hm >= time(17, 0)):
        return "Hafta sonu"
    nd = t.date()
    if (nd.month, nd.day) in ((12, 25), (1, 1)) and hm < open_t:
        return "Noel" if nd.month == 12 else "Yılbaşı"
    # 25.12 / 01.01 seansları bir önceki gün 17:00 NY'de başlar → 24.12 ve 31.12 akşamı da kapalı
    if (nd.month, nd.day) in ((12, 24), (12, 31)) and hm >= time(17, 0):
        return "Noel" if nd.day == 24 else "Yılbaşı"
    if not cme:
        return None
    if wd < 4 and time(17, 0) <= hm < time(18, 0):
        return "CME günlük arası"
    if _is_index(sym) and wd < 5 and time(16, 15) <= hm < time(17, 0):
        return "Endeks seans arası"
    us = _closed("USD", nd.year).get(nd) or early_closes("USD", nd.year).get(nd)
    if us:
        if us == "Kutsal Cuma":
            return "CME kapalı (Kutsal Cuma)"
        if CME_HALT_ON_US_HOLIDAY <= hm < time(18, 0):
            return f"CME erken durdu ({us})"
    return None


ROLLOVER_LABEL = {"utc_fixed": "20:50–21:15 UTC", "ny": "16:50–17:15 NY"}


def in_rollover(dt: datetime, mode: str = "utc_fixed") -> bool:
    """Günlük rollover yasağının TEK tanımı (canlı giriş kapısı, kokpit rozeti ve backtest bunu kullanır).
    utc_fixed: 20:50–21:15:59 UTC (tarihsel canlı pencere); ny: 16:50–17:15 NY (yaz saatine uyar)."""
    if mode == "ny":
        hm = dt.astimezone(NY).time()
        return time(16, 50) <= hm < time(17, 15)
    u = dt.astimezone(timezone.utc)
    return (u.hour == 20 and u.minute >= 50) or (u.hour == 21 and u.minute <= 15)


def in_weekly_open(dt: datetime) -> bool:
    t = dt.astimezone(NY)
    return t.weekday() == 6 and time(17, 0) <= t.time() < time(19, 0)


def evaluate(symbol: str, dt: datetime, cfg, extra: Optional[Dict[Tuple[str, date], str]] = None,
             rollover_fn: Optional[Callable[[datetime], bool]] = None) -> Optional[Block]:
    """Yeni işlem açılışını engelleyen zaman/takvim nedeni (yoksa None). cfg: MarketCalendarGuardConfig.
    Rollover her zaman uygulanır (kalkan kapalıyken de; tarihsel davranış). Diğer kurallar cfg.enabled ister.
    rollover_fn: utc_fixed modunda testlerin/backtestin enjekte ettiği rollover kontrolü."""
    if not cfg.enabled:
        return _rollover_block(dt, cfg, rollover_fn)
    if cfg.block_closed_sessions:
        why = market_closed(symbol, dt)
        if why:
            return Block("MARKET_CLOSED", why)
    info = holiday_info(symbol, dt, extra=extra if cfg.use_ff_holidays else None, markets=list(cfg.markets))
    if info:
        if info.kind == "closed" and cfg.block_holidays:
            return Block("HOLIDAY", f"{info.ccy} {info.name}")
        if info.kind == "early" and cfg.block_early_close:
            return Block("HOLIDAY_EARLY", f"{info.ccy} {info.name}")
        if info.kind == "year_end" and cfg.block_year_end:
            return Block("YEAR_END", info.name)
    roll = _rollover_block(dt, cfg, rollover_fn)
    if roll:
        return roll
    if cfg.block_weekly_open and in_weekly_open(dt):
        return Block("WEEKLY_OPEN", "Pazar 17:00–19:00 NY")
    return None


def _rollover_block(dt: datetime, cfg, rollover_fn) -> Optional[Block]:
    mode = cfg.rollover_mode
    hit = rollover_fn(dt) if (rollover_fn is not None and mode == "utc_fixed") else in_rollover(dt, mode)
    return Block("ROLLOVER", ROLLOVER_LABEL[mode]) if hit else None


def next_rollover(dt: datetime, mode: str = "utc_fixed") -> datetime:
    """dt'den sonraki ilk rollover başlangıcı (UTC) — kokpit 'Sonraki Rollover' bilgisi."""
    if mode == "ny":
        t = dt.astimezone(NY)
        cand = t.replace(hour=16, minute=50, second=0, microsecond=0)
        if cand <= t:
            cand = (t + timedelta(days=1)).replace(hour=16, minute=50, second=0, microsecond=0)
        return cand.astimezone(timezone.utc)
    u = dt.astimezone(timezone.utc)
    cand = u.replace(hour=20, minute=50, second=0, microsecond=0)
    return cand if cand > u else cand + timedelta(days=1)


def upcoming(symbols: List[str], start: date, days: int = 14,
             extra: Optional[Dict[Tuple[str, date], str]] = None) -> List[Dict[str, object]]:
    """Önümüzdeki günlerin tatilleri ve etkilenen semboller (UI listesi)."""
    out = []
    for i in range(days):
        d = start + timedelta(days=i)
        if d.weekday() >= 5:
            continue
        noon = datetime(d.year, d.month, d.day, 12, tzinfo=timezone.utc)
        hit: Dict[Tuple[str, str, str], List[str]] = {}
        for s in symbols:
            info = holiday_info(s, noon, extra=extra)
            if info and info.kind != "year_end":
                hit.setdefault((info.kind, info.ccy, info.name), []).append(s)
        for (kind, ccy, name), syms in hit.items():
            out.append({"date": d.isoformat(), "kind": kind, "market": ccy, "name": name, "symbols": syms})
    return out


def build_knowledge_section(cfg) -> dict:
    """Bilgi Bankası 'Piyasa Takvimi Kalkanı' bölümü — metinler güncel ayardan üretilir."""
    on = lambda b: "AÇIK" if (cfg.enabled and b) else "KAPALI"
    markets = ", ".join(cfg.markets)
    return {
        "id": "market_calendar",
        "category": "Piyasa Takvimi Kalkanı",
        "items": [
            {"term": "Tatil Kalkanı",
             "definition": "Sembolün ilgili piyasası (USD/XAU/NAS → ABD-CME, GBP → İngiltere, EUR → TARGET2, JPY → Japonya) "
                           "tam tatildeyken likidite çok düşer; 4 yıllık backtestte tatil işlemleri −0,43R/işlem "
                           "(normal gün −0,07R). Örn. 26.11.2026 Şükran Günü: 9 işlem, 9 SL.",
             "rule": f"Durum {on(cfg.block_holidays)}. Takvimler: {markets}. UTC takvim günü esas alınır; yalnızca yeni işlem "
                     f"engellenir (neden: HOLIDAY). ForexFactory 'Holiday' kayıtları {'de eklenir' if cfg.use_ff_holidays else 'kullanılmaz'}.",
             "tunable": True},
            {"term": "Kapalı Seans",
             "definition": "Hafta sonu (Cuma 17:00 → Pazar 17:00 NY; CME'de Pazar 18:00), CME günlük arası 17:00–18:00 NY "
                           "(XAU, NAS; endekste 16:15'ten itibaren), Kutsal Cuma, 24 Ara 17:00 NY → 25 Ara ve 31 Ara 17:00 NY → 1 Oca, "
                           "ABD tatili ve erken kapanış günlerinde 13:00 NY sonrası CME duruşu. Kapalı piyasada fiyat bayattır; "
                           "eski fiyattan işlem açılmamalı.",
             "rule": f"Durum {on(cfg.block_closed_sessions)} (neden: MARKET_CLOSED).", "tunable": True},
            {"term": "Rollover",
             "definition": "Günlük takas 17:00 NY'de olur; spread genişler. Yaz saatinde 21:00 UTC, kışın 22:00 UTC'ye denk gelir. "
                           "Varsayılan pencere 20:50–21:15 UTC'ye sabittir; NY modu yaz saatini izler ama backtestte "
                           "desteklenmedi (E18: Δ −0,003R, düşüş kötüleşti).",
             "rule": f"Her zaman açık (kalkan kapalıyken de). Geçerli pencere: {ROLLOVER_LABEL[cfg.rollover_mode]} (neden: ROLLOVER). "
                     "Swap maliyeti modellenmez; Çarşamba üçlü swap için ayrı kural yoktur.",
             "tunable": True},
            {"term": "Erken Kapanış ve Yıl Sonu",
             "definition": "ABD erken kapanış günleri (3 Tem, Kara Cuma, 24 Ara) ve 24.12–02.01 penceresi. Backtestte bu günler "
                           "pozitif ama belirsiz çıktı; engellemek için kanıt yok.",
             "rule": f"Erken kapanış: {on(cfg.block_early_close)} (HOLIDAY_EARLY) · Yıl sonu: {on(cfg.block_year_end)} (YEAR_END).",
             "tunable": True},
            {"term": "Haftalık Açılış",
             "definition": "Pazar 17:00–19:00 NY ilk saatler: spread geniş, hafta sonu boşlukları. Backtestte −0,45R (n=48) "
                           "ama istatistiksel olarak zayıf (p≈0,07).",
             "rule": f"Durum {on(cfg.block_weekly_open)} (neden: WEEKLY_OPEN).", "tunable": True},
        ],
    }
