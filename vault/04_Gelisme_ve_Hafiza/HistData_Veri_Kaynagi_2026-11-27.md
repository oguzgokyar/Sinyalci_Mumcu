---
title: HistData Veri Kaynağı (Backtest M1)
created: 2026-11-27
type: memory
tags: [backtest, veri, histdata, dukascopy, saat-dilimi]
---

# HistData Veri Kaynağı — Backtest M1 verisi (27.11.2026)

## Neden
Dukascopy gün dosyaları IP'mize sınırlı yanıt veriyordu: 30 sn zaman aşımı, 503, bağlantı kesilmesi.
3 paralel iş parçacığında başarısız deneme başarılıyı geçti (245/221). 6.620 gün dosyası için tahmini süre ~102 saatti.

## Ne yapıldı
- `src/backtest/market_data/histdata.py`:
  - Sayfadaki gizli form alanları (`tk` indirme anahtarı) okunur ve `get.php`'ye POST edilir. Yanıt ZIP; içindeki CSV çözülür.
  - Geçmiş yıllar **yıllık**, içinde bulunulan yıl **aylık** dosya olarak iner. Aylık adres geçmiş yıllar için boş `tk` döner.
  - Ek paket kullanılmadı. `dmidlo/histdata.com-tools` uygun değil: M1 desteği kaldırılmış (yalnızca tick) ve Temporal çalışma zamanı gerektiriyor.
- Depo: `data/market/m1/{SYM}/HDBID/{YYYY-MM}.parquet` + `.done`.
  - Dukascopy BID'den ayrı tutulur.
  - `store.write_month(..., merge, mark_done)` kullanılır.
  - NY→UTC dönüşümüyle komşu aya taşan saatler o aya eklenir, ama o ay kendi arşivi inmeden tamamlanmış sayılmaz.
- `loader.py` — BID kaynağı **ay bazında** seçilir, bir ay içinde kaynaklar karışmaz:
  1. Dukascopy ayı tamamsa → Dukascopy
  2. Değilse HistData varsa → HistData
  3. Değilse → Dukascopy'nin kısmi günleri
- Spread kuralları:
  - ASK (gerçek spread) yalnızca Dukascopy BID ile eşlenir.
  - HistData aylarında saatlik spread modeli kullanılır. Model Dukascopy BID+ASK örnek günlerinden kurulur.
- `scripts/bt_fetch_histdata.py`: plan çıkarır, arşivler arası 4 sn bekleyerek indirir, ayları yazar, Dukascopy paritesini raporlar (`data/market/histdata_status.json`).
- `scripts/bt_fetch.py`:
  - `--timeout` (varsayılan 90 sn).
  - HistData ayı inmişse Dukascopy BID yalnızca spread örnek günlerinde istenir. Eski davranış `--ignore-histdata` ile korunur.
  - İş sayısı 6.620'den 1.080'e düştü. Yeniden başlatma komutu: `--workers 1 --base-pause 4`.

## Doğrulama
- **Kapsam:** 65 arşiv, 0 hata, ~5 dk. 5 sembol × 46 ay (2023-01 → 2026-10), sembol başına 1,27–1,38 milyon M1 mum, toplam 86 MB.
- **Saat dilimi tuzağı:** HistData belgesi "EST, yaz saati yok" diyor, ama veri **New York duvar saati (DST dahil)**.
  - Kanıt 1: Haftalık FX açılışı ham veride kışın da yazın da Pazar 17:00. Altın 18:00.
  - Kanıt 2: Sabit +5 saat dönüşümü, Temmuz 2026 Dukascopy paritesinde −60 dk kayma verdi.
  - Düzeltme: `America/New_York` → UTC.
- **Parite** (Dukascopy BID, Temmuz 2026 ve Kasım günleri). Hepsinde kayma **0 dk**:

  | Sembol | Ortak dakika | Ortalama mutlak kapanış farkı |
  |---|---|---|
  | EURUSD | 47.932 | 0 |
  | GBPUSD | 32.481 | 0 |
  | USDJPY | 32.437 | 0,000028 |
  | XAUUSD | 31.252 | 0,0019 $ |
  | NAS100 | 30.277 | 0,017 puan |

  HistData ile Dukascopy BID aynı fiyat akışına sahip görünüyor.
- **Testler:** +27 test (`tests/backtest/test_histdata*.py`). Tam paket **340 passed**.

## Sınırlar / doğrulanmayanlar
- Kış dönemi parite ile değil, haftalık açılış saatiyle doğrulandı. Dukascopy kış günleri yavaşlatma yüzünden alınamadı.
- HistData'da hacim 0'dır. `load_m1` hacimsiz *düz* (O=H=L=C) mumları eler; fiyat yolu için kayıp yok.
- Bu ay (Kasım 2026) HistData'da yok. Bu ay için Dukascopy günleri kullanılır.
- HistData ücretsizdir ve trafik desteği ister. Nazik kullanılmalı.
