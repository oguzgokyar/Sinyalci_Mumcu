---
title: Backtest Çoklu Parite — Tüm Sonuç Görünümü
created: 2026-12-08
type: feature
tags: [backtest, filtre, api, istatistik, tdd]
---

# Backtest Çoklu Parite — Tüm Sonuç Görünümü

durum:: canli_restart_health_dogrulandi
katman:: backend_frontend
toplam_test:: 767_passed
basarisiz_test:: 1_onceden_mevcut
node_test:: 68_passed

## Kapsam
Önceki yalnız-grafik tekli filtre yerini sonuç pariteleri checkbox/çipleri + Uygula, Tümünü seç, Temizle akışına bıraktı. Taslak seçimde ağ isteği yok. Uygula ile kartlar, equity, A/B Δ/GA, walk-forward, sembol/yıl ve engel kırılımları ve replay listesi aynı yanıttan güncellenir. Boş taslakta Uygula pasiftir; hata eski uygulanan kapsamı değiştirmez. Yeni koşu/deney Tümü'ne döner.

## Mimari
- `src/backtest/result_view.py`: kayıtlı trades/blocked üzerinden `summarize_run`, `compare_trades`; maliyet bir kez uygulanır, sonlu JSON, yetersiz A/B veri durumu, 16 sonuç/60 saniye LRU+TTL. Kaynak kimliği ve canonical sembol seti cache anahtarındadır.
- `GET /api/v1/bt/runs/{rid}/result-view?symbol=XAUUSD&symbol=EURUSD`
- `GET /api/v1/bt/experiments/{code}/result-view?symbol=XAUUSD&symbol=EURUSD`
- Sync read-only uçlar mevcut btlab GET iznine bağlı; 401/403/404/409/422. Yeni koşu veya Registry yazımı yok.
- Yanıt: selection/source/arms(A,B: run_id, summary, equity, trades)/comparison/formal_verdict/availability/warnings.
- Alt kümede resmi karar değişmez: geçici değerlendirme keşif amaçlı olarak etiketlenir. V3 muhasebe onayı alt kümeye taşınmaz; seçili işlem PnL toplamı gösterilir. Sembolsüz eski engeller kapsam uyarısıyla dışlanır.
- UI ayrı resultGate/replayGate; B kolu replay satırı gerçek run_id taşır. Filtre dışı işlem ve geç context yanıtı temizlenir. Liste 400 sınırı filtrelemeden sonra uygulanır.
- Durum/veri haritası, yeni deney formu, karar defterinin genel listesi ve canlı monitör geçmiş sonuç filtresinden bağımsızdır.

## Doğrulama
- Backend TDD + API: 12 test; aynı saniyenin milisaniye sıralaması parent tarafından RED→GREEN düzeltildi.
- `node --test tests/ui_bt_equity_filter.test.cjs tests/ui_chart_stability.test.cjs tests/ui_event_context.test.cjs`: 68 passed (15 ortak filtre testi; eski tekli filtrenin testleri yeni sözleşmeyle değiştirildi). İki eski mock yeni result-view yanıtına uyarlandı, var olan kullanıcı test değişiklikleri korundu.
- Tam `PYTHONPATH=. .venv/bin/pytest tests/ -q`: 767 passed, 1 failed, 2 warnings. Hata önceden mevcut `tests/test_api.py::test_get_strategy_config`, kullanıcı haber ayarı 15 dakika, test 45 bekliyor. Config değiştirilmedi; paket bütünüyle yeşil değildir.
- Bağımsız kod incelemesi: somut blocker bulunmadı.
- Salt-okunur gerçek koşu #49, XAU+EUR: 284 kapalı işlem, net R ve equity son değeri -23.6224. Soğuk saf servis 89.14 ms, cache 8.29 ms; süreç peak RSS 181948 KiB. En büyük #18 8348 kayıt/3354 seçili kapalı: 958.81 ms, süreç peak RSS 333604 KiB. Bunlar izole servis ölçümleridir; canlı health etkisi veya HTTP gecikmesi ölçümü değildir.
- İzole gerçek Chromium; mevcut HTML/JS ve gerçek LightweightCharts + salt-okunur Registry ve yeni Python servis: #49 Tümü 656 kapalı/-8.6215R; XAU+EUR 284/-23.6224R; XAU 121/+4.245R; Tümü cache dönüşü sıfır istek. Boş taslak ve checkbox değişimi sıfır I/O. Kart/kırılım/listeler eşleşti.
- E19 A/B #43/#44: XAU+EUR A22/B19, equity 4.739/4.8033R; keşif rozeti + özgün belirsiz kararı; B replay listesi19. Masaüstü1440/mobil390, 0 JS hata ve yatay taşma. Mobil üst kart/checkbox ekran görüntüsü parent tarafından da incelendi; uzun sayfanın altı ilk viewport dışında.
- Kanıt scripti `/opt/data/cache/scratch/verify_bt_multi_select.py`; görseller `/opt/data/cache/scratch/bt_multi_select_verification/`.

## Yayın sınırı
Kullanıcı yayın onayı sonrası uvicorn PID 679852 TERM ile durduruldu; mevcut supervisor PID 806705 olarak 2026-12-08 09:24:20 UTC yeniden başlattı. Yerel ve HTTPS health 200; yeni iki result-view yolu girişsiz 401. İlgili testler yeniden 71 passed. Oturumlu canlı HTTPS DOM/API sonucu henüz doğrulanmadı. Özellik dışı çalışma ağacı değişiklikleri korunmuştur. Yerel geçmişte önceden bulunan cf5c71f E01 ön kayıt commit'i push aralığının atasıdır; geçmiş yeniden yazılmadı. Canlı strateji/risk ve kayıtlı sonuçlar bu geliştirmede değiştirilmedi.

[[01_Mimari/Backtest_Lab_Mimarisi]] · [[04_Gelisme_ve_Hafiza/Backtest_Sonuc_Parite_Filtresi_2026-12-08]]
