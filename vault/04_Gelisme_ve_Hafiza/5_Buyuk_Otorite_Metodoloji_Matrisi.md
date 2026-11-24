---
title: 5 Büyük SMC/OB/FVG Otoritesinin Metodoloji Matrisi
created: 2026-11-24
type: memory
tags: [otoriteler, ict, photon, phantom, mentfx, ttrades, karsilastirma]
---

# 5 Büyük SMC/OB/FVG Otoritesinin Metodoloji Matrisi

- katman:: metodoloji_analizi
- durum:: tamamlandi
- incelenen_figürler:: ICT_Photon_Phantom_MentFX_TTrades

## 1. Karşılaştırmalı Ekol Matrisi

| Kriter | 1. Michael J. Huddleston (ICT) | 2. Photon Trading (Matt Donlevey) | 3. Phantom Trading | 4. MentFX (Anton) | 5. TTrades (+ Casper SMC) |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Temel Felsefe** | Algoritmik IPDA, ERL/IRL Likidite Döngüsü | Mekanik Piyasa Yapısı (Swing vs Internal) | İşlemsel Emir Akışı (Arz mı Talep mi Kontrolde?) | Wyckoff + SMC Hibriti (4 Piyasa Evresi) | Modern Algoritmik SMC (FVG Döngüsü & CISD) |
| **HTF Bias Yöntemi** | D1/H4 20-40-60 gün lookback, Dış/İç Likidite | H4 Swing BOS (Sadece mum gövde kapanışıyla) | FLOR Kırılımı (Son talep/arz noktasının çöküşü) | HTF MentBlock dış likidasyon (Outer Liq.) | Daily Bias $\to$ H1 Yapı $\to$ M15 CISD |
| **OB / FVG Kriteri** | Sweep + Displacement + FVG. MT %50 kuralı | Extreme vs Decisional. Decisional için sweep şartı | 6 POI tipi; %50 gövde rafinasyonu | Blokta kurumsal emilim ve arkasında dengesizlik | 3-POI Hiyerarşisi: Önce FVG, yoksa Extreme |
| **Tuzak (IDM) Filtresi** | Likidite süpürmeyen OB; Dealing Range'in yanlışı | **IDM Kuralı:** BOS sonrası ilk iç tepe/dip tuzaktır | Likidite almayan Decisional doğrudan tuzaktır | Likidite bulutlarının önündeki retail bloklar | CE (%50) seviyesi gövdeyle ihlal edilen FVG'ler |
| **Giriş Modeli** | 2022 Modeli (MSS + FVG), OTE (%62-%79 Fib) | Confirmation Entry (M15 i-CHoCH + IDM sweep) | Single / Double Confirmation (M15 FLOR break) | Double MentBlock (Micro-sweep + micro-BOS) | CISD (Zıt mum serisi üstünde gövde kapanışı) |
| **Gövde vs Fitil** | MSS/MT için gövde kapanışı; sweep için fitil | Swing BOS için **kesinlikle gövde kapanışı** şart | FLOR ve yapı değişimi için gövde kapanışı | Dış likidasyon için gövde; emilim için fitil | CISD ve FVG ihlali için **kesinlikle gövde kapanışı** |
| **12-72h Bot Uygunluğu**| 7/10 (Sezgiye açık) | **9.5/10 (Tamamen mekanik if/else)** | 8.5/10 (Sistematik FLOR) | 6.5/10 (Görsel Wyckoff) | **10/10 (Kusursuz Boolean)** |

## 2. Bizim Sisteme Enjekte Edilen Hibrit Sentez
1. **Bias Belirleme (ICT + Photon):** Günlük trend yönü ve H4 gövde kapanışlı Swing BOS ile ana akım belirlenir. Premium/Discount filtresi ters yönlü işlemleri engeller.
2. **Tuzak Eleme (Photon + Phantom):** Fiyat bir BOS yaptıktan sonra ilk oluşan OB'ye asla emir verilmez. İnducement (IDM) süpürülmeden POI aktifleşmez.
3. **Mekanik Giriş Tetikleyicisi (TTrades):** Sübjektif CHoCH çizgileri yerine, M15 zaman diliminde son ters renkli mum serisinin üzerine gövdeyle kapanan **CISD mumu** aranır.

## İlgili Notlar
- [[02_Cekirdek_Moduller/SMC_Algoritmik_Motor]] — Formüller ve kurallar.
- [[02_Cekirdek_Moduller/CISD_Giris_Tetikleyicisi]] — TTrades CISD modeli.
- [[02_Cekirdek_Moduller/Tuzak_ve_Inducement_Filtresi]] — İnducement mantığı.
