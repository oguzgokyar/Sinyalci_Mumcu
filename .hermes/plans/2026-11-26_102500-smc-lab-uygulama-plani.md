# SMC Strateji Laboratuvarı — Uygulama Planı (rev4)

> **rev4 (28.11 22:40 UTC) — kullanıcı kararı: tek karar zinciri (INVARIANT 8).**
> - rev3 S1.2'deki `signal_engine = legacy | smc_v2` seçicisi **iptal**. SMC v2, `score_bars` + sabit pip SL'nin **yerine geçer**; iki motor yan yana yaşamaz.
> - Eski motorun ölçümü kayıtlı BASE koşusu olarak kalır (koşu 18, commit `5144bbf`). Kontrol kolu bir canlı mod değil, dondurulmuş commit'tir.
> - Tek zincire indirilecekler: elle uygulama (`/signals/{id}/execute`) aynı kapılardan geçer; `/backtest/run` eski motoru kaldırılır; kokpitin ayrı `SetupScorer`/HMM/SMT puanı yerine zincirin kendi kararı gösterilir; `/control/pause` gerçek bir kapı olur ya da kaldırılır; kullanılmayan `TradeStateMachine`, `cisd_trigger`, `AccountMode` temizlenir.
> - Lab kadansı ve `include_forming` canlıyla aynı tek değere sabitlenir.
> - **28.11 23:15 tamamlandı** (`2026-11-28_224500` planı): elle uygulama tek zincirde, `/backtest/run` silindi, duraklat gerçek, kokpit puanı zincirden. SMC v2 aynı `decision_chain` adımlarını doldurur; kapanan eksikler `STAGE_NOTES`'tan silinir ve `strategy_changelog.json`'a yazılır.

> **rev3 (28.11 22:30 UTC):** Backtest Lab (`src/backtest/`, `bt_routes.py`, 443 test) ayrı bir planla (`2026-11-27_123000-backtest-mimarisi.md`) kuruldu. Bu planın **altyapı fazları** (L1 veri, L3 simülatör, L5 değerlendirme, L6 API, L7 UI; G2/G3/G4/G5/G9, büyük ölçüde G6) **orada yapıldı ve yeniden yapılmayacak**. Geçerli kalan: **L2 (SMC v2 primitifleri), L4 (kurulum modelleri), kanıt kapısı ve gölge mod**. Bunlar mevcut Lab'ın üzerine kurulur. Yeni görev listesi en altta: "rev3 — Lab üzerine SMC katmanı". Holdout ve dönem kullanıcı kararıyla Lab'daki gibi: 2023-01 → 2026-07 IS, 2026-08 → 11 kilitli.
>
> rev2 notu:
> **rev2 (26.11):** Kritik eksikler eklendi (bkz. "rev2 — Kritik eksikler" ve "Karar doğrulama protokolü"):
> - G1: canlı veri paritesi ve ısınma verisi (Biquote H4/D1 UTC hizalı, 1h derinliği 169 mum)
> - G2: canlı kuralların simülatörde birebir uygulanması
> - G3: takvim zamanına göre kümelenmiş istatistik
> - G4: gerçek spread (ASK mumları) ve maliyet duyarlılığı
> - G5: ön kayıt ve tekrarlanabilirlik
> - G6: canlı performans izleme ve otomatik geri çekme
> - G7: test fikstürleri
> - G8: tek gösterge kaynağı
> - G9: karar defteri ve A/B karşılaştırma ekranı

> **Hermes için:** Görevleri sırayla, TDD ile (önce kırmızı test) uygula. Her görev ayrı commit; push yalnızca onayla.

**Amaç:** Projeyi, kanonik OB/FVG/SMC tanımlarını gelecek veriye bakmadan (lookahead olmadan) uygulayan, gerçekçi dolum ve maliyetle işlem simüle eden ve rastgele tabana karşı kanıt üreten bir araca dönüştürmek. Kanıt kapısını geçen model önce gölge modda, sonra paper autopilot'ta çalışır.

**Mimari:** Tasarım belgesi `.hermes/plans/2026-11-26_000752-smc-simulasyon-mimarisi.md`. Yeni paket `src/lab/` (veri, simülatör, modeller, değerlendirme) ve `src/smc/v2/` (primitifler). Canlı screener sonunda aynı `src/smc/v2` kodunu kullanır (sim/canlı paritesi).

**Teknoloji:** Python 3 + polars 2.1 (parquet yazımı kendi içinde, pyarrow gerekmez), duckdb 2.0, numpy, scipy, stdlib `lzma`/`struct`/`zoneinfo`. **Yeni paket kurulumu yok.**

---

## 0. Doğrulanmış başlangıç durumu (kodda kontrol edildi, 26.11 10:20 UTC)
| Öncül | Durum | Kanıt |
|---|---|---|
| Testler | **187 passed** (tam paket, izole) | `PYTHONPATH=. .venv/bin/pytest tests -q` |
| Test izolasyonu (A1) | Var: conftest env yolları tmp'ye; pytest altında canlı DB açılırsa hata | `tests/conftest.py`, `config.py:64-70` |
| Canlı mid ile giriş, bayat veri reddi (A2) | Var | `autopilot_engine.py:27-31, 636-645` |
| OB geçersizliği + bölge başına tek işlem (A7) | Var (yalnızca gövde kapanışıyla geçersizlik; tanım hâlâ "aralıktaki en uç mum") | `structure_engine.py:156-164`, `autopilot_engine.py:311-328` |
| Tek haber kaynağı (A5) | Var; ama **yalnızca bu haftanın takvimi**, geçmiş takvim yok | `src/ml/news_service.py` |
| Oluşan (`isOpen`) mum | **Hâlâ kararda** | `live_feed.py:77-106` |
| Yön | Hâlâ SMA50; BOS/CHoCH kullanılmıyor | `screener_engine.py:113, 126-127` |
| `/backtest/run` | Lookahead + sentetik veri; kanıt değil | `backtest_engine.py:82-216`, `routes.py:548-560` |
| Sunucu kaynakları | 2 çekirdek, 3 GB RAM, **8,7 GB boş disk** (%85 dolu) | `nproc`, `free -g`, `df -h` |
| Dukascopy veri akışı | Erişilebilir. Günlük `BID_candles_min_1.bi5` = LZMA + 24 baytlık kayıt `>5if`, **sıra: zaman, open, close, low, high, hacim**. Ay **0 tabanlı**. Sık `429/503` (yavaşlatma/yeniden deneme şart). USDJPY ve XAUUSD nokta değeri 1e3, EURUSD 1e5 | scratch probu `duka/` |
| Saat dilimi | `polars dt.convert_time_zone("America/New_York")` DST'yi doğru uyguluyor | prob |

**Reddedilmiş öneriler (kullanıcı kararı; bu planda yok):** ask/bid ile giriş (fiyat = mid), spread kalkanı, portföy korelasyon kalkanı (tasarımdaki "USD maruziyet tavanı" çıkarıldı), CISD onayı. Riske göre lot canlıda backlog'da; simülatörde sonuç R ile ölçülür, lot yalnızca $ eğrisi için kullanılır.

