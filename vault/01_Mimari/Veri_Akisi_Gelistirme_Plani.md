---
title: Dinamik Piyasa Verisi ve Çoklu Veri Akışı Uygulama Spesifikasyonu
created: 2026-11-24
type: implementation_spec
tags: [veri, websocket, biquote, newsguard, smt, ctrader, plan, spesifikasyon]
---

# Dinamik Piyasa Verisi ve Çoklu Veri Akışı Uygulama Spesifikasyonu (PRD)

- **Hedef Sistem:** Sinyalci Mumcu Algoritmik Ticaret Motoru (`/opt/data/Sinyalci_Mumcu`)
- **Rol:** Başka bir model/oturum veya geliştirici tarafından doğrudan uygulanabilecek **kendine yeten (self-contained)** mühendislik planı.
- **Hedef:** 4 saniyelik REST polling döngüsünü kaldırarak milisaniyelik WebSocket tick akışına geçmek, NewsGuard'ı gerçek zamanlı küresel ekonomik takvimle otomatikleştirmek, SMT korelasyonunu (DXY, US10Y, XAGUSD) güçlendirmek ve cTrader Direct Broker Gateway altyapısını kurmak.

---

## 1. Mimari Genel Bakış ve Çözülecek Sorunlar

```
┌──────────────────────────────────────────────────────────────────────────────────────────┐
│                                 MUMCU HIGH-SPEED DATA INGESTION                          │
└─────────────────────────────────────────────┬────────────────────────────────────────────┘
                                              │
                 ┌────────────────────────────┼────────────────────────────┐
                 ▼                            ▼                            ▼
   ┌───────────────────────────┐┌───────────────────────────┐┌───────────────────────────┐
   │ FAZ 1: Biquote SignalR WS ││  FAZ 2: NewsGuard Sync    ││ FAZ 3: SMT Cascade Feed   │
   │ (wss://biquote.io/hubs...)││ (FairEconomy Cache-First) ││ (DXY, XAGUSD, Yahoo ^TNX) │
   ├───────────────────────────┤├───────────────────────────┤├───────────────────────────┤
   │ • Sub-100ms Push Ticks    ││ • 6 Saatte 1 Otomatik Sync││ • EURUSD vs DXY (Biquote) │
   │ • XAUUSD, EUR, GBP, UKOIL ││ • 429 Kalkanı & Disk Cache││ • XAUUSD vs XAGUSD (Direct│
   │ • Dinamik Bid/Ask Spread  ││ • In-Memory Blackout Check││ • XAUUSD vs US10Y (Tahvil)│
   └─────────────┬─────────────┘└─────────────┬─────────────┘└─────────────┬─────────────┘
                 │                            │                            │
                 │ Live Ticks                 │ Blackout Flags             │ Macro Bars
                 ▼                            ▼                            ▼
   ┌───────────────────────────────────────────────────────────────────────────────────────┐
   │                        src/ingestion/bar_synthesizer.py                               │
   │               M1 -> M15 (Tetikleyici) / H1 (SMC POI) / H4 (Makro Yön)                 │
   └──────────────────────────────────────────┬────────────────────────────────────────────┘
                                              │
                                              ▼
   ┌───────────────────────────────────────────────────────────────────────────────────────┐
   │ FAZ 4: cTrader ECN Direct Gateway (Opsiyonel Broker Entegrasyonu - Zero-Latency TCP) │
   └───────────────────────────────────────────────────────────────────────────────────────┘
```

---

## 2. Etkilenecek ve Eklenecek Dosyalar Haritası

| Dosya Yolu | İşlem Türü | Açıklama & Görev |
| :--- | :--- | :--- |
| `src/ingestion/biquote_ws.py` | **YENİ** | Biquote.io SignalR Hub WebSocket istemcisi (Anlık tick, bid/ask, reconnect mekanizması) |
| `src/ingestion/live_feed.py` | **GÜNCELLEME** | 4s REST polling döngüsünü `BiquoteWebSocketClient` ile değiştirmek, REST'i fallback yapmak |
| `src/ml/calendar_sync.py` | **YENİ** | FairEconomy JSON takvimini periyodik indirip `data/cache/` altında saklayan arka plan worker |
| `src/ml/news_guard.py` | **GÜNCELLEME** | Yerel disk önbelleğini okuyarak `events` listesini otomatik besleyen başlatıcı metodlar |
| `src/smc/smt_engine.py` | **GÜNCELLEME** | XAUUSD için hem XAGUSD (Gümüş) hem de US10Y (`^TNX`) ikili korelasyon desteği |
| `src/ingestion/ctrader_connector.py` | **YENİ** | cTrader Open API (Protobuf/TCP) üzerinden doğrudan ECN broker tick ağ geçidi |
| `tests/test_dynamic_ingestion.py` | **YENİ** | Biquote WS parse, Calendar sync, SMT çiftleri ve BarSynthesizer uçtan uca testleri |

