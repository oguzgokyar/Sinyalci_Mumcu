# Backtest Mimarisi — Canlıyla Eşdeğer Geri Oynatma ve Ölçüm Altyapısı (rev1.2)

> **rev1.2 (27.11):** BT7 API + Frontend "Backtest Lab" ayrıntılandırıldı; K10 önerisi "BT5'ten sonra" olarak değişti; süre 9–10 gün.
> **rev1.1 (27.11):** Kullanıcı kararı: **K2 = 4 yıl (2023-01 → 2026-11), K3 = son 4 ay kilitli** (onaylandı). Eklenenler: §8.1 kullanım akışı (kim karar verir, nasıl kullanılır), aday değişikliklerin çekirdekte config bayrağı olarak eklenmesi (§3.1) ve K11 otomasyon düzeyi kararı.
> **Durum:** Onay bekliyor. Kullanıcı "başla" demeden kod yazılmaz.
> **Bağımsız plan.** `.hermes/plans/` altındaki önceki dosyalar ve analiz notları karar kaynağı değildir. Hiçbiri onaylanmadı ve uygulanmak üzere bekletilmiyor. Bu plan yalnızca **commit edilmiş kodu** (`a65840a`) esas alır. Önceki notlardan yalnızca yeniden doğrulanmış teknik gerçekler kullanıldı (§0).
> **Hermes için:** Görevler sırayla ve TDD ile (önce kırmızı test) yapılır. Her görev ayrı commit. Push yalnızca onayla.

**Amaç:** Bundan sonraki her strateji veya risk değişikliğinin, canlıya alınmadan önce, **canlı motorla aynı kodla**, gelecek veriye bakmadan (lookahead olmadan), gerçekçi dolum ve maliyetle ve istatistiksel olarak dürüst biçimde ölçülmesi. Sonuç tek bir sayı değil; rastgele tabana göre fark, güven aralığı ve A/B karşılaştırması olmalı.

