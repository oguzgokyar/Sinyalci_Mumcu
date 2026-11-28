# Strateji Sayfası ve Tek Karar Zinciri — Uygulama Planı

## Hedef
Emir kararı tek bir zincirden çıksın (INVARIANT 8). Teknik bilmeyen biri de bu zinciri, zincirdeki değişiklikleri ve "neden işlem açılmadı?" sorusunun cevabını tek bir **"Strateji"** sayfasında görebilsin.

## Bağlam ve varsayımlar (28.11.2026 22:40 UTC, kodla doğrulandı)
- **Repo:** `/opt/data/Sinyalci_Mumcu`, dal `master`.
- **Testler:** `PYTHONPATH=. .venv/bin/pytest -q tests` → `443 passed`. `PYTHONPATH=.` olmadan toplama 57 hatayla düşer.
- **Servis:** `.venv/bin/python -m uvicorn src.api.main:app --host 0.0.0.0 --port 8000` (PID 2657581, `--reload` yok).
  - Python değişikliği → servis yeniden başlatılmalı.
  - `ui/` dosyaları `/static` altından diskten sunulur; yeniden başlatma gerekmez.
- **Commit edilmemiş değişiklikler var:** `ui/index.html` (+366/−123, başka oturumdan), vault dosyaları ve takip edilmeyen planlar. **Görev 0'a bakın.**
- **Bugünkü zincir:** `AutopilotEngine._run_cycle_impl` (`src/execution/autopilot_engine.py:749-892`).
  1. `screener.scan_all()` → `score_bars` (`src/execution/screener_engine.py:73-210`). H1 mum, skor: SMA50 yönü 20, EMA10 geri çekilme 15, RSI 15, son OB teması 25, yönlü FVG var mı 15, displacement 10. Puan ≥ 60 ise yön belirlenir.
  2. Her aday için kontroller: cooldown (sessiz `continue`), haber, piyasa takvimi, `score ≥ 75`, ZONE_USED, giriş kapısı (`_entry_gate`: NO_LIVE_PRICE / FEED_STALE / FEED_DRIFT).
  3. Sabit pip SL ve 2R TP → `record_signal`.
  4. Risk kilitleri: otopilot açık mı, devre kesici, sembolde açık işlem, `len(open_trades) < 5` → `record_trade`.
- **İkinci zincir:** `POST /signals/{id}/execute` (`src/api/routes.py:311-359`) cooldown, haber, takvim, devre kesici, açık sembol ve 5 pozisyon kontrollerini atlıyor.
- **Üçüncü zincir:** `POST /backtest/run` (`routes.py:600-640`, `src/execution/backtest_engine.py`) sentetik veri kullanıyor ve ayrı mantıkla çalışıyor.
- **Ölü kontrol:** `/control/pause` yalnızca `is_bot_paused` global'ini değiştiriyor; bu değeri okuyan yok.
- **Kokpit:** "AI Rejim & Skor" kartı `SetupScorer` / HMM'den gelen `x/12 Skor` ve "CatBoost Onaylı" olasılık gösteriyor (`ui/index.html:159-169, ~1415-1421, ~1795-1800`). Bunlar karara katılmıyor ve zincirle çelişebiliyor.
- **Strateji sekmesi** (`ui/index.html:468-907`):
  - Kurgusal "11 Adımlı AI Swing Pipeline" (`/strategy/steps` sabit metin).
  - Bağlı olmayan "1. Algoritmik SMC & Skorlama" akordiyonu: `strat-min-score` 6–11 (gerçek eşik 75), `strat-fvg-atr` kullanılmıyor, `strat-tp1-*` yalnızca eski backtest'te.
  - Eski "Hızlı test" kartı.
  - Bağlı ve kalacak akordiyonlar: 2–6 (kasa, sinyal ömrü, pariteler, devre kesici, takvim).
