---
title: Canlı Veri WebSocket Kapsamı, Bayatlık Kalkanı ve Kokpit 200 Mum Güncellemesi (03.12.2026)
created: 2026-12-03
type: memory
tags: [biquote, websocket, ustec, nas100, kokpit, chart_config, strateji, tdd]
---

# Canlı Veri WebSocket Kapsamı, Bayatlık Kalkanı ve Kokpit 200 Mum Güncellemesi (03.12.2026)

- durum:: tamamlandi
- tarih:: 2026-12-03
- commitler:: [`2b0089e`, `f91027f`, `1c06280`, `d269dfb`]
- test_durumu:: 586_passed (`tests/test_live_feed_ws.py`: +12 test)
- etki_alani:: [`src/ingestion/biquote_ws.py`, `src/ingestion/live_feed.py`, `src/execution/screener_engine.py`, `src/common/settings_schema.py`, `src/execution/autopilot_engine.py`, `src/api/routes.py`, `src/api/main.py`, `ui/index.html`, `tests/test_live_feed_ws.py`]

---

## 1. Çözülen Problemler
1. **NAS100 / İzleme Listesi WS Kör Noktası:** `LiveMarketEngine`, `BiquoteWebSocketClient` kurulumunda `USTEC` (`NAS100`) ve kullanıcı ekli pariteleri başlangıçta aboneliğe almıyordu; sembol değiştirildiğinde veya izleme listesine yeni parite eklendiğinde canlı SignalR `Subscribe` çağrısı yapılmıyordu.
2. **Yanıltıcı WS Kaynak Etiketi ve Bayat Tick:** `get_market_state()`, `ws_client.is_connected` doğruysa tick yaşı kontrolsüz biçimde `"Biquote SignalR WS"` yazabiliyordu; `NAS100` spread değeri alias dönüşümü yapılmadığı için `0.0` kalabiliyordu.
3. **REST Bayatlık & Tekil Hata Kırılganlığı:** `fetch_biquote_quote()` Biquote REST yanıtındaki `stale: true` bayrağını reddetmiyor, `fetch_biquote_quote()` ve `fetch_biquote_bars()` geçici ağ hatalarında 1 yeniden deneme yapmıyordu. `ScreenerEngine` boş bar dönüşünde `last_bars[sym]` önbelleğini silebiliyordu ve fiyat için her taramada REST'e gidiyordu.
4. **Çoklu Sembol Yayını & NAS100 Ondalık Biçimi:** `main.py` WS yayını yalnızca seçili tek sembolü ittiği için kenar çubuğu diğer pariteler için anlık tick alamıyordu. Kokpit `ui/index.html` içinde 2 ondalık yalnız `XAU` için ayrılmıştı; `NAS100` (`27637.99000`) 5 ondalık gösteriliyordu.
5. **Kokpit Grafik Mum Sayısı (50 → 200) ve Strateji Sayfası Ayarı:** Grafik `50` mum ile sınırlıydı ve kullanıcı tarafından ayarlanamıyordu. Biquote REST uç noktası (`M15: 193`, `H1: 169`, `H4: 181` bar) tavanının ötesi için yerel Biquote parquet arşivinden tamamlama desteği yoktu.

---

## 2. Uygulanan Değişiklikler (4 Commit)
1. **`2b0089e` — Dinamik WS Aboneliği & 15 sn Bayatlık Süzgeci:**
   - `BiquoteWebSocketClient` (`biquote_ws.py`): `_ws`/`_loop` takibi, `add_symbols()` ve `await ensure_subscribed()` ile çalışma zamanında SignalR `Subscribe` gönderimi.
   - `LiveMarketEngine` (`live_feed.py`): `DEFAULT_SYMBOLS` + `primary_symbol` aliası başlangıç aboneliği; `on_ws_tick` çift yönlü alias spread haritası; `get_market_state()` içinde `max_age_seconds=15.0` taze tick denetimi (`feed.has_fresh_tick`, `feed.source`).
   - `routes.py` & `main.py`: `/strategy/watchlist`, `/strategy/watchlist/add`, `/market/state`, `/market/symbol` ve başlangıç döngüsü yeni sembolleri WS aboneliğine ekler.
