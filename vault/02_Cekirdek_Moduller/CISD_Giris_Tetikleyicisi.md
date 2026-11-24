---
title: TTrades CISD ve Giriş Tetikleyicileri
created: 2026-11-24
type: module
tags: [tetikleyici, cisd, ttrades, candle2, giris_onayi]
---

# TTrades CISD ve Giriş Tetikleyicileri

- katman:: giris_tetikleyicisi
- durum:: taslak_onaylandi
- kaynak:: TTrades_ve_Casper_SMC

## 1. Neden Klasik CHoCH Yerine CISD?
Klasik CHoCH tespitinde "hangi dalgalanma tepesi esas alınmalı?" sorusu sübjektif kalır ve algoritmada karmaşık fraktal arama gerektirir.
TTrades tarafından geliştirilen **CISD (Change in State of Delivery)** konsepti, saf matematiksel ve boolean bir kural sunar:
- **CISD Tanımı:** Fiyat POI'ye ulaştıktan sonra, son ardışık zıt renkli mum serisinin açılış/ekstrem seviyesinin üzerinde/altında **MUM GÖVDESİNİN KAPANMASI (Body Closure)** şartıdır.

```
Düşüş Serisi (Bearish Delivery):
[Kırmızı 1] -> [Kırmızı 2] -> [Kırmızı 3 (Dip - POI Tap)]
                                  │
                                  ▼
[Yeşil İtki Mumu]: Kırmızı serinin en yüksek açılış seviyesinin ÜZERİNDE GÖVDEYLE KAPANDI!
               --> BU MUM CISD MUMUDUR (State of Delivery Bullish'e Döndü).
```

## 2. Candle 2 Closure Modeli (Mekanik Süpürme Kuralı)
- **Mum 1 (C1):** Referans seviyeyi oluşturur.
- **Mum 2 (C2):** C1 seviyesini fitille deler (Sweep), fakat mum kapanışı C1 seviyesinin İÇİNDE gerçekleşir (**Sweep and Close Inside**).
- Bu kapanış, kurumsal reddi mekanik olarak onaylar ve Mum 3'ün yönsel itkisini dikte eder.

## 3. İki Kademeli Giriş Protokolü (M15 Tetikleyici)
1. **Adım 1:** Fiyat H1 POI'ye dokunduğunda M15 grafiğinde CISD mumu aranır.
2. **Adım 2:** CISD mumu ardında bir M15 FVG bırakmışsa:
   - **Limit Emir:** M15 FVG'nin proximal çizgisine veya %50 Consequent Encroachment (CE) seviyesine yerleştirilir.
   - **Piyasa Emri Alternatifi:** FVG çok dar ise CISD mumu kapandığı anda market emri verilir.
   - **Stop Loss:** CISD fitilinin ucunun $0.5 \times \text{ATR}$ arkasına yazılır.

## İlgili Notlar
- [[01_Mimari/Durum_Makinesi_FSM]] — FSM içindeki LTF_CONFIRMATION adımı.
- [[02_Cekirdek_Moduller/Risk_ve_Yurutme_Motoru]] — Pozisyon açıldıktan sonraki risk yönetimi.