- **Karar günlüğü** `data/journal/YYYY-MM-DD.jsonl.gz` (UTC gün dosyası, her döngü, `JournalWriter` `src/backtest/recorder.py:95`).
  - Testlerde `SINYALCI_JOURNAL_DIR` geçici dizine yönlendirilir (`tests/conftest.py`).
  - 27.11 günlüğü: 1925 döngü, ≥75 aday-döngü 616 (yalnızca 179'unda OB teması), ZONE_USED 66, açılan 5. Kalanların nedeni kaydedilmiyor.
- **Ek hatalar:**
  - `record_signal` aynı sembol/yönde geçerli ACTIVE sinyal varsa **eski id'yi** döndürüyor (`src/storage/db_manager.py:371-386`), ama işlem **yeni** üretilen `signal_uid` ile yazılıyor. Sonuç: sinyal ↔ işlem bağı kopuyor.
  - `len(open_trades)` döngüde güncellenmiyor; aynı döngüde 5'ten fazla işlem açılabilir (izleme listesi > 5 sembolse).
- **Gün sınırı:** devre kesiciyle aynı `circuit_cfg.day_boundary` (canlıda `tsi` = 21:00 UTC); `compute_day_start` / `day_label` (`autopilot_engine.py:40-54`).

## Yaklaşım
- **Yeni karar yolu açılmaz.** Zincirin sabitleri, adım adları ve eleme nedenleri tek modülde toplanır: `src/execution/decision_chain.py`. Otopilot her aday için bu modülle bir **iz satırı** (`trace`) üretir.
- **Davranış korunur:** `blocked` listesi ve açılan işlemler birebir aynı kalır. Bilinçli iki istisna: sinyal–işlem uid bağı ve 5 pozisyon sayacı düzeltmesi.
- İz döngü sonucuna eklenir ve karar günlüğüne kendiliğinden yazılır. Gün içi huni bellekte tutulur, yeniden başlatmada günlükten geri yüklenir. Tek endpoint `/strategy/pipeline` sayfayı besler.
- **Elle uygulama** aynı kalkan ve kilit fonksiyonlarını ve aynı emir fonksiyonunu (`open_paper_trade`) çağırır. Eski backtest, kurgusal adımlar, bağlı olmayan ayarlar ve ölü duraklat kaldırılır.
- **Kapsam dışı:** SMC v2 (OB zorunlu, FVG içinde giriş, yapısal SL). O iş `.hermes/plans/2026-11-26_102500-smc-lab-uygulama-plani.md` rev4'te. Bu plan zinciri **görünür ve tek** yapar; SMC v2 aynı sayfanın kutularını doldurur.

## Görevler

> Her görevde TDD: önce test (kırmızı), sonra en küçük uygulama (yeşil), sonra tam test.
> Test komutu her zaman: `PYTHONPATH=. .venv/bin/pytest -q <yol>`.
> Commit yalnızca kullanıcı Görev 0'da onay verdiyse yapılır; mesajlar her görevde verilmiştir.

### Görev 0 — Çalışma ağacını güvene al (2 dk)
1. `git status --short` ve `git diff --stat ui/index.html` çalıştır. Beklenen: `ui/index.html | 489 +++---` ve vault dosyaları.
2. **Kullanıcıya sor:** "Önceki oturumdan kalan `ui/index.html` + vault değişiklikleri ayrı bir commit olarak kaydedilsin mi? Bu plandaki her görev de ayrı commit olsun mu?"
   - Evet → `git add ui/index.html tests/test_ui_sidebar.py vault/ && git commit -m "chore: önceki oturumun kenar çubuğu/kokpit UI ve vault değişiklikleri"`
   - Hayır → commit adımlarını atla; işi bitirince tek diff olarak raporla.
3. `PYTHONPATH=. .venv/bin/pytest -q tests | tail -1` → `443 passed`.

---

### A. Zincir modülü ve iz (davranış değişmez)

#### Görev A1 — Skor ağırlıklarını adlandır (`screener_engine.py`)
Sayfa ağırlıkları koddan okuyacak; sayılar tek yerde olmalı.

1. Test ekle: `tests/test_decision_chain.py`
```python
"""Tek karar zinciri (INVARIANT 8): sabitler, iz satırları, huni ve endpoint."""
from src.execution.screener_engine import SCORE_WEIGHTS, DIRECTION_MIN_SCORE


def test_score_weights_named_and_total():
    assert SCORE_WEIGHTS == {"trend": 20, "pullback": 15, "rsi": 15, "order_block": 25, "fvg": 15, "displacement": 10}
    assert DIRECTION_MIN_SCORE == 60
```
2. `PYTHONPATH=. .venv/bin/pytest -q tests/test_decision_chain.py` → `ImportError` (kırmızı).
3. `src/execution/screener_engine.py`'de `class ScreenerCandidate` satırının **üstüne** ekle:
```python
# Zincirin kurulum puanı ağırlıkları (Strateji sayfası buradan okur; tek kaynak)
SCORE_WEIGHTS = {"trend": 20, "pullback": 15, "rsi": 15, "order_block": 25, "fvg": 15, "displacement": 10}
DIRECTION_MIN_SCORE = 60  # bu puanın altında yön (BUY/SELL) verilmez
```
4. `score_bars` içinde sabit sayıları değiştir (satırlar 118-184):
   - `score += 20` (×2) → `score += SCORE_WEIGHTS["trend"]`
   - EMA bloklarında `score += 15` (×2) → `SCORE_WEIGHTS["pullback"]`
   - RSI bloklarında `score += 15` (×2) → `SCORE_WEIGHTS["rsi"]`
   - OB bloklarında `score += 25` (×2) → `SCORE_WEIGHTS["order_block"]`
   - FVG bloklarında `score += 15` (×2) → `SCORE_WEIGHTS["fvg"]`
   - `score += 10` → `SCORE_WEIGHTS["displacement"]`
   - `if score >= 60:` → `if score >= DIRECTION_MIN_SCORE:`
   - `min(score, 45)` aynen kalır.
5. `PYTHONPATH=. .venv/bin/pytest -q tests/test_decision_chain.py tests/test_ob_lifecycle.py tests/test_structure_engine.py tests/test_fvg_engine.py` → hepsi geçer.
6. Commit: `refactor(screener): skor ağırlıkları adlandırıldı (davranış aynı)`

#### Görev A2 — `src/execution/decision_chain.py` (sabitler, nedenler, iz satırı)
1. `tests/test_decision_chain.py` sonuna ekle:
```python
from helpers_ap import cand
from src.execution import decision_chain as chain


def test_stage_order_and_reason_map():
    assert [s["id"] for s in chain.STAGES] == ["data", "setup", "shields", "signal", "risk", "order"]
    for code, (stage, label) in chain.REASONS.items():
        assert stage in chain.STAGE_INDEX and label, code
    assert chain.stage_of("BILINMEYEN_KOD") == "shields" and chain.label("BILINMEYEN_KOD") == "BILINMEYEN_KOD"


def test_base_code_and_qualifies():
    assert chain.base_code(cand(price=0.0)) == "NO_DATA"
    assert chain.base_code(cand(setup="NONE", score=55)) == "NO_DIRECTION"
    assert chain.base_code(cand(score=70)) == "LOW_SCORE"
    assert chain.qualifies(cand(score=75)) and not chain.qualifies(cand(score=74))


def test_fixed_sl_and_lot():
    assert chain.fixed_sl_distance("XAUUSD") == 6.0
    assert chain.fixed_sl_distance("NAS100") == 50.0 and chain.fixed_sl_distance("USTEC") == 50.0
    assert chain.fixed_sl_distance("USDJPY") == 0.35 and chain.fixed_sl_distance("EURUSD") == 0.0020
    assert chain.lot_size("XAUUSD") == 0.50 and chain.lot_size("GBPUSD") == 1.0


def test_trace_row_shape():
    row = chain.trace_row(cand(score=80, reason="A; B", bar_time="2026-11-27T10:00:00+00:00"), "ZONE_USED")
    assert row == {"symbol": "GBPUSD", "bar_time": "2026-11-27T10:00:00+00:00", "score": 80, "setup": "BUY",
                   "stage": "shields", "code": "ZONE_USED", "reasons": ["A", "B"]}
    assert chain.trace_row(cand(), "HOLIDAY", "ABD Şükran")["detail"] == "ABD Şükran"
```
2. Çalıştır → `ImportError` (kırmızı).
3. `src/execution/decision_chain.py` oluştur:
```python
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
    "LOW_SCORE": ("setup", "Puan 75'in altında"),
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
    return cand.score >= MIN_SIGNAL_SCORE and cand.setup in ("BUY", "SELL") and cand.price > 0


def base_code(cand) -> str:
    """Puan/yön/veri yüzünden elenen adayın nedeni (qualifies False iken)."""
    if not cand.price or cand.price <= 0:
        return "NO_DATA"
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


def trace_row(cand, code: str, detail: Optional[str] = None) -> Dict[str, Any]:
    row = {"symbol": cand.ticker, "bar_time": cand.bar_time, "score": cand.score, "setup": cand.setup,
           "stage": stage_of(code), "code": code,
           "reasons": [r for r in (cand.reason or "").split("; ") if r]}
    if detail:
        row["detail"] = detail
    return row
```
4. `PYTHONPATH=. .venv/bin/pytest -q tests/test_decision_chain.py` → `5 passed`.
5. Commit: `feat(chain): tek karar zinciri modülü — sabitler, adımlar, eleme nedenleri`

#### Görev A3 — Kalkan ve kilit fonksiyonları + tek emir noktası (`autopilot_engine.py`)
1. `tests/test_decision_chain.py` sonuna ekle (motor kurucusu `tests/test_market_calendar_guard.py:34-52` ile aynı desen):
```python
import asyncio
from datetime import datetime, timezone

from src.common.clock import SimClock
from src.execution.autopilot_engine import AutopilotEngine
from src.storage.db_manager import DatabaseManager
from helpers_ap import FakeScreener, open_trade

NOW = datetime(2026, 11, 25, 10, 5, tzinfo=timezone.utc)   # Çarşamba, piyasa açık


class _News:
    guard = None
    block = None

    def blocks_new_trade(self, symbol, now=None):
        return self.block

    def is_stale(self, now=None):
        return False

    def holidays(self):
        return {}


def make(tmp_path, prices=None):
    clock = SimClock(NOW)
    db = DatabaseManager(sqlite_path=str(tmp_path / "s.db"), duckdb_path=str(tmp_path / "a.duckdb"), clock=clock)
    px = prices or {"GBPUSD": 1.31, "EURUSD": 1.10, "XAUUSD": 3500.0, "USDJPY": 150.0, "NAS100": 20000.0, "AUDUSD": 0.65}
    eng = AutopilotEngine(db=db, screener=FakeScreener(), news_service=_News(), clock=clock,
                          price_source=lambda s: px.get(s.upper()), rollover_fn=lambda dt: False)
    return eng, db


def c(sym="GBPUSD", price=None, **kw):
    px = {"GBPUSD": 1.31, "EURUSD": 1.10, "XAUUSD": 3500.0, "USDJPY": 150.0, "NAS100": 20000.0, "AUDUSD": 0.65}
    p = price or px[sym]
    return cand(sym, price=p, atr14=p * 0.002, bar_time=NOW.replace(minute=0).isoformat(),
                updated_at=NOW.isoformat(), **kw)


def run(eng, cands):
    eng.screener.next_candidates = cands
    return asyncio.run(eng.run_cycle())


def test_entry_shield_block_codes(tmp_path):
    eng, _ = make(tmp_path)
    assert eng.entry_shield_block("GBPUSD", NOW) is None
    eng.news_service.block = "NEWS_BLACKOUT"
    assert eng.entry_shield_block("GBPUSD", NOW) == ("NEWS_BLACKOUT", None)
    eng.news_service.block = None
    eng.set_symbol_cooldown("GBPUSD", 30)
    assert eng.entry_shield_block("GBPUSD", NOW) == ("COOLDOWN", None)


def test_risk_lock_block_order(tmp_path):
    eng, _ = make(tmp_path)
    assert eng.risk_lock_block("GBPUSD", set(), 0, False) is None
    assert eng.risk_lock_block("GBPUSD", {"GBPUSD"}, 1, True) == "SYMBOL_OPEN"
    assert eng.risk_lock_block("GBPUSD", set(), 0, True) == "CIRCUIT"
    assert eng.risk_lock_block("GBPUSD", set(), 5, False) == "MAX_POSITIONS"
    eng.toggle_autopilot(False)
    assert eng.risk_lock_block("GBPUSD", set(), 0, False) == "AUTOPILOT_OFF"
    assert eng.risk_lock_block("GBPUSD", set(), 0, False, manual=True) is None
```
   `set_symbol_cooldown` imzası `autopilot_engine.py:255` civarında; dakika parametresiyle çağrılır. Uymuyorsa testi oradaki imzaya göre düzelt.
2. Çalıştır → `AttributeError: entry_shield_block` (kırmızı).
3. `src/execution/autopilot_engine.py`:
   - İmportlara ekle: `from src.execution import decision_chain as chain`
   - `_is_locked_now` metodunun hemen altına ekle:
```python
    # ---------- Tek karar zinciri (INVARIANT 8): otopilot ve elle uygulama aynı kapıları kullanır ----------
    def entry_shield_block(self, symbol: str, now: datetime) -> Optional[Tuple[str, Optional[str]]]:
        """Yeni işlem kalkanları: bekleme süresi, haber, piyasa takvimi. (kod, ayrıntı) ya da None."""
        if self.is_in_cooldown(symbol, now):
            return "COOLDOWN", None
        news = self.news_service.blocks_new_trade(symbol, now=now)
        if news:
            return news, None
        cal = self.calendar_block(symbol, now)
        if cal:
            return cal.code, (cal.detail or None)
        return None

    def risk_lock_block(self, symbol: str, open_symbols: set, open_count: int, locked: bool,
                        manual: bool = False) -> Optional[str]:
        """Risk kilitleri (sıra sabittir). manual=True: otopilot anahtarı aranmaz, kalan kilitler aynıdır."""
        if not manual and not self.enabled:
            return "AUTOPILOT_OFF"
        if symbol.upper() in {s.upper() for s in open_symbols}:
            return "SYMBOL_OPEN"
        if locked:
            return "CIRCUIT"
        if open_count >= chain.MAX_OPEN_POSITIONS:
            return "MAX_POSITIONS"
        return None

    def open_paper_trade(self, symbol: str, direction: str, price: float, sl: float, tp: float,
                         signal_uid: str, signal_id: int) -> int:
        """Zincirin tek emir noktası: otopilot ve elle uygulama paper işlemi buradan açar."""
        trade_id = self.db.record_trade(symbol=symbol, direction=direction, entry_price=price, stop_loss=sl,
                                        take_profit=tp, lot_size=chain.lot_size(symbol), fsm_state="IN_POSITION",
                                        signal_uid=signal_uid)
        self.db.update_signal_status(signal_id, "EXECUTED")
        return trade_id
```
4. Test → 2 yeni test geçer.
5. Commit: `feat(chain): ortak kalkan/kilit kontrolleri ve tek emir noktası`

#### Görev A4 — `_run_cycle_impl` zinciri bu fonksiyonlarla kursun ve iz üretsin
1. `tests/test_decision_chain.py` sonuna ekle:
```python
def test_trace_low_score_and_opened(tmp_path):
    eng, db = make(tmp_path)
    eng.screener.watchlist = ["GBPUSD", "EURUSD"]
    res = run(eng, [c("GBPUSD", score=70), c("EURUSD", score=80)])
    codes = {r["symbol"]: (r["stage"], r["code"]) for r in res["trace"]}
    assert codes == {"GBPUSD": ("setup", "LOW_SCORE"), "EURUSD": ("order", "OPENED")}
    assert res["trades_opened"] == 1 and res["blocked"] == []


def test_trace_silent_blocks_now_named_but_blocked_list_unchanged(tmp_path):
    eng, db = make(tmp_path)
    open_trade(db, symbol="GBPUSD")
    eng.set_symbol_cooldown("EURUSD", 30)
    res = run(eng, [c("GBPUSD"), c("EURUSD")])
    codes = {r["symbol"]: r["code"] for r in res["trace"]}
    assert codes == {"GBPUSD": "SYMBOL_OPEN", "EURUSD": "COOLDOWN"}
    assert res["blocked"] == []          # eski davranış: bu ikisi blocked listesine yazılmazdı


def test_trace_autopilot_off_records_signal(tmp_path):
    eng, db = make(tmp_path)
    eng.toggle_autopilot(False)
    res = run(eng, [c("GBPUSD")])
    assert res["trace"][0]["code"] == "AUTOPILOT_OFF" and res["signals_created"] == 1
    assert db.get_open_trades() == []


def test_trade_links_to_existing_signal_uid(tmp_path):
    eng, db = make(tmp_path)
    eng.toggle_autopilot(False)
    run(eng, [c("GBPUSD")])                       # sinyal ACTIVE kalır
    eng.toggle_autopilot(True)
    run(eng, [c("GBPUSD")])                       # record_signal aynı ACTIVE sinyali döndürür
    sig = db.get_signals(limit=5)[0]
    trade = db.get_open_trades()[0]
    assert trade["signal_uid"] == sig["signal_uid"] and sig["status"] == "EXECUTED"


def test_max_positions_counts_trades_opened_in_same_cycle(tmp_path):
    eng, db = make(tmp_path)
    px = {"USDJPY": 150.0, "NAS100": 20000.0, "XAUUSD": 3500.0, "AUDUSD": 0.65}
    for s, p in px.items():   # SL/TP canlı fiyattan uzak: _manage_open_trades bunları kapatmaz
        open_trade(db, symbol=s, entry=p, sl=round(p * 0.9, 5), tp=round(p * 1.1, 5))
    res = run(eng, [c("GBPUSD"), c("EURUSD")])
    assert res["trades_opened"] == 1
    assert [r["code"] for r in res["trace"]] == ["OPENED", "MAX_POSITIONS"]
```
2. Çalıştır → `KeyError: 'trace'` (kırmızı).
3. `src/execution/autopilot_engine.py` `_run_cycle_impl`:
   - **Erken dönüş bloğu** (`if locked and not summary.generate_signals_when_locked:`): dönen sözlüğe `"timestamp"` satırının üstüne ekle:
```python
                "trace": [chain.trace_row(c, "CIRCUIT_LOCKED" if chain.qualifies(c) else chain.base_code(c))
                          for c in candidates],
```
   - `signals_created = []` satırından `return {` satırının hemen öncesine kadar olan bloğu (yaklaşık satır 781-880) **tamamen** şununla değiştir:
```python
        signals_created = []
        trades_opened = []
        trades_blocked = []
        trace: List[Dict[str, Any]] = []

        open_trades = self.db.get_open_trades()
        open_symbols = {t["symbol"] for t in open_trades}
        open_count = len(open_trades)

        for cand in candidates:
            ok = chain.qualifies(cand)
            # 1. Kalkanlar (bekleme, haber, takvim) — eski sıra korunur: puandan önce bakılır
            shield = self.entry_shield_block(cand.ticker, now_dt)
            if shield:
                code, detail = shield
                if ok and code != "COOLDOWN":
                    trades_blocked.append({"signal_uid": None, "symbol": cand.ticker, "reason": code,
                                           **({"detail": detail} if detail else {})})
                trace.append(chain.trace_row(cand, code if ok else chain.base_code(cand), detail))
                continue
            # 2. Kurulum puanı ve yön
            if not ok:
                trace.append(chain.trace_row(cand, chain.base_code(cand)))
                continue
            direction = cand.setup
            # 3. Bölge başına tek işlem (A7)
            zkey = self.zone_key(cand)
            if zkey and zkey in self.traded_zones:
                trades_blocked.append({"signal_uid": None, "symbol": cand.ticker, "reason": "ZONE_USED"})
                trace.append(chain.trace_row(cand, "ZONE_USED"))
                continue
            # 4. Giriş kapısı (A2): giriş ve SL/TP canlı mid fiyattan; bayat/kaymış OHLC ile sinyal üretilmez
            gate_ok, live_price, gate_reason = self._entry_gate(cand)
            if not gate_ok:
                trades_blocked.append({"signal_uid": None, "symbol": cand.ticker, "reason": gate_reason})
                trace.append(chain.trace_row(cand, gate_reason))
                continue
            price = live_price
            # 5. Sinyal
            sl_dist = chain.fixed_sl_distance(cand.ticker)
            sign = 1 if direction == "BUY" else -1
            sl = round(price - sign * sl_dist, 5)
            tp1 = round(price + sign * sl_dist * chain.TP_R_MULTIPLE, 5)
            tp2 = round(price + sign * sl_dist * chain.TP2_R_MULTIPLE, 5)
            signal_uid = self.uid_fn(cand.ticker)
            expires_at = (
                compute_expires_at(now_dt, cand.ticker, self.signal_cfg).isoformat()
                if self.signal_cfg.enabled else None
            )
            sig_id = self.db.record_signal(
                symbol=cand.ticker, direction=direction, entry_price=price, stop_loss=sl,
                take_profit_1=tp1, take_profit_2=tp2, score=cand.score, reason=cand.reason,
                timeframe=cand.timeframe, ml_prob=round(cand.score / 100.0, 2),
                signal_uid=signal_uid, expires_at=expires_at
            )
            # record_signal geçerli ACTIVE sinyali yeniden döndürebilir: işlem o sinyalin uid'ine bağlanır
            signal_uid = (self.db.get_signal(sig_id) or {}).get("signal_uid") or signal_uid
            signals_created.append({"signal_uid": signal_uid, "symbol": cand.ticker, "direction": direction})
            # 6. Risk kilitleri — tarama ~20 sn sürer: işlem açmadan hemen önce kilidi taze veriyle yeniden kontrol et
            code = self.risk_lock_block(cand.ticker, open_symbols, open_count, locked)
            if code is None and self._is_locked_now():
                locked = True
                code = "CIRCUIT"
            if code == "CIRCUIT":
                trades_blocked.append({"signal_uid": signal_uid, "symbol": cand.ticker, "reason": "CIRCUIT"})
            elif code is None:
                # 7. Emir
                trade_id = self.open_paper_trade(cand.ticker, direction, price, sl, tp1, signal_uid, sig_id)
                trades_opened.append({"trade_id": trade_id, "signal_uid": signal_uid, "symbol": cand.ticker})
                open_symbols.add(cand.ticker)
                open_count += 1
                if zkey:
                    self._mark_zone_traded(zkey)
                code = "OPENED"
            trace.append(chain.trace_row(cand, code))
```
   - Alttaki `return {` sözlüğüne `"timestamp"` satırının üstüne `"trace": trace,` ekle.
   - Eski SL tablosu (`if "XAU" in cand.ticker: sl_dist = 6.0 ...`) ve eski `lot = 0.50 if ...` satırı bu değişiklikle kalkmış olmalı. `grep -n "sl_dist = 6.0\|lot = 0.50" src/execution/autopilot_engine.py` → boş.
4. Test: `PYTHONPATH=. .venv/bin/pytest -q tests/test_decision_chain.py` → tümü geçer.
5. **Davranış paritesi:** `PYTHONPATH=. .venv/bin/pytest -q tests` → `0 failed`. Özellikle `test_breaker_recheck.py`, `test_cooldown.py`, `test_market_calendar_guard.py`, `test_entry_gate.py`, `test_autopilot_lifecycle.py`, `tests/backtest/` (V4 mutabakat).
   - Bir test `signal_uid` değerini uid_fn çıktısıyla karşılaştırıp kırılırsa: yeni sinyalde değer aynıdır, yalnızca mükerrer-sinyal durumu değişir. Testi değil, beklentiyi kontrol et.
6. Commit: `feat(chain): döngü her aday için iz üretir; sinyal–işlem uid bağı ve 5 pozisyon sayacı düzeltildi`

#### Görev A5 — Günlük huni (`PipelineStats`) ve günlükten geri yükleme
1. `tests/test_decision_chain.py` sonuna ekle:
```python
import gzip as _gz
import json as _json


def _row(sym, bar, code):
    return {"symbol": sym, "bar_time": bar, "score": 80, "setup": "BUY", "stage": chain.stage_of(code),
            "code": code, "reasons": []}


def test_funnel_keeps_furthest_stage_per_bar():
    st = chain.PipelineStats()
    t = NOW
    st.add([_row("GBPUSD", "b1", "LOW_SCORE"), _row("EURUSD", "b1", "ZONE_USED")], t, "2026-11-25")
    st.add([_row("GBPUSD", "b1", "OPENED"), _row("EURUSD", "b1", "LOW_SCORE")], t, "2026-11-25")
    f = st.funnel()
    assert f["bars"] == 2
    by = {s["id"]: s for s in f["stages"]}
    assert by["data"]["entered"] == 2 and by["shields"]["entered"] == 2
    assert by["shields"]["stopped"] == 1 and by["shields"]["reasons"][0]["code"] == "ZONE_USED"
    assert by["order"]["entered"] == 1 and by["order"]["stopped"] == 0
    assert {r["symbol"]: r["code"] for r in st.symbols()} == {"GBPUSD": "OPENED", "EURUSD": "LOW_SCORE"}


def test_funnel_resets_on_new_day():
    st = chain.PipelineStats()
    st.add([_row("GBPUSD", "b1", "LOW_SCORE")], NOW, "2026-11-25")
    st.add([_row("GBPUSD", "b2", "LOW_SCORE")], NOW, "2026-11-26")
    assert st.funnel()["bars"] == 1 and st.funnel()["day"] == "2026-11-26"


def test_load_from_journal_filters_day_and_tolerates_truncation(tmp_path):
    p = tmp_path / "2026-11-25.jsonl.gz"
    with _gz.open(p, "wt", encoding="utf-8") as f:
        f.write(_json.dumps({"ts": "2026-11-24T20:00:00+00:00", "result": {"trace": [_row("GBPUSD", "old", "OPENED")]}}) + "\n")
        f.write(_json.dumps({"ts": "2026-11-25T10:00:00+00:00", "result": {"trace": [_row("GBPUSD", "b1", "OPENED")]}}) + "\n")
        f.write(_json.dumps({"ts": "2026-11-25T10:01:00+00:00", "result": {"status": "busy"}}) + "\n")
    with open(p, "ab") as f:
        f.write(b"\x1f\x8b\x08\x00yarim")          # yarım yazılmış gzip üyesi
    st = chain.PipelineStats()
    st.load_from_journal(datetime(2026, 11, 24, 21, 0, tzinfo=timezone.utc), "2026-11-25", tmp_path)
    assert st.loaded and st.funnel()["bars"] == 1
```
2. Çalıştır → `AttributeError: PipelineStats` (kırmızı).
3. `src/execution/decision_chain.py` sonuna ekle:
```python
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
        """Yeniden başlatma sonrası bugünün hunisini karar günlüğünden kurar (UTC gün dosyaları)."""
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
```
4. `src/execution/autopilot_engine.py`:
   - `__init__` içinde `self._cycle_ctx: Dict[str, Any] = {}` satırının altına: `self.pipeline_stats = chain.PipelineStats()`
   - `run_cycle` içinde `self._write_journal(result)` satırının altına: `self._record_pipeline(result)`
   - `_write_journal` metodunun altına ekle:
```python
    def _pipeline_day(self) -> Tuple[datetime, str]:
        boundary = self.circuit_cfg.day_boundary
        start = compute_day_start(self.clock.now(), boundary)
        return start, day_label(start, boundary)

    def _record_pipeline(self, result: Dict[str, Any]) -> None:
        """Günlük huni sayacı; hata döngüyü asla durdurmaz."""
        try:
            _, key = self._pipeline_day()
            self.pipeline_stats.add(result.get("trace") or [], self.clock.now(), key)
        except Exception as e:
            print(f"Zincir sayacı güncellenemedi: {e}")

    def pipeline_snapshot(self) -> Dict[str, Any]:
        """Strateji sayfası için bugünün hunisi ve sembol başına son karar (ilk çağrıda günlükten yüklenir)."""
        from src.backtest.paths import journal_dir
        start, key = self._pipeline_day()
        st = self.pipeline_stats
        if not st.loaded or st.day_key != key:
            st.load_from_journal(start, key, journal_dir())
        return {"day": key, "boundary": self.circuit_cfg.day_boundary, "funnel": st.funnel(), "symbols": st.symbols()}

    def chain_params(self) -> Dict[str, Any]:
        """Zincirin şu an geçerli sayısal kuralları (sayfa yalnızca bunu gösterir; kendi sayısı yoktur)."""
        from src.execution.screener_engine import SCORE_WEIGHTS, DIRECTION_MIN_SCORE
        return {
            "timeframe": "H1",
            "score_weights": SCORE_WEIGHTS,
            "direction_min_score": DIRECTION_MIN_SCORE,
            "min_signal_score": chain.MIN_SIGNAL_SCORE,
            "fixed_sl": {"FX": chain.fixed_sl_distance("EURUSD"), "JPY": chain.fixed_sl_distance("USDJPY"),
                         "XAU": chain.fixed_sl_distance("XAUUSD"), "NAS": chain.fixed_sl_distance("NAS100")},
            "tp_r": chain.TP_R_MULTIPLE,
            "max_open_positions": chain.MAX_OPEN_POSITIONS,
            "cooldown_min": self.reentry_cooldown_min,
            "risk_pct": self.risk_pct,
            "daily_dd_limit_pct": self.daily_drawdown_limit_pct,
            "signal_ttl_min": self.signal_cfg.default_ttl_min,
            "autopilot_enabled": self.enabled,
        }
```
5. Test: `PYTHONPATH=. .venv/bin/pytest -q tests/test_decision_chain.py` → tümü geçer. Ardından tam takım → `0 failed`.
6. Commit: `feat(chain): günlük huni sayacı ve karar günlüğünden geri yükleme`

#### Görev A6 — `GET /strategy/pipeline` endpoint'i ve değişiklik günlüğü
1. `src/execution/strategy_changelog.json` oluştur. Yalnızca doğrulanmış kayıtlar; yeni kayıt **en üste** eklenir:
```json
[
  {"date": "2026-11-28", "kind": "sayfa", "title": "Strateji sayfası: zincir görünür",
   "what": "Kurgusal 11 adım, bağlı olmayan algoritma ayarları ve eski hızlı backtest kaldırıldı; yerine canlı zincir, huni, son kararlar ve bu günlük geldi.",
   "why": "Sayfa gerçekte çalışan sistemi göstermiyordu.",
   "evidence": "vault/04_Gelisme_ve_Hafiza/Durum_Analizi_BT_Lab_ve_SMC_Plani_2026-11-28.md"},
  {"date": "2026-11-28", "kind": "zincir", "title": "Elle uygulama aynı kalkan ve kilitlerden geçer",
   "what": "Sinyal elle uygulanırken bekleme süresi, haber, piyasa takvimi, günlük zarar kilidi, açık sembol ve 5 işlem sınırı artık otopilottaki gibi kontrol edilir.",
   "why": "Elle uygulama ikinci bir karar yoluydu ve korumaları atlıyordu.",
   "evidence": "tests/test_signal_api.py"},
  {"date": "2026-11-28", "kind": "zincir", "title": "Sinyal–işlem bağı ve 5 işlem sınırı düzeltildi",
   "what": "Aynı aktif sinyal yeniden kullanıldığında işlem artık o sinyale bağlanır; aynı taramada açılan işlemler de 5 işlem sınırına sayılır.",
   "why": "Son kararlar listesinde işlem sonucu sinyale bağlanamıyordu; sınır tek taramada aşılabiliyordu.",
   "evidence": "tests/test_decision_chain.py"},
  {"date": "2026-11-28", "kind": "kural", "title": "Tek karar zinciri (INVARIANT 8)",
   "what": "Otopilot, elle uygulama ve Backtest Lab aynı SMC karar zincirini kullanır; karar modu veya motor seçici yoktur.",
   "why": "Kullanıcı kararı: tek karar sistemi, SMC (Order Block + FVG + yapı) mimarisi.",
   "evidence": "vault/04_Gelisme_ve_Hafiza/Gelistirme_Kurallari_ve_Invariantlar.md"},
  {"date": "2026-11-27", "kind": "zincir", "title": "Çarşamba XAU alış yasağı kaldırıldı",
   "what": "Hiç bağlanmamış olan kural koddan ve ayarlardan silindi.",
   "why": "Uygulanmayan kural yanıltıyordu.",
   "evidence": "vault/04_Gelisme_ve_Hafiza/Gelistirme_Kurallari_ve_Invariantlar.md"}
]
```
2. `src/execution/decision_chain.py` sonuna ekle:
```python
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
    rules = {
        "data": f"Zaman dilimi {p['timeframe']} · otopilot her taramada izleme listesindeki tüm sembollere bakar",
        "setup": (f"Trend {w['trend']} + geri çekilme {w['pullback']} + RSI {w['rsi']} + Order Block teması "
                  f"{w['order_block']} + FVG {w['fvg']} + güçlü kopuş {w['displacement']} · yön için ≥ "
                  f"{p['direction_min_score']}, sinyal için ≥ {p['min_signal_score']}/100"),
        "shields": f"Bekleme {p['cooldown_min']:g} dk · haber karartması · piyasa takvimi · bölge başına tek işlem · canlı fiyat",
        "signal": (f"SL sabit: FX {sl['FX'] * 10000:g} pip, JPY {sl['JPY'] * 100:g} pip, XAU {sl['XAU']:g} $, "
                   f"NAS {sl['NAS']:g} puan · hedef {p['tp_r']:g}R · sinyal ömrü {p['signal_ttl_min']} dk"),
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
```
3. `tests/test_decision_chain.py` sonuna ekle:
```python
from pathlib import Path


def test_changelog_valid_and_sorted():
    items = chain.load_changelog()
    assert items, "strategy_changelog.json boş olamaz"
    for it in items:
        assert all(it.get(k) for k in chain.REQUIRED_CHANGE_KEYS), it
    assert [i["date"] for i in items] == sorted([i["date"] for i in items], reverse=True)


def test_stages_with_rules_reflect_code(tmp_path):
    eng, _ = make(tmp_path)
    st = chain.stages_with_rules(eng.chain_params())
    assert [s["id"] for s in st] == [s["id"] for s in chain.STAGES]
    setup = next(s for s in st if s["id"] == "setup")
    assert "≥ 75/100" in setup["rule"] and "Order Block teması 25" in setup["rule"]
    assert "FX 20 pip" in next(s for s in st if s["id"] == "signal")["rule"]


def test_recent_decisions_joins_trade_by_uid():
    sigs = [{"created_at": "t", "symbol": "GBPUSD", "direction": "BUY", "score": 80, "reason": "A; B",
             "entry_price": 1.31, "stop_loss": 1.308, "take_profit_1": 1.314, "status": "EXPIRED",
             "invalidation_reason": "TTL_EXPIRED", "signal_uid": "#U1"},
            {"created_at": "t", "symbol": "EURUSD", "direction": "SELL", "score": 76, "reason": "",
             "entry_price": 1.1, "stop_loss": 1.102, "take_profit_1": 1.096, "status": "EXECUTED",
             "invalidation_reason": None, "signal_uid": "#U2"}]
    trades = [{"id": 7, "signal_uid": "#U2", "status": "CLOSED", "exit_reason": "TP", "pnl": 400.0}]
    out = chain.recent_decisions(sigs, trades, {"TTL_EXPIRED": "Süre doldu"})
    assert out[0]["invalidation_label"] == "Süre doldu" and out[0]["trade"] is None
    assert out[1]["trade"] == {"id": 7, "status": "CLOSED", "exit_reason": "TP", "pnl": 400.0}
```
   Ve endpoint testi: `tests/test_new_endpoints.py`'deki `test_get_strategy_steps` fonksiyonunu **sil**, yerine şunu ekle:
```python
def test_get_strategy_pipeline(client):
    r = client.get("/api/v1/strategy/pipeline")
    assert r.status_code == 200
    d = r.json()
    assert [s["id"] for s in d["stages"]] == ["data", "setup", "shields", "signal", "risk", "order"]
    assert all(s["plain"] and s["rule"] for s in d["stages"])
    for k in ("params", "symbols", "funnel", "recent", "changes", "autopilot_enabled"):
        assert k in d
    assert len(d["funnel"]["stages"]) == 6


def test_old_strategy_steps_removed(client):
    assert client.get("/api/v1/strategy/steps").status_code == 404
```
4. Çalıştır → endpoint testleri `404/KeyError` (kırmızı).
5. `src/api/routes.py`:
   - `@router.get("/strategy/steps")` fonksiyonunu (`get_strategy_steps`, satır ~489 ile bir sonraki `@router` arası) **tamamen sil**.
   - Yerine ekle:
```python
@router.get("/strategy/pipeline")
def get_strategy_pipeline():
    """Strateji sayfası: tek karar zincirinin adımları, canlı sembol durumu, günlük huni, son kararlar, değişiklikler."""
    from src.execution import decision_chain as chain
    params = autopilot_engine.chain_params()
    snap = autopilot_engine.pipeline_snapshot()
    trades = autopilot_engine.db.get_open_trades() + autopilot_engine.db.get_closed_trades(limit=200)
    return {
        "stages": chain.stages_with_rules(params),
        "params": params,
        "symbols": snap["symbols"],
        "funnel": {**snap["funnel"], "boundary": snap["boundary"]},
        "recent": chain.recent_decisions(autopilot_engine.db.get_signals(limit=20), trades, REASON_LABELS_TR),
        "changes": chain.load_changelog(),
        "autopilot_enabled": autopilot_engine.enabled,
    }
```
   (`REASON_LABELS_TR` routes.py'de zaten import edilmiş: `from src.execution.signal_lifecycle import (...)`. `grep -n REASON_LABELS_TR src/api/routes.py` ile doğrula.)
6. Test: `PYTHONPATH=. .venv/bin/pytest -q tests/test_decision_chain.py tests/test_new_endpoints.py` → geçer.
7. Commit: `feat(api): /strategy/pipeline; kurgusal /strategy/steps kaldırıldı`

---

### B. Tek zincir: ikinci ve üçüncü yolları kapat

#### Görev B1 — Elle uygulama aynı kalkan, kilit ve emir noktasından geçsin
1. `tests/test_signal_api.py`:
   - `api` fixture'ında `engine.live_engine = None` satırının altına ekle (haber takvimi test saatine göre değişmesin):
```python
    monkeypatch.setattr(engine.news_service, "blocks_new_trade", lambda s, now=None: None)
```
   - Dosya sonuna ekle:
```python
def test_manual_execute_blocked_by_circuit(api, monkeypatch):
    client, db, engine, prices = api
    sid = _sig(db)
    prices["GBPUSD"] = 1.3101
    monkeypatch.setattr(engine, "_is_locked_now", lambda: True)
    r = client.post(f"/api/v1/signals/{sid}/execute").json()
    assert r["status"] == "error" and r["code"] == "CIRCUIT" and r["label"]
    assert db.get_open_trades() == [] and db.get_signal(sid)["status"] == "ACTIVE"


def test_manual_execute_blocked_when_symbol_open(api):
    client, db, engine, prices = api
    from helpers_ap import open_trade
    open_trade(db, symbol="GBPUSD")
    sid = _sig(db)
    prices["GBPUSD"] = 1.3101
    r = client.post(f"/api/v1/signals/{sid}/execute").json()
    assert r["code"] == "SYMBOL_OPEN" and len(db.get_open_trades()) == 1


def test_manual_execute_blocked_by_news(api, monkeypatch):
    client, db, engine, prices = api
    sid = _sig(db)
    prices["GBPUSD"] = 1.3101
    monkeypatch.setattr(engine.news_service, "blocks_new_trade", lambda s, now=None: "NEWS_BLACKOUT")
    r = client.post(f"/api/v1/signals/{sid}/execute").json()
    assert r["code"] == "NEWS_BLACKOUT" and db.get_open_trades() == []


def test_manual_execute_works_when_autopilot_off(api):
    client, db, engine, prices = api
    engine.toggle_autopilot(False)
    sid = _sig(db)
    prices["GBPUSD"] = 1.3101
    assert client.post(f"/api/v1/signals/{sid}/execute").json()["status"] == "ok"
```
   `open_trade` varsayılan SL 1.3080 / TP 1.3140; `_manage_open_trades` bu testte çağrılmaz.
2. Çalıştır → ilk üç test `status == ok` döndüğü için kırmızı.
3. `src/api/routes.py` `execute_signal`: `if target["status"] != "ACTIVE": ...` bloğunun **hemen altına** ekle:
```python
    # Tek karar zinciri (INVARIANT 8): otopilotla aynı kalkanlar ve risk kilitleri (otopilot anahtarı hariç)
    from src.execution import decision_chain as chain
    sym = target["symbol"].upper()
    now_dt = autopilot_engine.clock.now()
    shield = autopilot_engine.entry_shield_block(sym, now_dt)
    open_trades = autopilot_engine.db.get_open_trades()
    code, detail = shield if shield else (
        autopilot_engine.risk_lock_block(sym, {t["symbol"] for t in open_trades}, len(open_trades),
                                         autopilot_engine._is_locked_now(), manual=True), None)
    if code:
        lbl = chain.label(code)
        return {"status": "error", "code": code, "label": lbl, "detail": detail,
                "message": f"{lbl}{' (' + detail + ')' if detail else ''}"}
```
   Fonksiyonun sonundaki `lot = ...` ve `trade_id = db.record_trade(...)` + `db.update_signal_status(...)` satırlarını şununla değiştir:
```python
    sig_uid = target.get("signal_uid") or f"#SIG-{target['symbol'][:3]}-EXEC"
    trade_id = autopilot_engine.open_paper_trade(target["symbol"], target["direction"], live,
                                                 target["stop_loss"], target["take_profit_1"], sig_uid, signal_id)
```
4. `PYTHONPATH=. .venv/bin/pytest -q tests/test_signal_api.py` → tümü geçer (eski testler dahil).
5. UI'de değişiklik gerekmez: `ui/index.html` ~2811 zaten `alert("İşlem açılmadı: " + (d.message || d.code))` gösteriyor.
6. Commit: `fix(chain): elle uygulama otopilotun kalkan/kilitlerinden ve tek emir noktasından geçer`

#### Görev B2 — Eski `/backtest/run` motorunu sil
1. `tests/test_new_endpoints.py`: `test_run_backtest_endpoint` fonksiyonunu sil, yerine:
```python
def test_old_backtest_run_removed(client):
    assert client.post("/api/v1/backtest/run", json={"symbol": "EURUSD"}).status_code in (404, 405)
```
2. Çalıştır → `200` döndüğü için kırmızı.
3. Sil:
   - `src/api/routes.py`: `from src.execution.backtest_engine import BacktestEngine, BacktestConfig, BacktestReport` satırı.
   - `# 3. İNTERAKTİF BACKTEST MOTORU` başlığından `from_synthetic_bar` fonksiyonunun sonuna kadar (`# 4. SMC VE SİNYALCİ AKADEMİSİ` başlığından hemen öncesi).
   - `git rm src/execution/backtest_engine.py tests/test_backtest_engine.py` (commit onayı yoksa normal `rm`).
4. `grep -rn "backtest_engine\|BacktestEngine\|from_synthetic_bar" src tests --include=*.py` → boş.
5. Tam takım → `0 failed`.
6. Commit: `chore: eski sentetik /backtest/run motoru kaldırıldı (INVARIANT 8)`

#### Görev B3 — "Duraklat" gerçek olsun: otopilotu kapatır
1. `tests/test_api.py` `test_control_pause_and_panic_close` içinde `res_pause` kontrolünden sonra ekle:
```python
    import src.api.routes as routes
    assert routes.autopilot_engine.enabled is False
    assert client.get("/api/v1/health").json()["is_paused"] is True
```
   `res_resume` kontrolünden sonra:
```python
    assert routes.autopilot_engine.enabled is True
```
2. Çalıştır → `enabled is False` başarısız (kırmızı).
3. `src/api/routes.py`:
   - `is_bot_paused = False` satırını sil.
   - `get_health` içinde `"is_paused": is_bot_paused,` → `"is_paused": not autopilot_engine.enabled,`
   - `pause_bot` / `resume_bot` gövdelerini değiştir:
```python
@router.post("/control/pause")
def pause_bot():
    autopilot_engine.toggle_autopilot(False)
    return {"status": "ok", "is_paused": True,
            "message": "Otopilot durduruldu: yeni işlem açılmaz; açık işlemlerin SL/TP yönetimi ve tarama sürer."}


@router.post("/control/resume")
def resume_bot():
    autopilot_engine.toggle_autopilot(True)
    return {"status": "ok", "is_paused": False, "message": "Otopilot yeniden açıldı."}
```
4. `grep -rn "is_bot_paused" src` → boş. Test geçer.
5. Commit: `fix(control): duraklat/devam et otopilot anahtarını kullanır (ölü bayrak kaldırıldı)`

---

### C. Strateji sayfası (UI)

> `ui/index.html` başka oturumun değişikliklerini içeriyor. Satır numaraları kayabilir; düzenlemeleri **aşağıdaki çapa metinlerine göre** yap. Her düzenlemeden sonra `grep` ile kontrol et.

#### Görev C1 — UI testleri (önce kırmızı)
1. `tests/test_ui_strategy_page.py` oluştur:
```python
# tests/test_ui_strategy_page.py — Strateji sayfası: tek karar zinciri görünür, eski yapı yok
import re
from pathlib import Path

HTML = Path("ui/index.html")
JS = Path("ui/strategy.js")

NEW_IDS = ["strat-chain", "strat-chain-stages", "strat-chain-updated", "strat-symbols", "strat-funnel",
           "strat-recent", "strat-changes"]
REMOVED = ["strategy-steps-ribbon", "step-detail-card", "bt-run-btn", "bt-trades-table-body",
           "runBacktestSimulation", "/api/v1/backtest/run", "/api/v1/strategy/steps", "loadStrategySteps",
           "saveStrategySettings", "strat-acc-algo", "11 Adımlı", "Hızlı test", "CatBoost Onaylı", "/12 Skor"]


def _h():
    return HTML.read_text(encoding="utf-8")


def test_nav_label_is_only_strateji():
    assert re.search(r'id="nav-strategy"[^>]*>\s*Strateji\s*</button>', _h())


def test_new_sections_present():
    h = _h()
    for i in NEW_IDS:
        assert f'id="{i}"' in h, i


def test_old_structures_removed():
    h, j = _h(), JS.read_text(encoding="utf-8")
    for s in REMOVED:
        assert s not in h and s not in j, s


def test_script_and_tab_hook():
    h = _h()
    assert '<script src="/static/strategy.js"></script>' in h
    block = h.split("tab === 'strategy'", 1)[1][:300]
    assert "loadStrategyPipeline()" in block


def test_js_contract():
    j = JS.read_text(encoding="utf-8")
    assert "/api/v1/strategy/pipeline" in j
    for fn in ("function loadStrategyPipeline", "function updateChainBadge", "function esc"):
        assert fn in j, fn
    assert "innerHTML" in j and "esc(" in j   # sunucu metni kaçışlanmadan basılmaz


def test_div_balance():
    h = _h()
    assert h.count("<div") == h.count("</div>")
```
2. Mevcut testleri güncelle:
   - `tests/test_ui_strategy_accordion.py`:
     - `REQUIRED_STRATEGY_IDS` listesinden ilk 5 satırı (`strat-risk-pct`, `strat-tp1-rr`, `strat-tp1-part`, `strat-min-score`, `strat-fvg-atr`) ve `# 1. SMC & Score Parameters` yorumunu sil.
     - `STRATEGY_ACCORDION_SECTIONS` listesinden `"strat-acc-algo",` satırını sil.
   - `tests/test_ui_bt.py`: `test_old_card_marked_not_evidence_with_link` fonksiyonunu sil.
3. `PYTHONPATH=. .venv/bin/pytest -q tests/test_ui_strategy_page.py` → kırmızı (`strategy.js` yok).

#### Görev C2 — `ui/strategy.js`
`ui/strategy.js` oluştur:
```javascript
// ui/strategy.js — Strateji sayfası: tek karar zinciri (INVARIANT 8). Karar vermez; /strategy/pipeline'ı gösterir.
(function () {
  const CLS = {
    ok: 'border-emerald-700', warn: 'border-amber-700', stop: 'border-red-800', idle: 'border-gray-800',
  };
  const SIGNAL_STATUS = { ACTIVE: 'Bekliyor', EXECUTED: 'İşleme dönüştü', EXPIRED: 'Düştü', CANCELLED: 'İptal edildi' };
  let lastPipeline = null;

  function esc(s) {
    return String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  }
  function fmtTime(iso) {
    if (!iso) return '-';
    return new Date(iso).toLocaleString('tr-TR', { timeZone: 'Europe/Istanbul', day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' });
  }
  function stageTitle(d, id) {
    const i = d.stages.findIndex(s => s.id === id);
    return i >= 0 ? `${i + 1}. ${d.stages[i].title}` : id;
  }

  function renderStages(d) {
    const el = document.getElementById('strat-chain-stages');
    if (!el) return;
    el.innerHTML = d.stages.map((s, i) => {
      const f = (d.funnel.stages || []).find(x => x.id === s.id) || { entered: 0, stopped: 0 };
      const passed = f.entered - f.stopped;
      const cls = f.entered === 0 ? CLS.idle : (f.stopped === 0 ? CLS.ok : (passed > 0 ? CLS.warn : CLS.stop));
      const count = f.entered === 0 ? 'Bugün aday gelmedi' : `Bugün ${f.entered} aday geldi · ${passed} geçti`;
      const notes = (s.notes || []).map(n => `<div class="text-[10px] text-amber-400 mt-1">⚠ ${esc(n)}</div>`).join('');
      return `<div class="p-2.5 rounded bg-dark-950 border ${cls}">
        <div class="text-[10px] text-gray-500 font-num">${i + 1}. adım ${i < d.stages.length - 1 ? '→' : ''}</div>
        <div class="font-bold text-gray-100">${esc(s.title)}</div>
        <div class="text-[11px] text-gray-300 mt-1">${esc(s.plain)}</div>
        <div class="text-[10px] text-gray-400 mt-1 font-num">${esc(s.rule)}</div>
        <div class="text-[10px] text-blue-300 mt-1 font-num">${esc(count)}</div>${notes}
      </div>`;
    }).join('');
  }

  function renderSymbols(d) {
    const el = document.getElementById('strat-symbols');
    if (!el) return;
    if (!d.symbols.length) { el.innerHTML = '<div class="text-gray-500">Henüz tarama kaydı yok.</div>'; return; }
    el.innerHTML = d.symbols.map(r => {
      const color = r.code === 'OPENED' ? 'text-emerald-400' : (['data', 'setup'].includes(r.stage) ? 'text-gray-400' : 'text-amber-400');
      return `<div class="p-2 rounded bg-dark-950 border border-gray-800">
        <div class="flex justify-between gap-2"><span class="font-bold text-gray-100 font-mono">${esc(r.symbol)}</span>
          <span class="text-[10px] text-gray-500 font-num">${fmtTime(r.ts)} · puan ${esc(r.score)}/100 · ${esc(r.setup)}</span></div>
        <div class="${color}">${esc(stageTitle(d, r.stage))}: ${esc(r.label)}${r.detail ? ' (' + esc(r.detail) + ')' : ''}</div>
        <div class="text-[10px] text-gray-500">${(r.reasons || []).map(esc).join(' · ')}</div>
      </div>`;
    }).join('');
  }

  function renderFunnel(d) {
    const el = document.getElementById('strat-funnel');
    if (!el) return;
    const f = d.funnel;
    if (!f.bars) { el.innerHTML = `<div class="text-gray-500">${esc(f.day || '')} için henüz kayıt yok.</div>`; return; }
    const max = Math.max(1, f.stages[0].entered);
    el.innerHTML = `<div class="text-[10px] text-gray-500 mb-1 font-num">Gün ${esc(f.day)} · ${f.bars} aday (sembol × saatlik mum)</div>` +
      f.stages.map((s, i) => {
        const reasons = s.reasons.map(r => `${esc(r.label)}: ${r.count}`).join(' · ');
        return `<div>
          <div class="flex justify-between"><span class="text-gray-200">${i + 1}. ${esc(d.stages[i].title)}</span>
            <span class="font-num text-gray-300">${s.entered}${s.stopped ? ' · elenen ' + s.stopped : ''}</span></div>
          <div class="h-1.5 bg-dark-950 rounded"><div class="h-1.5 bg-blue-600 rounded" style="width:${Math.round(100 * s.entered / max)}%"></div></div>
          ${reasons ? `<div class="text-[10px] text-amber-400">${reasons}</div>` : ''}
        </div>`;
      }).join('');
  }

  function renderRecent(d) {
    const el = document.getElementById('strat-recent');
    if (!el) return;
    if (!d.recent.length) { el.innerHTML = '<div class="text-gray-500">Henüz sinyal yok.</div>'; return; }
    el.innerHTML = d.recent.map(r => {
      const dir = r.direction === 'BUY' ? '<span class="text-emerald-400 font-bold">AL</span>' : '<span class="text-red-400 font-bold">SAT</span>';
      let outcome = SIGNAL_STATUS[r.status] || r.status;
      if (r.invalidation_label) outcome += ` (${r.invalidation_label})`;
      if (r.trade) {
        outcome = r.trade.status === 'OPEN' ? `İşlem #${r.trade.id} açık`
          : `İşlem #${r.trade.id} kapandı: ${r.trade.exit_reason || ''} ${r.trade.pnl != null ? (r.trade.pnl >= 0 ? '+' : '') + Number(r.trade.pnl).toFixed(2) + ' $' : ''}`;
      }
      return `<div class="p-2 rounded bg-dark-950 border border-gray-800">
        <div class="flex justify-between gap-2"><span>${fmtTime(r.time)} · <span class="font-mono text-gray-100">${esc(r.symbol)}</span> ${dir} · puan ${esc(r.score)}</span>
          <span class="text-[10px] text-gray-300">${esc(outcome)}</span></div>
        <div class="text-[10px] text-gray-400">${(r.reasons || []).map(esc).join(' · ')}</div>
        <div class="text-[10px] text-gray-500 font-num">Giriş ${esc(r.entry)} · SL ${esc(r.sl)} · TP ${esc(r.tp)}</div>
      </div>`;
    }).join('');
  }

  function renderChanges(d) {
    const el = document.getElementById('strat-changes');
    if (!el) return;
    el.innerHTML = d.changes.length ? d.changes.map(c => `<div class="p-2 rounded bg-dark-950 border border-gray-800">
        <div class="flex justify-between gap-2"><span class="font-bold text-gray-100">${esc(c.title)}</span>
          <span class="text-[10px] text-gray-500 font-num">${esc(c.date)} · ${esc(c.kind)}</span></div>
        <div class="text-gray-300">${esc(c.what)}</div>
        <div class="text-[10px] text-gray-400">Neden: ${esc(c.why)}</div>
        ${c.evidence ? `<div class="text-[10px] text-gray-500">Kanıt: ${esc(c.evidence)}</div>` : ''}
      </div>`).join('') : '<div class="text-gray-500">Kayıt yok.</div>';
  }

  function updateChainBadge() {
    const el = document.getElementById('score-badge');
    if (!el || !lastPipeline || typeof currentSymbol === 'undefined' || !currentSymbol) return;
    const r = (lastPipeline.symbols || []).find(x => x.symbol === String(currentSymbol).toUpperCase());
    el.innerText = r ? `${r.score}/100 · ${r.label}` : '--/100';
    el.title = 'Karar zincirinin bu semboldeki son kararı (ayrıntı: Strateji sayfası)';
  }

  async function loadStrategyPipeline() {
    try {
      const res = await fetch('/api/v1/strategy/pipeline');
      if (!res.ok) throw new Error('HTTP ' + res.status);
      const d = await res.json();
      lastPipeline = d;
      renderStages(d); renderSymbols(d); renderFunnel(d); renderRecent(d); renderChanges(d);
      const up = document.getElementById('strat-chain-updated');
      if (up) up.innerText = `Güncellendi ${fmtTime(new Date().toISOString())} · Otopilot ${d.autopilot_enabled ? 'açık' : 'kapalı'}`;
      updateChainBadge();
    } catch (e) {
      const el = document.getElementById('strat-chain-stages');
      if (el) el.innerHTML = `<div class="text-red-400">Zincir bilgisi alınamadı: ${esc(e.message)}</div>`;
    }
  }

  window.loadStrategyPipeline = loadStrategyPipeline;
  window.updateChainBadge = updateChainBadge;
  setInterval(() => {
    if (typeof activeTab !== 'undefined' && (activeTab === 'strategy' || activeTab === 'cockpit')) loadStrategyPipeline();
  }, 20000);
  loadStrategyPipeline();
})();
```

#### Görev C3 — `ui/index.html` düzenlemeleri (çapa metinleriyle)
1. **Sekme adı:** `>Strateji & Backtest</button>` → `>Strateji</button>`.
2. **Üst kart:** `<!-- 11-Step FSM Pipeline Visualization -->` yorumundan `<!-- Strategy Settings & Interactive Backtest Grid -->` yorumunun hemen öncesine kadar olan bloğu sil (bugün satır 469-503). Yerine:
```html
    <!-- STRATEJİ: tek karar zinciri (INVARIANT 8) — kaynak /api/v1/strategy/pipeline, ui/strategy.js -->
    <div id="strat-chain" class="bg-dark-900 border border-gray-800 rounded p-4 shadow-xl space-y-3">
      <div class="flex flex-wrap items-center justify-between gap-2 border-b border-gray-800 pb-2">
        <div>
          <h2 class="text-sm font-bold text-gray-100">Emir nasıl üretiliyor?</h2>
          <p class="text-[11px] text-gray-400">Otopilot, elle uygulama ve Backtest Lab aynı tek zinciri kullanır. Her kutu bir kontroldür; aday bir kutuda takılırsa işlem açılmaz. ⚠ işaretli satırlar bilinen eksiklerdir.</p>
        </div>
        <span id="strat-chain-updated" class="text-[10px] text-gray-500 font-num">-</span>
      </div>
      <div id="strat-chain-stages" class="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-2 text-xs"></div>
    </div>

    <div class="grid grid-cols-1 lg:grid-cols-2 gap-4">
      <div class="bg-dark-900 border border-gray-800 rounded p-4 shadow-xl">
        <h3 class="text-xs font-bold uppercase tracking-wider text-gray-200">Şu an semboller nerede?</h3>
        <p class="text-[11px] text-gray-400 mb-2">Son taramada her sembolün zincirde takıldığı adım ve nedeni.</p>
        <div id="strat-symbols" class="space-y-1.5 text-xs"></div>
      </div>
      <div class="bg-dark-900 border border-gray-800 rounded p-4 shadow-xl">
        <h3 class="text-xs font-bold uppercase tracking-wider text-gray-200">Bugünün hunisi</h3>
        <p class="text-[11px] text-gray-400 mb-2">Her sembolün her saatlik mumu bir aday sayılır. Hangi adımda kaç aday elendi, neden?</p>
        <div id="strat-funnel" class="space-y-1.5 text-xs"></div>
      </div>
    </div>

    <div class="grid grid-cols-1 lg:grid-cols-2 gap-4">
      <div class="bg-dark-900 border border-gray-800 rounded p-4 shadow-xl">
        <h3 class="text-xs font-bold uppercase tracking-wider text-gray-200">Son kararlar</h3>
        <p class="text-[11px] text-gray-400 mb-2">Son 20 sinyal: neden üretildi, sonra ne oldu.</p>
        <div id="strat-recent" class="space-y-1.5 text-xs max-h-96 overflow-y-auto pr-1"></div>
      </div>
      <div class="bg-dark-900 border border-gray-800 rounded p-4 shadow-xl">
        <h3 class="text-xs font-bold uppercase tracking-wider text-gray-200">Değişiklik günlüğü</h3>
        <p class="text-[11px] text-gray-400 mb-2">Zincirde ne değişti, neden, kanıtı nerede.</p>
        <div id="strat-changes" class="space-y-2 text-xs max-h-96 overflow-y-auto pr-1"></div>
      </div>
    </div>

