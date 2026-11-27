---
title: Veri Akışı, Depolama ve Sıfır Lookahead Mimarisi
created: 2026-11-24
type: architecture
tags: [veri, storage, redis, questdb, duckdb, lookahead]
---

# Veri Akışı, Depolama ve Sıfır Lookahead Mimarisi

- katman:: veri
- durum:: taslak_onaylandi
- veritabani:: Redis_QuestDB_DuckDB

## 1. Üç Kademeli Depolama Mimarisi (Storage Tiering)

```
┌────────────────────────────────────────────────────────┐
│ 1. HOT TIER (Redis / DragonflyDB)                     │
│ - Son 1.000 bar M1/M15/H1/H4 önbelleği                 │
│ - Anlık açık emir ve pozisyon durumları                 │
│ - Aktif POI (Unmitigated OB/FVG) haritası             │
├────────────────────────────────────────────────────────┤
│ 2. WARM TIER (QuestDB / TimescaleDB)                   │
│ - Son 1-2 yılın tick ve çoklu zaman dilimi OHLCV barları│
│ - Mikrosaniye zaman serisi SQL sorgulama hızı          │
├────────────────────────────────────────────────────────┤
│ 3. COLD TIER (DuckDB + Parquet Dosyaları on NVMe)     │
│ - 5-10 yıllık geçmiş backtest veri arşivi              │
│ - Feature Store ve ML (CatBoost/HMM) eğitim setleri   │
└────────────────────────────────────────────────────────┘
```

## 2. Deterministik Bar Sentezi ve Sıfır Lookahead Garantisi
Geliştiricilerin backtestlerde düştüğü en büyük tuzak, tamamlanmamış üst zaman dilimi mumunun en yüksek/en düşük seviyelerini alt zaman diliminde erken görmektir (Lookahead Leakage).

- **Kural 1:** Üst zaman dilimi barı (örn. H4), ancak `bar.close_time` anına ulaşıldığında ve bir sonraki barın ilk tick'i geldiğinde SMC hesaplama motoruna beslenir.
- **Kural 2:** M15 barında analiz yapılırken asla o an açık olan H4 mumunun High/Low'u hesaba katılmaz; yalnızca kapalı olan son H4 mumu (`H4[1]`) baz alınır.
- **Kural 3:** Bütün zaman damgaları sunucu saati ne olursa olsun katı UTC standardında normalize edilir.

## 3. Veri Akış Şeması
```
[Broker Tick / M1 Bar] 
       │
       ▼
[Bar Synthesizer] ──> M15, H1, H4, D1 Barları Tamamlandıkça Kapat
       │
       ├───> [Redis Hot Cache] (Canlı Durum)
       ├───> [QuestDB WAL] (Zaman Serisi Depolama)
       │
       ▼
[SMC Feature Engine (Polars)] ──> Yalnızca Kapalı Barlarla POI/Yapı Hesapla
```

## İlgili Notlar
- [[04_Gelisme_ve_Hafiza/HistData_Veri_Kaynagi_2026-11-27]] — Backtest M1 verisi: HistData (HDBID, 2023-01 → 2026-10) + Dukascopy (yakın günler, spread örnekleri); ay bazında kaynak seçimi.
- [[01_Mimari/Sistem_Mimarisi]] — Çoklu zaman dilimi hiyerarşisi.
- [[04_Gelisme_ve_Hafiza/Quant_ve_Topluluk_Tuzaklari]] — Lookahead bias ve simülasyon hataları.
