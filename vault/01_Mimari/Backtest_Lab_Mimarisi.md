---
title: Backtest Lab Mimarisi (BT0–BT7)
created: 2026-11-27
type: mimari
tags: [backtest, mimari, dogrulama, api, ui]
durum:: aktif
katman:: arastirma
---

# Backtest Lab Mimarisi (BT0–BT7)

Amaç: strateji/risk değişikliklerini **canlı motorun kendi koduyla**, gelecek veriye bakmadan, gerçek spread maliyetiyle ve istatistiksel olarak ölçmek. Plan: `.hermes/plans/2026-11-27_123000-backtest-mimarisi.md` (rev1.2). Araştırma: [[04_Gelisme_ve_Hafiza/Backtest_Mimarisi_Arastirma_2026-11-27]].

## Temel ilke: tek karar çekirdeği
- `AutopilotEngine` backtestte **olduğu gibi** çalışır; yalnızca portlar değişir: `clock` (`SimClock`), `price_source`, `uid_fn`, `rollover_fn` (`src/execution/autopilot_engine.py`), DB saati (`DatabaseManager(clock=...)`).
- Puanlama saf fonksiyondur: `score_bars()` (`src/execution/screener_engine.py`) — canlı tarayıcı ve backtest aynı fonksiyonu çağırır.
- Davranış değişmedi: `tests/core/test_characterization.py` (golden döngü) refaktörden önce yazıldı ve yeşil.

## Veri katmanı (`src/backtest/market_data/`, `data/market/`)
| Kaynak | Kapsam | Kullanım |
|---|---|---|
| HistData M1 BID (`side=HDBID`) | 2023-01 → 2026-10, 5 sembol | araştırma dönemi fiyatı → [[04_Gelisme_ve_Hafiza/HistData_Veri_Kaynagi_2026-11-27]] |
| Dukascopy M1 BID/ASK (`dukascopy.py`, `store.py`) | son günler, içinde bulunulan ay, ayda 2 ASK örnek günü | mutabakat penceresi, saatlik spread modeli |
| Biquote kaydı (`recorder.record_biquote`) | canlıdan 30 dk'da bir kapanmış H1/M5 | parite kontrolü |

- Ay bazında tek kaynak (`loader.bid_source`); mid = BID + spread/2; spread = gerçek ASK − BID ya da saatlik model (`resample.spread_model`).
- İndirici: `scripts/bt_fetch.py` (yavaşlatmaya dayanıklı, gün düzeyinde kalıcı), `scripts/bt_fetch_histdata.py`.
- Kalite: `quality.report` (boşluk, tekrar, sıçrama). Bilinen eksik: kışın XAU/NAS 22–23 UTC günlük arası boşluk sayılıyor (DST).

