---
title: AI Rejim Tespiti ve Setup Skorlama Katmanı
created: 2026-11-24
type: module
tags: [ai, ml, hmm, catboost, rejim, skorlama]
---

# AI Rejim Tespiti ve Setup Skorlama Katmanı

- katman:: ai_ml
- durum:: taslak_onaylandi
- modeller:: Gaussian_HMM_ve_CatBoost

## 1. Neden Saf Kural Tabanlı SMC Yetmiyor?
Quant testleri, piyasa rejimi gözetmeksizin her OB/FVG oluşumunda emir atmanın beklenen değerinin (expectancy) negatif olduğunu göstermiştir.
AI katmanımız iki aşamalı bir süzgeç görevi görür:
1. **Rejim Filtresi (HMM):** "Şu an piyasa kurumsal trendde mi, dar konsolidasyonda mı, yoksa kontrolsüz haber şokunda mı?"
2. **Setup Skorlayıcı (CatBoost):** "Oluşan bu spesifik formasyonun 1:2 R:R hedefine ulaşma olasılığı nedir?"

## 2. Gaussian HMM ile 3-Durumlu Piyasa Rejimi (`hmmlearn`)
Girdi özellikleri: Log-getiriler, Parkinson volatilite tahmini, H1 ATR / H4 ATR oranı.
- **Durum 0 (Düşük Volatilite / Range):** Likidite avı aşaması. Range sınırlarında sweep modelleri aktiftir, breakout modelleri kapatılır.
- **Durum 1 (Genişleme / Trend):** Kurumsal yönsel akış. BOS ve FVG devam işlemleri için en kârlı rejimdir.
- **Durum 2 (Volatil Şok / Kaos):** CPI/NFP haberleri, jeopolitik kırılmalar. **YENİ İŞLEM AÇILMASI TAMAMEN DONDURULUR.**

## 3. CatBoost Setup Skorlama Modeli
Her SMC sinyali oluştuğunda tabloya bir özellik vektörü çıkarılır:
- `htf_trend_alignment` : D1/H4 trend uyumu (1/0)
- `poi_depth_fib` : Fibo seviyesi (0.618 - 0.786)
- `idm_swept` : İnducement süpürüldü mü? (1/0)
- `displacement_ratio` : Gövde / ATR oranı
- `volume_delta_absorption` : CVD uyumsuzluğu var mı? (1/0)
- `killzone_alignment` : Londra/NY Killzone saati mi? (1/0)

**Karar Kuralı:** Modelin ürettiği kalibre edilmiş kazanma olasılığı:
$$P(\text{Win} \ge 1:2 \text{R}) \ge 0.68 \quad \land \quad \text{Beklenen Değer (EV)} > 0.40$$
Eşik altındaki tüm sinyaller otomatik olarak iptal edilir. Model kararları SHAP değerleriyle loglanır.

## İlgili Notlar
- [[01_Mimari/Durum_Makinesi_FSM]] — AI_VALIDATION durumu.
- [[03_AI_ve_Filtreler/Haber_Kalkani_ve_Swap_Yonetimi]] — Haber karartması ve emir akışı.
- [[04_Gelisme_ve_Hafiza/Quant_ve_Topluluk_Tuzaklari]] — Overfitting tuzakları.