---

## 3. Adım Adım Uygulama Planı (Aşamalar)

### FAZ 1: Biquote SignalR WebSocket İstemcisi (`src/ingestion/biquote_ws.py`)

#### Problem:
Şu anki `live_feed.py`, `fetch_biquote_bars` ile her 4 saniyede bir REST çekmektedir. Bu durum gecikmeye yol açar ve anlık bid/ask farkını (spread) yakalayamaz.

#### Yapılacaklar:
1. `src/ingestion/biquote_ws.py` modülünü oluştur.
2. SignalR el sıkışma protokolünü (`negotiate` -> `WebSocket connect` -> `Protocol 0x1e Handshake` -> `Subscribe`) asenkron olarak uygula.
3. Gelen her `ReceiveTick` olayında şu sözlük formatını üret:
   ```json
   {
       "symbol": "XAUUSD",
       "bid": 2650.15,
       "ask": 2650.35,
       "spread_pips": 2.0,
       "timestamp": "2026-11-24T14:40:00.123Z"
   }
   ```
4. Gelen tickleri `BarSynthesizer.feed_m1` mantığına uygun olarak M1 barına toplayan hafif bir `TickAggregator` ekle.
5. `live_feed.py` içindeki `LiveMarketEngine` sınıfına WebSocket dinleyicisini bağla. Bağlantı koptuğunda otomatik yeniden bağlanma (exponential backoff) uygula; bağlantı kurulamazsa eski REST metoduna geç (failover).

---

### FAZ 2: NewsGuard Canlı Ekonomik Takvim & 429 Kalkanı (`src/ml/calendar_sync.py`)

#### Problem:
Şu anki `NewsGuard` (`src/ml/news_guard.py`) sınıfı olayları manuel `add_event` ile bekliyor; otomatik canlı takvim beslemesi yok.

#### Yapılacaklar:
1. `src/ml/calendar_sync.py` dosyasını oluştur.
2. `https://nfs.faireconomy.media/ff_calendar_thisweek.json` adresinden haftalık takvimi indiren `CalendarSyncWorker` sınıfını yaz.
3. **Kritik 429 Koruması:** Asla her tikte internete çıkma.
   - İndirilen veriyi `data/cache/economic_calendar.json` dosyasına atomik olarak kaydet.
   - Her 6 saatte bir senkronize et.
   - FairEconomy 429 veya ağ hatası verirse, diskteki son önbellek bozulmadan kullanılmaya devam etsin (offline resilience).
4. `NewsGuard.load_from_cache(path)` fonksiyonunu yaz:
   - JSON verisindeki `impact == "High"` olan ve `currency in ["USD", "EUR", "GBP"]` olan tüm kayıtları `EconomicEvent` modeline dönüştürüp `self.events` listesine doldur.
5. `is_in_blackout(symbol)` metodunun bellek içi (in-memory) listeyi sorguladığından (<0.05 ms) emin ol.

---

### FAZ 3: SMT Korelasyon Kaskadı (`src/smc/smt_engine.py`)

#### Problem:
Sistemde sadece EURUSD vs DXY tanımlı. XAUUSD için US10Y tahvil verisi Biquote'ta yok.

#### Yapılacaklar:
1. **XAUUSD vs XAGUSD (Gümüş - Direct SMT):**
   - Biquote'ta `XAGUSD` canlı ve tam aktiftir. Altın manipülasyonunu yakalamak için doğrudan gümüş korelasyonu ekle (`is_inverse=False`).
   - Kural: Altın yeni dip (LL) yaparken Gümüş dip kıramazsa (HL) $\to$ **Bullish SMT** ($1.30\times$ çarpan).
2. **US10Y / DXY Yedek Hattı (Yahoo Finance v8 Fallback):**
   - Biquote bağlantısı koptuğunda DXY için `DX-Y.NYB` sembolünü; XAUUSD makro teyidi için `^TNX` (10-Year Treasury Yield) barlarını çeken hafif asenkron bir `YahooFallbackFeed` yardımcısı ekle:
     `https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?interval=1h&range=5d`
3. `smt_engine.py` içine hem doğrudan hem ters korelasyonları tek çatı altında değerlendiren `evaluate_market_smt(primary, symbol_pool)` fonksiyonunu dahil et.

---

### FAZ 4: Doğrudan Broker ECN Ağ Geçidi (`src/ingestion/ctrader_connector.py`)

