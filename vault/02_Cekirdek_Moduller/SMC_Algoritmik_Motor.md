---
title: SMC Algoritmik Motoru ve Matematiksel Formüller
created: 2026-11-24
type: module
tags: [smc, formuller, fvg, orderblock, bos, choch, displacement]
---

# SMC Algoritmik Motoru ve Matematiksel Formüller

- katman:: smc_cekirdek
- durum:: hazir_referans_kodlanmis
- referans_kod:: `research/smc_algorithmic_engine_reference.py`

## 1. Displacement (Kurumsal Hacimli Mum)
Bir mumun sıradan bir hareket yerine kurumsal itki sayılması için 2 katı gövde ve kısa fitil şartı:
- $\text{Body}_i > \text{SMA}(\text{Body}, 5)_i$
- $\text{Body}_i \ge 1.2 \times \text{ATR}(14)_i$
- $\text{UpperWick}_i \le 0.36 \times \text{Body}_i \quad \land \quad \text{LowerWick}_i \le 0.36 \times \text{Body}_i$

## 2. Fair Value Gap (FVG) ve Consequent Encroachment (CE %50)
Üç mumlu dengesizlik yapısı:
- **Bullish FVG:** $\text{Low}_i > \text{High}_{i-2} \ \land \ \text{Close}_{i-1} > \text{High}_{i-2}$
- **Bearish FVG:** $\text{High}_i < \text{Low}_{i-2} \ \land \ \text{Close}_{i-1} < \text{Low}_{i-2}$
- **Consequent Encroachment (CE %50):** 
  $$\text{CE} = \frac{\text{Low}_i + \text{High}_{i-2}}{2} \quad (\text{Bullish}) \qquad \text{veya} \qquad \frac{\text{High}_i + \text{Low}_{i-2}}{2} \quad (\text{Bearish})$$
- **Adaptif Boyut Eşiği:** $\text{GapSize} \ge 0.5 \times \text{ATR}(14)_i$. Küçük boşluklar gürültü sayılarak elenir.

## 3. Order Block (OB) ve Mean Threshold (MT %50)
- Yapısal kırılımdan (BOS/CHoCH) hemen önceki son ters konsolidasyon mumu.
- **Outlier Filtresi:** $(\text{High}_k - \text{Low}_k) < 2.0 \times \text{ATR}$ (Haber fitilleri elenir).
- **Mean Threshold (MT %50):** Fitil uçları değil, mum gövdesinin tam orta noktasıdır:
  $$\text{MT} = \frac{\text{OB.Open} + \text{OB.Close}}{2}$$
- **Mitigasyon:** Fiyatın MT seviyesine fitil atıp tepki vermesi.
- **Geçersizlik (Breaker Block):** Mum gövdesinin OB seviyesini ters yönde kırması. İptal edilen blok ters yönlü direnç/destek haline gelir.

### 3.1 Uygulama durumu (26.11.2026)
- `structure_engine.detect_structure_and_obs`: OB mumundan sonra bir **gövde kapanışı** uzak kenarın ötesindeyse `invalidated=True` olur (fitil geçişi süpürmedir, geçersizlik değildir).
- `has_swept_liquidity` / `is_extreme` artık sabit `True` değil; gerçek tespit henüz yok, varsayılan `False`.
- Screener yalnızca geçerli OB'lere temas puanı verir ve adaya `ob_top/ob_bottom/ob_created_at` yazar. Otopilot bölge başına tek işlem açar (KV `traded_zones`, 7 gün).

## 4. Break of Structure (BOS) vs Change of Character (CHoCH)
- **BOS (Trend Devamı):** Mevcut trend yönündeki bir önceki Swing High/Low seviyesinin kırılması.
- **CHoCH (Trend Dönüşü):** Trend yönünün tersine ilk defa gerçekleşen karşıt Swing kırılımı.
- **Katı Kural:** Kırılımın geçerli sayılması için **MUM GÖVDESİNİN (Body Close)** seviyenin üzerinde/altında kapanması ZORUNLUDUR. Sadece fitille geçilmesi BOS değil, likidite süpürmesidir (Sweep).

## 5. Premium, Discount ve OTE
- $\text{Equilibrium} = (\text{RangeHigh} + \text{RangeLow}) / 2$.
- Sadece **Discount (<%50)** bölgesinde Bullish OB/FVG aranır.
- Sadece **Premium (>%50)** bölgesinde Bearish OB/FVG aranır.
- **OTE (Optimal Trade Entry):** Fibonacci %61.8 - %78.6 aralığı.

## Uygulama Durumu (25.11.2026 denetimi)
- uygulama_uyumu:: kismi — FVG tanımı uygun; OB tanımı, OB yaşam döngüsü, sweep/IDM, Premium/Discount ve HTF bias kodda yok veya sabit kodlu.
- Ayrıntı ve ölçümler: [[04_Gelisme_ve_Hafiza/SMC_Uygunluk_Denetimi_OB_FVG_2026-11-25]]

## İlgili Notlar
- [[02_Cekirdek_Moduller/Tuzak_ve_Inducement_Filtresi]] — Hangi OB tuzak, hangisi geçerli?
- [[02_Cekirdek_Moduller/CISD_Giris_Tetikleyicisi]] — M15 mum kapanış tetikleyicisi.
- [[04_Gelisme_ve_Hafiza/5_Buyuk_Otorite_Metodoloji_Matrisi]] — 5 figürün karşılaştırması.
