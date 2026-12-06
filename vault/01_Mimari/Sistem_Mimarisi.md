---
title: Sistem Mimarisi ve Çoklu Zaman Dilimi Hiyerarşisi
created: 2026-11-24
type: architecture
tags: [mimari, hiyerarsi, mtf, swing]
---

# Sistem Mimarisi ve Çoklu Zaman Dilimi Hiyerarşisi

- katman:: mimari
- durum:: taslak_onaylandi
- zaman_dilimi:: D1_H4_H1_M15
- hedef_vade:: 12_ila_72_saat

## 1. Temel Felsefe: Neden 12-72 Saat?
12-72 saatlik swing vadeli işlem modeli (Forex paritelerinde ortalama 24-48 saat, XAUUSD'de 12-36 saat):
- Scalping'in (M1/M5) maruz kaldığı broker spread sıçramalarını, kaymaları (slippage) ve mikro-gürültüyü filtreler.
- Pozisyon işlemlerinin (Haftalık/Aylık) yüksek swap maliyetlerini ve rejim kayması risklerini minimize eder.
- Kurumsal emir akışının (Institutional Order Flow) hedeflerine ulaşması için gereken doğal piyasa döngüsüne kusursuz oturur.

## 2. Dört Kademeli Zaman Dilimi Hiyerarşisi (Top-Down Alignment)
Sistem kararlarını hiyerarşik 4 zaman dilimi filtresinden geçirir:

```
[1. D1 - Daily]  --> MAKRO YÖN (WHAT) : 20 EMA + D1 Swing Yönü + PDH/PDL Hedefleri
        │
[2. H4 - 4-Hour] --> ALTYAPI & POI (WHERE) : H4 Swing BOS (Gövde Kapanışlı) + Equilibrium (%50)
        │
[3. H1 - 1-Hour] --> EMİR BÖLGESİ (WHICH) : Unmitigated H1 FVG / Extreme OB + Inducement Kontrolü
        │
[4. M15 - 15-Min]--> TETİKLEYİCİ (WHEN) : Fiyat H1 POI'de iken M15 CISD (Gövde Kapanışı) + M15 FVG
```

## 3. Sistem Katmanları
1. **Data Ingestion Katmanı:** MT5 IPC / cTrader Open API üzerinden M1 verisi toplanır; deterministik olarak M15, H1, H4, D1 barları sentezlenir.
2. **SMC Feature Engine:** Polars tabanlı vektörel motor ile fraktal swingler, FVG'ler, OB'ler hesaplanır.
3. **AI / ML Filtreleme:** HMM piyasa rejim sınıflandırması + CatBoost başarı olasılık skoru ($P \ge 0.68$).
4. **Execution & Risk:** Dinamik lot hesabı, broker tarafında zorunlu Hard Stop-Loss ve 1:2.0R kâr realizasyonu.
5. **UI & Web Kokpiti:** Sol kenar çubuğu (sidebar - canlı bakiye/PnL ve etkin parite kartları), TradingView Lightweight Charts, canlı FSM/rejim paneli ve grafik altı 3'lü analiz/SMC grid'i (`ui/index.html`). Bkz. [[04_Gelisme_ve_Hafiza/Etkin_Pariteler_Kenar_Cubugu_ve_Kokpit_Grid_2026-11-27]].

## UI Grafik Kararlılığı (R1) ve Backtest Haber/Seans Denetimi

`ui/view_runtime.js` istek generation/abort ve ResizeObserver+RAF yardımcılarını paylaşır. Sinyaller detayı, feed ve Backtest ayrı istek sahipliğine; Kokpit fiyat görünümü symbol/TF, analitik görünümü gün kimliğine bağlıdır. Gizli grafik pozitif genişliğe kadar ertelenir; Lab chart boyutu container ile izlenir. Backend ve karar motoru değişmez. Bkz. [[04_Gelisme_ve_Hafiza/Grafik_Kararliligi_ve_Istek_Yarislari_2026-12-05]]. Tek grafik nesnesi yeniden kullanıldığından yeni kayıt kimliği (`kind/run/trade/signal/symbol/tf`) veya Kokpit tam yenilemesi fiyat eksenini `autoScale:true`'ya döndürür; aynı kaydın yeniden çizimi kullanıcı zoom'unu korur. Bkz. [[04_Gelisme_ve_Hafiza/Grafik_Fiyat_Ekseni_Otomatik_Olcek_2026-12-06]]. Seviyeli Sinyaller kayıtlarında görünür aralık kurulum odağına (`focusRange`, `Odak` çipi) daraltılır ve işaret boşluğu 20 px ile sınırlanır; canlı radar tüm pencereyi gösterir. Bkz. [[04_Gelisme_ve_Hafiza/Grafik_Kurulum_Odagi_2026-12-06]].

Backtest işlemlerinin tarihsel bağlam denetimi için `src/backtest/event_context/` (`tv_4y_20261205` sürümlü SQLite + Parquet) ve `src/execution/backtest_context_service.py` talep üzerine salt-okunur ±15 dk haber ve seans bağlamını (`ui/signals/signals_event_context.js` + `ui/bt.js` Lab adaptörü) üretir; tüm Sinyaller işlem kartlarında kayıtlı giriş `lot_size` değeri görünür. Bkz. [[04_Gelisme_ve_Hafiza/Backtest_Haber_Ve_Seans_Denetimi_2026-12-06]].

## İlgili Notlar
- [[01_Mimari/Veri_ve_Depolama_Plani]] — Bar sentezi ve veri tabanı mimarisi.
- [[01_Mimari/Durum_Makinesi_FSM]] — İşlem yaşam döngüsü durum makinesi.
- [[02_Cekirdek_Moduller/SMC_Algoritmik_Motor]] — Matematiksel formüller.
- [[04_Gelisme_ve_Hafiza/5_Buyuk_Otorite_Metodoloji_Matrisi]] — Otorite sentezi.