```
3. **Ayar ızgarası:**
   - `<!-- Strategy Settings & Interactive Backtest Grid -->` → `<!-- Strateji ayarları (yalnızca zincire bağlı olanlar) -->`
   - Hemen altındaki `<div class="grid grid-cols-1 lg:grid-cols-3 gap-4">` → `<div class="grid grid-cols-1 gap-4">`
   - Başlık `<span>Strateji Yapılandırması</span>` → `<span>Zincir Ayarları</span>`
   - Açıklama `Algoritmik motor ve risk parametrelerini buradan yönetin.` → `Zincirin canlıya bağlı ayarları: kasa ve risk, sinyal ömrü, pariteler, devre kesici, piyasa takvimi.`
4. **Algoritma akordiyonu:** `<!-- Accordion 1: Algoritmik SMC & Skorlama Parametreleri -->` yorumundan `<!-- Accordion 2: Sanal Kasa & Devre Kesici -->` yorumunun hemen öncesine kadar sil.
5. **Akordiyon numaraları:**
   - `2. Sanal Kasa & Devre Kesici` → `1. Sanal Kasa & Devre Kesici` (iki yerde: başlık ve devre kesici açıklamasındaki `"2. Sanal Kasa & Devre Kesici" bölümünden`)
   - `3. Sinyal Yaşam Döngüsü (TTL)` → `2. ...`
   - `4. Radar & Otopilot Pariteleri` → `3. ...`
   - `5. Devre Kesici & Günlük Limit` → `4. ...`
   - `6. Piyasa Takvimi Kalkanı` → `5. ...`
6. **Eski backtest kartı:** `<!-- Interactive Backtest Simulator (2 cols) -->` yorumundan, kartın kapanış `</div>`'ine kadar sil. Kart, `<!-- SEKME 3: UYGULAMA & API AYARLARI` yorumundan önceki üç `</div>`'in ilkiyle kapanır. Silmeden önce `<div` / `</div>` sayısını not al; sonrasında `test_div_balance` geçmeli.
7. **JS:**
   - `tab === 'strategy'` dalında `loadStrategySteps();` → `loadStrategyPipeline();`
   - `let strategySteps = [];` satırından `runBacktestSimulation` fonksiyonunun kapanış `}` satırına kadar olan bloğu sil: `loadStrategySteps`, `selectStrategyStep`, `saveStrategySettings`, `runBacktestSimulation`. Bir sonraki `// ====` başlığı ve `async function loadSettingsForForm` kalmalı.
   - `// STRATEGY & BACKTEST FUNCTIONS` → `// STRATEGY FUNCTIONS (zincir görünümü ui/strategy.js'te)`
   - `STRATEGY_SECTIONS` dizisinden `'strat-acc-algo',` satırını sil.
