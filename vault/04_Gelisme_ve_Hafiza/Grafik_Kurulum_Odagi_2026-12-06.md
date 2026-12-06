---
title: Sinyaller Grafiği — Kurulum Odağı (R3)
created: 2026-12-06
type: feature
tags: [ui, sinyaller, backtest, grafik, lightweight-charts]
---

# Sinyaller Grafiği — Kurulum Odağı (R3)

durum:: uygulandi_test_edildi
katman:: frontend
toplam_test:: 654_passed
node_test:: 39_passed
plan:: `.hermes/plans/2026-12-06_160000-sinyaller-grafik-kurulum-odagi.md`

## Sorun
Kayıt açılınca grafik tüm mum penceresini (giriş − 85 bar … çıkış + 12 bar) gösteriyordu. Penceredeki kurulumdan bağımsız büyük hareketler otomatik ölçeği genişletip SL–Giriş–TP bandını ince şeride sıkıştırıyordu (özellikle H4).

## Çözüm
- `ui/signals/signals_chart.js` `focusRange(detail, candles)`: yapı başlangıcı (`swept_swing_time`, `choch_ref_time`, `fvg_start_time`, `sweep_time`, yoksa giriş) − 3 bar … çıkış + 3 bar (açık kayıtta son mum + 2), en az 24 bar; `setVisibleLogicalRange` ile uygulanır. Bar indeksi `rawTime` (UTC) üzerinden; saat dilimi kaymasından bağımsız.
- Yalnızca seviyesi olan kayıtlar (BT, Geçmiş, Açık emir, Aktif sinyal); `live_radar` → `fitContent` (değişmedi).
- R2 kuralı korunur: odak yalnızca kayıt kimliği değişince uygulanır; katman aç/kapa zoom'u korur.
- **İşaret boşluğu kelepçesi:** Odakta bar genişliği ~30 px'e çıkınca LWC Sweep/Giriş oklarının dikey boşluğunu ~48 px'e büyütüyor, bu da bandı geri eziyordu (ölçüm: kelepçesiz 80 H4 işlemin 14'ü odakla *kötüleşti*). `autoscaleInfoProvider` seviyeli kayıtta `margins.above/below`'u 20 px ile sınırlar → 0 kötüleşme.
- "Odak" çipi (`#sig-layer-focus`, `layers.focus`, varsayılan açık, localStorage). Tıklanınca görünüm anında yeniden konumlanır (`SignalsChart.refocus`); canlı radarda gizli (`signals_inspector.js`, `hidden` korunur).
- Backend, karar motoru, overlay çiziciler ve Kokpit değişmedi. Fiyat kelepçesi (mum kırpma) bilinçli olarak YOK (plan D2).

## Ölçüm (CDP, koşu #41, 80 işlem; "pay" = SL..TP1 bandının grafik yüksekliğindeki oranı)
| TF | Önce medyan | Sonra medyan | Önce <%35 | Sonra <%35 | Kötüleşen | Bant tam görünür |
|---|---|---|---|---|---|---|
| H4 | %29 | %45 | 57 | 13 | 0 | 80/80 |
| H1 | %44 | %52 | 17 | 3 | 0 | 80/80 |
| M15 | — | %54 | — | 1 | — | 80/80 |

Örnekler (H4): NAS100 #389 %13→%48, EURUSD #388 %11→%42, NAS100 #350 %14→%43.

Bilinen istisna: hareketin işlemin kendi içinde olduğu USDJPY #423 (H1 %9→%14, H4 %8→%10). Çözmek için mum kırpan fiyat kelepçesi gerekir; önerilmedi.

Not: Plandaki ön-ölçüm (`focus_compare.py`) LWC işaret boşluğunu hesaba katmadığı için iyimserdi (H4 medyan %82); gerçek tarayıcı ölçümü yukarıdaki tablodur.

## Doğrulama
- RED: 9 Node + 1 pytest sözleşme testi mevcut kodda kırmızı; kelepçe testi ayrıca RED→GREEN.
- GREEN: Node 39/39 (`tests/ui_chart_stability.test.cjs`), pytest 654 passed (eşzamanlı Strateji oturumunun +2 testi dahil).
- CDP: Backtest H4/H1/M15, Canlı radar (çip gizli, fitContent), Geçmiş (odak aralığı + çip), R2 eksen senaryosu; JS hatası yok. Masaüstü 1440 + 390 px ekran görüntüleri `vision_analyze` ile kontrol, yatay taşma yok.
- Statik dosya; sunucu yeniden başlatma gerekmez.

## Gözlenen ayrı konular (kapsam dışı)
Yoğun kurulumlarda etiket çakışması (Ön BSL / CHoCH / SSL Sweep), sağ kenarda kırpılan son zaman etiketi.

Bağlantılar: [[04_Gelisme_ve_Hafiza/Grafik_Fiyat_Ekseni_Otomatik_Olcek_2026-12-06]], [[04_Gelisme_ve_Hafiza/Sinyaller_Backtest_Gorunumu_2026-12-06]]
