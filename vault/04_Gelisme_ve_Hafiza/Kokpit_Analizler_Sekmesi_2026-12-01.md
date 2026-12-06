---
title: Canlı Kokpit Alt Sekmeleri (Canlı Durum + Analizler)
created: 2026-12-01
type: feature
tags: [ui, kokpit, analizler, sweep-choch, gunluk-ozet, tdd]
---

# Canlı Kokpit Alt Sekmeleri (`Canlı Durum` + `Analizler`)

- durum:: kaldirildi
- kaldirilma:: 2026-12-06 (`f1e4e56`) — Sinyaller sayfası yerini aldı; bkz. [[04_Gelisme_ve_Hafiza/Kokpit_Analizler_Kaldirma_ve_Ayarlar_Alt_Sayfalari_2026-12-06]]
- tarih:: 2026-12-01
- katman:: backend_api + ui_kokpit
- plan:: `.hermes/plans/2026-12-01_140000-kokpit-canli-durum-ve-analizler-sekmeleri.md`

## 1. Mimari Özet
- `<!-- Metric Cards -->` (`ui/index.html`) 4 kartlı düzeniyle dokunulmadan korundu.
- Altındaki Kokpit Ana Grid `#cockpit-subtab-live` (**Canlı Durum**) içine alındı; yanına `#cockpit-subtab-analytics` (**Analizler**) alt sekmesi ve bağımsız JS denetleyicisi (`ui/cockpit_analytics.js`) eklendi.
- Gizli sekmedeyken `LightweightCharts` genişliğinin sıfırlanmasını önlemek için `switchTab('cockpit')` ve `resize` dinleyicileri `window.activeCockpitSubtab === 'live'` koşuluna bağlandı; `Canlı Durum`a dönüşte `chart.applyOptions({ width: container.clientWidth })` tetiklenir.

## 2. Backend & Veri Kaynakları
- `DatabaseManager` (`src/storage/db_manager.py`): `get_trades_opened_between` ve `get_signals_between` eklendi.
- `src/execution/cockpit_analytics.py` (`build_cockpit_analytics`) + `GET /api/v1/cockpit/analytics?day=YYYY-MM-DD&symbol=SYM` (`src/api/routes.py`):
  - **Sinyal & Tetik Teşhisi:** `screener_engine.last_bars` üzerinden `Sweep+CHoCH` 4 aşamalı kontrol, kırılmamış en yakın BSL / SSL seviyeleri (fiyat ve ATR mesafesi), sonraki kapalı H1 mumuna kalan dakika ve kalkan/engel durumu.
  - **Dönem & Piyasa Karakteri:** ATR14 / medyan oranı (Sıkışma/Normal/Geniş), 24s yön verimliliği (Efficiency Ratio), 100 barlık bant konumu (`%`), RSI(14), HMM rejimi ve 24s yaklaşan haberler.
  - **Risk, Getiri & Süre Profili:** Canlı kasa `1R` / `2R` bütçesi, doğrulanmış `Run 35 (P3A_WIDER_5M)` referansı (`n=424`, WR `%36.1`, `+0.061R`, medyan `38.3s`) ile son 30 gün canlı gerçekleşen istatistikler (`R` ve tutma süresi) ve varsa açık pozisyon durumu.
  - **Seçili Günün Otopsisi:** Takvim seçici (`<input type="date">`), `◀` / `▶` gün okları (`can_go_next` bugünü aşamaz) ve `Bugün` kısayolu ile TSİ/arşiv gün sınırına göre genel/parite özetleri, işlemler (`R` ve saat) ve sinyal düşme nedenleri (`REASON_LABELS_TR`). `NAS100` ↔ `USTEC` eş anlamlıları normalize edilir.

## 3. Doğrulama
- `tests/test_cockpit_analytics.py` (`4 passed`): DB sorguları, analiz/teşhis hesaplaması, API tarih sınırı/alias/422 ve UI alt sekme/resize sözleşmesi.
- Headless Chromium (`1440px` ve `390px`): yatay taşma yok (`scrollWidth <= clientWidth`), `Analizler` → `◀` önceki gün → `Canlı Durum` dönüşünde `#chart-container` canvas genişliği aktif (`664px` / `268px`).