## Geri oynatma (`src/backtest/market.py`, `runner.py`)
- `HistoricalMarket`: M1'den kapanmış H1 + **oluşan H1** (yalnızca `ts + 1 dk ≤ as_of` olan dakikalar → lookahead yok).
- `BacktestRunner`: dakika dakika ilerler; açık pozisyonlar her M1 mumunun yolunda yönetilir (önce ters uç → SL, sonra lehte uç → TP; aynı mumda ikisi → SL; boşlukla açılışta açılıştan dolum). Karar döngüsü `cadence_min` (0 = yalnızca H1 kapanışı, 5 = varsayılan, 1 = birebir).
- Geçici SQLite (canlı DB'ye dokunulmaz), ay ay parçalı koşu (durum parçalar arasında korunur), R brüt (mid) ve net (yarım+yarım spread).
- Haber: `HistoricalNews` (arşiv `data/cache/news_archive/`); 2023–2026 için geçmiş takvim yok → temel koşularda **haber filtresi kapalı** (raporda belirtilir).
- Ölçülen hız: 1 ay 5 sembol hızlı mod 18 sn, 5 dk mod 145 sn → 43 ay ≈ 13 dk / ≈ 1,75 saat.

## Değerlendirme (`src/backtest/eval/`, `pipeline.py`)
- Metrikler R tabanlı; kırılımlar sembol/saat/yıl/çıkış/yön.
- Belirsizlik: takvim günü bloklu bootstrap (%95 GA); A/B eşleştirilmiş gün bootstrap'i.
- Tabanlar: rastgele yön (aynı giriş anı ve SL/TP geometrisi; (aynı + ters)/2), ters yön.
- **K8 kabul kuralı:** performans/doğruluk → Δ GA alt sınırı > 0 ve walk-forward (6 ay) pencerelerinin ≥ %60'ında Δ > 0; risk → Δ GA alt sınırı > −0,03R ve en büyük düşüş iyileşir.
- Çoklu deneme: BH, DSR (deneme sayısı registry'den), PBO/CSCV.
- **Saatlik analiz (`eval/hourly.py`, 09.12):** giriş (karar) saatine göre 24 hücre — n, kazanma %, E[R], gün-blok %95 GA, keşif (<2025-01-01) / doğrulama E[R], rastgele yöne fark (net↔net); seans (Asya 00–06, Londra 06–11, Londra-NY 11–16, Geç 16–24 UTC) ve gün tabloları; **zarar-saati blok taraması** (1–6 saatlik bitişik bloklar, gece yarısını sarar, 144 hücre, ≥20 işlem, iki yarıda da negatif olanlar, tek yönlü bootstrap p + BH). Motor UTC'dir; TSİ yalnız etiket kaydırmasıdır (+3). Bkz. [[04_Gelisme_ve_Hafiza/Backtest_Saatlik_Analiz_2026-12-09]].

## Kayıt, ön kayıt ve kilitli dönem
- `RunSpec` (`spec.py`) — YAML; `bt/experiments/`. Ön kayıt dosyaları **koşudan önce commit edilir** (API otomatik yapar).
- Kilitli dönem: `HOLDOUT_START = 2026-08-01`; `check_holdout()` reddeder. Açılış deney başına **bir kez** (`bt_holdout_log`), onay metni = deney kodu.
- Registry: `data/backtest.duckdb` (`bt_runs`, `bt_trades`, `bt_blocked`, `bt_experiments`, `bt_holdout_log`); süreçler arası kilitte 30 sn yeniden deneme.

## Doğrulama paketi V1–V8
| Kod | Kontrol | Yer | Durum (27.11) |
|---|---|---|---|
| V1 | Lookahead yok | `test_market.py`, `test_score_bars.py` | ✓ |
| V2 | Çekirdek = eski kod | `test_characterization.py` | ✓ |
| V3 | Muhasebe (Σ PnL = bakiye = günlük defter) | `test_validation.py` | ✓ (gerçek veride de tutarlı) |
| V4 | Canlı mutabakat | `scripts/bt_reconcile.py` | ✗ 26.11: giriş 5/8, çıkış 5/5 → [[04_Gelisme_ve_Hafiza/BT_Mutabakat_2026-11-27]] |
| V5 | Gece paritesi (karar günlüğü yeniden puanlama) | `scripts/bt_journal_check.py` | ilk kontrol 20 aday / 0 sapma; cron kurulmadı |
| V6 | İstatistik kalibrasyonu | `test_eval.py` | ✓ |
| V7 | Kadans duyarlılığı | `pipeline.cadence_report` | rapor |
| V8 | Determinizm | `trades_hash` | ✓ |

## Canlı kayıt (BT0)
- Karar günlüğü `data/journal/YYYY-MM-DD.jsonl.gz` (30 gün): döngü girdileri (mumlar, adaylar, fiyatlar, durum) ve karar. V5 bununla yapılır.
- Haber arşivi: her FF senkronunda haftalık dosya.

## API — `src/api/bt_routes.py` (`/api/v1/bt`)
`GET /status` (+ `external_runs`: terminalden başlatılmış, `--job`'suz `bt.py run|compare` süreçleri, `/proc` taraması) · `POST /base-run` `{mode: fast|5m}` (temel koşu BASE_FAST/BASE.yaml; 409: başka bir iş ya da terminal koşusu çalışıyor) · `GET /catalog` · `GET/POST /experiments` · `GET /experiments/{code}` · `POST /experiments/{code}/run` (409: zaten çalışıyor) · `POST /experiments/{code}/holdout` (400 onay, 409 ikinci açılış) · `GET /jobs/{id}` · `GET /runs`, `/runs/{id}`, `/trades`, `/blocked`, `/equity` · `GET /runs/{id}/hourly`, `/experiments/{code}/hourly` (`symbol` tekrarlı, `tz=utc|tsi`; salt okunur, 16/300 sn önbellek; deneyde A, B ve saat başı Δ) · `GET /bars` (≤ 14 gün, tekrar oynatma) · `GET/PUT /live-flags` (onaylı) · `GET /live-monitor`.
- **Kısmi zincir ayarı (09.12):** `chain_experiment_config` bayraklı adaylarda B kolunun JSON'u kısmi olabilir; ön kayıt onu canlı zincirin TAM kopyasının üstüne birleştirir (`_merge_chain_cfg`, `ChainExperimentConfig` ile doğrulanır) ve A'ya da aynı canlı zinciri açıkça yazar. Eskiden `kv.update` tüm JSON'u değiştirdiği için `{"block_hours_utc":[…]}` tek başına çekirdeği şema varsayılanı `legacy`'ye döndürüyordu. `block_hours_utc` şemada 0–23, sıralı ve tekil normalleştirilir.
- **E22 — Saat penceresi yasağı:** katalogda `flag=chain_experiment_config`, hazır `b_kv` yok, `requires=block_hours_utc` (boş → 400). Motor tarafı mevcut `entry_shield_block` → `SESSION_HOUR` (canlı ile aynı kod).
- Ağır iş API sürecinde değil: `nice -n 15 scripts/bt.py compare|run … --job <id>` ayrı süreç; ilerleme `data/bt_jobs/<id>.json`; WS olayı **`bt_job_progress`** (~6 sn, `main.py` döngüsü), yedek 5 sn yoklama.
- Aynı A/B kolları (ör. hızlı modda E01) ön kayıtta reddedilir: H1 kapanışında oluşan mum yoktur.
- **P0 ölçüm bütünlüğü (28.11):**
  - **Ön kayıt kuralları.** Katalogda `flag=None` olan (kodu olmayan) aday 400 ile reddedilir. B kolu adayın bayrağını (RunSpec alanı ya da KV anahtarı) değiştirmiyorsa da 400.
  - **Geçersiz deneyler.** `Registry.invalidate_experiment` durumu `geçersiz` yapar ve kararı siler; ölçüm kanıt olarak kalır. Geçersiz deney çalıştırılamaz (409). E02, E03, E08 ve E10 geçersiz sayıldı.
  - **Rastgele taban.** `vs_random` artık net↔net karşılaştırır: taban da işlemin maliyetini öder, `cost_mult` tabana da uygulanır. Ayrıca `vs_random_gross` (brüt↔brüt) var.
    - BASE koşu 18 düzeltilmiş: −0,032R [−0,060; −0,002] (eski hesap −0,074R'ydi).
    - Eski kayıtlarda `basis` alanı yok; UI bunları "eski kayıt: net↔brüt" diye işaretler.
  - **Sinyal üst verisi.** `bt_trades`'te `signal_score` ve `signal_reason` var (sinyalle `signal_uid` üzerinden LEFT JOIN).
  - **Toplam karşılaştırma sayısı.** `trial_count_total()` → sonuçta `trials_total`, raporda `toplam_karsilastirma` (çoklu karşılaştırma uyarısı). BH düzeltmesi henüz yok.
  - **Spread modeli (P0.4) yapılmadı.** Yıl × saat modeli için ASK örnek günleri indirilmeli; Dukascopy hızına bağlı.

## Arayüz — "Backtest Lab" sekmesi (`ui/index.html` `#tab-btlab`, `ui/bt.js`)
1. Durum şeridi: sembol × ay kapsama haritası (HistData/Dukascopy/kısmi, kilitli çerçeve), V1–V8, gece paritesi, indirici.
2. Karar defteri: 16 aday (E01–E16), durum, ΔR, GA, kilit kullanımı.
3. **Temel koşu** (27.11): mod seçimi (hızlı ~15 dk / 5 dk 6+ saat) + "Temel koşuyu başlat". Aynı anda tek koşu; terminal koşusu varsa düğme pasif ve neden yazılı. Bitince sonuç kartı o koşuyu açar. Yeni deney: aday, semboller, dönem (≤ 2026-08), mod, B farkı (kapanmış mum / KV JSON), hipotez → ön kayıt + çalıştır, ilerleme + kalan süre.
4. Sonuç: kartlar (n, beklenti+GA, toplam R, düşüş, rastgele tabana fark, maliyetsiz, maliyet ×1/×1,5/×2, V3), Δ GA çubuğu, A/B sermaye eğrisi, walk-forward çubukları, sembol/yıl/engelleme kırılımları.
- **Çoklu sonuç paritesi (08.12, canlı restart ve health doğrulandı):** checkbox/çip + Uygula tüm sonuç kartları, grafik, A/B analizi, kırılımlar ve replay listesini birlikte filtreler. Yeni read-only `/runs/{rid}/result-view` ve `/experiments/{code}/result-view` GET uçları `symbol` tekrarlı parametre alır; mevcut Python istatistikleri ve 16/60sn cache kullanılır. Alt küme kararı keşif amaçlı; resmi verdict ve global V3 değişmez. B replay gerçek runId kullanır. Bkz. [[04_Gelisme_ve_Hafiza/Backtest_Coklu_Parite_Tum_Sonuclar_2026-12-08]].
5. İşlem tekrar oynatma: mum grafiği + giriş/SL/TP, "B'de yok · neden".
- **Saatlik analiz kartı (`#btlab-hourly`, `ui/bt_hourly.js`, 09.12):** sonuç bölümünde 24 hücrelik ısı satırı (n<10 soluk; deneyde A / B / Δ), UTC↔TSİ anahtarı (`localStorage sinyalci.btHourTz`, yeniden istek yok), seans + gün tabloları, zarar-saati taraması ve "sonradan seçilen saat hipotezdir" uyarısı. `commitResultView` her yüklemede aynı kayıt + parite seçimiyle `BtHourly.load` çağırır; nesil sayacı eski yanıtı yok sayar. Yeni deney formunda E22 seçilince `#btlab-hours-panel` (24 kutucuk, UTC/TSİ) açılır, JSON alanı kilitlenir.
6. Kilitli dönem paneli (kod yazarak + onay). 7. Canlı izleme + canlı bayraklar.
- Eski "İnteraktif Backtest Laboratuvarı" kartı: "Hızlı test — kanıt değildir" + Lab bağlantısı.

## SL/TP ve kasa risk deneyi (kodda, henüz yayınlanmadı)
E08 ailesi benzersiz kimlikle canlı snapshot A ve geometri/risk farkı B üretir. `trade_geometry_config` + mevcut `paper_risk_pct`, `frozen_kv=true`; canlı ayar değişmez. Form veya JSON ile SL/TP/risk ayrı denenebilir. Detay: [[04_Gelisme_ve_Hafiza/Ortak_SL_TP_Backtest_Risk_Yapilandirmasi_2026-12-08]].

## Test açıklaması
Result-view v2 `test_info`: frozen spec/extra üzerinden amaç, A/B gerçek alan farkları, ortak koşullar ve kaynak uyarıları. Sonuç başlığı altında bilgi kartı; filtre uygulanan kapsamı günceller. Canlı KV/YAML/LLM kullanılmaz; allowlist dışı değerler gösterilmez. Bkz. [[04_Gelisme_ve_Hafiza/Backtest_Test_Amaci_Bilgi_Karti_2026-12-08]]. Kart kontrollü restart ile yüklendi; yerel/HTTPS health200, anonim API401 doğrulandı.

## CLI
```
PYTHONPATH=. .venv/bin/python scripts/bt.py status
PYTHONPATH=. .venv/bin/python scripts/bt.py run bt/experiments/BASE.yaml --report
PYTHONPATH=. .venv/bin/python scripts/bt.py compare A.yaml B.yaml --code E01 --kind correctness --report
PYTHONPATH=. .venv/bin/python scripts/bt_reconcile.py --since 2026-11-27T13:47 --cadence 1 --report
PYTHONPATH=. .venv/bin/python scripts/bt_journal_check.py --day 2026-11-27
PYTHONPATH=. .venv/bin/python scripts/bt_hourly.py 53 --symbols XAUUSD GBPUSD NAS100 --tz tsi
```

## İlk temel sonuç
[[04_Gelisme_ve_Hafiza/BT_Kosu_BASE_FAST_A_2026-11-27]] — 2023-01 → 2026-07, hızlı mod: 6350 işlem, net beklenti −0,072R [−0,110; −0,036], rastgele yöne göre −0,082R [−0,117; −0,050]. Bugünkü kurallar 4 yılın tamamında, her sembolde ve her yılda negatif.

## İlgili
- [[01_Mimari/Veri_ve_Depolama_Plani]] · [[04_Gelisme_ve_Hafiza/Uygulama_Fazi_ve_Test_Raporu]] · [[04_Gelisme_ve_Hafiza/Islem_Analizi_2026-11-27]]