2. **`f91027f` — REST Bayatlık/Retry Kalkanı & `ScreenerEngine` WS Önceliği:**
   - `fetch_biquote_quote()` (`stale: true` reddi + `retries=1`) ve `fetch_biquote_bars()` (boş yanıt/hata durumunda `retries=1`).
   - `ScreenerEngine(..., ws_client=live_engine.ws_client)`: `analyze_symbol()` içinde önce 15 sn taze WS mid fiyatı (`_fresh_ws_price`), yoksa REST yedek; boş bar dönüşünde önceki `last_bars[sym]` korunur.
3. **`1c06280` — Çoklu Sembol `market_tick` & `NAS100` 2 Ondalık:**
   - `main.py`: `collect_watchlist_ticks()` izleme listesindeki birincil olmayan sembollerin taze WS ticklerini de `market_tick` olarak yayınlar.
   - `ui/index.html`: `isTwoDecSymbol()` (`XAU`, `NAS`, `USTEC`, `US30` → 2 ondalık, FX → 5 ondalık).
4. **`d269dfb` — Varsayılan 200 Mum, Biquote Arşiv Tamamlama & Strateji Ayarı:**
   - `ChartDisplayConfig` (`candle_count: int = 200`, `ge=50, le=500`), `CHART_DISPLAY_KV_KEY = "chart_display_config"` (`autopilot_engine.py`), `GET/PUT /api/v1/market/chart-config` (`routes.py`).
   - `live_feed.py`: `_prepend_biquote_archive_bars()` ile yalnızca yerel `data/market/biquote/` parquet arşivinden (`5m` veya `1h` yeniden örneklenerek) Biquote REST tavanı üstündeki eksik barlar öne eklenir (Dukascopy/Yahoo fiyat farkı nedeniyle karıştırılmaz).
   - `ui/index.html`: Strateji sekmesine kapalı varsayılanlı **6. Kokpit Grafik & Mum Sayısı** akordiyonu (`#strat-acc-chart-body`, `#chart-candle-count`, `#chart-cfg-badge`, `loadChartDisplayConfig`, `saveChartDisplayConfig`).

---

## 3. Doğrulama Kanıtları (03.12.2026, ~22:22–22:26 UTC)
- **Pytest Tam Paket:** `env -u PYTHONHOME PYTHONPATH=. .venv/bin/pytest tests -q --tb=line` → **586 passed** (574 mevcut + 12 yeni test `tests/test_live_feed_ws.py`).
- **Canlı Sunucu (`127.0.0.1:8000`, PID `4187227`):**
  - `GET /api/v1/market/chart-config` → `{"candle_count": 200}`; `PUT` ile `250` testinde `NAS100 M15` `250` mum verdi, ardından `200`'e geri alındı.
  - `GET /api/v1/market/state?symbol=EURUSD&timeframe=M15` (`marketState: open`) → `candles=200`, `feed={'source': 'Biquote SignalR WS', 'is_ws_connected': True, 'has_fresh_tick': True, 'spread_pips': 4.3}`.
  - `GET /api/v1/market/state?symbol=NAS100&timeframe=M15` (22:23 UTC CME günlük arası `marketState: closed`, Biquote REST `stale: true`) → `candles=200`, `spread_pips=0.63`, bayatlık süzgeci gereği `has_fresh_tick=False`, `source='Biquote REST'`; `GET /api/v1/feed/status` `USTEC`/`NAS100` spreadini (`0.63`) ve son `latest_tick`'i (`27638.495`) doğruladı.
  - `/ws` akışında `NAS100`, `EURUSD`, `GBPUSD`, `USDJPY` çoklu sembol `market_tick` yayını gözlendi.
- **Headless Chromium CDP:** Masaüstü (`1440×900`, `overflowDesktop: False`), `NAS100 M15` (`livePrice: '27637.99'`, `candleCount: '200 Bar (Yerel Saat)'`), Strateji sekmesi 6. akordiyon (`chartInput: '200'`, `chartBadge: '200 Mum'`), mobil (`390×844`, `overflow: 0 px`) ve `JS Runtime exceptions: []` doğrulandı.
- **Kısıt:** `H1` ve `H4` mum sayıları Biquote REST tavanı (`169`/`181`) seviyesindedir; `200`–`500` aralığının `H1`/`H4`'te dolması `data/market/biquote/` arşivinin zaman içinde birikmesine bağlıdır. Ayrıca `USTEC`/`XAUUSD` için aktif seans saatinde WS `has_fresh_tick=True` gözlemi, doğrulama CME günlük arası (`22:00–23:00 UTC`) içine denk geldiği için sonraki açık seansta teyit edilir.