**Mimari özeti:** Canlı karar mantığı (screener puanı, giriş kapıları, SL/TP, cooldown, bölge hafızası, devre kesici, sinyal yaşam döngüsü) saf bir **karar çekirdeğine** ayrılır. Canlı otopilot ve backtest bu çekirdeği **aynı kodla** çağırır; yalnızca veri, saat ve durum kaynağı değişir (NautilusTrader'ın "değişiklik yalnızca veri/yürütme sınırında" ilkesi). Geçmiş veri Dukascopy M1 BID+ASK'ten gelir. Canlının 18 sn'de bir oluşan mumla karar vermesi, M1'den yeniden kurulan oluşan H1 mumuyla taklit edilir.

**Teknoloji:** Python 3.11, polars 2.1, duckdb 2.0, numpy, scipy (kurulu). **Yeni paket yok.** Dukascopy erişimi stdlib `urllib` + `lzma` + `struct` ile.

---

## 0. Doğrulanmış öncüller (27.11.2026 12:30 UTC, kod ve canlı probla)

| Öncül | Durum | Kanıt |
|---|---|---|
| Test tabanı | **187 passed** | `PYTHONPATH=. .venv/bin/pytest tests -q` |
| Karar verisi | Yalnızca H1, `limit=50`, oluşan mum dahil (`isOpen` süzülmüyor) | `screener_engine.py:86`, `live_feed.py:77-106` |
| Karar saati | `run_cycle` yaklaşık 18 sn'de bir; SL/TP yönetimi 2 sn'de bir, canlı mid ile | `main.py`, `autopilot_engine.py:658-804, 856-888` |
| Saat bağımlılığı | `datetime.now()` 15'ten fazla yerde; yalnızca `_utcnow` enjekte edilebilir | `autopilot_engine.py:33-34, 56, 237, 255, 267, 319, 327, 474, 565, 678`; `screener_engine.py:87, 239` |
| Veri bağımlılığı | `analyze_symbol` mumları kendisi çekiyor; puanlama mantığı başka I/O yapmıyor | `screener_engine.py:84-220` |
| Durum | Açık işlemler/sinyaller SQLite'ta; cooldown ve bölge hafızası `system_kv`'de | `autopilot_engine.py:234-328` |
| PnL | `calculate_trade_metrics` (FX 100k, XAU 100 oz, endeks 1), değişmez | `autopilot_engine.py:63` |
| Çıkış kuralı | `evaluate_exit` saf: önce SL kontrol edilir ve o anki fiyattan dolar; TP1 seviyeden ve tam kapanış | `autopilot_engine.py:135-149` |
| Mevcut `/backtest/run` | Tüm seride tespit (lookahead), sentetik veri, maliyet yok; kanıt değil | `backtest_engine.py` |
| Dukascopy M1 | BID ve ASK günlük `*_candles_min_1.bi5` iniyor. LZMA kayıt `>5if` = zaman, open, **close, low, high**, hacim; ay 0 tabanlı. Nokta: FX 1e5, XAU 1e3, **NAS (`USATECHIDXUSD`) 1e3 doğrulandı**. Sık 503 → bekleme şart | `/opt/data/cache/scratch/duka_probe/` |
| Besleme paritesi | 26.11 EURUSD H1: Dukascopy BID − Biquote = **−0,29 pip** O/C, mutlak ≤ 0,31 pip (≈ yarım spread; Biquote mid). Saat hizası aynı (UTC) | aynı klasör |
| Parite (XAU/NAS) | **Doğrulanamadı** (sunucu yavaşlattı) | BT1.6'da yapılacak |
| Sunucu | 2 çekirdek, 3 GB RAM, 8,2 GB boş disk (%86 dolu) | `nproc`, `free`, `df` |
| Haber geçmişi | Yok. FF JSON yalnızca bu haftayı veriyor | `news_service.py` |
| Biquote geçmişi | 5m ≈ 24 saat, 1h ≈ 169 mum | probe |

## 1. "Çok iyi çalışan backtest" ölçütleri

1. **Parite:** Aynı girdide backtest ve canlı **aynı kararı** verir. Bu test ile kanıtlanır, varsayılmaz.
2. **Lookahead yok:** t anındaki karar yalnızca t'ye kadar bilinen veriyi kullanır. Veri t'de kesilerek yapılan önek testiyle kanıtlanır.
3. **Canlının zaman modeli:** Oluşan mumla verilen karar ve mum içindeki SL/TP yolu taklit edilir. Yalnızca kapanmış mumla yapılan backtest canlıyı ölçmez.
4. **Gerçekçi maliyet:** Gerçek BID/ASK spread'i dakika bazında kullanılır. Brüt (mid, paper ile aynı) ve net sonuç ayrı raporlanır; maliyet ×1 / ×1,5 / ×2 duyarlılığı da verilir.
5. **İstatistiksel dürüstlük:** Rastgele yön tabanı, takvim günü bloklu bootstrap ile güven aralığı, tek değişkenli eşleştirilmiş A/B, walk-forward, kilitli holdout, deneme sayısı (Deflated Sharpe) ve parametre taramalarında PBO/CSCV.
6. **Tekrarlanabilirlik:** Her koşu kod commit'ini, veri manifest hash'ini, config hash'ini ve tohumu kaydeder. Aynı girdi her zaman aynı sonucu verir.
7. **Kendini doğrulama:** Backtester'ın kendisi test edilir (§4). Doğrulama paketi yeşil olmadan hiçbir sonuç rapora girmez.
8. **Sunucuya sığma:** 2 çekirdek ve 3 GB RAM'de çalışır, canlı servisi aç bırakmaz (`nice 10`, en fazla 2 işçi).

## 2. Araştırma özeti (kaynaklar)

| Konu | Bulgu | Bu plandaki karşılığı |
|---|---|---|
| Backtest–canlı paritesi | NautilusTrader: aynı çekirdek backtest ve canlıda çalışır; değişiklik yalnızca veri/yürütme istemcisi sınırındadır; olay sırası deterministiktir. https://nautilustrader.io/blog/why-nautilustrader-exists/ | Karar çekirdeği + portlar (BT2) |
| Oluşan mum ve mum içi yol | Oluşan mumla verilen sinyaller mum kapanınca değişebilir (repaint). Kapanmış mumla yapılan backtest bunu göremez. Alt zaman dilimiyle mum içi dolum ("bar magnifier") iyileştirir ama gerçek tick akışı değildir; açık ve kapalı sonuçlar karşılaştırılmalıdır. https://blog.alphainsider.com/tradingview-backtest-vs-live-trading-why-they-diverge-and-how-to-fix-it/ , https://tickerly.net/pine-script-strategy-tester-limitations/ | M1'den oluşan mum (BT3), kadans duyarlılık testi (V7) |
| Aşırı uydurma olasılığı | Bailey, Borwein, López de Prado, Zhu, "The Probability of Backtest Overfitting": PBO, CSCV ile hesaplanır. https://www.davidhbailey.com/dhbpapers/backtest-prob.pdf | Parametre taramalarında PBO (BT5) |
| Deneme sayısı | Bailey ve López de Prado (2014), "The Deflated Sharpe Ratio": yayınlanan backtestlerde en çok eksik olan bilgi denenen varyant sayısıdır. https://papers.ssrn.com/sol3/papers.cfm?abstract_id=2460551 | Her koşu deney grubunun deneme sayısını kaydeder (BT5) |
| Zaman serisi doğrulama | López de Prado, AFML ch.7/12: purging, embargo, CPCV. https://quantmemo.com/concepts/combinatorial-purged-cv | Walk-forward pencereleri arasında embargo (en uzun tutma süresi kadar) (BT5) |

## 3. Hedef mimari

```
                 ┌──────────────────── karar çekirdeği (saf, src/core/) ────────────────────┐
                 │ score_bars()  →  entry gates  →  SL/TP/lot  →  manage (evaluate_exit)    │
                 │ cooldown · bölge hafızası · devre kesici (TSİ günü) · sinyal yaşam döngüsü │
                 └──────▲──────────────▲──────────────▲──────────────▲──────────────────────┘
                        │ MarketPort   │ Clock        │ NewsPort     │ StatePort
         ┌──────────────┴───┐  ┌───────┴──────┐ ┌─────┴──────┐ ┌─────┴──────────────┐
 CANLI   │ Biquote REST+WS  │  │ gerçek saat  │ │ NewsService│ │ SQLite + system_kv │  ← AutopilotEngine (ince adaptör)
 BACKTEST│ Dukascopy M1 mid │  │ SimClock     │ │ yok/kural  │ │ bellek içi durum   │  ← src/backtest/runner.py
         └──────────────────┘  └──────────────┘ └────────────┘ └────────────────────┘
                                            ↓
            src/backtest: veri deposu · oluşan mum kurucu · M1 yol çözücü · maliyet · metrik/istatistik · koşu kaydı (DuckDB) · rapor
```

### 3.1 Karar çekirdeği (`src/core/`)
- `ports.py`: `Clock.now()`, `MarketPort.bars(sym, tf, limit, as_of)` ve `MarketPort.price(sym, as_of)`, `NewsPort.blocks(sym, now)`, `StatePort` (açık işlemler, aktif sinyaller, cooldown, bölgeler, günlük toplamlar).
- `scoring.py`: `score_bars(ticker, bars, now) -> ScreenerCandidate`. Bugünkü `analyze_symbol` mantığı **birebir** taşınır. `analyze_symbol` artık mumu çekip bu fonksiyonu çağıran bir sarmalayıcıdır.
- `kernel.py`:
  - `decide(now, candidates, state, cfg, market, news) -> Decision(signals, opens, blocked)`. `_run_cycle_impl` içindeki aday döngüsünün aynısı.
  - `manage(now, state, price_fn) -> exits` (`_manage_open_trades` ile aynı).
  - `sweep(now, candidates, state, cfg, price_fn) -> expired` (`_sweep_active_signals` ile aynı).
- **Davranış değişikliği yok.** Bilinen hatalar bile korunur (ör. sinyalin açık pozisyon kontrolünden önce kaydedilmesi). Düzeltmeler ancak backtest ile ölçüldükten sonra, ayrı kararlarla yapılır.
- Bütün `datetime.now()` çağrıları `Clock`'a bağlanır.
- **Aday değişiklikler çekirdekte config bayrağı olarak eklenir** (ör. `require_ob_tap: bool = False`), varsayılanı bugünkü davranıştır. Backtest bayrağı açıp ölçer. Kabul edilirse canlıda yalnızca bayrak açılır. Böylece canlıya giden kod, backtest'te ölçülen kodun **aynısıdır** ve kötü sonuçta bayrak kapatılarak tek adımda geri dönülür.

### 3.2 Geçmiş veri (`src/backtest/data/`)
- `dukascopy.py`: gün dosyası çözücü (BID/ASK), yavaşlatmalı indirici (2–32 sn üstel bekleme, 503 HTML gövdesi tanıma).
- `store.py`: `data/market/m1/{SYM}/{SIDE}/{YYYY-MM}.parquet` ve `.done` işaretleri; kaldığı yerden devam; manifest (dosya hash listesi).
- `resample.py`: M1 → M5/H1 **UTC hizalı** (Biquote ile aynı; canlı paritesi için). H4/D1 için hiza parametresi (`utc` | `ny17`) eklenir; varsayılan `utc`.
- `mid = (bid + ask) / 2`. Canlı Biquote mid ile tutarlı (§0).
- `quality.py`: hafta içi boşluk, düz mum, yinelenen damga, uç sıçrama.

### 3.3 Geri oynatma motoru (`src/backtest/`)
- `market.py` `HistoricalMarket(as_of)`:
  - `bars(H1, 50, as_of)`: kapanmış 49 mum + M1'den kurulan **oluşan mum** (canlıdaki Biquote davranışı). `include_forming=False` seçeneği de var.
  - `price(as_of)`: o dakikanın M1 mid kapanışı.
- `clock.py` `SimClock`.
- `path.py`: iki karar anı arasında açık pozisyonları M1 yolunda `evaluate_exit` ile yönetir.
  - Aynı M1 mumunda hem SL hem TP görülürse SL kabul edilir.
  - SL dolumu seviyeden yapılır; mum boşlukla açılmışsa açılış fiyatından. Kayma parametresi vardır.
  - TP seviyeden dolar (canlıyla aynı).
- `runner.py`, karar kadansı `mode`:
  - `faithful`: her N dakikada bir `decide` çalışır (N = 1 veya 5). Canlının 18 sn'lik döngüsüne en yakın mod.
  - `fast`: yalnızca H1 kapanışında `decide`, yol yine M1. Geniş tarama için.
- `costs.py`: dakika bazında gerçek spread (ASK − BID). Giriş ve çıkışta yarım spread net sonuca yazılır; brüt ve net ayrı tutulur.
- `state.py`: bellek içi `StatePort`. Günlük defter canlıdaki `compute_day_start(tsi)` ile tutulur.

### 3.4 Ölçüm (`src/backtest/eval/`)
- `metrics.py`: n, kazanma oranı, beklenti (R), toplam R, PF, en büyük düşüş (R ve $), tutma süresi, MFE/MAE; sembol, seans, yıl ve haftanın günü kırılımları.
- `baselines.py`: **B-RND** (aynı giriş anlarında rastgele yön, aynı SL/TP geometrisi, 20 tohum), **B-FLIP** (ters yön).
- `stats.py`: takvim günü bloklu bootstrap ile %95 GA; eşleştirilmiş A/B Δ ve GA; walk-forward (pencereler arası embargo); holdout kilidi; Benjamini–Hochberg; Deflated Sharpe; CSCV ile PBO.
- `spec.py`: `RunSpec` (YAML). İçerik: semboller, dönem, mod/kadans, config override'ları (canlıdaki aynı pydantic modelleri), maliyet çarpanı, tohum.
- `registry.py`: DuckDB `data/backtest.duckdb` (canlının `analytics.duckdb` dosyasından ayrı). Tablolar `bt_runs`, `bt_trades`, `bt_decisions` (engellenen adaylar ve nedenleri dahil), `bt_experiments` (deneme sayacı).
- `report.py`: Markdown (vault'a) ve JSON.
- CLI: `scripts/bt.py run|compare|report`.

## 4. Backtester'ın kendini doğrulaması (zorunlu kapı)

| # | Doğrulama | Nasıl | Kabul |
|---|---|---|---|
| V1 | Lookahead yok | Önek testi: veri t'de kesilince t'deki karar ve aday puanı tam veridekiyle aynı | Bütün t'lerde birebir |
| V2 | Çekirdek = eski kod | Refaktörden **önce** yazılan karakterizasyon testleri; `run_cycle`/`manage` çıktıları sabitlenir | Refaktör sonrası birebir + 187 eski test yeşil |
| V3 | Muhasebe | Σ işlem PnL = bakiye değişimi; günlük defter = gün toplamı; PnL = `calculate_trade_metrics` | Kuruşu kuruşuna |
| V4 | Canlı işlemlerle mutabakat | 26.11 00:17 UTC (bugünkü kodun dağıtımı) → 27.11 aralığında Dukascopy verisiyle `faithful/1m` koşusu. Canlı config, aynı haftanın haber takvimi ve başlangıç durumu (o anki açık #96, cooldown'lar, bölgeler) kullanılır. Karşılaştırma #97–#107 ve sonraki işlemlerle yapılır; daha eski işlemler düzeltilmiş bayat veri hatasıyla açıldığı için dışarıda kalır. BT0 kaydı biriktikçe pencere uzatılır | Canlı girişlerin ≥ %80'i ±20 dk içinde aynı sembol ve yönde; çıkış nedeni uyumu ≥ %80; her uyumsuzluk tek tek açıklanır |
| V5 | İleriye dönük parite | Canlıya **karar günlüğü** eklenir (her döngünün girdileri ve kararı). Gece işi aynı girdilerle çekirdeği yeniden çalıştırır | %100 aynı karar (aynı kod olduğu için sapma bir bağlantı hatasıdır) |
| V6 | İstatistik kalibrasyonu | Sıfır kenarlı rastgele stratejide yanlış pozitif oranı; ekilmiş bilinen kenarın tespit edilmesi | Yanlış pozitif ≤ %5; +0,2R kenar n ≥ 1000'de tespit |
| V7 | Kadans duyarlılığı | Aynı spec `fast` / `faithful-5m` / `faithful-1m` ile | Fark raporlanır. Büyük fark = stratejinin oluşan muma bağımlılığı (bulgu olarak) |
| V8 | Determinizm | Aynı spec iki kez | Aynı sonuç hash'i |

## 5. Görevler

Ortak komut: `PYTHONPATH=. .venv/bin/pytest tests -q`. Yeni testler `tests/backtest/` ve `tests/core/` altında. `SINYALCI_MARKET_DIR` ve `SINYALCI_BT_DUCKDB` conftest'te tmp'ye yönlendirilir (mevcut izolasyon deseni).

### BT0 — Canlıda kayıt başlatma (0,5 gün, veri birikmeye hemen başlasın)
- **BT0.1 Biquote kaydedici:** Her saat kapanmış H1 ve M5 mumları `data/market/biquote/{SYM}/{tf}/{YYYY-MM}.parquet` dosyasına eklenir (yinelenmez). Amaç: gelecekteki besleme paritesi ve 24 saatten eski 5m verisi.
  - Testler: `test_recorder_appends_closed_bars_only`, `test_recorder_dedupes`.
- **BT0.2 Haber arşivi:** Saatlik FF senkronundan sonra haftalık JSON `data/cache/news_archive/{YYYY-Www}.json` olarak saklanır. Amaç: ileride geçmiş haber filtresi.
  - Test: `test_news_archive_written_once_per_week_version`.
- **BT0.3 Karar günlüğü (V5 için):** Her `run_cycle`'da aday listesi, canlı fiyatlar, kullanılan mumların hash'i, durum özeti ve karar `data/journal/{YYYY-MM-DD}.jsonl.gz` dosyasına yazılır. Tahmini boyut ≈ 1 MB/gün; 30 gün saklanır.
  - Testler: `test_journal_line_schema`, `test_journal_rotation`.
- **Canlı davranış değişmez;** yalnızca yazma eklenir. Yazma hatası döngüyü durdurmaz (try/except + sayaç).

### BT1 — Geçmiş veri katmanı (1 gün + arka planda indirme)
- **BT1.1** `decode_day`: oclh sırası, nokta değeri, 0 tabanlı ay, HTML 503 gövdesi.
  - Testler: `test_decode_oclh_order`, `test_point_sizes_fx_jpy_xau_nas`, `test_month_zero_based`, `test_html_body_raises`.
- **BT1.2** İndirici: üstel bekleme ve 5 deneme.
  - Testler: `test_retry_503_then_ok`, `test_gives_up_after_5`, `test_weekend_empty`.
- **BT1.3** Aylık depo, kaldığı yerden devam, manifest hash.
  - Testler: `test_resume_skips_done`, `test_manifest_hash_stable`, `test_load_range_spans_months`.
- **BT1.4** UTC hizalı yeniden örnekleme ve mid.
  - Testler: `test_h1_utc_buckets`, `test_mid_from_bid_ask`, `test_ohlc_aggregation`.
- **BT1.5** Kalite raporu.
  - Testler: `test_weekday_gap_detected`, `test_weekend_not_gap`.
- **BT1.6** Besleme paritesi raporu: Biquote (BT0 kaydı + son 7 günlük 1h) ile Dukascopy mid'in H1 OHLC farkı, sembol bazında.
  - Test: `test_parity_report_shape`.
  - Kabul: mutlak ortalama fark FX ≤ 0,5 pip, XAU ≤ 0,3 $, NAS ≤ 2 puan. Aşılırsa rapora uyarı düşer ve sembol "parite şüpheli" etiketi alır.
- **BT1.7** İndirme betiği `scripts/bt_fetch.py`. Önce EURUSD 2026-11 (kabul), sonra 5 sembol × BID+ASK × K2 dönemi, `terminal(background=True, notify=True)` ile.
  - Tahmin: ≈ 10 bin istek, yavaşlatmayla 10–20 saat; disk < 0,5 GB.

### BT2 — Karar çekirdeği çıkarımı (1,5 gün, davranış değişmez)
- **BT2.0 Karakterizasyon testleri (refaktörden önce, yeşil):** `tests/core/test_characterization.py`. `FakeScreener` yerine sabit mum fikstürlerinden üretilen adaylarla `run_cycle` + `manage_positions`'ın açılış, engelleme, sinyal ve çıkış çıktıları JSON olarak sabitlenir. Kapsanan durumlar: cooldown, ZONE_USED, FEED_DRIFT/STALE, NO_LIVE_PRICE, haber blackout'u, rollover, CIRCUIT, 5 pozisyon sınırı, TP1/SL, sinyal TTL/drift/setup kaybı.
- **BT2.1** `Clock` portu; bütün `datetime.now` çağrıları bağlanır.
  - Test: `test_no_wallclock_in_core` (AST taraması: `src/core` içinde `datetime.now` yok).
- **BT2.2** `score_bars` çıkarımı.
  - Testler: `test_score_bars_equals_analyze_symbol` (aynı mumlarla eski ve yeni puan, neden metni ve OB alanları birebir), `test_score_bars_no_io`.
- **BT2.3** `kernel.decide/manage/sweep` ve `StatePort`. `AutopilotEngine` ince adaptöre dönüşür (SQLite/KV state).
  - Kabul: BT2.0 testleri ve 187 eski test değişmeden yeşil.
- **BT2.4** Lookahead önek testi (V1): `test_decide_prefix_equivalence` (gerçek EURUSD/XAU fikstürü, t ∈ {60, 120, 240}).
- **Dağıtım:** BT2 sonunda bir kez yeniden başlatma. `/operations/summary` ve `/scan-now` kontrolü; 1 saat canlı izlenip karar günlüğünde hata olmadığı doğrulanır.

### BT3 — Geri oynatma motoru (1,5 gün)
- **BT3.0 Hız ölçümü:** `score_bars` çağrısı başına ms. Sonuca göre `faithful` varsayılan kadansı (K4) kesinleşir.
  - Test: `test_bench_marker` (`@pytest.mark.slow`).
- **BT3.1** `HistoricalMarket` + oluşan mum kurucu.
  - Testler: `test_forming_bar_from_m1_until_as_of`, `test_closed_bars_never_include_future_minutes`, `test_price_is_m1_mid_close`.
- **BT3.2** M1 yol çözücü.
  - Testler: `test_sl_first_same_bar`, `test_gap_fill_at_open`, `test_tp_fills_at_level`, `test_uses_evaluate_exit`.
- **BT3.3** Runner (`fast` / `faithful`), bellek içi state, TSİ gün defteri, devre kesici.
  - Testler: `test_cooldown_blocks_reentry_sim`, `test_circuit_breaker_locks_day_sim`, `test_max_open_5_sim`, `test_zone_once_sim`, `test_blocked_reasons_recorded`.
- **BT3.4** Maliyet modeli.
  - Testler: `test_spread_from_ask_bid_minute`, `test_net_vs_gross`, `test_cost_multiplier`.
- **BT3.5** Bellek: sembol bazında akış ve ay ay yükleme (3 GB sınırı).
  - Test: `test_runner_streams_months`.

### BT4 — Doğrulama paketi (1 gün)
- V3, V6, V7, V8 testleri `tests/backtest/test_validation_*.py` altında. V6 `slow` işaretli.
- V4 mutabakat betiği `scripts/bt_reconcile.py` + rapor `vault/04_Gelisme_ve_Hafiza/BT_Mutabakat_<tarih>.md`.
- V5 gece işi: `scripts/bt_journal_check.py` (cron, 03:00 TSİ). Sapma olursa Telegram uyarısı gönderilir.
- **Kabul:** V1–V8 yeşil. V4 eşiği tutmazsa sebebi (veri farkı, kadans, durum) bulunup düzeltilmeden BT5'e geçilmez.

### BT5 — Ölçüm, deney kaydı, rapor (1 gün)
- Metrikler, tabanlar, istatistik, spec/hash, DuckDB kaydı, rapor, CLI.
- Testler: `test_metrics_known_sequence`, `test_calendar_block_bootstrap`, `test_paired_delta_ci`, `test_walkforward_embargo`, `test_holdout_refused_by_default`, `test_holdout_unlock_logged`, `test_dsr_penalizes_trials`, `test_pbo_cscv_known_case`, `test_run_records_commit_data_config_hash`, `test_rerun_identical`, `test_trial_counter_increments`.

### BT6 — Temel rapor: bugünkü motor (0,5 gün + hesaplama)
- Değişiklik yapılmamış canlı motor (`a65840a`, canlı config), K2 döneminde `faithful` ve `fast` modda, 5 sembol, tabanlarla birlikte.
- Çıktı: `vault/04_Gelisme_ve_Hafiza/BT_Temel_Rapor_<tarih>.md`.
  - İçerik: R beklentisi ve GA, B-RND farkı, sembol ve seans kırılımları, maliyet duyarlılığı, kadans farkı, engelleme nedenlerinin dağılımı.
  - Uyarı notları: "haber filtresi yok", "parite şüpheli semboller".
- Bu rapor, sonraki her A/B için **kontrol koludur**.

### BT7 — API ve Frontend "Backtest Lab" (2 gün; BT5'ten sonra, BT6 ile paralel)

**API** (`src/api/bt_routes.py`, `main.py`'de `include_router`)
- `GET /api/v1/bt/status`: veri kapsamı (sembol × ay), parite raporu, son gece kontrolü (V5), doğrulama paketi (V1–V8) durumu, kilit durumu.
- `GET /api/v1/bt/catalog`: aday değişiklikler (E01–E15), her birinin bayrağı ve parametre şeması.
- `POST /api/v1/bt/experiments`: deney oluşturur ve ön kaydını yapar (YAML yazılır ve commit edilir). `GET /api/v1/bt/experiments` ve `GET /api/v1/bt/experiments/{id}`.
- `POST /api/v1/bt/experiments/{id}/run` → iş kimliği. İlerleme WS olayı `bt_job_progress` ile gelir (mevcut `websocket_hub.broadcast`), yedek olarak 5 sn yoklama.
- `GET /api/v1/bt/runs/{id}`, `/trades`, `/blocked`, `/equity`.
- `POST /api/v1/bt/experiments/{id}/holdout`: onay metni ister ve kayda geçer; aynı deney için ikinci kez açılamaz (`409`).
- `GET /api/v1/bt/live-flags`: canlıdaki bayraklar ve izleme durumu. `PUT /api/v1/bt/live-flags/{flag}`: yalnızca onay modalıyla; mevcut config deseniyle anında uygulanır.
- Testler: `test_bt_status_shape`, `test_catalog_lists_flags`, `test_experiment_preregistered_before_run`, `test_run_returns_job_id`, `test_holdout_second_unlock_409`, `test_live_flag_put_requires_confirm`, `test_bt_routes_use_tmp_paths`.

**Frontend** (`ui/index.html` + yeni `ui/bt.js`, `/static/bt.js` olarak servis edilir; yeni kütüphane yok: Tailwind CDN + yerel `lightweight-charts.js`; Δ/GA ve walk-forward grafikleri SVG/CSS)
- Yeni sekme: `nav-bt` "Backtest Lab" / `tab-bt`. `switchTab` dizisine `'bt'` eklenir; grafikler sekme açılınca yeniden boyutlanır.
- Bölümler mevcut akordiyon deseniyle (`BT_SECTIONS`):
  1. **Durum şeridi** `bt-status`: veri kapsama ısı haritası (sembol × ay), parite rozeti (FX/XAU/NAS), gece parite kontrolü ✓/✗, doğrulama paketi V1–V8, kilitli dönem rozeti ("2026-08 → 2026-11 kilitli").
  2. **Karar defteri** `bt-ledger`: E01–E15 satırları. Kolonlar: durum (taslak / sırada / çalışıyor / kabul önerisi / red / belirsiz / canlıda), Δ R, %95 GA, kilitli dönem kullanıldı mı, tarih. Satıra tıklanınca deney ayrıntısı açılır.
  3. **Yeni deney** `bt-new`: katalogdan aday ve parametreleri, semboller, dönem (bitiş en geç 2026-07; kilitli aralık seçilemez), mod (hızlı / birebir), maliyet çarpanı. Buton `bt-run-btn` ("Ön kayıt + çalıştır"); ilerleme çubuğu `bt-progress` ve tahmini kalan süre.
  4. **Sonuç (A/B)** `bt-result`:
     - KPI kartları: n, beklenti A ve B, Δ ve GA (yatay güven aralığı çubuğu, sıfır çizgisiyle), rastgele tabana fark, PF, en büyük düşüş, brüt/net.
     - Öneri rozeti `bt-verdict` ve Türkçe gerekçeler (ör. "GA sıfırı kesiyor").
     - Walk-forward penceresi başına Δ çubukları (≥ %60 kuralı işaretli).
     - A ve B equity eğrileri (R cinsinden, Lightweight Charts).
     - Kırılım tabloları (sembol, seans, yıl), maliyet duyarlılığı (×1 / ×1,5 / ×2), kadans farkı (hızlı / birebir).
     - Engellenen aday nedenleri (A ile B karşılaştırmalı).
  5. **İşlem tekrar oynatma** `bt-replay`: işlem listesi; satıra tıklanınca mum grafiğinde OB bölgesi, giriş/SL/TP işaretleri ve "A'da açıldı / B'de engellendi (neden)" bilgisi.
  6. **Kilitli dönem** `bt-holdout`: "Kilitli 4 ayı aç" butonu. Onay modalında deney adı yazılarak onaylanır; sonuç ayrı kartta gösterilir.
  7. **Canlı izleme** `bt-live`: canlıya geçen her bayrak için son 2–3 haftanın canlı R'si ile backtest dağılımı (bant grafiği), durum (uyumlu / uyarı) ve "bayrağı kapat" butonu (onay modalıyla).
- Strateji sekmesindeki eski "İnteraktif Backtest Laboratuvarı" kartının başlığı "Hızlı test — kanıt değildir" olur ve "Backtest Lab'a git" bağlantısı eklenir. ID'ler korunur.
- Testler `tests/test_ui_bt.py`: `test_bt_tab_and_nav_exist`, `test_switchtab_includes_bt`, `test_bt_section_ids`, `test_bt_js_served`, `test_holdout_requires_confirm_modal`, `test_live_flag_toggle_requires_confirm`, `test_div_balance`, `test_old_backtest_card_labelled`.
- Doğrulama: gerçek tarayıcıda ekran görüntüsü (CDP), masaüstü ve mobil genişlikte.

- Eski `/backtest/run` yanıtına `"deprecated": true` eklenir.

## 6. Ölçülebilecek aday değişiklikler (katalog — **hiçbiri karar değil**)

Backtest hazır olunca hangisinin ölçüleceğini birlikte seçeriz. Her biri tek değişkenli A/B olarak, BT6 kontrol koluna karşı çalışır.

| Kod | Aday | Tür | Not |
|---|---|---|---|
| E01 | Kararı yalnızca kapanmış mumla vermek | doğruluk/performans | V7 ile doğrudan ilişkili |
| E02 | OB temasını zorunlu kapı yapmak | doğruluk | Bugün OB olmadan 75 puana ulaşılabiliyor |
| E03 | Displacement'a yön şartı | doğruluk | |
| E04 | FVG puanına konum şartı | doğruluk | |
| E05 | EMA10 mesafesini ATR'ye bağlamak | doğruluk | |
| E06 | RSI tavanını SMC puanlarından sonra uygulamak | doğruluk | |
| E07 | SL yöntemi (sabit / bölgeye dayalı / ATR katı) × lot yöntemi | risk + performans | Lot yöntemi dolar riskini değiştirir; ayrı karar |
| E08 | TP yöntemi (2R tam / 1R / kısmi + BE / runner) | performans | |
| E09 | Seans penceresi | performans | 26.11 ile 27.11 arasında bulgu tersine döndü |
| E10 | Bölge yakınlığı eşiği | performans | |
| E11 | Örtüşmeye dayalı bölge tekilliği | doğruluk | |
| E12 | Açık riski sayan devre kesici | risk | |
| E13 | Üst zaman dilimi yön filtresi | performans | HTF verisi Dukascopy'den |
| E14 | Tatil filtresi (kural tabanlı ABD tatilleri) | risk | Geçmiş takvim gerekmez |
| E15 | Kurulum tersine dönünce çıkış | performans | |

Haber filtresi geçmişte ölçülemez. BT0.2 arşivi biriktikçe ileriye dönük ölçülür.

## 7. Riskler ve ödünleşimler
1. **Refaktör riski (BT2):** Canlı motoru değiştiren tek iş bu. Önce karakterizasyon testleri yazılır, davranış değişmez, tek seferde dağıtılır ve 1 saat izlenir.
2. **Dukascopy ≠ Biquote:** Yarım spread farkı beklenir. XAU/NAS paritesi doğrulanmadı; BT1.6 bunu açıkça raporlar.
3. **Hız:** `faithful-1m` uzun sürebilir. BT3.0 ölçümüne göre kadans seçilir; geniş taramalar `fast` ile yapılır, son kararlar `faithful` ile.
4. **Mum içi yol:** M1 de tick değildir; aynı M1'de SL ve TP görülürse SL kabul edilir (muhafazakâr). Canlı 2 sn tick kullanır; küçük fark beklenir ve V4 bunu ölçer.
5. **Haber filtresi yok:** Raporlarda belirtilir.
6. **Disk:** Toplam < 0,5 GB. İndirmeden önce `df -h` kontrolü yapılır.
7. **Aşırı uydurma:** Holdout kilidi, deneme sayacı, DSR ve PBO. Sonuca bakıp parametre değiştirmek deneme sayısını artırır ve rapora yazılır.
8. **Kenar çıkmayabilir:** Backtest'in amacı kanıt üretmek. "Bu değişiklik işe yaramıyor" sonucu da geçerli ve değerli bir sonuçtur.

## 8. Kararlar (uygulamadan önce onay)

| # | Karar | Seçenekler | Önerim |
|---|---|---|---|
| K1 | Veri kaynağı | **Dukascopy M1 BID+ASK** / Biquote kaydı (yalnızca ileriye dönük) / Yahoo 60 gün | **Dukascopy.** Ücretsiz, paket gerekmez, EURUSD paritesi −0,3 pip. Biquote kaydı (BT0) yalnızca parite için |
| K2 | Dönem | **2023-01 → 2026-11** ✅ kullanıcı onayı | 4 yıl |
| K3 | Holdout | **Son 4 ay (2026-08 → 2026-11) kilitli** ✅ kullanıcı onayı | Her karar için bir kez açılır ve kayda geçer |
| K4 | Karar kadansı | **faithful-5m varsayılan + fast tarama + faithful-1m doğrulama** / yalnızca bar kapanışı | **5m varsayılan.** Kesin değer BT3.0 hız ölçümünden sonra |
| K5 | Fiyat tabanı | **mid (canlıyla aynı) + ayrı net maliyet** / yalnızca bid-ask | **mid + net.** Canlı paper mid kullanıyor; net sonuç gerçek maliyeti gösterir |
| K6 | Parite yöntemi | **Çekirdek çıkarımı (aynı kod)** / ayrı backtest kopyası | **Çekirdek.** Ayrı kopya zamanla canlıdan sapar; parite kanıtlanamaz |
| K7 | Karar günlüğü (BT0.3) | **evet, 30 gün** / hayır | **Evet.** Paritenin sürekli kanıtı; ≈ 1 MB/gün |
| K8 | A/B kabul kuralı | **Performans: OOS eşleştirilmiş Δ beklenti GA alt sınırı > 0 ve walk-forward pencerelerinin ≥ %60'ında Δ > 0. Risk: Δ GA alt sınırı > −0,03R ve DD iyileşmesi** / yalnızca ortalama | **Önerilen kural.** n küçükken yanlış kararı önler |
| K9 | Backtest bitene kadar canlı motor | **Olduğu gibi devam (paper), strateji değişikliği yok** / durdur | **Devam.** Yalnızca BT0/BT2 dokunuşları; ölçülmeden strateji değişikliği yok |
| K10 | BT7 (API + Frontend) zamanı | **BT5'ten sonra, BT6 ile paralel** / en sona / hiç (yalnızca CLI) | **BT5'ten sonra.** Yarı otomatik kullanımda karar defteri, kilitli dönem onayı ve canlı bayraklar arayüzde yönetilir; sona bırakılırsa ilk kararlar yalnızca sohbetten verilir. (rev1.2: önceki "sonra" önerisi değişti) |
| K11 | Otomasyon düzeyi | **Yarı otomatik:** analiz ve öneri otomatik, canlıya alma kullanıcı onayıyla / tam manuel / tam otomatik (kabul edileni canlıya kendisi alır) | **Yarı otomatik.** Tam otomatikte kilitli dönem ve deneme sayacı makineye emanet edilir ve hata fark edilmeden canlıya geçebilir; tam manuelde ölçüm disiplini kişiye bağlı kalır |

## 8.1 Kullanım akışı (K11 = yarı otomatik)

**Kim ne yapar**
| İş | Kim | Otomatik mi |
|---|---|---|
| Veriyi güncellemek (Dukascopy günlük ek indirme) | sistem | gece cron'u |
| Canlı ↔ çekirdek parite kontrolü (V5) | sistem | gece; sapmada Telegram |
| Deneyi tanımlamak (hangi değişiklik, hangi ayar) | kullanıcı ister, Hermes deney dosyasını yazar | — |
| Koşuyu çalıştırmak, tabanları, A/B'yi ve istatistiği hesaplamak | sistem | evet |
| Kabul kuralını (K8) uygulayıp "kabul / red / belirsiz" önerisi | sistem | evet |
| Kilitli 4 ayı açmak | kullanıcı onayıyla, karar başına bir kez | kayda geçer |
| Değişikliği canlıda açmak (bayrak) | **kullanıcı onayı** ("başla") | hayır |
| Canlıya geçen değişikliğin ilk 2–3 haftasını izlemek | sistem | haftalık rapor; beklentinin altına düşerse uyarı |

**Bir değişikliğin yolculuğu**
1. Fikir: "OB temasını zorunlu yapalım" (E02).
2. Hermes kodu çekirdeğe kapalı bayrak olarak ekler. Canlı davranış değişmez; testler yeşil.
3. Deney dosyası (`bt/experiments/E02.yaml`: temel ve aday) koşudan **önce** commit edilir.
4. `scripts/bt.py compare` 2023-01 → 2026-07 aralığında, walk-forward ile çalışır → Δ beklenti, GA, DD ve engellenen işlem sayısı çıkar.
5. Öneri "kabul" ise kilitli 4 ay bir kez açılır. Orada da Δ ≥ 0 değilse öneri "red" olur.
6. Rapor vault'a yazılır ve Telegram'a kısa özet gider. Karar defterine (`bt_experiments`) işlenir.
7. Kullanıcı onaylarsa canlıda bayrak açılır. Sonraki 2–3 hafta canlı R'si backtest dağılımıyla karşılaştırılır; uyumsuzsa uyarı ve bayrağı kapatma önerisi gelir.

**Süre:** `fast` mod 4 yılda dakikalar, `faithful-5m` mod saatler mertebesinde (kesin değer BT3.0 hız ölçümünde). Uzun koşular arka planda ve düşük öncelikte çalışır; bitince bildirim gelir.

## 9. Uygulama sırası ve süre
BT0 → BT1 (indirme arka planda başlar) → BT2 → BT3 → BT4 → BT5 → BT7 ‖ BT6. Toplam ≈ 9–10 iş günü + indirme süresi. BT2 dışında canlı motorun davranışı değişmez.

## 10. Dağıtım ve doğrulama
1. Her görevde tam test paketi yeşil olur; sayı kaydedilir.
2. BT0 ve BT2 sonunda: `ps aux | grep [u]vicorn` → PID kill → `run_server.sh` yeniden başlatır → `/operations/summary` ve `/scan-now` kontrol edilir → günlük ve kaydedici dosyalarının yazıldığı doğrulanır.
3. BT4: V1–V8 sonuç tablosu vault'a yazılır.
4. BT6: temel rapor vault'a yazılır, `00_Index.md`'ye bağlanır, test raporu güncellenir.

## 11. Kabul ölçütleri (tüm plan)
- Çekirdek canlı ve backtest tarafından ortak kullanılıyor; karakterizasyon ve 187 eski test yeşil.
- V1 (lookahead yok), V3 (muhasebe) ve V8 (determinizm) birebir. V4 mutabakatı ≥ %80 ve uyumsuzluklar açıklanmış.
- Her rapor şunları içeriyor: B-RND farkı ve GA, brüt/net ve maliyet duyarlılığı, kadans duyarlılığı, deneme sayısı, "haber filtresi yok" notu, parite durumu.
- Tek komutla A/B: `scripts/bt.py compare base.yaml cand.yaml` → Δ ve GA, K8 kuralına göre "kabul/red" önerisi.
