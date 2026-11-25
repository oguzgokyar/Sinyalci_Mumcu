---
title: Canlı Kokpit İşlem Kartı Tasarım Modernizasyonu ve Dinamik Risk Barı
created: 2026-11-24
updated: 2026-11-24
type: memory
tags: [ui, kokpit, slider, pnl, risk_reward, tradingview, tailwind]
---

# Canlı Kokpit İşlem Kartı Tasarım Modernizasyonu ve Dinamik Risk Barı

- durum:: tamamlandi
- katman:: Presentation & Web UI
- etki_alani:: [ui/index.html, ui/live_card_preview.png]
- test_durumu:: 95_passed

---

## 1. Mimari İhtiyaç ve Kullanıcı Talebi
Mevcut Canlı Kokpit'te (`active-position-card`) açık pozisyonlar alt alta yığılmış (stacked) ve görsel risk/ödül göstergesi bulunmayan dikey bir kart yapısında sunuluyordu. Kullanıcı tarafından iletilen modern, yatay iki bölümlü (Sol: Canlı PnL & Fiyat, Sağ: SL/Giriş/TP + Risk/Ödül Çubuğu) kart konsepti kokpite ve işlemler masasına entegre edildi.

---

## 2. Uygulanan Tasarım ve Frontend Mimarisi

### A. Sol Vurgu Şeridi (Accent Border)
* İşlem yönüne göre anında görsel ayırt edicilik:
  * `BUY` / `BULLISH` pozisyonları için `border-l-4 border-l-emerald-500`
  * `SELL` / `BEARISH` pozisyonları için `border-l-4 border-l-red-500`

### B. İki Bölümlü Hiyerarşik Gövde
1. **Sol Panel (Finansal Vurgu):**
   * Koyu panel zemininde (`bg-[#07090e]`) büyük puntoyla `CANLI KÂR / ZARAR` ($ ve %) değeri.
   * Altında `GÜNCEL FİYAT` değeri (açık mavi / cyan, belirgin tipografi).
2. **Sağ Panel (Seviyeler, Risk Çubuğu ve Zamanlama):**
   * Üstte 3 kolonlu `SL (pips)`, `GİRİŞ` ve `TP1 (pips)` seviyeleri.
   * Ortada **Risk/Ödül Dinamik İlerleme Çubuğu (Slider)**.
   * Altta `Giriş Saati` ve `⏱ X dk açık` kronometre bilgisi.

### C. Normalleştirilmiş Canlı Risk / Ödül Slider Algoritması
Risk ve hedef kâr hem BUY hem de SELL işlemleri için insan odaklı sezgisel koordinata normalize edilmiştir:
* Sol Taraf = Risk / Kayıp Bölgesi (Kırmızı degrade, Maksimum Risk: `-$Risk`)
* Sağ Taraf = Ödül / Kâr Bölgesi (Yeşil degrade, Hedef Kazanç: `+$Reward`)
* Merkez (%50) = Giriş / Başa Baş (Breakeven)

```javascript
let sliderPos = 50;
if (isProfit && targetReward > 0) {
  sliderPos = 50 + (Math.min(pnlVal / targetReward, 1.0) * 50);
} else if (!isProfit && maxRisk > 0) {
  sliderPos = 50 - (Math.min(Math.abs(pnlVal) / maxRisk, 1.0) * 50);
}
sliderPos = Math.max(3, Math.min(97, sliderPos)); // Kenar taşma koruması
```
* Canlı fiyat girişteyken beyaz dairesel ışıklı imleç (`thumb`) tam merkezde durur. Fiyat kâra geçtikçe sağa (yeşile), zarara gittikçe sola (kırmızıya) dinamik kayar.

---

