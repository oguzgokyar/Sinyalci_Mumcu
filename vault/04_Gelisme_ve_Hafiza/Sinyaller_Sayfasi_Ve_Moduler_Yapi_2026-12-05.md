---
title: Sinyaller Sayfası ve Modüler Yapı Ayrımı
created: 2026-12-05
type: architecture
durum:: tamamlandi
katman:: ui_ve_analiz_servisi
zaman_dilimi:: H1_M15_H4
tags: [sinyaller, ui, sweep_reversal, moduler_mimari, tdd]
---

# Sinyaller Sayfası ve Modüler Yapı Ayrımı (05.12.2026)

`İşlemler & Sinyaller` sekmesi **`İşlemler`** ve yeni **`Sinyaller`** sayfası (`#tab-signals`) olarak ikiye ayrıldı; mevcut `Sweep+CHoCH` karar motoru (`src/smc/sweep_reversal.py`) ve `AutopilotEngine` döngüsü değişmeden izole grafik anatomisi ve hata teşhis çalışma alanı eklendi (`603 passed`).

## 1. Backend İzole Modülleri (Sıfır Karar Motoru Müdahalesi)
1. **`src/smc/sweep_anatomy.py`** — Saf analiz ve hata teşhisi modülü:
   - `extract_sweep_geometry()`: kapalı H1 barları üzerinden `swept_level`, `swept_swing_time`, `sweep_time`, `sweep_extreme`, `choch_level`, `choch_ref_time`, `choch_time`, `fvg_bottom..fvg_top`, `structural_sl`, `chase_atr` ve en yakın karşıt likidite engeli (`barrier`) koordinatlarını üretir.
   - `inspect_live_radar_structure()`: kurulum oluşmamış canlı paritelerde en yakın kırılmamış `BSL`/`SSL` havuzlarını ve varsa taze `Sweep` sonrası beklenen `CHoCH` kırılım seviyesini hesaplar.
   - `evaluate_signal_diagnostics()`: sinyal/işlem sonrası `MFE`, `MAE`, `fvg_retested`, `EXPIRED/CANCELLED` için *counterfactual* (`TP1_WOULD_HIT`/`SL_WOULD_HIT`) ve deterministik uyarı etiketleri (`WIDE_SL`, `FVG_CHASE`, `LIQUIDITY_BARRIER`, `MFE_REVERSAL`, `CLEAN_RETEST`) üretir.
2. **`src/execution/signals_view_service.py`** — Hafif veri birleştirme & LRU/RAM önbellek servisi:
   - `build_signals_feed()`: Canlı (Açık Emirler + Aktif Sinyaller + 5 Parite Radar) ve Geçmiş listesini üretir (`USTEC ↔ NAS100` alias normalizasyonu).
   - Varsayılan geçmiş filtresi **`meaningful`**: `legacy` stratejide yalnızca `EXECUTED` (`66`) + `Sweep+CHoCH` (`SMC`) tüm kayıtlar (`2`) = **`68` sinyal** (`1.554` legacy `EXPIRED/CANCELLED` tek tık `all` altında).
   - Biquote parquet LRU önbelleği (`maxsize=16`) + canlı RAM barları (`live_engine.cached_bars` / `screener.last_bars`); Dukascopy/Yahoo verisi asla karıştırılmaz (`25.11.2026` öncesi arşivsiz kayıtlarda temiz `has_candles=False`).
3. **`src/api/signals_routes.py`** — İzole `APIRouter` (`/api/v1/signals-view`):
   - `GET /feed?filter_mode=meaningful|smc|all`
   - `GET /signal/{signal_id}?tf=H1|M15|H4`
   - `GET /trade/{trade_id}?tf=H1|M15|H4`
   - `GET /live/{symbol}?tf=H1|M15|H4`

## 2. Frontend Modüler Yapısı (`ui/signals/*.js`)
`ui/index.html` içinde yalnızca yerleşim kabuğu (`#nav-signals`, `#tab-signals`) tutulur; tüm mantık 6 küçük modüle ayrılmıştır:
- `ui/signals/signals_state.js`: durum yönetimi, `localStorage` katman tercihleri (`structure`, `fvg`, `rr`, `tp2`, `liquidity`), kısa istemci detay önbelleği.
- `ui/signals/signals_chart_overlays.js`: Lightweight Charts v4.2.1 native `ISeriesPrimitive` kanvas eklentileri (`ZoneRectPrimitive`, `SegmentLinePrimitive`).
- `ui/signals/signals_sidebar.js`: sol sidebar (`Canlı` / `Geçmiş` kartları; mobilde yatay peek karusel).
- `ui/signals/signals_chart.js`: mum grafiği, `autoscaleInfoProvider` ile `SL`/`TP1`/`TP2` otomatik Y ekseni ölçekleme, canlı WS `onWsPrice`, katman aç/kapa.
- `ui/signals/signals_inspector.js`: sağ alt 2 kart (`Sinyal Yapısı & Strateji Teşhisi` ve `Emir, Risk & Performans Değerlendirmesi`) + `Canlıda Aç` / `Pas Geç` / `Pozisyonu Kapat` aksiyonları.
- `ui/signals/signals_page.js`: `window.SignalsPage` orkestratörü, `İşlemler` → `Yapı ↗` tek tık geçişi ve `activeTab === 'signals'` kilidi.

## 3. Doğrulama
- `tests/test_signals_view.py` (6 test) + `tests/test_ui_signals_page.py` (2 test) + güncellenen `tests/test_ui_audit_panel.py` (2 test).
- Tüm paket: `603 passed`; 6/6 JS dosyası `node --check` temiz; Headless Chromium CDP (`1440×900` ve `390×844`) 0 overflow ve 0 JS hatası.
