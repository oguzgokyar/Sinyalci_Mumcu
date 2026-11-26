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
- [[01_Mimari/Veri_Akisi_Gelistirme_Plani]] — Dinamik piyasa verisi, Biquote SignalR WS, NewsGuard FairEconomy takvimi ve cTrader Gateway uygulama spesifikasyonu (PRD).
- [[01_Mimari/Durum_Makinesi_FSM]] — 11 aşamalı işlem yaşam döngüsü (`SCAN_BIAS` $\to$ `WAIT_POI_TAP` $\to$ `LTF_CONFIRM` $\to$ `IN_POSITION`).
- [[01_Mimari/Iletisim_ve_Port_Haritasi]] — Port haritası, Traefik SSL ve WebSocket bağlantı rotaları.
- [[01_Mimari/Dinamik_Konfigurasyon_ve_HotReload]] — Observer tabanlı dinamik ayar enjeksiyonu, Fernet şifreleme ve SQLite/YAML çift yönlü senkronizasyonu.

## 02. Çekirdek Modüller (SMC & İnfaz)
- [[02_Cekirdek_Moduller/SMC_Algoritmik_Motor]] — Displacement, FVG (CE %50), OB (Mean Threshold %50), BOS/CHoCH ve OTE matematiksel kuralları.
- [[02_Cekirdek_Moduller/Tuzak_ve_Inducement_Filtresi]] — Photon & Phantom İnducement (IDM) kuralı; likidite süpürmeyen tuzak OB'lerin elenmesi.
- [[02_Cekirdek_Moduller/CISD_Giris_Tetikleyicisi]] — TTrades CISD (Change in State of Delivery) ve Candle 2 Closure objektif tetikleme modelleri.
- [[02_Cekirdek_Moduller/Sinyal_Yasam_Dongusu_TTL]] — Sinyal yaşam süresi: sembol bazlı TTL, H1 tavanı, R cinsinden fiyat kayması, SL/TP teması, kurulum bozulması; Strateji sekmesinden ayarlanabilir.
- [[02_Cekirdek_Moduller/Risk_ve_Yurutme_Motoru]] — Sabit %0.75-1.0 risk, dinamik ATR stop-loss, 1:2.0R'da %50 kâr realizasyonu ve runner izleme.

## 03. AI / ML & Piyasa Kalkanları
- [[03_AI_ve_Filtreler/AI_Rejim_ve_Skorlama_Katmani]] — 3 durumlu Gaussian HMM (Range, Trend, Şok) ve CatBoost setup skorlayıcı ($P(\text{Win}) \ge 0.68$).
- [[03_AI_ve_Filtreler/Haber_Kalkani_ve_Swap_Yonetimi]] — Yüksek etkili haber karartması (±30-45 dk), XAUUSD 21:00 seans molası ve Çarşamba Triple Swap kalkanı.
- [[03_AI_ve_Filtreler/Basari_Artirma_ve_SMT_Korelasyonu]] — SMT Divergence (EURUSD/DXY, XAUUSD/US10Y), CME vadeli veri, kısıtlılıklar ve altın denge formülü.

## 04. Geliştirme Hafızası & Metodoloji Sentezi
- [[04_Gelisme_ve_Hafiza/Canli_Piyasa_Verisi_ve_PnL_Hata_Cozumleri]] — Canlı Biquote WebSocket akışı, SignalR ping kalp atışı, dinamik PnL metrikleri ve devre kesici iyileştirmeleri.
- [[04_Gelisme_ve_Hafiza/Canli_Kokpit_Islem_Karti_UI_Modernizasyonu]] — İki panelli canlı işlem kartı tasarımı, sol yön vurgu şeridi ve dinamik Risk/Ödül slider çubuğu entegrasyonu.
- [[04_Gelisme_ve_Hafiza/Sinyal_Yasam_Dongusu_Hata_Cozumleri]] — Bayat ACTIVE sinyal, bayat fiyatla dolum hataları ve kasa/kod uyumsuzlukları (hot-reload, pause, FSM).
- [[04_Gelisme_ve_Hafiza/TP1_Tam_Kapanis_ve_2sn_Yonetim]] — TP hedefinde kapanmama: TP1 yalnızca RISK_FREE yapıyordu; TP1 tam kapanış + 2 sn yönetim döngüsü.
- [[04_Gelisme_ve_Hafiza/Ayarlar_Sayfasi_Akordiyon_Modernizasyonu]] — Ayarlar (#tab-settings) sayfasının bağımsız açılıp kapanan Tailwind akordiyon yapısına dönüştürülmesi, varsayılan kapalı state ve test kalkanı.
- [[04_Gelisme_ve_Hafiza/Strateji_Yapilandirmasi_Akordiyon_Modernizasyonu]] — Strateji (#tab-strategy) yapılandırmasının 4 modüllü bağımsız akordiyon yapısına dönüştürülmesi, varsayılan kapalı state ve test kalkanı.
- [[04_Gelisme_ve_Hafiza/Tam_Sistem_Denetimi_2026-11-24]] — 6 ajanlı denetim: testlerin canlı DB'de panik kapanış yapması, 0-PnL panik, kalıcı "günlük" devre kesici, yetkisiz API.
- [[04_Gelisme_ve_Hafiza/Gunluk_PnL_ve_Devre_Kesici_Duzeltmesi]] — Kalıcı kilit hatası: günlük PnL tarih sınırı, aç/kapa devre kesici, kilitliyken sinyal üretimi, Günlük Zarar/Kâr kartları.
- [[04_Gelisme_ve_Hafiza/Islem_Analizi_2026-11-25]] — Derin işlem analizi: Biquote OHLC gecikmesi, autopilot haber kalkanının boş olması, sabit pip SL/ATR uyumsuzluğu, etkisiz skor filtreleri.
- [[04_Gelisme_ve_Hafiza/Arastirma_SLTP_ve_Strateji_Bosluklari_2026-11-25]] — 60 günlük backtest: SL/TP/giriş yöntemleri, rastgele taban karşılaştırması, bölge-çapalı yöntem önerisi, plan-kod boşluk tablosu, haber kaynağı doğrulaması.
- [[04_Gelisme_ve_Hafiza/SMC_Uygunluk_Denetimi_OB_FVG_2026-11-25]] — Sinyal algoritmasının OB/FVG/BOS tanımlarına uygunluğu: OB temaslarının %5,8'i SMC-uyumlu, yön SMA50'den, SMC bonus puan; ölçüm ve eksik listesi.
- [[04_Gelisme_ve_Hafiza/Uygulama_Fazi_ve_Test_Raporu]] — Güncel test sayısı, TDD doğrulama ve modüler bileşen raporu.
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
