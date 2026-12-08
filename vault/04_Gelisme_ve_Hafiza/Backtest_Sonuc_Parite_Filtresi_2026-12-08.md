---
title: Backtest Sonuç Grafiği Parite Filtresi
created: 2026-12-08
type: feature
tags: [backtest, ui, grafik, filtre, tdd]
---

# Backtest Sonuç Grafiği Parite Filtresi

durum:: uygulandi_regresyon_baz_hatasi_var
katman:: frontend
toplam_test:: 755_passed
basarisiz_test:: 1_onceden_mevcut
node_test:: 69_passed

## Davranış
- Backtest Lab → Sonuç grafiğinde Grafik paritesi: Tümü / tek sembol.
- Seçenekler koşu/deney üst verisi ve tüm işlem sembollerinden oluşur; sıfır kapanan işlemli sembol seçilebilir.
- Kapanan işlemlerin geçerli kapanış zamanına göre kümülatif net R katkısı çizilir. Bu, sembolle bağımsız yeniden koşu değildir.
- A/B aynı pariteyle çizilir; boş kol sahte sıfır serisi üretmez. Tümü mevcut equity yanıtını kullanır.
- Kartlar, kabul/red, Δ, walk-forward ve tekrar oynatma değişmez; kapsam açıklaması görünür.
- Filtre seçiminde sıfır ek istek; yeni backtest/DB yazımı yok. Yeni sonuç Tümü'ne döner; ayrı son-istek kapısı geç yanıtları eler.
- Aynı saniyedeki kapanışlarda son kümülatif değer korunur; eski ilk-noktayı-tut davranışının toplam eksiltmesi giderildi.

## Kod ve doğrulama
- Bağımsız incelemede eksik YAML + dolu koşu listesinde üst veri tamamlama koşulu hatası bulundu; gerçek API biçimli regresyon önce RED, düzeltme sonrası GREEN. Her iki kolun `spec.symbols` kapsamı ayrı kontrol edilir.
- `ui/bt.js`, `ui/index.html`; `tests/ui_bt_equity_filter.test.cjs` (16 Node davranış testi), `tests/test_ui_bt_equity_filter.py` wrapper ve `tests/test_ui_bt.py` sözleşmesi.
- TDD dilimleri alt ajan tarafından RED→GREEN çalıştırıldı; ana oturum Node ve tam pytest sonuçlarını ayrıca çalıştırdı.
- `node --check ui/bt.js`: PASS.
- `node --test tests/ui_bt_equity_filter.test.cjs tests/ui_chart_stability.test.cjs tests/ui_event_context.test.cjs`: 69 passed.
- `PYTHONPATH=/opt/data/Sinyalci_Mumcu .venv/bin/pytest tests/ -q`: 755 passed, 1 failed, 2 warnings. Baz çizgisi 753 passed, aynı 1 failed idi. Node alt testleri pytest toplamına ayrıca eklenmedi.
- Önceden mevcut hata: `tests/test_api.py::test_get_strategy_config`, `news_blackout_before_min` gerçek ayar 15; test 45 bekliyor. Kullanıcının mevcut `config/app_settings.json` değişikliği korunmuştur; hata gizlenmedi, tam paket yeşil değildir.
- İzole gerçek Chromium + gerçek LightweightCharts ile mevcut sonuç HTML/JS ve fixture API: EURUSD son 0.75R, XAUUSD 2R, Tümü 2.75R; boş GBPUSD açıklaması; seçimde istek sayısı 3'te sabit; 0 JS hatası; 1440/390 px yatay taşma yok. Mobil ekran görüntüsü görsel incelendi; filtre/grafik görünür. İzole stil düzeni küçük metinler içerir; canlı tam sayfa CSS/auth doğrulaması sayılmaz.
- Tarayıcı deneyi: `/opt/data/cache/scratch/verify_bt_equity.py`; ekran görüntüleri `/opt/data/cache/scratch/bt_equity_verification/equity-1440.png`, `equity-390.png`.
- A/B ve yarışlar Node ile doğrulandı; gerçek kullanıcı oturumunda A/B tarayıcı kontrolü yapılmadı.
- Kullanıcı yayın onayı sonrası mevcut canlı uvicorn çalışma dizininin `/opt/data/Sinyalci_Mumcu` olduğu ve servis edilen `ui/bt.js`/`ui/index.html` dosyalarının geliştirme dosyalarıyla SHA-256 eşitliği doğrulandı. Statik dosya değişimi için motor yeniden başlatılmadı. Yerel ve HTTPS health 200; oturumsuz statik/sayfa erişimi 303 login (auth korunuyor). Oturumlu HTTPS DOM doğrulaması yapılmadı. İlgili pytest yeniden 25 passed. Yalnız özellik dosyaları commit/push kapsamındadır.

## İlgili
[[01_Mimari/Backtest_Lab_Mimarisi]] · [[04_Gelisme_ve_Hafiza/Uygulama_Fazi_ve_Test_Raporu]]
