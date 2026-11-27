---
title: BT Mutabakat 2026-11-27
created: 2026-11-27
type: backtest_validation
tags: [backtest, V4, mutabakat]
---

# V4 Canlı ↔ Backtest Mutabakatı (26.11 03:17 → 27.11 03:00 TSİ)

- sonuc:: KALDI
- giris_uyumu:: 0.625 (eşik 0,80; ±20 dk, aynı sembol + yön)
- cikis_uyumu:: 1.0 (eşik 0,80)
- kadans:: 1 dk · canlı işlem 8 · BT işlem 7
- baslangic_durumu:: açık [96], cooldown {}, bölge 0
- engellemeler:: {'ZONE_USED': 612}

## Eşleşen işlemler

| Canlı | Sembol | Yön | Canlı giriş (TSİ) | BT giriş | Δ dk | Canlı çıkış | BT çıkış |
|---|---|---|---|---|---|---|---|
| #98 | NAS100 | BUY | 26.11 08:32 | 26.11 08:32 | 0.6 | SL_HIT | SL_HIT |
| #100 | EURUSD | BUY | 26.11 10:45 | 26.11 10:31 | 14.0 | SL_HIT | None |
| #102 | XAUUSD | SELL | 26.11 13:18 | 26.11 13:36 | 18.0 | SL_HIT | SL_HIT |
| #103 | NAS100 | BUY | 26.11 15:41 | 26.11 15:42 | 0.1 | SL_HIT | SL_HIT |
| #104 | XAUUSD | BUY | 26.11 17:31 | 26.11 17:32 | 0.6 | SL_HIT | SL_HIT |

## Yalnızca canlıda

- #97 XAUUSD BUY 26.11 05:21 → SL_HIT
- #99 XAUUSD SELL 26.11 09:16 → SL_HIT
- #101 GBPUSD BUY 26.11 12:22 → SL_HIT

## Yalnızca backtestte

- XAUUSD BUY 26.11 07:33 → SL_HIT
- GBPUSD BUY 26.11 10:32 → None

## Açıklamalar

**Çıkış uyumu 5/5.** #100 canlıda pencere sonrasında (27.11 09:17 TSİ) kapandı, BT'de pencere sonunda açık; ikisi de "pencere içinde açık" sayılır (ölçüm kuralı düzeltildi).

**Giriş uyumsuzlukları (3 canlı, 2 BT) — hepsi eşik sınırında:**
- Eşleşmeyen 3 canlı girişin (#97, #99, #101) üçü de canlıda **tam 75 puanla** (eşik) açıldı. BT tarafındaki 2 fazla giriş de 75 puanla açıldı; ±1 dk içinde puan 60–75 arasında oynuyor.
- Kapanmış H1 mum farkı (Biquote − Dukascopy, 26.11, 35 mum): EURUSD/GBPUSD ≈ 0,2–0,3 pip, XAUUSD ort. 0,13 $ (en fazla 0,77 $). Saat hizası doğru (±1 saat kaydırınca fark 100 kat artıyor).
- Puanlama ikili eşiklerden (RSI bantları, OB teması, EMA mesafesi %0,8) oluştuğu için çok küçük fiyat farkları 75 sınırındaki kararları çevirebiliyor. Bu bir kod hatası değil, **veri kaynağı duyarlılığı** bulgusudur.
- **NAS100 farklı enstrüman:** Biquote USTEC ile Dukascopy USATECHIDXUSD arasında ortalama +16, en fazla 65 puan fark var (sabit değil). NAS seviyeleri (OB, SL, TP) iki kaynakta farklı çıkar.
- 26.11 için tam canlı girdiler yeniden kurulamıyor: Biquote mum kaydı 25.11 07:00'de başladı (50 mumun tamamı 27.11 sabahı doldu), karar günlüğü 27.11 13:47'de başladı.

**Sonraki adım:** 27.11 13:47 sonrası karar günlüğü (canlının gördüğü mumların birebiri) + Dukascopy 27–28.11 günleri inince V4 bu pencerede tekrarlanır; aynı zamanda girdi paritesi (günlük mumları ↔ Dukascopy mumları, aday puanı farkı) ölçülür. Eşik sınırı duyarlılığı backtest sonuçlarının yorumunda belirsizlik kaynağı olarak not edilir.