8. **Kokpit kartı:** `<!-- AI & Market Regime Card -->` bloğunu (başlık "AI Rejim & Skor (HMM)", `score-badge`, `prob-badge` satırları) şununla değiştir:
```html
      <!-- Karar zinciri kartı (kaynak: /api/v1/strategy/pipeline; rejim yalnızca bilgi) -->
      <div class="bg-dark-900 border border-gray-800 rounded p-3 shadow-lg">
        <div class="text-xs text-gray-400 uppercase tracking-wider">Karar Zinciri</div>
        <div class="flex items-center gap-2 mt-1">
          <span id="score-badge" class="text-xs bg-blue-950 text-blue-300 border border-blue-800 px-2 py-0.5 rounded font-bold font-num">--/100</span>
        </div>
        <div class="text-[11px] text-gray-400 mt-2">
          Piyasa rejimi (bilgi, karara katılmaz): <span id="regime-badge" class="font-bold text-gray-300">-</span>
        </div>
      </div>
```
   JS'te `setup_score` / `setup_prob` yazan iki yeri düzelt:
   - `document.getElementById('regime-badge').className = data.regime === 'SHOCK' ? ... : ...;` ifadesini (3 satır) sil; `innerText` satırı kalsın.
   - `document.getElementById('score-badge').innerText = \`${data.setup_score}/12 Skor\`;` ve `document.getElementById('prob-badge').innerText = ...;` satırlarını sil. Yerlerine `if (window.updateChainBadge) updateChainBadge();` yaz.
   - WebSocket bloğunda `const scEl = document.getElementById('score-badge');` + sonraki satır ve `const prEl = document.getElementById('prob-badge');` + sonraki satırı sil. Yerlerine `if (window.updateChainBadge) updateChainBadge();` yaz.
   - `grep -n "prob-badge\|setup_score\|/12 Skor" ui/index.html` → boş.
