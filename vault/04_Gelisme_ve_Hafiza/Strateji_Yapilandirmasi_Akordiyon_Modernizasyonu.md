---
title: Strateji Yapılandırması Akordiyon Modernizasyonu ve UI Refactor
created: 2026-11-24
type: memory
tags: [ui, strategy, accordion, refactor, tailwind, tdd]
---

# Strateji Yapılandırması Akordiyon Modernizasyonu

- durum:: tamamlandi
- bilesen:: `ui/index.html` (`#tab-strategy` - Strateji Yapılandırması Formu)
- test:: `tests/test_ui_strategy_accordion.py` (4_passed)
- toplam_proje_testi:: 103_passed
- bagli_plan:: [[.hermes/plans/2026-11-24_231500-strategy-accordion-ui.md]]

---

## 1. Talep ve Yapılan Değişiklikler

Strateji sekmesindeki (`#tab-strategy`) uzun dikey "Strateji Yapılandırması" paneli, Ayarlar sekmesindeki gibi bağımsız ve açılır-kapanır modern Tailwind akordiyon yapısına dönüştürüldü:

1. **4 Bağımsız Akordiyon Modülü:**
   - `strat-acc-algo`: **1. Algoritmik SMC & Skorlama** (İşlem riski, TP1 RR/Kâr oranı, Min Skor eşiği, FVG ATR çarpanı ve `saveStrategySettings()`).
   - `strat-acc-wallet`: **2. Sanal Kasa & Devre Kesici** (Başlangıç sermayesi, Sıfırla `resetWalletBalance()`, Risk %, Günlük Devre Kesici % ve Soğuma süresi).
   - `strat-acc-lifecycle`: **3. Sinyal Yaşam Döngüsü (TTL)** (Aktif switch, Hazır profiller, Varsayılan süre, H1 kapanış tavanı, Sembol bazlı süre tablosu `sig-ttl-table`, Fiyat kayması slider `sig-max-drift`, Tolerans ve `saveSignalLifecycleSettings()`).
   - `strat-acc-watchlist`: **4. Radar & Otopilot Pariteleri** (Yeni parite ekleme `addNewWatchlistSymbol()`, aktif sayaç ve takip listesi `strat-watchlist-items`).

2. **Varsayılan Kapalı State:**
   - Sayfa veya sekme yüklendiğinde tüm akordiyon panelleri varsayılan olarak kapalıdır (`hidden` sınıfı).

3. **Görsel Geçişler ve Dönen Chevron İkonları:**
   - Başlıklarda Tailwind `transition-transform duration-200` geçişli SVG okları kullanıldı. Panel açıldığında ok 180 derece döner (`rotate-180`) ve mavi vurgu kazanır.

4. **Event Bubbling Kalkanı:**
   - "+ Ekle", "Sıfırla" gibi butonlara basıldığında akordiyonun kazara kapanmasını önlemek için `event.stopPropagation()` ve `toggleStrategyAccordion` içinde etkileşimli element filtrelemesi yapıldı.

5. **Toplu Kontroller:**
   - Başlık alanına tek dokunuşla çalışan **"Hepsini Aç"** ve **"Hepsini Kapat"** (`toggleAllStrategyAccordions(openAll)`) butonları eklendi.

6. **DOM & API Bütünlüğü:**
   - 22 adet form/eleman ID'si ve arkadaki dinamik render motorları (`renderSigTtlTable()`, `renderWatchlistManager()`) eksiksiz korundu.

---

## 2. Doğrulama ve Testler

- `tests/test_ui_strategy_accordion.py` ile TDD döngüsü tamamlandı:
  - `test_ui_index_exists`: PASS
  - `test_strategy_accordion_elements_present_and_default_closed`: PASS
  - `test_all_strategy_input_ids_strictly_preserved`: PASS
  - `test_strategy_header_action_buttons_prevent_bubbling`: PASS
- Toplam proje regresyon testi: **103 passed** (`PYTHONPATH=. .venv/bin/pytest tests/`).
