---
title: Lab — Beklenen Doğruluk ve Karar Doğrulama Protokolü (26.11.2026)
created: 2026-11-26
type: research
tags: [lab, backtest, ab_test, beklenti, istatistik]
---

# Lab — Beklenen Doğruluk ve Karar Doğrulama Protokolü

- durum:: plan_rev2
- katman:: arastirma
- plan:: `.hermes/plans/2026-11-26_102500-smc-lab-uygulama-plani.md` (rev2)
- ilgili:: [[01_Mimari/SMC_Simulasyon_Mimarisi]], [[Kaynak_Dogrulama_SMC_2026-11-26]], [[Tam_Sistem_Analizi_ve_Puanlama_2026-11-26]]

## rev2 kritik eksikler (özet)
- G1 Canlı veri paritesi (Biquote H4: 00/04/08 UTC, D1: 00:00 UTC; 1h derinliği 169 mum)
- G2 Canlı kurallar simülatörde birebir
- G3 Takvim günü blok bootstrap
- G4 ASK mumlarından gerçek spread + maliyet duyarlılığı
- G5 Ön kayıt + commit/veri hash'i
- G6 Canlı izleme ve otomatik geri çekme
- G7 Test fikstürleri
- G8 Tek gösterge kaynağı
- G9 Karar defteri + A/B ekranı

## Beklenen doğruluk
| Metrik | Şimdi | Geliştirme sonrası | Güven |
|---|---|---|---|
| Tespit doğruluğu (tanıma uyum) | OB temaslarının %5,8'i | ~%100 (altın + önek testleri) | Yüksek |
| Lookahead / tekrar boyama | Var | 0 | Yüksek |
| Sinyal sıklığı | H1 mumlarının %25–28'i | Sembol başına haftada ~0,5–2 | Orta |
| Kazanma oranı (2R) | %28–34 | %30–38 | Orta (literatür şans düzeyi) |
| Beklenti / işlem | −0,08R (canlı ≈ −33 $/işlem) | Kanonik modeller −0,13…+0,05R. Kapıyı geçen olursa GA > 0; geçen olmazsa işlem yok (0R) | Düşük–orta |
| DD | — | Killzone/HTF ile −%30–45 | Orta |

**Yorum:** Kesin kazanç tespit doğruluğunda. Tahmin doğruluğunda gerçekçi artış +0–4 puan kazanma oranı. +5 puanın üstündeki her sonuç OOS ve holdout'ta doğrulanana kadar şüphelidir.

## Karar doğrulama (A/B)
1. Tek değişkenli spec karşılaştırması: aynı veri, maliyet ve tohum.
2. Eşleştirilmiş Δ beklenti + takvim günü blok bootstrap GA.
3. Kabul kuralı:
   - Performans kararı: Δ GA alt > 0 ve walk-forward pencerelerinin ≥ %60'ında Δ > 0.
   - Güvenlik kararı: Δ GA alt > −0,03R ve DD iyileşmesi.
4. Holdout yalnızca son aday için, bir kez.
5. Her karar karar defterine yazılır; reddedilenler de.
6. Ölçülemeyenler (haber filtresi, veri kaynağı) gölge modda ileriye dönük ölçülür.

**Ölçülebilir en küçük fark:** n=200 → ±0,20R · n=750 → ±0,10R · n=3000 → ±0,05R.