9. **Script etiketi:** `<script src="/static/bt.js"></script>` satırının **üstüne** `<script src="/static/strategy.js"></script>` ekle.
10. Test: `PYTHONPATH=. .venv/bin/pytest -q tests/test_ui_strategy_page.py tests/test_ui_strategy_accordion.py tests/test_ui_bt.py tests/test_ui_sidebar.py tests/test_ui_settings_accordion.py` → tümü geçer.
11. Commit: `feat(ui): Strateji sayfası — canlı karar zinciri, huni, son kararlar, değişiklik günlüğü; eski backtest ve kurgusal adımlar kaldırıldı`

---

### D. Doğrulama, servis ve hafıza

#### Görev D1 — Tam test ve servis
1. `PYTHONPATH=. .venv/bin/pytest -q tests | tail -1`. Beklenen: `0 failed`.
   - Sayı = 443 − 4 silinen (`test_backtest_engine`, `test_run_backtest_endpoint`, `test_get_strategy_steps`, `test_old_card_marked_not_evidence_with_link`) + 4 değiştirilen yerine eklenen + yeni testler.
   - Yeni testler: `test_decision_chain.py` ≈ 20, `test_signal_api.py` +4, `test_ui_strategy_page.py` 6. Gerçek sayıyı rapora yaz.
