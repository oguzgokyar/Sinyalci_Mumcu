---
title: Canlı Piyasa Verisi, WebSocket ve PnL Hata Çözümleri
created: 2026-11-24
updated: 2026-11-24
type: memory
tags: [pnl, biquote, websocket, troubleshooting, bugfix, smc, kokpit]
---

# Canlı Piyasa Verisi, WebSocket ve PnL Hata Çözümleri

- durum:: tamamlandi
- etki_alani:: [src/execution/autopilot_engine.py, src/ingestion/biquote_ws.py, src/ingestion/live_feed.py, src/api/routes.py, ui/index.html]
- test_durumu:: 44_passed

---

## 1. Tespit Edilen Problemler ve Kök Neden Analizi

### A. Emir Kartlarında Kâr/Zarar Dinamik Güncellenmiyordu
- **Kök Neden 1 (Forex Çarpanı):** `autopilot_engine.py` içinde döviz çiftleri için `mult = 10.0` kullanılmıştı (1 standart lot = 100.000 birim yerine 10 çarpanı). 20 piplik bir kâr $200 yerine $0.02 hesaplanıyor ve ekranda `+$0.00` olarak donup kalıyordu.
- **Kök Neden 2 (Endeks Çarpanı):** NAS100 için `mult = 100.0` kullanılmıştı (1 endeks puanı $1 yerine $100). 50 puanlık normal bir salınım -$5.125 zarar üreterek **Günlük Devre Kesiciyi (-%3 / -$1500)** haksız yere kilitliyordu.
- **Kök Neden 3 (Devre Kesici Deadlock):** Devre kesici kilitlendiğinde `run_cycle()` fonksiyonu erken `return` ediyordu; bu yüzden açık pozisyonların SL/TP yönetimi (`_manage_open_trades`) ve radar taraması tamamen duruyordu.
- **Kök Neden 4 (Statik Fiyat Önceliği):** `get_live_positions()` anlık WebSocket tick'i yerine eski screener radarındaki fiyata bakıyordu.

### B. Bazı Yerlerde Forex / Emtia Değerleri Donup Kalıyordu
- **Kök Neden 1 (SignalR Alias Eksikliği):** Biquote.io üzerinde NAS100 sembolü `USTEC` olarak geçer. `biquote_ws.py` istemcisinde `SYMBOL_ALIAS_MAP` olmadığı ve `DEFAULT_SYMBOLS` içinde yer almadığı için endeks tickleri yakalanamıyordu.
- **Kök Neden 2 (SignalR Ping/Keep-Alive Yokluğu):** SignalR JSON protokolünde sunucu periyodik ping bekler (`{"type": 6}\x1e`). Ping atılmadığı için soket bağlantısı 2-3 dakika sonra sessizce kopuyordu.
- **Kök Neden 3 (Bayat Tick Kontrolü Eksikliği):** `get_latest_tick()` gelen tick'in zamanını kontrol etmediği için, bağlantı kopsa dahi saatler önceki son tick'i canlı veri olarak döndürüyordu.

### C. Ekran Uzun Süre Açık Kalınca Göstergelerin Sapması
- **Kök Neden 1 (LightweightCharts Bar Kayması):** Yeni bir H1/M15 barı açıldığında yalnızca son bar `update()` ediliyor, bar dizisinin tamamı (`setData`) senkronize edilmiyordu. Bu durum zaman ekseninde kümülatif kaymaya yol açıyordu.
- **Kök Neden 2 (Hatalı Altın SMT Benchmark'ı):** XAUUSD için Biquote'ta verisi bulunmayan `US10Y` sembolü benchmark seçilmişti (0 bar dönüyordu). Bu yüzden Altın'da SMT hesaplaması kilitleniyordu. DXY ile ters korelasyon benchmark'ı kurularak çözüldü.
- **Kök Neden 3 (Aşırı HTTP Polling):** Her 6 saniyede bir tüm zaman dilimleri için 50'şer barlık ağır REST OHLC istekleri atılıyordu. Bu sıklık 30 saniyeye dengelendi; aradaki saniyelik fiyat güncellemeleri WebSocket tick'leri üzerinden sağlandı.

### D. Canlı Kokpit Emirlerinde Güncel Fiyat Görünmüyordu
- `ui/index.html` içindeki `renderPositionsData()` fonksiyonunda sadece Giriş, SL ve TP vardı; Güncel Fiyat alanı eklenmemişti.

---

## 2. Uygulanan Mimari Çözümler

### 1. Matematiksel Olarak Kesin Metrik Motoru (`calculate_trade_metrics`)
```python
# Forex: 1.0 Lot = 100.000 birim. 1 pip (0.0001) = $10.00 USD.
# Altın (XAUUSD): 1.0 Lot = 100 oz. $1.00 hareket = $100.00 USD.
# Gümüş (XAGUSD): 1.0 Lot = 5000 oz.
# Endeks (NAS100 / USTEC): 1.0 Lot = 1 kontrat. 1 endeks puanı = $1.00 USD.
# JPY Çiftleri (USDJPY): (Fiyat Farkı * Lot * 100.000) / Güncel Fiyat (USD dönüşümlü).
```

### 2. Canlı Fiyat Önceliklendirme (`get_realtime_price`)
1. **Biquote WebSocket Tick:** $\le 15$ saniye taze ise doğrudan sub-second tick kullanılır.
2. **LiveEngine Anlık Fiyat:** Aktif parite ise motorun hafızasındaki anlık fiyat.
3. **Biquote REST Snapshot:** Hızlı sub-second REST sorgusu.
4. **Screener Radar Önbelleği / Giriş Fiyatı:** Fallback. Sadece gösterim içindir; karar veren çağrılar (`allow_cache=False, fallback_price=None`) bu adımları atlar → [[04_Gelisme_ve_Hafiza/Sinyal_Yasam_Dongusu_Hata_Cozumleri]].

### 3. Devre Kesici & Açık Pozisyon Ayrımı
- `summary.daily_circuit_breaker_active` aktif olsa bile:
  - `screener.scan_all()` radar fiyatlarını güncellemeye devam eder.
  - `_manage_open_trades()` (2 sn tick + run_cycle) açık pozisyonları denetler: TP1 -> `TP1_HIT` tam kapanış, SL -> `SL_HIT`/`BE_EXIT`.
  - Sadece **yeni işlem açılması** bloke edilir.

### 4. WebSocket SignalR Kalp Atışı (Ping) & Alias Eşleme
- 15 saniyelik arka plan `_ping_loop` (`{"type": 6}\x1e`) eklendi.
- `NAS100` $\leftrightarrow$ `USTEC` çift yönlü alias eşlendi.
- `get_latest_tick(max_age_seconds=10.0)` ile bayat tick süzgeci getirildi.

### 5. Canlı Kokpit ve İşlemler Masası UI Entegrasyonu
- Kokpit emir kartına mavi, yanıp sönen **Güncel Fiyat** alanı ve pip mesafesi eklendi.
- WebSocket'ten gelen `positions_tick` hem Canlı Kokpit kartını (`renderPositionsData`) hem de İşlemler Masasını (`renderOperationsPositionsData`) anında günceller.
- Bar sayısı değiştiğinde `candleSeries.setData()` ile grafik zaman kayması sıfırlanır.

---

## 3. Doğrulama ve Test Sonuçları
- `tests/test_pnl_and_positions.py` ile Forex, Altın ve Endeks PnL metrikleri doğrulandı.
- Toplam **44 test** başarıyla geçti (`pytest tests/`).
- Canlı REST ve WebSocket soketleri üzerinden tüm paritelerde anlık veri akışı teyit edildi.
