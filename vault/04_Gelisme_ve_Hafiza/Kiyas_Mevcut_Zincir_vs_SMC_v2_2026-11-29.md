# Kıyas: Mevcut zincir vs SMC v2 taslağı (2026-11-29)
durum:: ön ölçüm (Lab değil)
katman:: strateji
donem:: 2023-01-01 → 2026-08-01 (kilitli dönem açılmadı)

Betik: `araştırma/Hermes Araştırma/smc2_kiyas_compare_h1.py` — her H1 kapanışında yalnızca kapanmış mumlarla karar, M1 yolunda SL/TP (aynı dakikada ikisi → SL), maliyet = girişteki spread/R, sembol başına tek işlem. Kalkan/haber/cooldown yok.
Simülatör doğrulaması: mevcut zincir burada 8,36 işlem/gün, %32,8, net −0,060R; Lab BASE koşu 18: 8,4, %32,9, −0,065R → uyumlu.
SMC v2 parametreleri `.hermes/plans/2026-11-28_234001-smc-v2-tek-zincir.md` ön kayıt tablosundan, **değiştirilmeden**.

| Ölçü | Mevcut zincir | SMC v2 |
|---|---|---|
| İşlem (gün başı) | 7791 (8,36) | 484 (0,52) |
| Kazanma | %32,8 | %31,0 |
| Brüt R/işlem | −0,015 | −0,070 |
| Maliyet R/işlem | 0,044 | 0,031 |
| Net R/işlem [%95 GA] | −0,060 [−0,092; −0,029] | −0,101 [−0,226; +0,022] |
| Toplam net R | −467 | −49 |
| Maks. düşüş | 489 R | 53,5 R |
| En uzun kayıp serisi | 22 | 10 |
| Pozitif ay | 9/43 | 15/43 |

- Δ (v2 − mevcut) = −0,041R [−0,173; +0,088] → **fark yok / belirsiz**.
- v2 rastgeleye göre (2R/1R'de rastgele brüt ≈ 0): −0,07R → kenar yok.
- v2 sembol: XAU +0,025 (113), EUR −0,064, GBP −0,162, JPY −0,109, NAS −0,242. Yıl: 2023 −0,005, 2024 −0,187, 2025 +0,004, 2026 −0,262.
- v2 kırılım: BOS −0,060 (269), CHoCH −0,152 (215). Medyan stop 1,64 ATR.
- Kod dağılımı (saat): NO_ZONE 83 567, WAIT_ZONE 8 598, R_BAND 70.
- Mevcut zincirde OB metni geçen işlemler (6826) −0,055R: OB teması tek başına ayırt etmiyor.

Sonuç: v2 işlem başına daha iyi değil (belirsiz); kazancı **daha az işlem, ~10 kat az toplam kayıp ve düşüş, daha düşük maliyet/R** ve mimari tutarlılık. Bu veride parametre ayarı yapılmamalı (aynı IS dönemi → aşırı uyum); değişiklik yeni ön kayıtla.
Bağlantılar: [[04_Gelisme_ve_Hafiza/Durum_Analizi_BT_Lab_ve_SMC_Plani_2026-11-28]]