### D. Tıklanabilir Kartlar ve M15 İnfaz Grafiği Navigasyonu
Kullanıcı deneyimini güçlendirmek amacıyla işlem kartları tek tıklamayla grafiğe odaklanacak şekilde interaktif hale getirildi:
* **Merkezi Fonksiyon (`focusTradeChart`):**
  1. `switchTab('cockpit')`: Kullanıcı İşlemler Masası sekmesindeyse Canlı Kokpit'e geçirir.
  2. `selectSymbol(symbol)`: Kokpit parite seçimini ilgili enstrümana çeker ve WebSocket kotasyonunu senkronize eder.
  3. `selectTimeframe('M15')`: Zaman dilimini otomatik olarak M15 (tetikleme / execution grafiği) dilimine alır ve mumları çizer.
* **Event Bubbling Koruması:** `closeSinglePosition` butonuna `event.stopPropagation()` eklenerek pozisyon kapatma esnasında istem dışı grafik değişimi engellendi.
* **Aktif Kart Odak Halkası (Focus Ring):** O an grafikte açık olan parite ile kartın paritesi eşleştiğinde karta `ring-2 ring-blue-500/70 shadow-lg shadow-blue-950/40` mavi odak çerçevesi ve başlığa `M15 ↗` rozeti eklenir.

---

### E. Sinyal Yaşam Döngüsü UI Bileşenleri (24.11.2026)
* **Strateji › Sinyal Yaşam Döngüsü (TTL) paneli** (`#sig-lifecycle-panel`, sol sütun, Kasa bloğunun altında): aç/kapa, 3 hazır profil (Ölçüme Dayalı / Sabit 60 dk / Swing 4 saat; sadece formu doldurur), varsayılan süre, H1 tavanı, izleme listesinden üretilen sembol süre tablosu (sembole özel değer + ↺ ile varsayılana dönüş, etkin ömür, 2 saatlik ölçüm referansı), kayma kaydırıcısı ve canlı R:R önizlemesi `(2 − x)/(1 + x)`, kayma yönü, elle açma politikası, kurulum toleransı, "Son 7 gün" düşme nedeni şeridi. Kayıt `PUT /api/v1/signals/lifecycle/config` ile yapılır; maskeli `/settings` gövdesi kullanılmaz. 120 dk üzeri sürede sarı uyarı gösterilir.
* **İşlemler › Üretilen Sinyaller kartı:** ACTIVE kartta saniyelik `⏳ Kalan mm:ss / TTL`, renkli R rozeti (yeşil < 0.6×sınır, sarı ≤ sınır, kırmızı aşıldı) ve canlı fiyat. Süre dolunca veya `valid=false` olunca "Canlıda Aç" butonu kilitlenir. Kapanan sekmesinde `EXPIRED · <neden>` etiketi. `signals_tick` WS olayıyla liste anında yenilenir.
* **Elle açma:** `SIGNAL_INVALID` durumunda uyarı gösterilir; uyar modunda `confirm()` ile `?force=true` gönderilir.
* **Bilgi Bankası:** Bölümlere `id="kb-<id>"` bağlantısı eklendi (Strateji'deki ⓘ simgesi buraya kaydırır). `tunable` kartlarda "Kural" yerine mavi "Ayarlanabilir" rozeti.
* **Gerçek tarayıcı ekran görüntüleri:** `ui/tab_strategy_signal_ttl.png`, `ui/tab_operations_signal_ttl.png`, `ui/tab_knowledge_signal_ttl.png`.
* Ayrıntı: [[02_Cekirdek_Moduller/Sinyal_Yasam_Dongusu_TTL]]

---

## 3. Doğrulama ve Testler
* **TDD Testleri:** `PYTHONPATH=. .venv/bin/python -m pytest tests/` çalıştırılarak mevcut 44 testin tamamının yeşilde kaldığı doğrulandı.
* **Görsel İnceleme (Vision QA):** Headless Chromium ile `ui/live_card_preview.png` ve `ui/card_clicked_preview.png` ekran görüntüleri alındı; XAUUSD kartına tıklandığında grafiğin saniyesinde M15 XAUUSD görünümüne geçtiği ve odak çerçevesinin yandığı vision_analyze ile doğrulandı.
