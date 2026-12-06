---
title: Grafik Fiyat Ekseni Otomatik Ölçek (Parite/İşlem Geçişi)
created: 2026-12-06
type: bugfix
tags: [ui, sinyaller, backtest, kokpit, grafik, lightweight-charts]
---

# Grafik Fiyat Ekseni Otomatik Ölçek — R2

durum:: uygulandi_test_edildi
katman:: frontend
toplam_test:: 651_passed
node_test:: 29_passed

## Belirti
Sinyaller sayfasında (özellikle **Backtest** koşusunun işlemleri arasında gezinirken; Canlı/Geçmiş'te de) parite veya işlem değişince yeni mumlar geliyor ama grafik eski fiyat aralığında kalıyor. Yeni paritenin değerleri görünür alanın dışında kaldığı için ekran boş görünüyordu.

## Kök neden
- Lightweight Charts 4.2.1: kullanıcı **sağ fiyat eksenini sürükleyince** `rightPriceScale.autoScale=false` kalıcı olur (grafik seviyesinde, seriye değil).
- `ui/signals/signals_chart.js` `ensureChart` tek grafik nesnesini tüm kayıtlarda yeniden kullanır; `renderDetail` yalnızca `timeScale().fitContent()` çağırıyordu → zaman ekseni sıfırlanıyor, fiyat ekseni sıfırlanmıyordu.
- Kokpit `fetchLiveMarketData(true)` (`ui/index.html`) aynı eksiklikte; ayrıca `priceFormat` yalnızca `initChart` anında ayarlandığından XAU→EUR geçişinde eksen 2 ondalıkta kalıyordu.
- Tekerlek zoom ve grafik içi sürükleme `autoScale`'i bozmaz; yalnızca eksen şeridi sürüklemesi bozar (CDP gerçek fare olaylarıyla ölçüldü).

## Ölçüm (CDP, koşu #41, düzeltme öncesi → sonrası)
| Adım | Önce | Sonra |
|---|---|---|
| XAU #425'te fiyat ekseni sürüklendi | autoScale=false, 3851–4403 | aynı (kullanıcı zoom'u) |
| Katman aç/kapa (FVG) | — | zoom korunur (autoScale=false, 3851–4403) |
| NAS100 #424 | ekran 3851–4403 → **dışarıda** | 26389–30141 ✓ |
| USDJPY #423 | **dışarıda** | 156.7–166.8 ✓ |
| GBPUSD #412 / USDJPY #347, #386 | **dışarıda** | hepsi görünür ✓ |
| Canlı radar XAU→EUR→NAS, Geçmiş, Kokpit XAU→EUR | eski aralık | doğru aralık ✓ |

## Düzeltme
- `signals_chart.js`: `detailViewportKey(detail)` = `[kind, run_id, trade.id, signal.id|uid, symbol, timeframe]`. Anahtar değişince `resetViewport()` → `chart.priceScale('right').applyOptions({autoScale:true})` + `fitContent()`. Aynı kayıt yeniden çizildiğinde (katman toggle, bağlam yüklenmesi) kullanıcı zoom'u korunur.
- `index.html` `fetchLiveMarketData`: `isFullReset || !isChartInitialized` dalında `priceFormat` (2/5 ondalık) + `autoScale:true`; periyodik (`false`) güncellemeler zoom'a dokunmaz.
- Backend, karar motoru, overlay matematiği ve `autoscaleInfoProvider` değişmedi.

## Doğrulama
- RED: 5 yeni Node testi mevcut kodda kırmızı (`tests/ui_chart_stability.test.cjs`).
- GREEN: Node 29/29, pytest 651 passed (taban 651).
- Canlı statik dosyalarla izole Chromium CDP: `bt_axis`, `axis`, `cockpit` senaryoları PASS; `vision_analyze` ekran görüntüsü USDJPY 157–166, SL/Giriş/TP görünür.
- Geçici çözüm (eski sürüm için): fiyat eksenine çift tık.

## Bilinen / kapsam dışı
- Büyük hareketli işlemlerde (ör. USDJPY #423, 30.07 ~5¥ düşüş) otomatik ölçek tüm pencereyi kapsadığından kurulum bölgesi ince bantta kalabilir; kurulum odaklı ölçek ayrı bir iyileştirme kararıdır.

Bağlantılar: [[04_Gelisme_ve_Hafiza/Grafik_Kararliligi_ve_Istek_Yarislari_2026-12-05]], [[04_Gelisme_ve_Hafiza/Sinyaller_Backtest_Gorunumu_2026-12-06]]
