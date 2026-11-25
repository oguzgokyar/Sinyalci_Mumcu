---
title: 11 Aşamalı Durum Makinesi (State Machine - FSM)
created: 2026-11-24
type: architecture
tags: [fsm, durum_makinesi, yurutme, is_akisi]
---

# 11 Aşamalı Durum Makinesi (State Machine - FSM)

- katman:: mimari
- durum:: taslak_onaylandi
- calisma_dongusu:: 12_ila_72_saat

## 1. Durum Makinesi Akış Şeması

```
[0. BOOT / RECONNECT]
       │
       ▼
[1. SCAN_BIAS (D1/H4)] ──────(Yön Belirsiz / Konsolidasyon)───> [Bekle 1 Saat]
       │ (H4 Swing BOS Gövde Kapanışıyla Netleşti)
       ▼
[2. POI_MAPPING (H1)]
       │ (Discount/Premium Unmitigated FVG/Extreme OB Bulundu, IDM Kontrol Edildi)
       ▼
[3. WAIT_POI_TAP] ───────────(Fiyat POI'ye Dokundu)───────────> [4. LTF_CONFIRMATION (M15)]
                                                                        │
                                (4 Saat İçinde Onay Yok / Yapı İhlal)   │ (M15 CISD + FVG Geldi)
                                ◄───────────────────────────────────────┘
                                                                        │
                                                                        ▼
                                                             [5. AI_VALIDATION]
                                                                        │
                                   (HMM Şok Rejimi VEYA CatBoost P < 0.68 VEYA Haber Blackout)
                                   ┌────────────────────────────────────┴────────────────────┐
                                   ▼                                                         ▼
                             [REDDET / PAS GEÇ]                                     [6. ORDER_DISPATCH]
                                                                                             │ (Limit Emir + Hard SL/TP)
                                                                                             ▼
                                                                                   [7. PENDING_ACTIVE]
                                                                                             │
                                                        (6 Saat Doldu / Retest Gelmedi)      │ (FILLED)
                                                        ◄────────────────────────────────────┘
                                                                                             │
                                                                                             ▼
                                                                                   [8. IN_POSITION]
                                                                                             │
                                                               ├──(SL Vuruldu)───────────────┼──> [11. POST_TRADE]
                                                               │                             │
                                                               │                             ▼ (1:2.0R Seviyesine Ulaşıldı)
                                                               │                   [9. RISK_FREE_SCALE]
                                                               │                             │ (%50 TP1 Alındı, SL -> BE+1 Pip)
                                                               │                             ▼
                                                               │                   [10. RUNNER_TRAIL]
                                                               │                             │
                                                               └──(TP2 / Trail / 72h Süre)───┴──> [11. POST_TRADE]
```

## 2. Durum Açıklamaları ve Geçiş Şartları
1. **`BOOT / RECONNECT`:** Broker API (MT5) bağlantısı kontrol edilir, açık pozisyonlar ve bekleyen emirler hafızaya alınır.
2. **`SCAN_BIAS`:** D1 ve H4 grafiklerinde Swing BOS kontrol edilir. Gövde kapanışı şarttır.
3. **`POI_MAPPING`:** H1 grafiğinde unmitigated FVG ve Extreme OB haritalanır. İnducement süpürülmemiş ara OB'ler elenir.
4. **`WAIT_POI_TAP`:** Fiyatın H1 POI'nin Consequent Encroachment (%50) veya Mean Threshold seviyesine dokunması beklenir.
5. **`LTF_CONFIRMATION`:** M15'te ters renkli mum serisi üzerine gövde kapanışı (TTrades CISD) ve yeni M15 FVG aranır.
6. **`AI_VALIDATION`:** HMM volatilite şokunda değilse, CatBoost başarı skoru $\ge 0.68$ ise ve 45 dk içinde High-Impact kırmızı haber yoksa onay verilir.
7. **`ORDER_DISPATCH`:** M15 FVG sınırına limit emir girilir. Stop Loss, manipülasyon fitilinin arkasına yazılır.
8. **`PENDING_ACTIVE`:** Emir 6 saat içinde dolmazsa veya yapı bozulursa iptal edilir.
9. **`IN_POSITION`:** Pozisyon canlı olarak takip edilir.
10. **`RISK_FREE_SCALE`:** 1:2.0R sağlandığında pozisyonun %50'si kapatılır, SL başabaş + 1 pipe çekilir. **Not:** Otopilot paper akışı bunu kullanmaz; TP1'de tam kapanış yapar ([[04_Gelisme_ve_Hafiza/TP1_Tam_Kapanis_ve_2sn_Yonetim]]).
11. **`RUNNER_TRAIL & POST_TRADE`:** Kalan %25 runner H1 swing dipleri/tepeleri boyunca taşınır; metrikler DuckDB'ye işlenir.

## 3. Uygulamadaki Gerçek Durum ve Sinyal Katmanı (24.11.2026)
- `src/execution/state_machine.py` bu 11 aşamalı akışı modeller ama **hiçbir yerden çağrılmaz**. Canlı otopilot (`autopilot_engine.py`) H1 tarayıcı skoru ≥ 75 olduğunda **anında market girişi** yapar; `PENDING_ACTIVE` (6 s), `LTF_CONFIRMATION` (4 s) ve 72 s pozisyon süreleri uygulanmaz.
- Sinyal kayıtları kendi yaşam döngüsüne sahiptir: `ACTIVE → EXECUTED | EXPIRED | CANCELLED`. `EXPIRED` geçişi süre, fiyat kayması, SL/TP teması veya kurulum bozulmasıyla otomatik olur → [[02_Cekirdek_Moduller/Sinyal_Yasam_Dongusu_TTL]].

## İlgili Notlar
- [[02_Cekirdek_Moduller/Sinyal_Yasam_Dongusu_TTL]] — Sinyal TTL ve geçersizleşme politikası.
- [[02_Cekirdek_Moduller/CISD_Giris_Tetikleyicisi]] — M15 CISD mekaniği.
- [[02_Cekirdek_Moduller/Risk_ve_Yurutme_Motoru]] — Kısmi kâr ve dinamik stop.
- [[03_AI_ve_Filtreler/AI_Rejim_ve_Skorlama_Katmani]] — AI onay kapısı.
