---
title: Kokpit Analizler Kaldırma ve Ayarlar Alt Sayfaları
created: 2026-12-06
type: feature
tags: [ui, kokpit, ayarlar, temizlik, tdd]
---

# Kokpit Analizler Kaldırma ve Ayarlar Alt Sayfaları

- durum:: uygulandi_test_edildi
- tarih:: 2026-12-06
- katman:: ui + api
- toplam_test:: 661_passed
- node_test:: 40_passed
- plan:: `.hermes/plans/2026-12-06_222337-kokpit-analizler-kaldirma-ve-ayarlar-alt-sayfalar.md`
- commitler:: `f1e4e56` (Analizler kaldırma), `d2d2413` (Ayarlar alt sayfaları)

## 1. Kokpit → Analizler kaldırıldı
**Gerekçe:** Sinyaller sayfası BSL/SSL, piyasa karakteri ve yapı incelemesini zaten sağlıyor; alt sekme yinelenen görünüm ve ek yük (açılış isteği, 30 sn yoklama, her `signals_tick`'te yeniden çekim) üretiyordu.

**Silinenler:** `#cockpit-subtabs`, `#cockpit-subtab-live` sarmalayıcı (içerik yerinde), `#cockpit-subtab-analytics` (`ck-an-*`), `ui/cockpit_analytics.js`, `GET /api/v1/cockpit/analytics`, `src/execution/cockpit_analytics.py`, `tests/test_cockpit_analytics.py`, 2 Node testi.

**Tuzak (kapatıldı):** `switchTab` grafik genişliğini `window.activeCockpitSubtab === 'live'` koşuluna bağlıyordu; değişken yalnız silinen JS'de tanımlıydı → Kokpit'e dönüşte grafik yeniden boyutlanmayacaktı. Koşul `tab === 'cockpit' && chart` yapıldı; Node testi eski koşulla kırılıyor (RED doğrulandı).

**Karar zinciri etkisi:** yok — otopilot, tarama, pozisyon yönetimi modülü kullanmıyordu (grep ile doğrulandı).

**Kaybolan:** geçmiş gün otopsisi (gün seçici) ve Run 35 OOS beklenti kıyası. `/daily-stats` API'si duruyor; ileride İşlemler sekmesine kart olarak eklenebilir.

## 2. Ayarlar → sol menü + 3 alt sayfa
- `#tab-settings`: `flex flex-col md:flex-row`; sol `#settings-nav` (masaüstü dikey `md:w-48`, mobilde yatay kaydırmalı satır), içerik `#settings-content` (`flex-1 min-w-0`).
- Sayfalar: `#settings-page-system` (mevcut 4 akordiyon, **tüm input ID'leri ve `saveAllSettings` aynen**), `#settings-page-user` ve `#settings-page-admin` (giriş sistemi gelene kadar yer tutucu).
- `ui/settings/settings_shell.js`: `switchSettingsPage(page)`, `onSettingsTabActivated()`; son sayfa `localStorage` (`sinyalci.settingsPage`); yalnız açık sayfanın yükleyicisi çalışır, arka plan yoklaması yok.
- Ayarlar sekmesinde sağdaki kasa/parite kenar çubuğu (`#sidebar-watchlist`) gizlenir; diğer sekmelerde geri gelir.
- Canlıya bağlı olmayan alanlar `data-unwired` rozetiyle işaretlendi: broker, yedek veri sağlayıcı, LLM, Telegram. Bağlı tek alan haber karartma (`data-wired="news-blackout"`).

## 3. Doğrulama
- Taban 654 → 661 pytest; Node 39 → 40 (−2 analytics, +1 kokpit yeniden boyut, +2 ayarlar kabuğu).
- Yeni: `tests/test_ui_cockpit_single_view.py` (4), `tests/test_ui_settings_pages.py` (7); `tests/test_ui_settings_accordion.py` değişmeden yeşil.
- Canlı (uvicorn 22:38 UTC yeniden başlatıldı): `/api/v1/cockpit/analytics` → 404, `/static/cockpit_analytics.js` → 404; `scan-now` 5 aday, açık pozisyon yok.
- Chromium CDP 1440 px + 390 px: JS hatası 0, yatay taşma 0; Kokpit→İşlemler→Kokpit grafik 737/340 px; Ayarlar 3 sayfa geçişi, kenar çubuğu gizli/geri; `vision_analyze` PASS.
- `Tüm Ayarları Kaydet` tarayıcıdan çalıştırıldı: haber karartma 45/15 korundu.

## 4. Öğrenilen
- **Önceden var olan hata:** `saveAllSettings` boş Telegram Chat ID'yi `null` yerine `""` yazıyor (`index.html` `set-tg-chat`). Alan canlıya bağlı olmadığı için etkisiz; test sırasında oluşan değer `None`'a geri alındı. Düzeltme, Telegram bağlanırken ele alınmalı.
- Kaldırılan modülün global bayrağına başka dosyada koşul bağlanmışsa (`activeCockpitSubtab`), silme sessizce davranış değiştirir → `ui/` ve `src/` için "yasaklı belirteç" testi eklendi.

## İlgili
- [[04_Gelisme_ve_Hafiza/Kokpit_Analizler_Sekmesi_2026-12-01]] (kaldırıldı)
- [[01_Mimari/Iletisim_ve_Port_Haritasi]]
- Uzman erişim planı: `.hermes/plans/2026-12-06_212337-uzman-inceleme-modu-ve-erisim-korumasi.md` (Kullanıcı/Admin sayfaları bu plandaki giriş/yetki fazlarıyla dolar)
