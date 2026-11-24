---
title: Sinyalci Mumcu - Ana Dizin ve Sistem Hafızası
created: 2026-11-24
updated: 2026-11-24
type: index
tags: [index, mimari, smc, forex, emtia]
---

# Sinyalci Mumcu — Sistem Hafıza ve Mimari Kataloğu

> **Sinyalci Mumcu:** 12-72 saatlik swing / intraday-swing vadede Forex (EURUSD, GBPUSD) ve Emtia (XAUUSD / Altın, Brent) piyasalarında kurumsal **Order Block (OB)** ve **Fair Value Gap (FVG)** konseptlerini; **Photon Trading İnducement**, **TTrades CISD Tetikleyicisi**, **Gaussian HMM Rejim Tespiti** ve **CatBoost Setup Skorlaması** ile birleştiren prodüksiyon seviyesinde algoritmik trade sistemidir.

---

## 01. Sistem Mimarisi & Altyapı
- [[01_Mimari/Sistem_Mimarisi]] — Çoklu zaman dilimi (D1 $\to$ H4 $\to$ H1 $\to$ M15) hiyerarşisi ve genel veri akışı.
- [[01_Mimari/Veri_ve_Depolama_Plani]] — MT5/cTrader beslemesi, Redis (hot) + QuestDB (warm) + DuckDB (cold) katmanları ve sıfır lookahead garantisi.
- [[01_Mimari/Durum_Makinesi_FSM]] — 11 aşamalı işlem yaşam döngüsü (`SCAN_BIAS` $\to$ `WAIT_POI_TAP` $\to$ `LTF_CONFIRM` $\to$ `IN_POSITION`).

## 02. Çekirdek Modüller (SMC & İnfaz)
- [[02_Cekirdek_Moduller/SMC_Algoritmik_Motor]] — Displacement, FVG (CE %50), OB (Mean Threshold %50), BOS/CHoCH ve OTE matematiksel kuralları.
- [[02_Cekirdek_Moduller/Tuzak_ve_Inducement_Filtresi]] — Photon & Phantom İnducement (IDM) kuralı; likidite süpürmeyen tuzak OB'lerin elenmesi.
- [[02_Cekirdek_Moduller/CISD_Giris_Tetikleyicisi]] — TTrades CISD (Change in State of Delivery) ve Candle 2 Closure objektif tetikleme modelleri.
- [[02_Cekirdek_Moduller/Risk_ve_Yurutme_Motoru]] — Sabit %0.75-1.0 risk, dinamik ATR stop-loss, 1:2.0R'da %50 kâr realizasyonu ve runner izleme.

## 03. AI / ML & Piyasa Kalkanları
- [[03_AI_ve_Filtreler/AI_Rejim_ve_Skorlama_Katmani]] — 3 durumlu Gaussian HMM (Range, Trend, Şok) ve CatBoost setup skorlayıcı ($P(\text{Win}) \ge 0.68$).
- [[03_AI_ve_Filtreler/Haber_Kalkani_ve_Swap_Yonetimi]] — Yüksek etkili haber karartması (±30-45 dk), XAUUSD 21:00 seans molası ve Çarşamba Triple Swap kalkanı.
- [[03_AI_ve_Filtreler/Basari_Artirma_ve_SMT_Korelasyonu]] — SMT Divergence (EURUSD/DXY, XAUUSD/US10Y), CME vadeli veri, kısıtlılıklar ve altın denge formülü.

## 04. Geliştirme Hafızası & Metodoloji Sentezi
- [[04_Gelisme_ve_Hafiza/5_Buyuk_Otorite_Metodoloji_Matrisi]] — ICT, Photon, Phantom, MentFX ve TTrades metodolojilerinin karşılaştırmalı analizi.
- [[04_Gelisme_ve_Hafiza/Quant_ve_Topluluk_Tuzaklari]] — r/algotrading verileri (%48-52 placebo oranı), lookahead bias, geciken OB'ler ve spread patlamaları.
- [[04_Gelisme_ve_Hafiza/Gelistirme_Kurallari_ve_Invariantlar]] — Proje boyunca asla ihlal edilmeyecek kurallar ve kontrol listesi.

---

## Dataview Durum Sorgusu

```dataview
TABLE durum AS "Geliştirme Durumu", katman AS "Mimari Katman", zaman_dilimi AS "Zaman Dilimi"
FROM ""
WHERE katman != null
SORT file.name ASC
```
