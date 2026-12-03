---
title: İşlem Analizi — 03.12.2026 (#117)
created: 2026-12-03
type: memory
tags: [analiz, gunluk, nas100, sweep_reversal, yapisal_sl, haber_riski]
---

# İşlem Analizi — 03.12.2026 (21:42 UTC / 00:42 TSİ itibarıyla)

- durum:: bulgular_dogrulandi_kod_degismedi
- katman:: karar_zinciri + yurutme
- donem:: TSİ 03.12 (`2026-12-02T21:00Z` → `2026-12-03T21:00Z`) + `21:42Z`'ye kadar açık takip
- net:: 1 işlem açıldı (`#117 NAS100 BUY`, hâlâ **AÇIK**), 0 kapanan; realize **$0,00**; gün sonu (`21:00Z`) yüzen **+$38,70** (`equity $44.795,66`); güncel (`21:42Z`) yüzen **+$46,15** (`+0,10R`, `equity $44.803,11`)
- kod_surumu:: `eff513d` / `bf9ca83` (`sweep_reversal` + `02.12` puanlama denetimi, kaynak dosyalar `02.12 22:22Z`'den beri sabit; süreç PID `4122686` `18:16:51Z`'de yeniden başlamış)
- ilgili:: [[Karar_Zinciri_Puanlama_Denetimi_2026-12-02]], [[BT_E19_2026-12-03]], [[Islem_Analizi_2026-11-27]]

## İşlemler

| # | Sembol | Yön | TSİ Açılış | Skor | Giriş | SL | TP1 | Lot | SL/ATR | Risk (1R) | MFE / MAE | Sonuç / Durum |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 117 | NAS100 | BUY | 03.12 19:00:18 | 85 (`40+20+25`) | 27.583,50 | 26.953,98 | 28.842,54 | 0,71 | **3,98×** | $446,96 | +0,30R / -0,09R | **AÇIK** (+$46,15 · +0,10R) |

- **Kurulum geometrisi (kapanmış H1 mumları @ 16:00:18 UTC):**
  - Süpürülen swing dip: `27.175,02` (`02.12 23:00Z` mumu).
  - Süpürme mumu: `10:00Z` (`13:00 TSİ`, `L = 27.156,26`, `C = 27.226,75`).
  - Dip genişlemesi: `11:00Z` (`L = 27.069,01`) ve `12:00Z` (`L = 26.993,50`, `C = 27.050,00`) ile bacak dibi `26.993,50`'ye indi.
  - CHoCH & FVG: `15:00Z` (`18:00–19:00 TSİ`) mumu `27.595,00`'te kapanarak `27.585,94` (`04:00Z`) tepesini gövdeyle kırdı; bacak FVG `27.256,74–27.388,26` (`131,52` puan = `0,83× ATR14`).
  - Yapısal SL: `26.993,50 - 0,25 × 158,0729 = 26.953,98179` (`629,52` puan = `3,98× ATR14`, `1,0–4,5` bandı içinde).
  - Biquote 5m kontrolü (`16:00Z` mumu `27.582,07–27.714,24`): giriş `27.583,50` tam bar içi; `score_bars` (`27.585,75`) vs `_entry_gate` (`27.583,50`) farkı `0,014 ATR`.
  - MFE `27.773,74` (`17:50Z` / `20:50 TSİ`, `+$135,07` / `+0,302R`), MAE `27.524,76` (`19:45Z` / `22:45 TSİ`, `-$41,71` / `-0,093R`).

## Çalışanlar (verinin doğruladığı düzeltmeler)
1. **Canlı mid girişi + kapanmış H1 mumları (`A2` / `closed_only`):** `15:00Z` mumu kapanır kapanmaz ilk taramada (`16:00:18Z`) sıfır bayat-fiyat kaymasıyla (`0,014 ATR`) giriş yapıldı; `16:00` 5m barıyla tam uyumlu.
2. **Yapısal SL & %1 dinamik risk lotu (`P3A_WIDER_5M`):** Eski `50` puan (`$50`) gürültü içi stoplar yerine sweep fitili arkası `3,98× ATR` stop kondu; lot `$44.756,96 × %1 = $447,57 / 629,52 = 0,71` (`max_risk $446,96`, `2R hedef $893,92`).
3. **Sinyal kirliliği yok & `traded_zones` kilidi (`A7`):** Gün boyu `5` sembolde yalnızca `1` sinyal üretildi ve işleme dönüştü (`0 EXPIRED`); aynı bölge (`NAS100|BUY|2026-12-03T10:00:00+00:00|27388.26|27256.74`) hemen kilitlendi.
4. **02.12 karar zinciri & V5 determinizm düzeltmeleri (`808b623`..`c3d93a2`):** `data/journal/2026-12-03.jsonl.gz` içindeki **4.050 döngü / 20.245 aday** canlı `chain_experiment_config` ile V5'ten geçirildi — **0 sapma** (`ok: True`). `08:32Z`'deki 1 taramalık veri kesintisi hariç tüm `20.240` aday `0/40/60/85` puan ve `NO_ZONE/WAIT_ZONE/R_BAND/ZONE_USED/OPENED` kodlarını tutarlı üretti.
5. **TSİ günlük defter & takvim ayrımı:** `daily_pnl` `2026-12-03` satırı `21:00:31Z`'de doğru kesinleşti; `21:15Z` sonrasında `NAS100` `MARKET_CLOSED` ("Endeks seans arası") gösterse de açık `#117` yönetilmeye devam etti.

## Sorunlar (mekanizma ile)
1. **Açık pozisyon varken 39 sahte `SHIELD_BLOCKED: ZONE_USED` uyarısı (`src/execution/autopilot_engine.py:1090-1093, 1152-1167`, `src/storage/event_logger.py:135-148`):** `_run_cycle_impl` içinde `ZONE_USED` (`:1090`) ve `_entry_gate` (`:1095`), `SYMBOL_OPEN` (`risk_lock_block`, `:1152`) kontrolünden önce koşuyor ve `trades_blocked`'a yazılıyor; `ScanDiffTracker.record_cycle` ise `blocked` listesini fark gözetmeden her 18 sn döngüde `WARN` olarak basıyor. `#117` açıldıktan sonra fiyat `27.665,31` (`4,5× ATR`) sınırında gidip geldikçe `85 (ZONE_USED)` ↔ `60 (R_BAND)` arasında 12 kez salındı ve **39** `SHIELD_BLOCKED` uyarısı üretti. Ayrıca farklı bir bölgede yeni bir `85` çıksa `SYMBOL_OPEN` (`:1152`) `record_signal` (`:1127`) sonrasında olduğu için gereksiz `ACTIVE` sinyal de oluşurdu.
2. **`confirm` girişi + bacak uzaması sonucu geniş SL (`3,98× ATR`) ve uzak hedef (`+1.259` puan / `+%4,56`) (`src/smc/sweep_reversal.py:199-213, 237-240`):** `10:00Z` sweep sonrası fiyat `12:00Z`'de `26.993,50`'ye kadar sarktığı ve `15:00Z`'de `601,5` puanlık tek sıçramayla CHoCH'u kırdığı için `confirm` girişi bacağın tepesinden (`27.583,50`) gerçekleşti. `2R` hedef (`28.842,54`), son 7 günlük H1 tepesinin (`27.773,74`) `1.069` puan üzerinde. Karşı-olgu: `retest` modu (`FVG 27.256,74–27.388,26`) fiyat `16:00–21:42Z` arasında en düşük `27.524,76` gördüğü için işleme hiç girmeyecekti.
3. **Açık pozisyon yarınki ABD NFP verisine karşı korumasız (`src/execution/autopilot_engine.py:844, 1243-1287`):** `NewsGuard` yalnızca yeni işlem açılışını durdurur; `_manage_open_trades` haber penceresi kontrol etmez ve `evaluate_exit` SL'yi hedef fiyattan değil canlı fiyattan (`curr_price`) kapatır. `#117` kapanmazsa `04.12 16:30 TSİ` (`13:30 UTC`) üçlü **HIGH** USD verisinde (`Non-Farm Employment Change`, `Unemployment Rate`, `Average Hourly Earnings`) `$446,96` (`1R`) ile açık kalacak.
4. **`NAS100` WebSocket abonesi değil; 2 sn pozisyon yönetimi senkron REST çağrısı atıyor (`src/ingestion/live_feed.py:154-157`, `src/execution/autopilot_engine.py:590-607`):** `biquote_ws.py` `USTEC`'i desteklediği hâlde `LiveMarketEngine.ws_client` aboneliğinde yok; `manage_positions()` her 2 sn'de `fetch_biquote_quote("NAS100")` REST isteğine düşüyor (`08:32:05Z`'de tüm 5 sembolde 1 taramalık `NO_DATA` kesintisi gözlendi). Ayrıca `market_calendar.py:232` `21:15–22:00 UTC` arasını `MARKET_CLOSED` sayarken Biquote `/api/USTEC` bu pencerede 63 farklı canlı tick üretmeye devam etti.
5. **Kokpit Analizler iki küçük teşhis sapması (`src/execution/cockpit_analytics.py:201, 432-454`):** (a) `step_rband_ok = ev.code is None` olduğu için `WAIT_ZONE` elenen kurulumda `4,16× ATR` (`1–4,5` içinde) kırmızı (`ok=false`) görünüyor; (b) `live_30d_symbol` için `NAS100` ortalama R değeri **`-18,67R`** görünüyor çünkü 24.11'deki eski `BE_EXIT` `#16` işleminin daraltılmış SL riski (`$0,10`) ve `-$49,80` kapanışı (`-498,0R`) ortalamayı bozuyor.
6. **Diğer 4 sembolde `0` işlem (hata değil):** `XAUUSD` (0 sweep), `EURUSD` (3 BULL sweep, CHoCH yok), `USDJPY` (1 BULL sweep, CHoCH yok), `GBPUSD` (`09:00Z` sweep + `10:00Z` CHoCH var ama bacakta FVG boşluğu `0` olduğu için `NO_ZONE`). `Run 35` beklenen sepet frekansı (`~9,9/ay`) ile uyumlu.
7. **Operasyonel kayıtlar:** `02.12 22:45:09Z` (`03.12 01:45 TSİ`) `CIRCUIT_OVERRIDE` (`override_day: 2026-12-03`) elle basılmış; gün içi maks açık risk `-$446,96` (`-%0,89`) limitin (`-$1.500`) altında kaldığı için etkisi olmadı ve `21:00Z`'de sona erdi. `18:10:30–18:16:58Z` arasında `388` sn sunucu yeniden başlama boşluğu var.

## Önerilen Sıra

### Mevcut plan / sonraki faz adayları (strateji değişikliği — Lab ön kaydı gerekir)
1. **Açık pozisyonlar için yüksek etkili haber / NFP kalkanı (`Karar_Zinciri_Puanlama_Denetimi_2026-12-02.md`):** Yarınki `16:30 TSİ` NFP öncesi `#117` için karar (manuel izleme/kapatma) ve Lab'da haber öncesi kapatma/daraltma kuralı.
2. **Geniş bacaklı `confirm` girişleri (`retest` vs uzama sınırı):** `E19` (R bandı `3,0–5,0`) Lab'da `belirsiz` kaldı; `3,98× ATR` gibi geniş tek bacakları sınırlamak için `retest` veya bacak/CHoCH geç giriş sınırı Lab'da tek değişkenli ölçülmeli.

### Yeni operasyonel / kod düzeltmeleri (karar kuralını değiştirmez)
1. **`_run_cycle_impl` `SYMBOL_OPEN` sırası + `SHIELD_BLOCKED` tekilleştirme:** Açık pozisyonu olan sembolde `ZONE_USED` log spam'ini (`39` uyarı) ve erken `ACTIVE` sinyal riskini kaldırır.
2. **`USTEC`'i `LiveMarketEngine.ws_client` aboneliğine ekleme:** `NAS100` 2 sn pozisyon takibini senkron REST'ten WS akışına taşır.
3. **`cockpit_analytics.py` R-band step ve `BE_EXIT` 30g R düzeltmesi:** UI analiz kartındaki yanlış kırmızı `R bandı` işaretini ve `-18,67R` tarihi bozulmayı düzeltir.