## Genel kurallar
- Test komutu: `PYTHONPATH=. .venv/bin/pytest tests -q` (tek dosya: `... tests/lab/test_x.py -v`)
- Yeni testler `tests/lab/` altında (`tests/lab/__init__.py` gerekmez; conftest kökte).
- Piyasa verisi: `data/market/` (gitignore'da). Testlerde `SINYALCI_MARKET_DIR` tmp'ye yönlendirilir (conftest'e eklenir).
- `calculate_trade_metrics` çarpanları değişmez; simülatör PnL'i bu fonksiyonla hesaplanır.
- Her nesne `created_idx` (oluştuğu mum) ve `confirmed_idx` (bilinebildiği ilk mum) taşır; model yalnızca `confirmed_idx <= t` olanları görür.
- Fiyat: Dukascopy BID + yarım spread = mid. Giriş/çıkış mid ± yarım spread maliyeti.

---

## Faz L0 — Hazırlık (0,5 gün)

### T0.1 Oluşan mumu kararda kullanmamak
**Dosyalar:** Değiştir `src/ingestion/live_feed.py:77-106` · Test `tests/test_live_feed.py`
1. Kırmızı test:
```python
def test_fetch_drops_open_bar(monkeypatch):
    payload = {"bars": [
        {"openTime": "2026-11-26T10:00:00Z", "open": 1, "high": 1, "low": 1, "close": 1, "isOpen": True},
        {"openTime": "2026-11-26T09:00:00Z", "open": 1, "high": 2, "low": 0.5, "close": 1.5, "isOpen": False}]}
    _patch_urlopen(monkeypatch, payload)
    bars = live_feed.fetch_biquote_bars("EURUSD", TimeFrame.H1, 50)
    assert [b.timestamp.hour for b in bars] == [9]
```
2. Uygulama: `raw_bars = [b for b in raw_bars if not b.get("isOpen")]`. Kokpit (`LiveMarketEngine`) canlı mumu WS ile ayrıca güncellediği için `fetch_biquote_bars(..., include_open=True)` parametresi eklenir; kokpit `True`, screener varsayılan `False`.
3. `test_entry_gate.py` içindeki `FEED_STALE` testleri yeşil kalmalı (son kapanmış mum saat başından 1 saat geride olacağı için `BAR_GRACE` mantığı "son **kapanmış** mum = önceki saat" olarak güncellenir: `bar_dt < hour_start - 1h` → bayat). Test: `test_closed_bar_previous_hour_is_fresh`.
4. Commit: `fix(feed): decide on closed bars only; open bar kept for cockpit`

### T0.2 Market verisi dizini ve izolasyon
**Dosyalar:** Oluştur `src/lab/__init__.py`, `src/lab/paths.py` · Değiştir `tests/conftest.py`
```python
# src/lab/paths.py
import os
from pathlib import Path
def market_dir() -> Path:
    return Path(os.environ.get("SINYALCI_MARKET_DIR", "data/market"))
```
Test `tests/lab/test_paths.py::test_market_dir_isolated_in_tests` → `market_dir()` tmp altında olmalı.

---

## Faz L1 — Tarihsel veri katmanı (1 gün + arka planda indirme)

### T1.1 bi5 mum çözücü
**Dosyalar:** Oluştur `src/lab/data/dukascopy.py` · Test `tests/lab/test_dukascopy.py`
```python
POINT = {"EURUSD": 1e5, "GBPUSD": 1e5, "USDJPY": 1e3, "XAUUSD": 1e3, "USATECHIDXUSD": 1e3}  # NAS: T1.1'de gerçek dosyayla doğrula
ALIAS = {"NAS100": "USATECHIDXUSD"}

def decode_day(raw: bytes, symbol: str, day: date) -> pl.DataFrame:
    data = lzma.decompress(raw)
    p = POINT[symbol]
    rows = [struct.unpack(">5if", data[i:i + 24]) for i in range(0, len(data), 24)]
    base = datetime(day.year, day.month, day.day, tzinfo=timezone.utc)
    return pl.DataFrame({
        "ts": [base + timedelta(seconds=r[0]) for r in rows],
        "open": [r[1] / p for r in rows], "close": [r[2] / p for r in rows],
        "low": [r[3] / p for r in rows], "high": [r[4] / p for r in rows], "volume": [r[5] for r in rows]})
```
Testler:
- `test_decode_candles_oclh_order` (struct + lzma ile kurulan fikstür: open=1.10000, close=1.10010, low=1.09990, high=1.10020 → kolonlar doğru)
- `test_point_size_jpy_xau_fx`
- `test_url_month_is_zero_based` → `day_url("EURUSD", date(2026,1,5))` içinde `/2026/00/05/`
- `test_decode_rejects_html_error_body` (503 HTML gövdesi → `DataUnavailable`)

### T1.2 Yavaşlatmalı indirici
**Dosyalar:** `src/lab/data/dukascopy.py` · Test aynı dosya
- `fetch_day(symbol, day, opener=urllib.request.urlopen, sleep=time.sleep)`: User-Agent, 429/503'te üstel bekleme (2, 4, 8, 16, 32 sn), 5 denemeden sonra `DataUnavailable`. Hafta sonu boş gövde → boş DataFrame.
- Testler: `test_retry_on_429_then_success`, `test_gives_up_after_5`, `test_weekend_empty_ok`.

### T1.3 Aylık parquet deposu ve devam ettirme
**Dosyalar:** Oluştur `src/lab/data/store.py` · Test `tests/lab/test_store.py`
- Yerleşim: `market_dir()/m1/{SYM}/{YYYY-MM}.parquet` + `{YYYY-MM}.done` işaret dosyası.
- `download_month(sym, year, month)`: tamamlanmış ay atlanır; yarım kalan ay baştan.
- `load_m1(sym, start, end) -> pl.DataFrame`: düz (O=H=L=C, hacim 0) mumlar elenir.
- Testler: `test_resume_skips_done_month`, `test_load_m1_filters_flat_bars`, `test_load_range_spans_months`.

### T1.4 New York hizalı yeniden örnekleme
**Dosyalar:** Oluştur `src/lab/data/resample.py` · Test `tests/lab/test_resample.py`
- Kural: `ny = ts.convert_time_zone("America/New_York")`; işlem günü 17:00 NY'de başlar. `shifted = ny - 17h` ile gün/H4 kovaları: H4 açılışları NY 17,21,01,05,09,13; D1 = 17:00 NY kapanışı; W1 = Pazar 17:00 NY.
- Testler:
  - `test_h4_buckets_ny_aligned`
  - `test_daily_close_17ny_across_dst` (9 Mart 2026 ve 2 Kasım 2026 civarı: UTC kapanış saati 22 → 21 → 22)
  - `test_resample_ohlc_values` (open = ilk, high = max, low = min, close = son)
  - `test_bar_close_time_column` (`close_ts` kolonu, karar zamanı için)

### T1.5 Veri kalitesi raporu
**Dosyalar:** Oluştur `src/lab/data/quality.py` · Test `tests/lab/test_quality.py`
- Çıktı: eksik dakika oranı, hafta içi boşluklar (> 10 dk), yinelenen zaman damgası, uç sıçrama (> 20 × ATR).
- Testler: `test_weekend_not_reported_as_gap`, `test_weekday_gap_detected`, `test_duplicates_counted`.

### T1.6 İndirme betiği (arka plan)
**Dosyalar:** Oluştur `scripts/lab_fetch.py`
```
PYTHONPATH=. .venv/bin/python scripts/lab_fetch.py --symbols EURUSD,GBPUSD,USDJPY,XAUUSD,NAS100 --start 2015-01 --end 2026-10 --sleep 1.5
```
- Önce yalnızca **EURUSD 2025** (kabul testi), sonra tamamı `terminal(background=True, notify=True)` ile.
- Tahmin: ~5 × 12 yıl × 260 gün ≈ 15 bin istek; yavaşlatmayla 6–10 saat. Disk ≈ 0,4–0,8 GB.

**Faz L1 kabul:** EURUSD 2025 H1 ≈ 6.200 mum; kalite raporunda hafta içi boşluk < %0,5; dosyadan rastgele 3 günün kapanışları Yahoo 15m verisiyle ±1 pip içinde (scratch'teki `bt_data.pkl`).

---

## Faz L2 — SMC v2 primitifleri (2–3 gün)
Tümü `src/smc/v2/` altında saf fonksiyonlar. Girdi: kapanmış mumlardan oluşan `pl.DataFrame` (`ts, open, high, low, close, close_ts`) ve `atr14` kolonu.

### T2.0 Tipler
**Dosyalar:** Oluştur `src/smc/v2/types.py`
```python
@dataclass(frozen=True)
class Swing: kind: str; price: float; idx: int; confirmed_idx: int; scope: str  # "internal" | "swing"
@dataclass(frozen=True)
class StructureEvent: kind: str; direction: str; level: float; idx: int; scope: str  # BOS/CHoCH
@dataclass
class Zone:  # FVG ve OB ortak
    kind: str; direction: str; top: float; bottom: float; created_idx: int; confirmed_idx: int
    variant: str = ""; mid: float = 0.0
    state: str = "fresh"   # fresh → touched → mid_breached → invalidated (→ breaker / inverted)
    history: list = field(default_factory=list)  # (idx, state)
    def state_at(self, t: int) -> str: ...
```
Test `tests/lab/test_v2_types.py::test_state_at_returns_state_as_of_t`.

### T2.1 Swing (iç ve dış, onay gecikmeli)
**Dosyalar:** `src/smc/v2/swings.py` · Test `tests/lab/test_v2_swings.py`
- `find_swings(df, k, scope)`: `idx` mumu, solundaki ve sağındaki k mumun en yükseği/en düşüğü; `confirmed_idx = idx + k`. Eşitlikte ilk mum geçerli.
- Varsayılanlar: iç `k = 3`, dış `k = 10` (parametre).
- Testler: `test_swing_confirmed_k_bars_later`, `test_tie_keeps_first`, `test_internal_and_swing_scopes`.

### T2.2 Yapı (BOS/CHoCH)
**Dosyalar:** `src/smc/v2/structure.py` · Test `tests/lab/test_v2_structure.py`
- Kurallar:
  - Kırılım yalnızca **gövde kapanışıyla**.
  - Her swing seviyesi en fazla bir olay üretir; bir mumda yalnızca en son onaylı karşı swing değerlendirilir (eski seviyeler birikmez).
  - Başlangıç trendi `None`; ilk kırılım trendi belirler (etiketi `BOS`).
  - Trend tersine kırılım `CHoCH`.
- Testler: `test_bos_requires_body_close`, `test_wick_only_is_not_bos`, `test_one_event_per_level`, `test_single_break_per_bar`, `test_first_break_sets_trend`, `test_choch_on_reversal`, `test_scopes_independent`.

### T2.3 Likidite ve süpürme
**Dosyalar:** `src/smc/v2/liquidity.py` · Test `tests/lab/test_v2_liquidity.py`
- Seviyeler:
  - EQH/EQL: iki onaylı swing arasındaki fark ≤ 0,1 × ATR
  - PDH/PDL ve PWH/PWL: NY günü ve haftası
  - Asya aralığı: 19:00–00:00 NY
- Süpürme: fitil seviyeyi ≥ 0,05 × ATR aşar ve gövde seviyenin içinde kapanır; `confirmed_idx` = o mum.
- Testler: `test_eqh_within_tolerance`, `test_pdh_from_ny_day`, `test_asia_range_bounds`, `test_sweep_wick_through_close_inside`, `test_close_beyond_is_break_not_sweep`.

### T2.4 Displacement
**Dosyalar:** `src/smc/v2/displacement.py` · Test `tests/lab/test_v2_displacement.py`
- Kural: gövde ≥ 1,2 × ATR14, gövde > SMA(gövde, 5), iki fitil de ≤ 0,36 × gövde; yön kaydı.
- Testler: `test_displacement_direction`, `test_wick_ratio_036`, `test_small_body_rejected`.

### T2.5 FVG
**Dosyalar:** `src/smc/v2/fvg.py` · Test `tests/lab/test_v2_fvg.py`
- Tanım: 3 mum; boşluk ≥ `min_gap_atr` × ATR (varsayılan 0,5); `confirmed_idx` = 3. mum; `mid` = CE.
- Durum geçişleri (her mum için):
  - `touched`: fiyat yakın kenara değdi
  - `mid_breached`: fiyat CE'yi geçti
  - `filled`: uzak kenar geçildi
  - `inverted`: gövde uzak kenarın ötesinde kapandı (IFVG)
- Testler: `test_bullish_bounds`, `test_min_gap_atr`, `test_state_sequence`, `test_confirmed_at_third_close`, `test_inversion_on_close_beyond`.

### T2.6 OB varyant A (eXpeed tanımı, önceden sabit)
**Dosyalar:** `src/smc/v2/orderblock.py` · Test `tests/lab/test_v2_ob_expeed.py`
- Tanım:
  - Ters renkli mum, dibi son 12 mumun en düşüğü (ayı için tepesi en yükseği), gövde ≥ 0,1 × ATR.
  - Doğrulama: sonraki 12 mum içinde bir mum OB tepesinin **üstünde kapanır**, bundan önce OB dibinin altında kapanış olmamalı. `confirmed_idx` = doğrulama mumu.
  - Uzak kenar = min(OB dibi, sonraki mumun dibi).
  - İlk dönüş penceresi 48 mum.
- Testler: `test_requires_opposite_colour`, `test_lowest_of_12`, `test_validation_close_outside_within_12`, `test_invalid_if_close_below_before_validation`, `test_far_edge_includes_next_candle`, `test_first_return_window_48`.

### T2.7 OB varyant B (ICT/LuxAlgo)
**Dosyalar:** aynı dosya · Test `tests/lab/test_v2_ob_ict.py`
- Tanım: yapıyı kıran (T2.2) displacement bacağından önceki **son ters renkli mum**; aralığı < 2 × ATR (outlier filtresi). `confirmed_idx` = kırılım mumu.
- Testler: `test_last_opposite_candle_before_break`, `test_requires_displacement_leg`, `test_outlier_filter_2atr`.

### T2.8 OB yaşam döngüsü
- Durumlar: `touched` (ilk temas), `mid_breached` (gövde MT ötesinde kapandı; yalnızca bilgi, eXpeed kuralı desteklemiyor), `invalidated` (gövde uzak kenar ötesinde kapandı), ardından `breaker` (ters yön bölgesi).
- Testler: `test_first_touch_marks_touched`, `test_mt_breach_flag_only`, `test_invalidated_on_close_beyond_far_edge`, `test_breaker_after_invalidation`.

### T2.9 Dealing range, PD, OTE
**Dosyalar:** `src/smc/v2/ranges.py` · Test `tests/lab/test_v2_ranges.py`
- Aralık: son onaylı dış swing yüksek ve düşük. `position = (fiyat − düşük) / (yüksek − düşük)`; discount < 0,5. OTE: 0,62–0,79 geri çekilme.
- Testler: `test_pd_from_last_external_swings`, `test_ote_band`, `test_range_updates_only_on_confirmation`.

### T2.10 Seanslar (NY saati, DST)
**Dosyalar:** `src/smc/v2/sessions.py` · Test `tests/lab/test_v2_sessions.py`
- Pencereler: Londra killzone 02:00–05:00 NY, NY AM 07:00–10:00 NY, Asya 19:00–00:00 NY.
- Testler: `test_london_kz_utc_shift_summer_winter` (UTC 06–09 yaz, 07–10 kış).

### T2.11 Lookahead önek özelliği testi (kritik)
**Dosyalar:** Oluştur `tests/lab/test_v2_no_lookahead.py`
```python
@pytest.mark.parametrize("detector", ALL_DETECTORS)
@pytest.mark.parametrize("t", [60, 120, 199])
def test_prefix_equivalence(detector, t):
    df = random_walk_bars(seed=7, n=200)          # + gerçek fikstür (EURUSD 2025-03, 500 H1)
    full = detector(df)
    prefix = detector(df.head(t + 1))
    seen_full = normalize([o for o in full if o.confirmed_idx <= t], as_of=t)
    seen_prefix = normalize([o for o in prefix if o.confirmed_idx <= t], as_of=t)
    assert seen_full == seen_prefix
```
`normalize` her nesneyi `state_at(t)` ile alır. Tek bir dedektör bu testi geçemezse faz bitmiş sayılmaz.

**Faz L2 kabul:** tüm `tests/lab/test_v2_*` yeşil; önek testi 7 dedektörün hepsinde yeşil; eski testler (187) yeşil.

---

## Faz L3 — Yürütme simülatörü (1–2 gün)
**Dosyalar:** `src/lab/sim/orders.py`, `costs.py`, `path.py`, `engine.py`, `sizing.py` · Testler `tests/lab/test_sim_*.py`

### T3.1 Maliyet modeli (`costs.py`)
- Sembol başına tipik spread (EURUSD 0,8 pip, GBPUSD 1,2 pip, USDJPY 1,0 pip, XAU 0,30 $, NAS 1,5 puan).
- Rollover (16:55–17:10 NY) çarpanı ×3, kayma 0,1 pip, swap tablosu (Çarşamba ×3). Hepsi ayar dosyasından gelir.
- Testler: `test_cost_in_R`, `test_rollover_spread_multiplier`, `test_swap_triple_wednesday`.

### T3.2 Dolum kuralları (`path.py`)
```python
def limit_fill(order, m1: pl.DataFrame, mode="trade_through", tick=...) -> Optional[Fill]:
    # BUY limit: M1 low <= price - tick  (touch modunda: low <= price)
    # Açılış zaten limitin ötesindeyse (boşluk) dolum = o mumun açılışı
    # Dolumdan önce iptal seviyesi (uzak kenar) görülürse None
```
- Testler: `test_limit_needs_trade_through`, `test_touch_mode_fills_on_touch`, `test_gap_fill_at_open`, `test_cancel_if_zone_broken_before_fill`, `test_ttl_expiry`.

### T3.3 Çıkış çözümü (M1 yolu)
- Kurallar: aynı M1 mumunda SL ve TP görülürse SL kabul edilir. TP1 opsiyonel kısmi (%50) → BE. Zaman stopu. Limitin dolduğu mumda yalnızca SL kontrol edilir.
- Testler: `test_sl_first_same_bar`, `test_tp_hit`, `test_time_stop_exit_at_open`, `test_partial_tp_then_be`, `test_fill_bar_only_sl_checked`.

### T3.4 Motor (`engine.py`)
- Akış: kurulum TF mumları sırayla gezilir. `model.on_bar(ctx)` → `OrderIntent` döner; `ctx` yalnızca `confirmed_idx <= t` nesneleri içerir. Emirler M1 yolunda çözülür.
- Kısıtlar: sembol başına tek pozisyon/emir; bölge hafızası (bir bölgede tek işlem); bekleyen emir TTL'i.
- Bellek: veri sembol sembol işlenir (3 GB RAM sınırı).
- Testler: `test_one_position_per_symbol`, `test_zone_traded_once`, `test_model_never_sees_unconfirmed` (sahte model, `ctx`'te `confirmed_idx > t` görürse assert), `test_deterministic_with_seed`.

### T3.5 PnL tutarlılığı ve lot (`sizing.py`)
- Kurallar: lot = risk $ / (R × kontrat). Kontrat büyüklükleri `calculate_trade_metrics` ile aynı kaynaktan **okunur, değiştirilmez**. PnL bu fonksiyonla hesaplanır.
- Testler: `test_sim_pnl_matches_calculate_trade_metrics` (EURUSD, USDJPY, XAU, NAS), `test_lot_from_risk`.

---

## Faz L4 — Kurulum modelleri ve tabanlar (1–2 gün)
**Dosyalar:** `src/lab/models/base.py`, `ob_first_return.py`, `fvg_tap_reject.py`, `a_plus.py`, `sweep_continuation.py`, `choch_fvg_fade.py`, `baselines.py`, `filters.py`, `registry.py` · Testler `tests/lab/test_models_*.py`

| Görev | Model | Kural özeti | Ana testler |
|---|---|---|---|
| T4.1 | Protokol + kayıt | `SetupModel.on_bar(ctx) -> list[OrderIntent]`; `params` pydantic; `registry["M-OB1"]` | `test_registry_lists_models` |
| T4.2 | M-OB1 | H4 veya H1 OB (A/B varyantı) ilk dönüşü. Yakın kenarda limit. SL = uzak kenar + 0,25 ATR. R 0,5–3 ATR dışındaysa red. TP 2R | `test_ob1_limit_at_near_edge`, `test_ob1_rejects_r_outside_band`, `test_ob1_once_per_zone` |
| T4.3 | M-FVG1 | HTF yönünde taze FVG'ye dokunuş; LTF mum boşluk kenarının ötesinde kapanınca giriş | `test_fvg1_tap_and_reject_close`, `test_fvg1_requires_htf_alignment` |
| T4.4 | M-A+ | HTF bias + karşı likidite süpürmesi + iç CHoCH + displacement FVG/OB girişi + PD (CISD **yok**) | `test_aplus_sequence_order`, `test_aplus_requires_sweep_before_choch` |
| T4.5 | M-SWC | Süpürme sonrası süpürme yönünde **devam** | `test_swc_direction_continuation` |
| T4.6 | M-FADE | CHoCH + FVG geri çekilmesinde ters yön | `test_fade_inverts_textbook_direction` |
| T4.7 | Filtreler | `htf_bias` (D1/H4 dış yapı), `pd`, `killzone`, `regime` (ATR yüzdeliği). **Haber filtresi simülasyonda yok**: geçmiş takvim verisi bulunmuyor (rapora "haber filtresi yok" yazılır) | `test_filters_toggle_independently` |
| T4.8 | Tabanlar | B-RND: aynı anda rastgele yön, 10 tohum, aynı SL/TP geometrisi. B-CTRL: aynı uzaklıkta rastgele kontrol seviyesi (forextester/nordman yöntemi). B-TREND: yalnızca HTF yönü | `test_random_baseline_same_timestamps`, `test_control_level_same_distance`, `test_baselines_deterministic` |

---

## Faz L5 — Değerlendirme ve kanıt kapısı (1 gün)
**Dosyalar:** `src/lab/eval/metrics.py`, `bootstrap.py`, `walkforward.py`, `multitest.py`, `dsr.py`, `gate.py` · Testler `tests/lab/test_eval_*.py`
- **Metrikler:** n, kazanma oranı, beklenti (R), toplam R, PF, maksimum DD (R ve %), ortalama tutma süresi, MFE/MAE, sembol/seans/yıl kırılımları.
  - Testler: `test_metrics_known_sequence`, `test_maxdd_r`.
- **Bootstrap:** işlemlerden blok bootstrap (blok = 10), %95 GA.
  - Testler: `test_bootstrap_ci_contains_mean`, `test_ci_width_shrinks_with_n`.
- **Walk-forward:** 24 ay IS + 6 ay OOS, kaydırmalı; WFE = OOS beklenti / IS beklenti.
  - Test: `test_walkforward_windows_non_overlapping_oos`.
- **Holdout kilidi:** `2015-01-01 – 2017-12-31` varsayılan olarak çalıştırılamaz. Açmak için `unlock_holdout=True` gerekir; bu her açılışta `lab_holdout_log` tablosuna yazılır.
  - Testler: `test_holdout_refused_by_default`, `test_holdout_unlock_logged`.
- **Çoklu test:** aynı deney grubundaki tüm varyantlara Benjamini–Hochberg; Deflated Sharpe (deneme sayısı rapora yazılır).
  - Testler: `test_bh_known_vector`, `test_dsr_penalizes_trials`.
- **Kalibrasyon:** sıfır kenarlı rastgele model 100 sentetik koşuda %5'ten fazla yanlış pozitif vermemeli.
  - Test: `test_zero_edge_false_positive_rate` (`@pytest.mark.slow`, varsayılan koşuda atlanır).
- **Kanıt kapısı (`gate.py`):** `evaluate_gate(result) -> GateVerdict(passed, reasons)`. Geçme şartları:
  - OOS ve holdout beklentisi > 0; bootstrap GA alt sınırı > 0 (maliyet sonrası)
  - B-RND ve B-CTRL'e karşı BH-p < 0,05
  - OOS'ta ≥ 200 işlem
  - WFE 0,5–1,5
  - Sembollerin çoğunda aynı işaret
  
  Her ihlal Türkçe bir gerekçe olarak raporlanır. Testler: `test_gate_fails_small_n`, `test_gate_fails_ci_crossing_zero`, `test_gate_passes_synthetic_edge`.

---

## Faz L6 — Koşucu, kalıcılık, API (1 gün)
- **T6.1 Deney tanımı** (`src/lab/spec.py`): `RunSpec(model, params, symbols, setup_tf, path_tf, start, end, fill_mode, filters, baselines, seed, unlock_holdout)`. Test: `test_spec_validation`.
- **T6.2 Koşucu** (`src/lab/runner.py`): `run(spec) -> RunResult` (model + tabanlar + metrikler + kapı).
  - Test: `test_runner_end_to_end_small_fixture` (1 ay EURUSD fikstürü, < 10 sn).
- **T6.3 Kalıcılık:** DuckDB (`config.storage.duckdb_path`) tabloları `lab_runs` ve `lab_trades`.
  - Test: `test_run_persisted_and_reloaded`.
- **T6.4 İş kuyruğu** (`src/lab/jobs.py`): tek işçi iş parçacığı (2 çekirdek, 3 GB RAM), durumlar `queued → running → done/failed`, ilerleme yüzdesi.
  - Testler: `test_single_worker_serializes`, `test_failed_job_reports_error`.
- **T6.5 API** (`src/api/lab_routes.py`, `main.py`'de `include_router`):
  - `POST /api/v1/lab/runs`, `GET /api/v1/lab/runs`, `GET /api/v1/lab/runs/{id}`, `GET /api/v1/lab/runs/{id}/trades`
  - `GET /api/v1/lab/models` (parametre şemaları)
  - `GET /api/v1/lab/data/status` (sembol bazında kapsanan aylar ve kalite özeti)
  - Testler (`tests/lab/test_lab_api.py`): `test_post_run_returns_job_id`, `test_models_schema`, `test_data_status_shape`, `test_runs_use_tmp_market_dir`.
- **T6.6 Eski `/backtest/run`:** Uç nokta kalır, yanıta `"deprecated": true, "note": "Kanıt değildir; /lab/runs kullanın"` eklenir.
  - Test: `test_backtest_run_marked_deprecated`.

## Faz L7 — UI "Simülasyon Lab" sekmesi (1–2 gün)
**Dosyalar:** `ui/index.html` · Test oluştur `tests/test_ui_lab.py`
- **Sekme:** `nav-lab` / `tab-lab`, `switchTab` dizisine `'lab'` eklenir (`index.html:998`).
- **Form:** `lab-model`, `lab-symbols`, `lab-setup-tf`, `lab-start`, `lab-end`, `lab-fill-mode`, `lab-filters`, `lab-run-btn`.
- **Sonuç kartları:** `lab-kpi-n`, `lab-kpi-exp`, `lab-kpi-ci`, `lab-kpi-pf`, `lab-kpi-dd`, `lab-kpi-vs-rnd`, `lab-gate-badge` ("Kapı: Geçti / Geçmedi" + gerekçeler).
- **Grafikler:**
  - `lab-equity-chart` (Lightweight Charts). Gizli sekmede genişlik 0 olacağından sekme açılınca `applyOptions({width})` çağrılır.
  - `lab-trades-table`: satıra tıklanınca `lab-replay-chart` işlem mumlarını, bölge sınırlarını (price line) ve giriş/SL/TP işaretlerini gösterir.
- **Veri durumu:** `lab-data-status`.
- **Strateji sekmesi:** Eski backtest kartının başlığı "Hızlı test (kanıt değildir)" yapılır; ID'ler korunur.
- **Testler:** `test_lab_tab_and_nav_exist`, `test_lab_ids_present`, `test_switchtab_includes_lab`, `test_div_balance`.

## Faz L8 — Araştırma koşuları (1 gün, büyük kısmı arka planda)
- **Deney 1 — OB:** M-OB1 (A ve B varyantları) × {H4, H1} × {trend filtresi açık/kapalı} × 5 sembol, IS/OOS 2018-01 → 2026-10.
- **Deney 2 — FVG:** M-FVG1 × {H1, M15 tetik}.
- **Deney 3 — Mahadzva hipotezleri:** M-SWC ve M-FADE (EURUSD/GBPUSD H1).
- **Deney 4 — A+:** M-A+ (önceden sabitlenmiş tek varyant).
- **Holdout:** Yalnızca kapının OOS kısmını geçen en fazla 2 model için **bir kez** açılır.
- **Rapor:** `vault/04_Gelisme_ve_Hafiza/Lab_Deney_Raporu_<tarih>.md` (her deneyin varyant sayısı, BH sonucu, kapı kararı).

## Faz L9 — Canlı parite ve gölge mod (1–2 gün; yalnızca L8 sonrası)
1. `ScreenerEngine` yerine `src/lab/live_adapter.py` gelir: canlı kapanmış mumlar `src/smc/v2` primitiflerine, ardından seçilen modele verilir. Eski skor motoru bir bayrakla korunur: KV `signal_engine = legacy | lab`, varsayılan `legacy`.
2. **Gölge mod:** KV `lab_shadow_model`. Model sinyali `signals` tablosuna `source='lab_shadow'` olarak yazılır, işlem açılmaz. Canlı ve sim sonuçları haftalık karşılaştırılır.
3. **Terfi:** Yalnızca `evaluate_gate` geçmiş model `signal_engine=lab` olabilir. API kapısı geçmemiş modeli reddeder (`409`).
4. **Testler:**
   - `test_live_and_sim_same_signal_on_same_bars` (parite)
   - `test_shadow_signals_do_not_trade`
   - `test_promotion_requires_gate`
   - Devre kesici ve bayat veri kapısının lab motoruyla da çalıştığı mevcut testlerin parametrize edilmesi
5. Değişmezler korunur: canlı mid, 2 sn SL/TP yönetimi, devre kesici yalnızca yeni işlem, WS ping/alias.

## rev2 — Kritik eksikler (ilgili fazlara eklenir)

| # | Eksik | Neden kritik | Görev ve testler | Faz |
|---|---|---|---|---|
| G1 | **Canlı veri paritesi ve ısınma verisi.** Biquote H4 mumları 00/04/08 UTC'de, D1 mumları 00:00 UTC'de açılıyor (simülatör NY 17:00 hizalı). 1h geçmişi yalnızca 169 mum (~7 gün) | Canlıda farklı mumlar ve eksik HTF bağlamı, simülasyonda test edilenden farklı sinyal üretir | `src/lab/live_adapter.py`: HTF bağlamı Dukascopy deposundan (günlük `lab_fetch --update` cron, 1 gün gecikmeli) + Biquote son 5 gün 5m → NY hizalı yeniden örnekleme ile birleştirilir. **Besleme paritesi raporu**: çakışan 30 günde Biquote ve Dukascopy H1 OHLC farkı (pip) ve tespit edilen OB/FVG bölgelerinin örtüşme oranı. Testler: `test_live_htf_ny_aligned`, `test_warmup_merges_store_and_live`, `test_feed_parity_report_shape`. Kabul: bölge örtüşmesi ≥ %90, yoksa gölge mod uyarısı | L9 (rapor L1 sonunda) |
| G2 | **Canlı kurallar simülatörde birebir uygulanmıyor:** `evaluate_exit` (TP1 tam kapanış, SL o anki fiyattan), 15 dk cooldown, günlük devre kesici, en fazla 5 açık işlem, bölge başına tek işlem | Simülasyonda doğrulanan karar canlıda aynı sonucu vermez | `RunSpec.live_rules=True` (varsayılan): simülatör aynı fonksiyonları **import eder** (`evaluate_exit`, cooldown, devre kesici gün sınırı `tsi`). Testler: `test_sim_uses_evaluate_exit`, `test_sim_cooldown_blocks_reentry`, `test_sim_circuit_breaker_locks_day`, `test_sim_max_open_5` | L3 |
| G3 | **Kümelenmiş sinyaller:** EURUSD ve GBPUSD aynı anda sinyal verir; işlem bazlı bootstrap aşırı iyimser p değeri üretir (harshatangirala: basit varyans boş sinyallerin %28–41'ini "anlamlı" buldu) | Sahte anlamlılık | Bootstrap ve p değerleri **takvim günü blokları** ile, tüm semboller birlikte. Testler: `test_calendar_block_bootstrap_groups_by_day`, `test_clustered_null_fpr_below_6pct` (slow) | L5 |
| G4 | **Varsayılan spread tablosu gerçekçi değil** | Literatürde kenarı silen şey maliyet | ASK mumları da indirilir (`ASK_candles_min_1.bi5`, aynı biçim; probda yavaşlatma nedeniyle 503, uygulamada doğrulanacak). Dakikalık gerçek spread hesaplanır, maliyet modeli seans/saat bazında. Her raporda maliyet duyarlılığı (×1, ×1,5, ×2) zorunlu. Testler: `test_spread_from_ask_bid`, `test_report_has_cost_sensitivity` | L1, L3, L5 |
| G5 | **Ön kayıt ve tekrarlanabilirlik** | Sonuca bakıp parametre değiştirmek (p-hacking) | `lab/experiments/*.yaml` deney dosyası koşudan **önce** commit edilir. Koşu git commit hash'ini, veri manifest hash'ini ve tohumu kaydeder; aynı girdi aynı sonucu verir; deneme sayısı otomatik sayılır (DSR). Testler: `test_run_records_commit_and_data_hash`, `test_rerun_identical`, `test_uncommitted_experiment_warns` | L6 |
| G6 | **Canlı performans izleme ve otomatik geri çekme** | Terfi eden model canlıda bozulursa fark edilmez | `src/lab/monitor.py`: canlı/gölge R serisi simülasyon dağılımıyla karşılaştırılır. Son 30 işlemin beklentisi simülasyonun 5. yüzdeliğinin altına düşerse ya da DD 95. yüzdeliği aşarsa model gölge moda geri alınır ve Telegram uyarısı gider. Testler: `test_monitor_demotes_on_underperformance`, `test_monitor_alert_once` | L9 |
| G7 | **Test fikstürü yok** (`data/` gitignore'da) | Testler indirmeye bağımlı kalır | `tests/fixtures/eurusd_2025_03_m1.csv.gz` (~300 KB) ve `xauusd_2025_03_m1.csv.gz` commit edilir | L1 |
| G8 | **Göstergeler iki yerde:** ATR canlıda rolling mean (`fvg_engine.py:7-23`) | Sim ve canlı farklı bölge boyutu üretir | ATR, swing ve FVG tek modülde (`src/smc/v2`); canlı ve sim aynı fonksiyonu çağırır; eski fonksiyonlar `legacy` kalır. Test: `test_live_and_sim_share_atr` | L2, L9 |
| G9 | **Karar defteri ve A/B karşılaştırma** | Kararlar ölçümle bağlanmazsa izlenemez | `lab_decisions` tablosu: karar, deney id'leri, Δ beklenti ve GA, karar (kabul/red), tarih. Bilgi Bankası'nda "Karar Defteri" bölümü. UI'da `lab-compare` (iki koşu yan yana, Δ ve GA). Testler: `test_decision_requires_experiment_ids`, `test_compare_endpoint_paired_delta`, `test_ui_lab_compare_ids` | L6, L7 |

## Karar doğrulama protokolü (A/B)
1. **Tek değişken:** Temel spec ile aday spec yalnızca bir kararda farklıdır. Veri, maliyet ve tohum aynıdır.
2. **Eşleştirilmiş karşılaştırma:** Aynı zaman damgalarında üretilen işlemler eşlenir. Δ beklenti için takvim günü blok bootstrap'ı ile %95 GA hesaplanır.
3. **Kabul kuralı:**
   - Performans kararlarında Δ GA alt sınırı > 0 olmalı ve walk-forward pencerelerinin ≥ %60'ında Δ > 0 olmalı.
   - Güvenlik/risk kararlarında beklenti anlamlı biçimde kötüleşmemeli (Δ GA alt sınırı > −0,03R) ve DD veya varyans iyileşmeli.
4. **Holdout:** Yalnızca son aday için, bir kez açılır.
5. **Kayıt:** Sonuç karar defterine yazılır. Reddedilen kararlar da kaydedilir; aynı karar yeni kanıt olmadan tekrar denenmez.
6. **Simülasyonla ölçülemeyen kararlar** (haber filtresi, veri kaynağı, UI) gölge modda ileriye dönük ölçülür ya da mühendislik testleriyle doğrulanır.

**Ölçülebilir en küçük fark (2R hedefte R'nin standart sapması ≈ 1,41):**

| İşlem sayısı | %95 GA yarı genişliği |
|---|---|
| 200 | ±0,20R |
| 750 | ±0,10R |
| 3000 | ±0,05R |

5 sembol × 8,8 yıl IS/OOS ile H1 modelleri ~2000–4000, H4 modelleri ~500–1000 işlem üretir. H4'te 0,1R'den küçük farklar ayırt edilemez.

**L1 hazır olana kadar** mevcut Yahoo 60 gün aracı (`araştırma/Hermes Araştırma/sltp_backtest_2026-11-25/`) yalnızca kaba kontrol içindir: n = 100–450, ±0,07–0,14R.

## Dağıtım ve doğrulama (her faz sonunda)
1. `PYTHONPATH=. .venv/bin/pytest tests -q`: hepsi yeşil, toplam sayı kaydedilir.
2. L6 ve sonrasında: `ps aux | grep [u]vicorn` → PID kill → `run_server.sh` 3 sn içinde yeniden başlatır.
3. Kontroller:
   - `curl -s :8000/api/v1/lab/models`
   - `curl -s :8000/api/v1/lab/data/status`
   - Küçük bir koşu: `POST /api/v1/lab/runs {"model":"M-OB1","symbols":["EURUSD"],"start":"2025-01","end":"2025-03"}` → `done`
   - `curl -s :8000/ | grep -c 'id="tab-lab"'` → 1
4. Canlı autopilot sağlık kontrolü: `/operations/summary`, `/scan-now`.
5. Vault: mimari not, test raporu (`toplam_test`), indeks, faz notu.

## Kabul ölçütleri (tüm plan)
- Önek testi bütün dedektörlerde yeşil (lookahead yok).
- Simülatör PnL'i `calculate_trade_metrics` ile birebir.
- Her koşu raporunda tabanlar, maliyetler, deneme sayısı, kapı kararı ve "haber filtresi yok" notu var.
- UI'da bir koşu başlatılıp sonuç, equity ve işlem tekrar oynatması görülebiliyor.
- Kapıyı geçmeyen model canlıda işlem açamıyor (test ile).

## Riskler
| Risk | Etki | Önlem |
|---|---|---|
| Dukascopy yavaşlatması (429/503) | İndirme saatler sürer | Üstel bekleme, aylık devam ettirme, arka plan işi, önce tek sembol/yıl |
| Disk (%85 dolu, 8,7 GB boş) | Veri ≈ 0,5–0,8 GB | Yalnızca M1 saklanır, üst zaman dilimleri bellekte üretilir; indirme öncesi `df -h` kontrolü |
| 3 GB RAM / 2 çekirdek | Uzun koşular, canlı servisle yarış | Tek işçi, sembol bazında akış, koşular düşük öncelikte (`os.nice(10)`) |
| Aşırı uydurma | Sahte "kenar" | Önceden sabit tanımlar, holdout kilidi, BH, DSR, deneme sayısı raporu |
| Kapıyı hiçbir model geçmez | Canlıda işlem sayısı sıfır olabilir | Bu bir başarı ölçütü: kanıtsız işlem açılmaz; legacy motor yalnızca kullanıcı kararıyla açık kalır |

## Uygulama sırası ve süre tahmini
L0 → L1 (indirme arka planda başlar) → L2 → L3 → L4 → L5 → L6 → L7 → L8 → L9. Toplam ≈ 11–15 iş günü + indirme süresi (rev2 eksikleri yaklaşık +2 gün). Her görev ayrı commit.

## Açık kararlar
| # | Karar | Önerim |
|---|---|---|
| K1 | Veri kaynağı | Dukascopy'den doğrudan HTTP + stdlib (`lzma`/`struct`); **paket kurulumu yok** |
| K2 | Dönem ve holdout | 2015-01 → 2026-10; holdout 2015–2017 kilitli; IS/OOS 2018 → 2026 |
| K3 | Semboller | EURUSD, GBPUSD, USDJPY, XAUUSD, NAS100 |
| K4 | Zaman dilimleri | Bağlam D1/H4 · kurulum H4/H1 · tetik M15 · yol M1 |
| K5 | Dolum modu | Varsayılan trade-through; "touch" yalnızca karşılaştırma |
| K6 | Kanıt kapısı eşikleri | L5'teki 5 şart |
| K7 | Simülasyonda haber filtresi | Yok (geçmiş takvim yok); raporda belirtilir |
| K8 | Eski `/backtest/run` | Kalsın, "deprecated" işaretli; UI'da "kanıt değildir" |
| K9 | Canlıya geçiş | Önce gölge mod; kapı geçilmeden `signal_engine=lab` yapılamaz |
| K10 | Kapı geçilene kadar mevcut legacy autopilot | Paper olarak açık kalsın, UI'da "deneysel" rozeti (ayrı küçük görev L7'de) |
| K11 | T0.1 (oluşan mumun atılması) | Hemen; canlı davranışı değiştirdiği için ayrı commit ve dağıtım |
| K12 | ASK verisi (G4) | Tüm dönem için indir (disk ×2 ≈ 1–1,6 GB); yer yetmezse yalnızca 2023–2026 |
| K13 | Canlı HTF ısınma verisi (G1) | Dukascopy günlük güncelleme cron'u (gece 02:00 TSİ) + Biquote son 5 gün |
| K14 | Otomatik geri çekme eşikleri (G6) | Son 30 işlem < sim 5. yüzdelik veya DD > sim 95. yüzdelik |
| K15 | Kabul kuralı (A/B) | Performans: Δ GA alt > 0; güvenlik: Δ GA alt > −0,03R ve DD iyileşmesi |

---

## rev3 — Lab üzerine SMC katmanı (28.11)

### Doğrulanmış durum (kod ve Lab kayıtları, 28.11 22:10 UTC)
| Konu | Durum | Kanıt |
|---|---|---|
| Testler | 443 passed | `pytest tests -q` |
| Lab = canlı motor | `BacktestRunner`, `AutopilotEngine`'in kendisini SimClock + HistoricalMarket ile çalıştırıyor | `src/backtest/runner.py:123-155` |
| Canlı mutabakat (V4) | 27.11 penceresinde 5/5 giriş ve çıkış eşleşti | `BT_Mutabakat_2026-11-27_2200.md` |
| BASE (canlı motor, 2023-01 → 2026-07, 5 sembol, 5 dk) | 8346 işlem · %32,9 kazanma · **brüt −0,023R, net −0,065R [−0,096; −0,034]** · maliyet 0,042R/işlem · günde 8,4 işlem · çıkıştan sonraki 60 dk içinde yeniden giriş %27,6 · medyan tutma 164 dk | koşu 18 |
| Rastgele yön tabanı | Brüt +0,009R; ters yön brüt +0,031R, net ≈ −0,011R | koşu 18 işlemleri |
| Sinyal motoru | Hâlâ SMA50 yönü + skor; sabit pip SL (FX 20 pip, XAU 6 $, NAS 50, JPY 35 pip) | `screener_engine.py:115`, `autopilot_engine.py:821-830` |
| Katalog | E02–E13, E15: `flag=None` (uygulanmamış) | `src/backtest/catalog.py:19-39` |

### P0 — Ölçüm bütünlüğü (yeni deneyden önce)
- **P0.1 Geçersiz deneyler.** E02, E03, E08 ve E10'un B kolu aynı: `include_forming: false`, `kv: {}`, yalnızca XAUUSD. Sonuçlar ve walk-forward satırları birebir aynı. Yani bu dört deney aslında E01'i XAU'da ölçtü; "red" kararları adlarındaki değişiklik için **geçersiz**.
  - Neden: `bt_routes.py:222-261` ön kaydı `flag=None` olan adaylar için de kabul ediyor ve B farkının adayın bayrağı olup olmadığını denetlemiyor.
  - Çözüm: `flag is None` ise 400 döndür; B farkı adayın `flag` / `b_kv` anahtarlarını içermeli. Defterde 4 deney `gecersiz` durumuna alınır, vault notlarına düzeltme yazılır. Gerçek bulgu ayrıca kaydedilir: "E01-XAU: kapanmış mumla karar XAU'da −0,103R [−0,194; −0,012]".
  - Testler: `test_prereg_rejects_unimplemented_flag`, `test_prereg_b_must_touch_candidate_flag`, `test_ledger_invalid_status`.
- **P0.2 Rastgele taban maliyet tutarsızlığı.** `summarize_run` stratejinin **net** değerini tabanın **brüt** değeriyle karşılaştırıyor (`pipeline.py:42-48`; `r_random` maliyetsiz). Fark ≈ 0,042R abartılı. Çözüm: `r_random_net = r_random − (giriş + çıkış yarım spread)/R`; rapor brüt-brüt ve net-net verir. Test: `test_vs_random_uses_same_cost_basis`.
- **P0.3 Sinyal üst verisi.** `bt_trades` kaydında skor, neden bileşenleri, model ve bölge yok. Skor/bileşen kırılımı yapılamıyor. Sinyal satırı işlemle birleştirilip kaydedilir. Test: `test_bt_trades_include_signal_meta`.
- **P0.4 Spread modeli.** 2023-01 → 2026-10 BID kaynağı HistData; ASK yalnızca 26 gün (Kasım 2026) var ve saatlik medyan model bütün döneme uygulanıyor. Her çeyrekten 5'er ASK günü indirilir, model yıl × saat olur. Haber ve rollover sıçramaları için ×1,5 duyarlılığı zaten raporda. Test: `test_spread_model_by_year_hour`.
- **P0.5 Deneme sayacı.** Her deneyde `deneme_sayisi:: 2`; deneyler arası toplam ve BH yok. Global sayaç ve aile bazında BH eklenir. Test: `test_global_trial_counter`.

### S1 — Motor genişletmesi (canlı ve Lab ortak; varsayılanlar bugünkü davranış)
- **S1.1 Çok zaman dilimli mum portu:** `MarketPort.bars(sym, tf, limit, as_of)`; H4/D1 (UTC hizalı, Biquote ile aynı; `ny17` parametresi).
  - Lab: `HistoricalMarket` M1'den üretir.
  - Canlı: Biquote H4/D1 + BT0 kaydedicisi; derinlik yetmezse Dukascopy deposundan ısınma.
  - Testler: `test_market_bars_h4_utc`, `test_live_htf_warmup_merge`.
- **S1.2 Strateji eklentisi:** KV `signal_engine = legacy | smc_v2:<model>`. `_SimScreener` ve canlı screener aynı fabrikadan scorer alır. Test: `test_engine_factory_same_in_live_and_bt`.
- **S1.3 Yapısal SL/TP:** Aday `sl`, `tp`, `zone` taşıyabilir. `run_cycle` adayınkini kullanır, yoksa sabit pip (legacy). Test: `test_candidate_sl_overrides_fixed_pip`.
- **S1.4 Bölgeye temas girişi:** Sinyal ACTIVE kalır; canlı mid yakın kenara ≤ 0,25 ATR geldiğinde canlı mid'den işlem açılır. Uzak kenar kırılırsa `ZONE_BROKEN`, lehe kaçarsa `MISSED` (mevcut TTL altyapısı). Testler: `test_zone_touch_entry`, `test_zone_broken_cancels`.
- **S1.5 Günlük işlem tavanı:** Sembol başına günde N işlem (bayrak; legacy için de E-deneyi). Test: `test_daily_cap_per_symbol`.

### S2 — SMC v2 primitifleri
L2 görevleri (T2.0–T2.11) aynen geçerli. Değişen: hizalama varsayılanı UTC (Lab paritesi), `ny17` parametre. Önek testi (T2.11) zorunlu.

### S3 — Kurulum modelleri
L4 modelleri (M-OB1, M-FVG1, M-A+, M-SWC, M-FADE) `smc_v2:<model>` scorer'ı olarak yazılır. Tabanlar Lab'ın B-RND/B-FLIP'i (P0.2 düzeltmesiyle).

### S4 — Deney programı (ön kayıt sırası)
| Sıra | Deney | A | B | Not |
|---|---|---|---|---|
| 1 | E-CAP | BASE | BASE + günde sembol başına 2 işlem | Legacy aşırı işlemine karşı risk deneyi |
| 2 | E-SLZ | BASE | BASE + yapısal SL (OB uzak kenar + 0,25 ATR, R bandı 0,5–2 ATR) | Maliyet/R düşüşü beklenir |
| 3 | M-OB1-H1 / M-OB1-H4 | B-RND | model | Kanonik OB (eXpeed tanımı) |
| 4 | M-FVG1 | B-RND | model | |
| 5 | M-SWC, M-FADE | B-RND | model | Mahadzva hipotezleri |
| 6 | En iyi model + HTF/killzone filtresi | model | model + filtre | Tek değişken |

Kilitli dönem yalnızca kapıyı IS'te geçen en fazla 2 model için, bir kez açılır.

**Güç:** H4 modelleri 2023–2026'da ~300–800 işlem verir (GA ±0,10–0,16R). Daha fazla güç için K16'ya bakın.

### S5 — Gölge mod ve terfi
Mevcut `live-flags` + `live-monitor` kullanılır. `signal_engine=smc_v2:*` yalnızca kapı (`evaluate_gate`) geçilmişse açılabilir (409). Gölge sinyaller `source='shadow'` olarak yazılır ve işlem açmaz.

### rev3 kararları
| # | Karar | Önerim |
|---|---|---|
| K16 | Geçmişi HistData BID ile 2015'e uzatmak (yalnızca araştırma; ASK yok, spread modeli) | Evet: H4 modellerinde n ×3; disk ~+60 MB |
| K17 | P0'ı SMC'den önce yapmak | Evet: geçersiz deney ve taban tutarsızlığı varken yeni karar alınmaz |
| K18 | E01 canlıya alınsın mı? | Hayır: legacy'de kapanmış mum XAU'da anlamlı kötü; v2 primitifleri kapanmış mumla, giriş bölge temasıyla |
| K19 | Legacy motor | Paper'da devam; S4'ün 1–2. deneyleri kabul alırsa yalnızca bayrakla |
