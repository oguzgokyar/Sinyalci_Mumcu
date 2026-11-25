---
title: Ayarlar Sayfası Akordiyon Modernizasyonu ve UI Refactor
created: 2026-11-24
type: memory
tags: [ui, settings, accordion, refactor, tailwind, tdd]
---

# Ayarlar Sayfası Akordiyon Modernizasyonu

- durum:: tamamlandi
- bilesen:: `ui/index.html` (`#tab-settings`)
- test:: `tests/test_ui_settings_accordion.py` (4_passed)
- bagli_plan:: [[.hermes/plans/2026-11-24_224500-settings-accordion-ui.md]]

---

## 1. Talep ve Yapılan Değişiklikler

Kullanıcı talebi doğrultusunda `ui/index.html` altındaki `#tab-settings` (Uygulama & API Ayarları) sayfası yeniden yapılandırıldı:

1. **Bağımsız Akordiyon Yapısı:**
   - 4 ana bölümün her biri bağımsız olarak açılıp kapanabilen modern akordiyon kartlarına dönüştürüldü:
     - `acc-broker`: 1. Broker & İnfaz Köprüsü
     - `acc-feeds`: 2. Piyasa Veri Akışları (Data Feeds)
     - `acc-llm`: 3. Yapay Zeka & LLM Sağlayıcı
     - `acc-shields`: 4. Bildirimler & Piyasa Kalkanları
   - Herhangi bir bölümün açılması diğer açık bölümleri kapatmaz (çoklu görünüm serbestisi).

2. **Varsayılan Kapalı Durum:**
   - Sayfa ilk açıldığında tüm bölümler varsayılan olarak kapalıdır (`hidden` sınıfı ile).

3. **Görsel Geçişler ve Dönen Chevron İkonları:**
   - Başlıklarda Tailwind geçişli SVG chevron ikonları (`rotate-180`) kullanıldı. Açıldığında ikon döner ve mavi vurgu kazanır.

4. **Event Bubbling Kalkanı:**
   - Başlık satırlarında yer alan "Bağlantıyı Test Et", "Piyasa Akışını Test Et" gibi butonlara basıldığında akordiyonun kazara kapanmasını önlemek için butonlara `event.stopPropagation()` bağlandı ve `toggleSettingsAccordion` içinde buton/input/select filtrelemesi uygulandı.

5. **Toplu Kontroller:**
   - Sekme üst çubuğuna operatör kolaylığı için **"Hepsini Aç"** ve **"Hepsini Kapat"** butonları eklendi.

6. **DOM ve API Korunumu:**
   - 16 adet form girdi ID'si (`set-broker-type`, `set-account-mode`, vb.), `loadSettingsForForm()`, `saveAllSettings()` ve `/api/v1/settings` uç noktaları eksiksiz korundu.

---

## 2. Doğrulama ve Testler

- `tests/test_ui_settings_accordion.py` ile TDD döngüsü tamamlandı:
  - `test_ui_index_exists`: PASS
  - `test_settings_accordion_elements_present_and_default_closed`: PASS
  - `test_all_settings_input_ids_strictly_preserved`: PASS
  - `test_test_target_buttons_prevent_event_propagation`: PASS
- Toplam sistem testi: **99 passed** (`PYTHONPATH=. .venv/bin/pytest tests/`).
