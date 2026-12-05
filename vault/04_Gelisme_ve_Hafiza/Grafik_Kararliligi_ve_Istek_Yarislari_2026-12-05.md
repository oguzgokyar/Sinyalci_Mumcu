---
title: Grafik Kararlılığı ve İstek Yarışları
created: 2026-12-05
type: bugfix
tags: [ui, sinyaller, grafik, async, regresyon]
---

# Grafik Kararlılığı — R1

durum:: uygulandi_test_edildi
katman:: frontend
toplam_test:: 607_passed
node_test:: 24_passed

## Kök neden ve düzeltme
- Sinyaller'de eski detay/feed/BT isteği yeni seçimi eziyordu. `ui/view_runtime.js` generation + AbortController koruması; detay kimliği sekme/TF/kind/ID/sembol ile doğrulanır.
- Backtest'ten çıkınca trade isteği invalidate edilir; A→B→A geçişinde ilk A kabul edilmez. Katalog istekleri single-flight ve 60 sn TTL; Canlı açılışında katalog çekilmez.
- Kokpit aynı sembolde eski H4 cevabını M15'e yazabiliyordu; symbol + timeframe + generation kontrolü eklendi. Analitik gün cevapları da sıralanır.
- Sinyaller/Kokpit gizli genişlikte oluşturulmaz. Ortak `ResizeObserver` + RAF boyutu izler; yeni polling yok. Kokpit observer'ı watchlist yüklemesinden sonra bağlanır. Lab observer'ları chart instance değişse de tek kalır.
- Seçim anahtarları `signalId/signal_id`, `tradeId/trade_id` eşlenir.
- Cache hit özgün TTL'yi uzatmaz. Yeni seçim beklenirken eski detayın WS tick/layer render'ı uygulanmaz. Gerçek seçili boş arşiv hâlâ dürüst boş durumdur.

## Doğrulama
- Başlangıç full suite: 606 passed / 2 mevcut warning.
- Scratch: ana hatalar önce RED sonra GREEN; 607 passed; ana değişiklikler buradan dar patch'lerle aktarıldı.
- Repo final full suite: 607 passed / 2 aynı warning; `tests/test_ui_chart_stability.py` Node suite'i tek pytest testi olarak çalıştırır. 24 Node testi ayrıca sayılır, 607'ye yeniden eklenmez.
- `scripts/verify_chart_stability.py`: gerçek Chromium CDP, yalnız GET/HEAD; POST/PUT/DELETE girişimleri engellenir ve assertion ile reddedilir. Detay/sekme yarışı, H4→M15, container-only resize ve 1440/390 px: PASS, JS exception/unhandled rejection 0, mutation attempt 0.
- Sinyaller container/table 424/424 px; Lab mobil 340/340 px. Tüm değişen JS ve inline script syntax temiz.
- `src/`, `config/`, `requirements.txt` diff boş. Motor/SLTP/risk/PnL/DB/WS backend değişmedi.

## Sınırlar
- Commit/push/restart yapılmadı; statik dosyalar aynı worktree'den sunulur, tarayıcı tam yenilemesi gerekir.
- R1b mobil global yerleşim ve R2/R3 backend/WS mimarisi uygulanmadı. Mobil grafik aşağıda kalabilir; dar alanda overlay etiketleri örtüşebilir.
- Piyasa kapalı; piyasa açık tick/SLTP soak ve 30 dk kullanım gözlemi doğrulanmadı. Bağımsız kod incelemesi tamamlandı: TTL bulgusu inceleme sırasında zaten düzeltilmişti. Üç yeni RED testle iptal sonrası yükleniyor/aria-busy temizliği, BT listesini arka plan feed hatasından koruma ve Analizler alt sekmesinden çıkışta eski cevabı invalidate etme doğrulandı; düzeltme sonrası 24 Node + 607 pytest ve Chromium yeniden PASS.

Plan: `.hermes/plans/2026-12-05_192726-grafik-kararliligi-regresyonsuz-gecis.md`.
