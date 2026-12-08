---
title: Backtest Test Amacı ve Değişken Bilgi Kartı
created: 2026-12-08
type: feature
tags: [backtest, aciklama, ui, tdd]
---

# Backtest Test Amacı ve Değişken Bilgi Kartı

durum:: canli_restart_health_dogrulandi
katman:: backend_frontend
toplam_test:: 772_passed
node_test:: 69_passed
basarisiz_test:: 1_onceden_mevcut

Sonuç başlığının altında “Bu test neyi ölçüyor?” açık kartı: kayıtlı açıklama, A kontrol/B aday, gerçek kayıtlı alan farkları ve uygulanan parite kapsamı. Native details altında ortak koşullar, kayıtlı runId/kod/spec hash ve kaynak açıklaması. Amaç eksikse belirtilmemiş; bugünkü canlı ayardan veya değişebilir YAML'den amaç türetilmez.

## Kaynak ve sınırlar
- Yeni saf `src/backtest/test_info.py`: frozen spec + `{**extra.kv, **spec.kv}`, bilinen alan allowlist'i, iç JSON alan farkları; eksik false/0 sayılmaz, bozuk JSON değerleri gösterilmez. İzinli olmayan KV alanlarının yalnız sayısı gösterilir; değerleri dökülmez.
- `src/backtest/result_view.py`: test_info ekli, hesap sürümü2; istatistik değişmedi. Ek HTTP/LLM/DB yazımı yok.
- `ui/bt.js`: commitResultView ile aynı snapshot render, filtrede yalnız kapsam güncel; failResultLoad kartı temizler. Kayıtlı metin HTML escaping ile güvenli gösterilir.
- Kod sürümü/+dirty, seed, çoklu alan farkı ve eksik snapshot uyarıları. Description tarihsel açıklamadır, doğrulanmış başarı/hipotez iddiası değil.
- Tek koşu A/B kardeşini tahmin etmez. Bilinmeyen/harita tipli izinli alan ayrıntısı güvenlik için gösterilmez; yorum kapsamı eksik olabilir.

## Doğrulama
- Saf açıklama 4 pytest RED→GREEN; result-view eksik test_info RED→GREEN; HTML eksik kart RED→GREEN.
- İlgili pytest 24 passed; tam paket 772 passed,1 failed,2 uyarı. Önceden mevcut hata `test_api.py::test_get_strategy_config`, kullanıcı news before15/test45; değiştirilmedi.
- İlgili Node69 passed; escaping ve uygulanan kapsam testi dahil. Son Node testi eklenmeden tam pytest çalıştırıldı; wrapper ayrıca son Node çalıştırmasıyla doğrulandı.
- Gerçek Chromium + gerçek kayıtlı run49/E19 read-only harness yeniden çalıştı: 0 JS hata,1440/390 yatay taşma yok, çoklu filtre metrikleri korunuyor. E19 A43/B44 bilgi kartında üst sınır4.5→5, alt1→3 ve XAUUSD+EURUSD kapsamı görsel incelendi; kart mobilde okunur, taşma yok.
- Görsel: `/opt/data/cache/scratch/bt_multi_select_verification/expE19-xau-eur-390.png`; script `/opt/data/cache/scratch/verify_bt_multi_select.py`.
- Alt ajan sağlayıcısı403 ile başlayamadı; sağlayıcı değiştirilmedi, ana oturum uyguladı. Kullanıcı yayın onayı sonrası uvicorn806705 TERM ile durduruldu, mevcut supervisor821802 PID ile yeniden başlattı. Yerel/HTTPS health200; anonim result-view401. İlgili testler yeniden25 passed. Yalnız özellik dosyaları commit/push kapsamına alındı. Auth canlı DOM doğrulanmadı.

[[01_Mimari/Backtest_Lab_Mimarisi]] · [[04_Gelisme_ve_Hafiza/Backtest_Coklu_Parite_Tum_Sonuclar_2026-12-08]]