2. Servisi yeniden başlat (Python değişti; hafta sonu, açık GBPUSD #106 DB'de kalır):
```bash
kill 2657581; sleep 2
cd /opt/data/Sinyalci_Mumcu && nohup .venv/bin/python -m uvicorn src.api.main:app --host 0.0.0.0 --port 8000 >> data/uvicorn.log 2>&1 &
sleep 6; curl -s localhost:8000/api/v1/health
```
   Beklenen: `"status":"ok"`. PID değiştiyse `pgrep -f "uvicorn src.api.main"` ile yeniyi bul. Mevcut başlatma bir terminal arka plan süreciyse aynı yöntemle (`terminal(background=True)`) başlat.
3. Endpoint kontrolü:
```bash
curl -s localhost:8000/api/v1/strategy/pipeline | .venv/bin/python -c "import sys,json; d=json.load(sys.stdin); print([s['id'] for s in d['stages']], d['funnel']['day'], d['funnel']['bars'], len(d['recent']), len(d['changes']))"
```
   Beklenen: `['data', 'setup', 'shields', 'signal', 'risk', 'order'] <gün> <n> 20 5`. Hafta sonu ve yeni günlük satırlarında henüz `trace` yok, o yüzden `bars` 0 olabilir; ilk döngüden sonra artar.
4. `curl -s -o /dev/null -w "%{http_code}\n" -X POST localhost:8000/api/v1/backtest/run -H 'content-type: application/json' -d '{}'` → `404` veya `405`.

#### Görev D2 — Gerçek tarayıcıda görsel kontrol
`browser_exec` ile `http://localhost:8000` aç → `switchTab('strategy')` → `capture_screenshot()`. Kontrol et:
- Sekme adı "Strateji".
- 6 kutu, kural metinleri ve ⚠ notlar var.
- Sembol kartları, huni, son kararlar ve değişiklik günlüğü dolu.
- Eski hızlı test kartı yok.

Ardından kokpite geç → "Karar Zinciri" kartında `x/100 · <neden>` göründüğünü doğrula. Tarayıcı konsolunda hata olmamalı: `js("window.__errs||[]")` ya da CDP `Runtime` ile kontrol et. Ekran görüntüsü yolunu kullanıcıya ver.

#### Görev D3 — Vault, indeks, test raporu
1. Yeni not: `vault/02_Cekirdek_Moduller/Karar_Zinciri_ve_Strateji_Sayfasi.md`
   - frontmatter + `durum:: canli`, `katman:: yurutme`
   - İçerik:
     - 6 adım ve kodları (`decision_chain.REASONS` tablosu)
     - `trace` alanı ve günlükte saklanması
     - `PipelineStats` (sembol × H1 mumu, en ileri adım, gün sınırı = devre kesici)
     - `/strategy/pipeline` alanları
     - Elle uygulama kuralı: otopilot anahtarı hariç aynı kilitler
     - Değişiklik günlüğü süreci: "zinciri değiştiren her commit `src/execution/strategy_changelog.json` en üstüne kayıt ekler"
     - Bilinen eksikler (`STAGE_NOTES`) ve SMC v2'de silinecekleri
2. `vault/00_Index.md`: Çekirdek modüller bölümüne `[[02_Cekirdek_Moduller/Karar_Zinciri_ve_Strateji_Sayfasi]]` ekle.
3. `vault/04_Gelisme_ve_Hafiza/Uygulama_Fazi_ve_Test_Raporu.md`:
   - `toplam_test::` değerini D1'deki gerçek sayıyla güncelle.
   - Modül listesine `test_decision_chain`, `test_ui_strategy_page` ekle; `test_backtest_engine` kaldırıldı notu.
   - `backtest_engine` / `/backtest/run` geçen satırlara "28.11'de kaldırıldı (INVARIANT 8)" notu.
4. `vault/04_Gelisme_ve_Hafiza/Durum_Analizi_BT_Lab_ve_SMC_Plani_2026-11-28.md`: "Strateji sayfası ve pipeline denetimi" bölümüne "Uygulandı: …" satırı ekle.
5. `.hermes/plans/2026-11-26_102500-smc-lab-uygulama-plani.md` rev4 notuna şunu ekle: "elle uygulama, `/backtest/run`, duraklat, kokpit puanı tamamlandı (bu plan). SMC v2 aynı `decision_chain` adımlarını doldurur; `STAGE_NOTES` kapanan eksikler için silinir."
6. Commit: `docs(vault): karar zinciri ve Strateji sayfası; test raporu`

## Test ve doğrulama özeti
| Kontrol | Komut | Beklenen |
|---|---|---|
| Birim + API | `PYTHONPATH=. .venv/bin/pytest -q tests/test_decision_chain.py tests/test_signal_api.py tests/test_new_endpoints.py tests/test_api.py` | tümü geçer |
| UI sözleşmesi | `PYTHONPATH=. .venv/bin/pytest -q tests/test_ui_*.py` | tümü geçer |
| Davranış paritesi | `PYTHONPATH=. .venv/bin/pytest -q tests/backtest tests/test_breaker_recheck.py tests/test_cooldown.py tests/test_entry_gate.py tests/test_market_calendar_guard.py` | tümü geçer (`blocked` listeleri değişmedi) |
| Tam takım | `PYTHONPATH=. .venv/bin/pytest -q tests` | `0 failed` |
| Kalıntı | `grep -rn "backtest_engine\|is_bot_paused\|strategy/steps\|/12 Skor\|prob-badge" src ui tests` | boş |
| Canlı | `curl …/strategy/pipeline` (D1.3) | 6 adım, 5 değişiklik kaydı |
| Görsel | D2 ekran görüntüsü | yeni sayfa, eski kart yok |

## Riskler, ödünleşimler ve açık sorular
1. **Bilinçli davranış değişiklikleri (2):**
   - (a) Mükerrer ACTIVE sinyalde işlem artık o sinyalin uid'ine bağlanıyor. Sinyal ↔ işlem raporları düzelir; Lab `bt_trades` uid'leri değişebilir.
   - (b) 5 pozisyon sınırı aynı döngüde açılanları da sayıyor. 5 sembolde etkisiz; izleme listesi büyürse risk düşer.
   - İkisi de testle sabitlendi ve değişiklik günlüğüne yazılmalı (A6 değişiklik günlüğünde kayıtlı).
2. **Elle uygulama artık daha kısıtlı:** devre kesici açıkken, haber saatinde ya da aynı sembolde açık işlem varken elle işlem açılamaz. INVARIANT 8 bunu gerektiriyor. Açık soru: "Ben bilerek açmak istiyorum" diye bir geçersiz kılma isteniyor mu? Önerim **hayır**: devre kesicinin zaten "bugün için kaldır" düğmesi var.
3. **ZONE_USED elle uygulamada aranmıyor:** sinyal OB bilgisini saklamıyor; sinyal zaten tek kullanımlık (EXECUTED). SMC v2'de sinyale bölge anahtarı eklenince bu kilit de ortak olur.
4. **Huni geçmişi:** `trace` yalnızca bu sürümden sonra yazılan günlük satırlarında var. 27–28.11 için sayfada huni boş görünür. Eski günleri yeniden puanlayarak doldurmak mümkün (`journal_check.py` gibi) ama YAGNI; istenirse ayrı görev.
5. **Günlük okuma maliyeti:** ilk `/strategy/pipeline` çağrısı bugünün 1–2 gzip dosyasını tarar (~5–10 MB, ~1–2 sn). Sonraki çağrılar bellekten gelir. Sayfa 20 sn'de bir yeniler; yük ihmal edilebilir.
6. **Kokpit rejim rozeti** (HMM) bilgi olarak kaldı ve "karara katılmaz" diye etiketlendi. Açık soru: tamamen kaldırılsın mı? Kaldırmak `live_feed` HMM hesaplamasını da gereksiz kılar; ayrı temizlik görevi.
7. **Kapsam dışı ölü kod:** `TradeStateMachine` (`src/execution/state_machine.py`), `cisd_trigger`, `AccountMode` ve "TP1 kısmi / TP2" ayarları (Ayarlar sekmesi, `settings_schema`) kalıyor. Hepsi zincire bağlı değil; kaldırmak testleri ve ayar dosyasını etkiler. Kullanıcı onayıyla ayrı görev.
8. **`ui/index.html` çakışması:** başka oturumun commit edilmemiş değişiklikleri aynı dosyada. Görev 0 onaysız geçilirse diff karışık olur; düzenlemeler satır numarasıyla değil çapa metinleriyle yapılmalı.
9. **Kısmi TP invariantı:** INVARIANT 5 (2R'de %50 kısmi + BE) kodda uygulanmıyor; sistem 2R'de tam kapanıyor. Sayfa gerçeği gösterir ("hedef 2R"). Invariant metni ile kod arasındaki bu çelişki ayrı bir karar gerektirir.