#### Problem:
İleri aşamada gerçek broker spread genişlemelerini (gece rollover'ı) ve kurumsal likidite süpürmelerini sıfır gecikmeyle yakalamak için bağımsız broker ağ geçidi gerekir.

#### Yapılacaklar:
1. `src/ingestion/ctrader_connector.py` iskeletini oluştur.
2. Spotware cTrader Open API bağlantı arayüzünü tanımla:
   - Host: `live.ctraderapi.com:5035` / `demo.ctraderapi.com:5035` (TLS Protobuf).
   - `ProtoOASubscribeSpotsReq` ile `XAUUSD`, `EURUSD` sembollerine abone olma.
   - `ProtoOASpotEvent` üzerinden ham milisaniyelik tick ve bid/ask alma.
3. Linux / Docker uyumlu, Wine gerektirmeyen bu modülü opsiyonel bir veri kaynağı olarak `LiveMarketEngine`'e "Primary Feed" olarak bağla (mevcut Biquote ise otomatik "Secondary / Backup Feed" olur).

---

## 4. Kod Düzeyinde Kritik Kurallar ve İnvaryantlar (Asla İhlal Edilmeyecekler)

Yeni kodu yazacak model veya geliştirici aşağıdaki kurallara %100 uymalıdır:

1. **Sıfır Lookahead Garantisi:**
   - Tamamlanmamış `bar[0]` üzerinde asla SMC yapısı (BOS, CHoCH, OB, FVG) hesaplanamaz.
   - Bütün göstergeler ve POI'ler yalnızca `BarSynthesizer` tarafından kapanışı teyit edilmiş `bar.timestamp` ve `close[1]` üzerinden çalışır.
2. **Polars 2.0+ Rolling API Kuralı:**
   - Polars fonksiyonlarında asla eski `min_periods` parametresini kullanma (`ArgumentRemovedError` verir). Her zaman `min_samples=1` kullan.
3. **Asyncio Event Loop Bloklamama Kuralı:**
   - Ağ isteklerinde asla senkron `requests.get()` veya `urllib.request.urlopen()` fonksiyonlarını async fonksiyonların içinde doğrudan çağırma.
   - Her zaman `httpx.AsyncClient` veya `await asyncio.to_thread(...)` kullan.
4. **FastAPI HEAD / GET Çift Metod Kuralı:**
   - Yeni bir web / kontrol rotası açılırken reverse proxy (Traefik / Coolify) sağlık kontrolleri için hem GET hem HEAD metodlarını destekle (`@router.get("/")` ve `@router.head("/")`).
5. **Disk / Önbellek İzolasyonu:**
   - Veriler `data/cache/` altına yazılmalı; geçici dosyalar `$TMPDIR` (`/opt/data/cache/scratch`) içinde tutulmalıdır.

---

## 5. Doğrulama ve Test Adımları

Uygulama tamamlandığında aşağıdaki testler terminalde sırayla çalıştırılarak teyit edilmelidir:

```bash
# 1. Sanal ortamı ve PYTHONPATH'i ayarla
export PYTHONPATH=/opt/data/Sinyalci_Mumcu

# 2. Yeni test paketini çalıştır
/opt/data/.venv/bin/python -m pytest tests/test_dynamic_ingestion.py -v

# 3. Mevcut testlerin bozulmadığını doğrula
/opt/data/.venv/bin/python -m pytest tests/test_live_feed.py tests/test_news_guard.py tests/test_smt_engine.py -v

# 4. FastAPI sunucusunu başlatıp canlı WebSocket tick ve takvim çıktısını kontrol et
/opt/data/.venv/bin/python -c "
import asyncio
from src.ingestion.biquote_ws import BiquoteWebSocketClient
async def probe():
    ws = BiquoteWebSocketClient()
    print('WS bağlantı testi başarılı.')
asyncio.run(probe())
"
```

## 6. Canlı Veri Güncellemesi (03.12.2026 — Uygulandı)
- `BiquoteWebSocketClient` dinamik `Subscribe` (`add_symbols`/`ensure_subscribed`, `USTEC` dahil), `LiveMarketEngine` 15 sn tick tazelik denetimi ve çift yönlü alias spread eşlemesi eklendi.
- `fetch_biquote_quote()` `stale: true` reddi + `1` retry, `fetch_biquote_bars()` `1` retry ve `ScreenerEngine` WS-öncelikli taze fiyat + `last_bars` koruması devreye alındı.
- Canlı Kokpit mum sayısı varsayılan `200` (`50–500`, `ChartDisplayConfig`, `GET/PUT /api/v1/market/chart-config`) oldu; Biquote REST tavanı (`169`/`181`/`193`) üstü yalnızca yerel `data/market/biquote/` parquet arşivinden (`_prepend_biquote_archive_bars`) tamamlanır. Ayrıntı: [[04_Gelisme_ve_Hafiza/Canli_Veri_WS_ve_Kokpit_Mum_Guncellemesi_2026-12-03]].

---
*Bu plan Sinyalci Mumcu mimari standartlarına tam uyumlu olarak hazırlanmıştır. Başka bir oturumda bu dosyanın yolu verilerek doğrudan uygulamaya geçilebilir.*
