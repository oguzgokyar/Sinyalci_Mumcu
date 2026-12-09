# Backtest Haber ve Seans Denetimi — Geliştirme Mimarisi

> **For Hermes:** Uygulama onayından sonra `subagent-dev-orchestration` ve TDD becerileriyle görev görev ilerle. Bu belge mimari öneridir; uygulama kodu değildir.

**Revizyon:** 1.3 (Uygulandı ve doğrulandı — `651 passed` pytest + `31 passed` Node; `tv_4y_20261205` veri seti `data/calendar_history/` altında yayında) — Kullanıcı talebiyle **Sinyaller sayfasındaki tüm gerçekleşmiş işlemlerde (Backtest, Geçmiş kapalı ve dönem sonu açık) giriş `lot_size` değerinin gösterimi** plana eklendi; mevcut API ve UI boşlukları koddan doğrulandı. (Rev 1.2: talep üzerine diskte SQLite indeksi modeli; Rev 1.1: H4 hizası, bant çizimi ve Lab istek yarışı).
**Amaç:** Etkin paritelerin son dört yıllık ekonomik olaylarını ve piyasa/seans durumlarını, mevcut backtest işlemlerine sonuçlarını değiştirmeden bağlamak; grafikte açıklama saatinin 15 dakika öncesini ve sonrasını göstermek, kâr/zarar ilişkisini denetlenebilir kılmak.
**Mimari:** Kaynağı sürümlenmiş tarihsel olay deposu → salt-okunur olay/seans bağlamı → işlem zaman ilişkisi → mevcut Sinyaller/Backtest grafiğine bağımsız katman. İşlem üretim motoru, risk/PnL hesapları ve kayıtlı koşular değişmez.
**Teknoloji:** Mevcut Python, FastAPI, Polars/Parquet, SQLite, stdlib `zoneinfo`, Lightweight Charts 4.2.1 primitives, mevcut ViewRuntime. Yeni paket/ücretli sağlayıcı kurulumu bu planın onayıyla otomatik yetkilendirilmez.

---

## 1. Kapsam ve sınırlar

### Korunacaklar
- `src/execution/autopilot_engine.py`, `src/execution/screener_engine.py`, `src/smc/sweep_reversal.py`.
- `src/backtest/runner.py`, `src/backtest/pipeline.py`, `src/backtest/market.py` işlem davranışı.
- `calculate_trade_metrics` ve Forex=100.000, altın=100 oz, endeks=1 çarpanları.
- Canlı DB/KV, canlı NewsGuard 45/15 dakika kuralı, WebSocket/ping/SL-TP yönetimi.
- `data/backtest.duckdb` koşu/trade kayıtları ve eski metrikleri; tarihsel veriye not eklemek için bunlara yazılmaz.
- Kilitli dönem erişim/onay sınırları; yeni deney, holdout açma veya strateji optimizasyonu yapılmaz.

### İlk sürümün çıktısı
1. Kaynak hakları ve kapsamı doğrulanmış, etkin sembollere bağlı dört yıllık haber veri seti.
2. Sinyaller → Backtest grafiğinde ±15 dakika haber bandı, açıklama çizgisi ve seans katmanları.
3. Giriş/çıkış/pozisyon açıkken maruziyet ayrımı ve kaynak/kapsama rozeti.
4. Seçili koşu için tüm işlemlerden hesaplanan haber/seans kırılımları ve filtreler.
5. Aynı servis/çizim modülünü kullanan Backtest Lab işlem tekrar oynatma adaptörü (ayrı UI doğrulama kapısı).
6. Sinyaller sayfasında gerçekleşmiş tüm işlemlerin (Backtest kartları, Geçmiş kapalı işlemler ve sağ detay/metrik paneli) kayıtlı giriş `lot_size` değerinin eksiksiz gösterimi.

### Kapsam dışı
- Haber saatlerinde otomatik yeni işlem engelleme, açık pozisyon kapatma, SL/TP veya lot değiştirme.
- Eski koşudan haber işlemlerini silerek "filtreli stratejinin getirisi" üretmek. Pozisyon limiti/cooldown/devre kesici yüzünden bunun için ayrı replay gerekir.
- Gerçek haber tick slippage/spread/swap modelinin iyileştirildiği iddiası. İşaretleme analiz doğruluğunu artırır; M1 simülasyonu tick gerçekliğine dönüşmez.
- Ücretli üyelik satın alma, yeni scraper/paket kurma, CAPTCHA/erişim kontrolü aşma.

## 2. Doğrulanan mevcut durum

Aşağıdakiler kaynak kodu ve belirtilen salt-okunur sorgulardan doğrulandı; vault tek başına kanıt sayılmadı.

| Bulgu | Kanıt |
|---|---|
| SQLite'da etkin liste XAUUSD, EURUSD, GBPUSD, USDJPY, NAS100 | `system_kv.watchlist_symbols`, `mode=ro` sorgusu; okuyucu `src/execution/autopilot_engine.py:557` |
| USD/EUR/GBP/JPY ekonomik olayları gerekir; XAUUSD ve NAS100 için USD | `src/ml/news_guard.py:28-40`; XAU ekonomik para birimi gibi veri çekim hedefi yapılmamalı |
| 44 kayıtlı koşunun 13'ü Sweep+CHoCH; bu 13'ünün tamamında `metrics.news_filter=none` | `data/backtest.duckdb` READ_ONLY ile `bt_runs(id,spec,extra,metrics)` sorgusu; config `extra.kv` ve `spec.kv` birleştirilerek okundu |
| Sweep koşuları 2023-01-01'den başlıyor, son kayıtlı dönem 2026-12-04'te bitiyor | Aynı kayıt sorgusu; bütün aralığın her sembolde fiyat verisiyle eksiksiz olduğu iddia edilmez |
| Yerel haber arşivi yalnız 2026-W48 ve W49 | `data/cache/news_archive/*.json` dosya envanteri |
| Standard Lab koşusu `RunConfig.news` vermiyor | `src/backtest/pipeline.py:170-171`; `src/backtest/runner.py:44,165` |
| HistoricalNews var ama eksik kapsamı bloklayan bir güvence değil | `src/backtest/news.py:19-26`: `covered()` var, `is_stale()` daima False; sıfır olay tam kapsam demek değildir |
| Haftalık FF arşivi içerik değişince aynı dosyanın üzerine yazıyor | `src/backtest/recorder.py:72-88`; point-in-time sürüm arşivi değil |
| Takvim kalkanı ile piyasanın fiziksel açıklığı ayrı tutulmalı | `src/common/market_calendar.py:195-209,261-285` |
| Mevcut seanslar genelleştirilmiş | `src/common/market_calendar.py:160-161,213-239`: metal/endeks CME yaklaşımı, ABD tatillerinde tek 13:00 NY durma kuralı |
| Backtest trade ayrıntısına yeni salt-okunur veri eklemek için hazır sınır var | `src/execution/backtest_view_service.py:390-568`, `src/api/signals_routes.py:99-108` |
| Mevcut grafik en yakın muma yuvarlıyor ve tarayıcı saat farkını ekliyor | `ui/signals/signals_chart.js:19-38,146-148`; ±15dk için bu fonksiyon doğrudan kullanılamaz |
| Overlay çözümleyici zaman bulunamazsa kenara yaslanıyor | `ui/signals/signals_chart_overlays.js:11-26`; haber bandı için ayrı kesin zaman çözümleme gerekir |
| Seçim istekleri için generation/abort koruması ve 5dk detail cache var | `ui/signals/signals_page.js:73-110`; eşzamanlı, commitlenmemiş ViewRuntime düzenlemeleri mevcut |
| Lab replay ayrı grafik kullanıyor | `ui/bt.js:356-384`; aynı olay servisi için ince adaptör yeterli |
| Mevcut denetimin all_ok alanı haber/seans kapsamını içermiyor | `src/execution/backtest_view_service.py:370`; UI `ui/signals/signals_bt_panel.js:172-185` '%100 Doğrulandı' yazıyor |
| Giriş `lot_size` gösterimi yalnız canlı açık emirde var; Backtest ve Geçmiş kapalı işlemlerde gizli | `backtest_view_service.py:263,517` ve `signals_view_service.py:549` `lot_size` döndürüyor, `signals_view_service.py:371-380` feed özetinde eksik; UI'da yalnız `signals_sidebar.js:51` ve `signals_inspector.js:137` (`OPEN`+`live`) basıyor, `signals_bt_panel.js:117-137` ve `signals_inspector.js:169-175` basmıyor |

**Çalışma zamanı sınırı:** Bu incelemede localhost:8000 GET bağlantısı reddedildi ve `src.api.main`/`run_server.sh` süreci bulunmadı. Sunucu başlatılmadı/değiştirilmedi. Bu nedenle bu turdaki etkin liste API değil, salt-okunur kalıcı KV'den doğrulandı; canlı DOM doğrulaması yapılmadı.
**Test durumu:** Önceki soru turunda ilgili 91 test geçti. Bu mimari turunda test çalıştırılmadı; yeni özellik için RED/GREEN veya tam paket başarı iddiası yok.

## 3. Tarih ve sembol kapsamı

- Harfi harfine son dört yıl: **2022-12-05 → veri çekiminin sabitlenecek UTC kesim anı** (bu incelemede 2026-12-05).
- Kayıtlı uzun backtestlerle örtüşen bölüm **2023-01-01 → koşunun kendi bitişi**. 2022 Aralık için mum/işlem yoksa bu ayrıca gösterilir; haber var diye mum üretilemez.
- Job başlangıcında etkin semboller ve bunların para birimleri snapshot olarak sabitlenir. Sonradan watchlist değişmesi eski veri setini değiştirmez.
- Güncel kapsamda XAUUSD→USD, NAS100/USTEC→USD, EURUSD→EUR+USD, GBPUSD→GBP+USD, USDJPY→USD+JPY.
- EUR için yalnız 'European Union' ülkesini almak yetmez: ECB/euro bölgesi ile ilgili üye ülke açıklamalarının EUR eşlemesi sağlayıcıya özgü açık bir tabloda tutulur. Kaynağın boş `Currency` alanı veya `$` sembolü doğrudan para birimi kodu sayılmaz.
- Mevcut koşu görüntülenirken o koşunun sembolleri korunur. Güncel watchlist filtresi eski işlemleri sessizce saklamaz; kapsanmayan semboller UNKNOWN olur.

## 4. Tarihsel veri kaynağı — seçim kapısı

| Aday | Doğrulanan | Sınırlama / karar |
|---|---|---|
| **TradingView Public Economic Calendar (`economic-calendar.tradingview.com/events`)** | **Ücretsiz, API anahtarsız HTTPS JSON.** `robots.txt` (`Allow: /events`) izinli. Canlı testle **2022-12-05 → 2026-12-05** aralığı (`USD`, `EUR`, `GBP`, `JPY` + `US,EU,DE,FR,IT,ES,GB,JP`), yerel `UTC ISO (...Z)` saatleri, DST geçişleri (Mart 2023 / Kasım 2025) ve `importance (-1/0/1)` doğrulandı; 2026-12-04 NFP `13:30:00Z` yerel FF arşiviyle birebir eşleşti | **Önerilen birincil ücretsiz kaynak.** Uç nokta başına **2.000 satır sınırı** var (2024 Q1 tek istekte 2.000'e takıldı, aylık toplam 2.851 idi) → **haftalık parçalar** (~180–230 olay) + `>= 1800` satırda otomatik aralık bölme zorunlu. Resmi ücretli SLA taşımaz; anlık konuşmalar (`BOJ Gov Speaks` vb.) sınıflandırması FF'den farklı olabilir |
| Forex Factory kamu takvimi | Canlı projedeki para birimi/etki sınıflandırmasıyla aynı köken | İzinli export/erişim ve yıllık kapsam için ekstra risk; Cloudflare engeli ve kapsam boşlukları nedeniyle yedek/çapraz kontrol dışı birincil öneri değil |
| Ehsanrs2 açık HF veri seti | Snapshot 2007-01-01 → 2025-04-07, offsetli tarih, etki ve para birimi | Tek başına son dört yıl talebini karşılamıyor; otomatik fallback değil |
| Trading Economics / EODHD / FMP | Resmi dokümanlar mevcut | Ücretli plan/anahtar gerekiyor; ücretsiz kaynak varken otomatik açılmaz |

**Önerilen yaklaşım:** **TradingView (`economic-calendar.tradingview.com/events`)** üzerinden haftalık parçalarla, oran sınırlı (`rate limit`) ve `>= 1800` satırda otomatik ikiye bölen (bisect) tek kaynaklı import. Eksik veya ağ hatası veren haftalar **asla** "olay yok" sayılmaz; `coverage.parquet` içinde `FAILED/UNKNOWN` kalır. Kaynaklar sessizce birleştirilmez.

Pilot doğrulaması (yapılan ve tam importta tekrarlanacak kontroller): her yıldan kış/yaz bir dönem, ABD/Avrupa yaz saati geçiş haftaları (`2023-03`, `2025-11`), USD NFP/TÜFE/FOMC ve EUR/GBP/JPY merkez bankası açıklamaları. Zaman kesinliği olmayan (`DATE_ONLY` / TBD / tatil) kayıtlara sahte `00:00 ±15dk` bandı çizilmez.

## 5. Veri katmanı (önerilen yeni modüller)

### 5.1 Sürümlü ve bağımsız depo

Önerilen kod: `src/backtest/event_context/` altında `models.py`, `providers.py`, `store.py`, `coverage.py`.
Önerilen veri kökü: `data/calendar_history/`; yeni yol `src/backtest/paths.py` içinde `SINYALCI_CALENDAR_HISTORY_DIR` override'ıyla tanımlanır. Mevcut iki FF haftalık arşivi korunur.

- `raw/<provider>/<dataset_version>/...` değişmez kaynak yanıtları.
- `normalized/<dataset_version>/events.parquet` kanonik olaylar; gerekirse yıl/para birimi bölümleri.
- `normalized/<dataset_version>/context.sqlite`: aynı sürümün sorgu indeksi; ekonomik olaylarda `(currency, scheduled_at_utc)` indeksi. API `mode=ro` ile açar; import bitince değişmez sürüm yayınlanır. SQLite stdlib kullanılır, yeni sunucu/paket veya canlı SQLite/DuckDB kilidi eklenmez. Parquet arşiv/taşıma içindir; interaktif sorguda dört yıllık Parquet bütünü taranmaz.
- `manifest.json`: veri seti kimliği, kaynak, çekim UTC kesimi, istenen/gerçek aralık, sembol ve para birimi snapshot, kaynak/saat dönüşüm bilgisi, içerik hash'leri, doğrulama sonucu.
- `coverage.parquet`: para birimi × tarih parçası; COMPLETE / PARTIAL / UNKNOWN / FAILED, sayfa sayısı, truncation şüphesi, zaman kesinliği. COMPLETE yalnız çekim protokolünün tamamlandığını anlatır, dünyadaki tüm haberlerin bilindiği iddiası değildir.
- Tek yazıcı import job'u, atomik dataset yayınlama; API yalnız tamamlanmış sürümü okur. Yeni versiyon yarım kaldığında eski sürüm sessizce 'güncel' diye sunulmaz.
- Aylık/haftalık küçük parçalar, oran limiti, bounded retry, resume. Sayfa limiti dolarsa aralık bölünür; 0 kayıt otomatik 'eksiksiz ve haber yok' yapılmaz.
- İlk sürümde yeni daemon/cron gerekmez. Dört yıllık import onaydan sonra tek seferlik ayrı süreç; ekran açılışında dış ağa çağrı yok.
- Kullanıcı 'takvimi indir/güncelle' demedikçe import başlamaz; başlangıç/lifespan, tick, tarama ve zamanlanmış yenileme yollarına bağlanmaz. Tek aktif import; akış/parça tabanlı yazma, küçük işlem grupları ve tek indirme eşzamanlılığı. Boşta çalışan worker/izleyici yok.

### 5.2 Olay sözleşmesi

Alanlar: `event_id`, `provider_event_id`, `dataset_version`, `provider`, `source_url`, `event_name`, `currency`, `country`, `impact_raw`, `impact_normalized`, `scheduled_at_utc`, varsa `released_at_utc`, `time_precision`, `timing_basis`, `retrieved_at_utc`, `reference_period`.

- Orijinal tarih metni/offset saklanır. Kaynağın UTC sözleşmesi varsa offset içermeyen tarih buna göre çevrilir; aksi halde yerel timezone varsayılmaz.
- `time_precision`: EXACT / ESTIMATED / DATE_ONLY / UNKNOWN. Tarih-only, tatil, tentative, all-day olaylarına sahte 00:00 ±15dk penceresi üretilmez.
- `impact_normalized`: HIGH / MEDIUM / LOW / UNKNOWN; holiday ayrı olay türüdür. Bilinmeyen etki LOW'a düşmez.
- Kaynağın bütün etki düzeylerini sakla; varsayılan grafikte HIGH+MEDIUM, LOW isteğe bağlı, UNKNOWN görünür uyarıyla seçilebilir. Etki sınıfları sağlayıcılar arasında birebir aynı kabul edilmez.
- Sabit event ID ile güncellemeleri eşle; aynı saatteki NFP/işsizlik/ücretler ayrı olaylardır, silinmez. UI aynı saati gruplayabilir.
- Actual/forecast/revised değerleri ilk sürümün karar veya sınıflandırma girdisi değildir. 'O gün önceden biliniyordu' iddiası için yalnız güncel arşiv yeterli değil; sürüm/known_at yoksa tarihsel takvim bağlamı olarak etiketlenir.

Önerilen fonksiyon sınırları: `fetch_page(request)`, `normalize_event(raw, provider_contract)`, `publish_dataset(staging)`, `events_for(symbol,start,end,dataset_version)`, `coverage_for(currencies,start,end)`.

## 6. Seans bağlamı: işlem yapılamaz ile düşük likiditeyi ayır

Önerilen modül: `src/backtest/event_context/sessions.py`.

Ayrı türler:
1. `INSTRUMENT_CLOSED`: hafta sonu, ürün/broker bakım arası ve doğrulanmış ürün tatil kapanışı.
2. `CASH_SESSION_CLOSED`: örneğin Nasdaq nakit seansı kapalı ama NAS100 CFD/endeks vadeli fiyatı akabilir; tek başına hatalı işlem değildir.
3. `BANK_HOLIDAY`: EUR/GBP/JPY/USD banka tatili; FX piyasası kesin kapalı demek değildir.
4. `ROLLOVER`: ilgili koşunun sabit UTC/NY kuralı; fiziksel kapanışla eş anlamlı değil.
5. `QUOTE_GAP`: mum/fiyat eksikliği; tek başına borsa kapalı kanıtı değil.
6. `RULE_BLOCK`: koşunun kendi takvim yapılandırmasına göre yeni giriş yasağı; fiziksel açıklıktan bağımsız.

Mevcut `market_calendar` tek davranış kaynağı olarak okunur, kopya guard yazılmaz. Fakat mevcut geniş CME/tatil genellemeleri 'broker resmi saatleri' olarak sunulmaz. Her interval `basis=RUN_RULE|OFFICIAL_EXCHANGE|BROKER|DATA_OBSERVATION`, `version`, `source_url`, `confidence` taşır.

Nasdaq resmi nakit saatleri ve ürün bazlı CME tatil dosyaları ayrı referanstır; broker NAS100/XAUUSD işlem saatlerinin yerine sessizce geçmez. 2023–2026 resmi yıllık tatil/istisna listeleri, olağanüstü kapanışlar ve erken kapanışlar ayrıca doğrulanır. Broker geçmiş saati bulunamazsa 'kesin broker seansı' alanı UNKNOWN kalır. Bu nedenle mevcut canlı market_calendar kuralını değiştirmek bu feature'ın gereği değildir.

Takvimler `zoneinfo` ile kendi yerel bölgesinde hesaplanır, çıktılar UTC olur. Koşunun `extra.kv` + `spec.kv` ayarına göre **o koşudaki kural**, doğrulanmış pazar takvimine göre **piyasa bağlamı** ayrı gösterilir. Öncelikli tek neden yerine eşzamanlı interval listesi tutulur (tatil+rollover gibi).

Önerilen sınırlar: `session_intervals(symbol,start,end,version)`, `run_policy_context(run,symbol,start,end)`.

## 7. İşlem ilişkilendirme — grafikten bağımsız kesin zaman hesabı

Önerilen modül: `src/backtest/event_context/attribution.py`.

- Haber zamanları ve işlem kayıtları UTC'de karşılaştırılır; grafiğin yuvarlanmış mum konumu kullanılmaz.
- Görsel pencere sabit 15dk önce + 15dk sonra. Yeni execution guard ayarı değildir.
- Nokta üyeliği için iki uç dahil: `event_time-15dk <= instant <= event_time+15dk`; t=event hem pre hem post sayılmaz, EVENT alt türüdür. Giriş/çıkış bu sınıra göre test edilir.
- Süre maruziyeti için gerçek zaman kesişimi hesaplanır; ortak uçtaki sıfır süre 'pozisyon süre maruziyeti' sayılmaz. Üst üste binen aralıkların süreleri union üzerinden hesaplanır.
- `entry_in_news_window`, `exit_recorded_in_news_window`, `held_through_news_window`, `event_during_hold` ayrı alanlardır. Saatlerce önce açılmış pozisyonun haberde SL olması 'haber anında açılmış işlem' diye yazılmaz.
- `event_delta_minutes_at_entry` ve bağlı event ID'leri; aynı para biriminde birden çok olay varsa tüm ilişki korunur, toplam işlem bir kez sayılır.
- Runner çıkışları M1 yolunu mum kapanışında kaydeder (`runner.py:180-205`). Bu nedenle `exit_recorded_at` ile olası temasın M1 intervali ayrılır. Pencere sınırında kesin tick sırası bilinmiyorsa `exit_touch_overlap=POSSIBLE`; kesin temas dakikası/saniyesi uydurulmaz.
- Giriş/çıkışın kapalı seansta olması, pozisyonun hafta sonu boyunca taşınması ve pazartesi gap dolumu farklı etiketlerdir.
- Kaynak/kapsama eksikse FALSE/normal yerine UNKNOWN döner; başarı/başarısızlığa göre farklı kalite kuralı uygulanmaz.
- Dönem sonu OPEN satırları kendi koşu bitişinde sansürlenir, wall-clock bugün veya keyfi +24h analiz bitişi olarak kullanılmaz (`build_backtest_trade_detail` mevcut gösterim bitişi bu açıdan yeniden kullanılmamalı).

## 8. Servis ve API

Önerilen servis: `src/execution/backtest_context_service.py`. Bu servis kayıtlı run/trade'ı okur, olay/seans/coverage verisini birleştirir, hiçbir trade sonucunu yazmaz.

**Talep-üzerine çalışma sözleşmesi (kullanıcı şartı):** Yeni 'Haber / Seans' inceleme katmanları başlangıçta kapalıdır. Katman açılmadığında yeni context sorgusu/hesabı yapılmaz; mevcut mum/detail yolu aynı kalır. Açık katmanda yalnız seçili işlem ve bounded grafik aralığı yüklenir; default detail yanıtına ağır hesap zorunlu eklenmez. Mevcut detail uç isteğe bağlı `include_context=false` (varsayılan) ile genişletilebilir; yalnız açılan katman bu bayrağı kullanır. Ek viewport context istekleri tek seçim-generation sahibine bağlıdır; tek uçuş + debounce ile çalışır. İptal edilen istemci isteğinin backend'i durdurmadığı kabul edilerek sorgular zaten küçük ve sınırlı tutulur.

**Kaynak bütçesi:** Dört yıllık Python listesi/dict/RAM indeksi veya startup preload YOK. SQLite sıralı indeksinden yalnız gereken tarih/para birimleri ve alanlar çekilir; sayfalı sonuç, bounded tarih aralığı, sorgu deadline/progress-handler ve sınırlı SQLite page cache kullanılır. Yeni servis için büyük LRU yerine ilk sürümde uygulama düzeyi context cache'i yok; istemcide yalnız seçili görünümün sonucu tutulur. Sekme/katman kapanınca payload, primitive ve bekleyen istek bırakılır. İşletim sisteminin geri kazanılabilir disk cache'i sıfır RAM garantisi değildir; hedef sıfır sürekli hesaplama ve ölçülmüş sınırlı ek bellek tüketimidir.

**Toplu analiz ayrımı:** 'Koşunun tüm işlemlerini analiz et' ayrı kullanıcı düğmesidir, işlem açıldığında otomatik başlamaz. Yeni kalıcı servis yerine yalnız iş sürerken yaşayan düşük öncelikli tek subprocess, trade'ları gruplar halinde işler; aynı anda tek toplu iş, kaynak/süre sınırı ve iptal vardır. Sonuç sürümlü ayrı yan dosyaya atomik yazılır, süreç sonlanır. API yalnız küçük hazır sonucu okur; mevcut canlı DB veya backtest registry içine analiz sonucu yazılmaz. Yeni periyodik polling/WS olayı eklenmez; tamamlanma mevcut iş altyapısına uygun talep akışıyla veya kullanıcının sonuç yenilemesiyle görülür. Entegrasyonda mevcut job altyapısının kilitleri tekrar izlenmeden ortak job sahipliği varsayılmaz.

Ana detay uç mevcut kalır:
`GET /api/v1/signals-view/bt/runs/{run_id}/trades/{trade_id}?tf=H1`

Önerilen ek payload alanı `market_context`:
- `dataset_version`, `session_version`, `annotation_policy={before_min:15,after_min:15}`.
- `coverage`, `events`, `intervals`, `trade_exposure`, `warnings`.
- Haber/tatil katmanı eksikse mumlar ve mevcut geometri yine kullanılabilir; yalnız yeni denetim UNKNOWN olur. Mevcut `audit.all_ok` geniş kapsamlı '%100 doğruluk' iddiası olarak kullanılmaz: 'M1/geometri kontrolleri geçti' ve 'haber/seans kapsaması' ayrı satırlar.

Önerilen yeni read-only uçlar (`src/api/signals_routes.py`):
- `/bt/runs/{run_id}/context-summary`: seçili sembol/outcome/event-impact filtreleriyle tüm uygun işlemlerin istatistiği; tek sayfayı özetlemez.
- `/bt/runs/{run_id}/trades/{trade_id}/context?start=&end=`: Lab adaptörü ve görünür pencere değişimleri için, kayıtlı trade sembolüne bağlı ve bounded tarih aralığı; keyfi sembol/sonsuz tarih isteği yok.
- `/bt/context/coverage`: mevcut dataset sürümü ve para birimi×ay kapsama tablosu.

Mevcut trade listesine opsiyonel `context_filter` ve küçük rozet alanları eklenebilir; koşu çapında bu filtreler yalnız kullanıcının ürettiği hazır analiz sonucunu okur, liste yüklenirken toplu hesap başlatmaz. Filtre/sıralama/toplamlar önce tüm analiz sonucunda uygulanır, sonra sayfalanır. Diskteki summary sonucu anahtarı `(run_id, dataset_version, session_version, policy, filters)`; detail client cache'in dataset güncellemesinde açık invalidasyonu/sürüm kontrolü gerekir. Context katmanı kapanınca ilgili istemci sonucu bırakılır.

Kilitli dönem rozetleri korunur. Henüz açılmamış döneme yeni sorguyla dolaylı erişim verilmez. Var olan izinli holdout işlemlerinin bağlam incelemesi de araştırma kaydında 'incelendi' diye açık tutulur; bundan sonra o dönem kör doğrulama sayılmaz.

## 9. Grafik ve kullanıcı deneyimi

Önerilen yeni modül: `ui/signals/signals_event_context.js`; yeni çizici `TimeWindowPrimitive` mevcut `signals_chart_overlays.js` içine veya bu modüle dar kapsamla eklenir. Aynı çizici Lab replay adaptöründen de çağrılır.

**Bağımsız inceleme sonrası kaynakta doğrulanan ek riskler:** H4 bucket'ları UTC'de üretiliyor (`src/backtest/market.py:62-65`), ancak mevcut `toChartTime` önce yerel offset ekleyip sonra H4'e floor yapıyor (`signals_chart.js:25-38`). Bu sıralama kaydırılmış mum sınırlarıyla uyuşmuyor; yeni event çizicisi UTC bar aralıklarını doğrudan kullanmalı. Mevcut `ZoneRectPrimitive` fiyat koordinatlarına bağlı (`signals_chart_overlays.js:44-48`) ve bulunamayan iki zaman için uç fallback'leri tüm ekranı kaplayan kutuya dönüşebilir (`:14-26,47-48,66`). Bu primitive haber bandına olduğu gibi çevrilmez: yeni zaman bandı fiyat ekseninden bağımsız, mumların arkasında çizilir. `ui/bt.js:356-375` replay isteğinde seçim-generation kontrolü yok; Lab adaptörü eklenmeden önce aynı dar akışa abort+kimlik kontrolü konmalıdır. Bu bulgular browser'da yeniden üretilmiş hata değil, kaynak kodunda doğrulanmış entegrasyon riskleridir.

### Görsel dil
- Kırmızı/turuncu saydam dikey bant: haberden 15dk önce/15dk sonra; merkezde tam açıklama çizgisi.
- Etiket: 'USD · NFP · HIGH · 16:30 TSİ'; hover/yan panel kaynak ve tam UTC/TSİ başlangıç-bitiş saatlerini gösterir.
- Aynı saat olayları '+N olay' grubu; ayrıntıda tek tek listelenir.
- Gri tarama: doğrulanmış ürün kapanışı; farklı çizgi/desen: nakit seans dışı; sarı/amber: banka tatili/rollover. Yalnız renk değil açık tür adı da kullanılır.
- Katman düğmeleri: Haber / Seans / Tatil-Rollover. Veriyi/görünümü değiştirir, stratejiyi değiştirmez.
- İşlem kartı: 'Haber penceresinde giriş', 'Haber sırasında açık', 'Çıkış zamanı haber penceresinde', 'Seans dışı / doğrulanamadı'.
- Giriş lot değeri (`lot_size`): Sinyaller → Backtest sol liste kartlarında (`signals_bt_panel.js`), Geçmiş işlem kartlarında (`signals_sidebar.js`, `signals_view_service.py:371-380` özetine `lot_size` eklenerek) ve sağ metrik panelinde (`signals_inspector.js`) `CLOSED`, dönem sonu `OPEN` ve `bt_trade` satırlarının tümünde kayıtlı gerçek `lot_size` değeri görünür (`--` yalnız kayıt gerçekten `null` ise gösterilir; yeni lot hesabı/fallback yapılmaz).

### Kritik çizim doğruluğu
- Yeni bant için `toChartTime`'ın floor/nearest davranışı kullanılmaz. Olaylar gerçek UTC epoch ile tutulur; display dönüşümü tek sınırda yapılır. Mevcut tüm sinyal grafiğine geniş saat refaktörü bu işe gizlenmez.
- H1/H4 barının içinde 30dk bant gösterimi bar içi oransal konumlandırma ile yapılır; H4 bandı tek H4 mumuna genişletilmez. 'Bar içi zaman konumu, fiyat yolu değil' açıklaması bulunur. ±15dk hassas incelemede M15'e geçiş önerilir.
- Bant okunamayacak kadar dar olduğunda gerçek süre geometrisi genişletilmez; ayrı ince çizgi/ikon ve tooltip ile görünürlük sağlanır. Kullanıcı bir ikonun piksel genişliğini 30 dakikalık gerçek eksen genişliği sanmamalı. İnterpolasyonun bar-merkezi/bar-hücresi hizası M15/H1/H4 sabit fixture'larıyla kanıtlanmadan kesin koordinat formülü kabul edilmez.
- `timeToCoordinate` olmayan zamanlarda viewport kenarına fallback YOK. Yalnız aynı kesintisiz seans içindeki barlar arasında kontrollü interpolasyon yapılır; hafta sonu/veri boşluğu üzerinden interpolasyon yapılmaz.
- Lightweight Charts boş piyasa saatlerini sıkıştırır. Hafta sonuna sahte OHLC mum eklenmez; Cuma→Pazar/Pazartesi geçişinde 'kapalı X saat / takvim boşluğu' seam rozeti + yan panel tam aralık gösterilir. Bu sıkıştırılmış işaretin genişliği gerçek süre gibi sunulmaz.
- Tarihsel grafik TSİ saatini açıkça belirtir. Yeni kod tarayıcının **bugünkü** timezone offsetini geçmiş saat doğruluğu kaynağı saymaz; UTC hesap ve `Europe/Istanbul` formatlama kullanılır. Mevcut grafik ile adaptörün tek dönüşüm yaptığı browser testinde kanıtlanır.
- FVG/Sweep/RR çizimleriyle katman sırası ve autoscale korunur; dikey bant fiyat aralığını büyütmez.
- İstek kimliği `(run,trade,tf,dataset,window)`; ViewRuntime generation/abort korumasına uyulur. Kullanıcı hızlı işlem/TF değiştirdiğinde önceki haber bantları yeni grafiğe eklenmez.
- Dört yıl tüm olaylar tarayıcıya taşınmaz: sadece görünür grafik aralığı + pencere tamponu ve debounce; yeni polling/WS döngüsü yok.
- Backend olayları RAM dizisi olarak indekslemez; import sırasında kurulan sürümlü SQLite disk indeksi kullanılır. Yalnız katman açıkken bağlam istenir; görünür pencere genişlerse ek context isteği aynı selection-generation denetimine tabi olur. İstemci abort'unun çalışan backend işini kendiliğinden durdurduğu varsayılmaz.

## 10. Kâr/zarar karşılaştırması

Özet tablo eksenleri:
- Giriş: haber ±15dk / haber dışı / UNKNOWN.
- Çıkış: kayıtlı çıkış ±15dk, olası M1 temas örtüşmesi ayrıca.
- Maruziyet: pozisyon açıkken açıklama gerçekleşti / gerçekleşmedi / UNKNOWN.
- Seans: ürün kapalı / nakit seans dışı / banka tatili / rollover / normal / UNKNOWN.

Her satırda n, kazanç/zarar/adet sıfır, kazanma oranı, ortalama net R, toplam net R, PnL ve kapsaması doğrulanan işlem sayısı. OPEN işlemler kapalı başarı oranına girmez. Aynı olay grubundaki bir işlem birden fazla kez sayılmaz; gruplar örtüşüyorsa toplamlarının genel toplam olmadığı açıkça belirtilir. Net R=0 bağımsız 'başabaş' sınıfıdır; mevcut win/loss liste semantiği sessizce değiştirilmez.

Bu tablolar ilişkiyi gösterir, neden-sonuç veya yeni strateji getirisi kanıtı değildir. Küçük örneklem uyarısı, sembol/yıl ve haber etki düzeyi kırılımı gerekir. Çok sayıda olay üzerinde en iyi filtreyi seçmek overfit riski taşır. Yeni otomatik haber guard'ı istenirse daha sonra ön kayıtlı bağımsız Lab deneyi ve kullanıcı onayı gerekir.

## 11. Uygulama sırası ve TDD kapıları

**Task 0 — Eşzamanlı çalışma ve izin sınırı.** `git status/diff` tekrar okunacak. Şu an `ui/index.html`, `ui/bt.js`, `ui/signals/signals_chart.js`, `signals_page.js`, `signals_bt_panel.js` ve vault dosyalarında başka çalışma mevcut. Önceden var olan değişiklikler sahipleriyle ayrıştırılır; kullanıcının onayı olmadan commit/üzerine yazma yapılmaz. Stabilite çalışmasının üstüne kör dosya kopyalama yasak. İlk uygulama adımı izole test ortamında mevcut full-suite baseline; bu plan turunda yapılmadı.

**Task 1 — Kaynak pilotu ve sözleşme.** Sağlayıcı/erişim onayını al; ayrı örnek veri çekimiyle dört yıl, EUR eşlemesi, tam saat/estimated ayrımını doğrula. Pilot başarısızsa tam indirmeyi başlatma; hata ve eksik kapsamı bildir.
- Yeni testler: `tests/backtest/test_calendar_history_provider.py` → `test_timezone_contract_required`, `test_tentative_is_not_midnight`, `test_pagination_splits_full_page`, `test_http_error_not_empty_success`, `test_eur_member_country_mapping`, `test_same_time_events_preserved`.

**Task 2 — Sürümlü depo ve import.** Yeni `src/backtest/event_context/{models,providers,store,coverage}.py`, `scripts/bt_import_calendar.py`, dar `src/backtest/paths.py` eklemesi; mevcut bağımlılıklarla. Tam indirme provider gate'inden sonra ve canlı motor dışında.
- `tests/backtest/test_calendar_history_store.py`: `test_publish_is_atomic`, `test_import_resume_idempotent`, `test_manifest_freezes_scope`, `test_missing_month_unknown`, `test_zero_events_needs_success_manifest`, `test_update_creates_version`.
- Testler yeni storage override'ını tmp_path'e yönlendirmeli; `tests/conftest.py` izolasyon listesi dar eklenir.

**Task 3 — Seans ve ilişkilendirme.** `sessions.py`, `attribution.py`; engine dosyaları değiştirilmez.
- `tests/backtest/test_trade_event_context.py`: ±15dk iki sınır, sınırın 1 saniye dışı, olay zamanı, önceden açık pozisyon, aynı saat çok haber, overlapping union, UNKNOWN kapsam, M1 çıkış temas aralığı, hafta sonu gap, OPEN satırının run.end'de sansürlenmesi.
- `tests/backtest/test_session_context.py`: yaz/kış NY, ABD/Avrupa farklı DST haftaları, banka tatili≠FX kapalı, Nasdaq nakit kapalı≠CFD kapalı, run-policy≠current-KV, ürün takvimi bulunamıyorsa UNKNOWN, olağanüstü tatil override.

**Task 4 — Salt-okunur servis/API.** Yeni `src/execution/backtest_context_service.py`; mevcut `backtest_view_service.py` payload ve `signals_routes.py` dar eklenir.
- `tests/test_backtest_context_api.py`: sembol/koşu izolasyonu, pahalı geometriyi summary için tekrar hesaplamama, filtrelerin sayfalama öncesi uygulanması, dataset cache invalidasyonu, missing dataset'in eski mum/geometry yanıtını bozmaması, holdout sınırlarının korunması, hiçbir live DB/registry yazımı olmaması.
- Ek talep-üzerine testleri: `test_context_disabled_performs_no_io`, `test_startup_does_not_load_history`, `test_query_uses_currency_time_index`, `test_context_query_bounded_and_paginated`, `test_summary_requires_explicit_request`, `test_only_one_bulk_job`, `test_tab_close_releases_context`, `test_summary_worker_exits`. Gerçek veriyle sorgu planı, peak RSS ve context kapalı/açık karşılaştırmalı canlı endpoint gecikmeleri ölçülür; mevcut motorun p95 gecikmesi için baseline ve kabul eşiği uygulama öncesi sabitlenir.
- Mevcut `tests/test_signals_bt_view.py`, `tests/test_signals_view.py` regresyonları.

**Task 5 — Sinyaller grafiği, giriş lot görünümü ve denetim paneli.** Yeni modüler çizim + mevcut state/inspector/chart/panel bağlama; `ui/index.html` yalnız script/katman anchor'larıyla minimal ekleme. `signals_view_service.py` geçmiş özetine `lot_size` eklenir; `signals_bt_panel.js`, `signals_sidebar.js` ve `signals_inspector.js` üzerinden Backtest ve Geçmiş işlemlerde giriş `lot_size` gösterilir.
- `tests/ui_event_context.test.cjs` (Node stdlib): H1/H4 bar içi 30dk bant, boş seans üzerinden interpolasyon yapmama, UTC/TSİ tek dönüşüm, çizicinin autoscale'e dokunmaması, stale async yanıtının elenmesi, yeniden render'da detach, kart/detay lot formatı.
- `tests/test_ui_event_context.py` DOM sözleşmesi; mevcut `tests/test_ui_chart_stability.py`, `tests/ui_chart_stability.test.cjs`, `tests/test_ui_signals_page.py`, `tests/test_signals_view.py`, `tests/test_signals_bt_view.py` korunur ve lot alanı doğrulanır.
- Browser: desktop +390px; gerçek ekran görüntüsü; H1/H4/M15, pan/zoom, gap, çok olay tooltip, hızlı run/trade/TF switch ve console exception kontrolü.

**Task 6 — Koşu summary/filtre ve Lab adaptörü.** Aynı ilişkilendirme verisi; ikinci takvim mantığı yazılmaz. `ui/bt.js` replay'e run ID bağlamı taşınır ve ortak renderer kullanılır. Legacy koşular için tarafsız context erişimi sweep detayıyla karıştırılmaz; yeni context servisi strateji bağımsızdır, mevcut Sweep liste filtresi korunur.
- `test_context_summary_uses_all_trades`, `test_unknown_not_normal`, `test_open_not_win_rate`, `test_overlap_counts_once`, `test_zero_r_separate`, `test_summary_payload_totals_match`, `test_lab_context_wrong_selection_ignored`.

**Task 7 — Doğrulama, dokümantasyon ve teslim.** Tam pytest, JS syntax/Node, gerçek veri örnekleri, eski sonuç eşitliği; onaylı deploy ve gerekiyorsa açıkça istenen commit/push. Uygulama sonrasında vault mimari/atomik öğrenim/test raporu/index güncellenir; bu plan turunda vault'a yazılmaz.

Her kod görevi: fixture/test yaz → hedef selector'da RED gözle → minimal uygulama → GREEN → regresyon. Buradaki yeni test adları öneridir; henüz dosyaları oluşturulmadı veya çalıştırılmadı, başarısız/geçen sayıları tahmin olarak bile kanıt diye kullanılmaz.

## 12. Kabul kriterleri

- Veri manifesti istenen dört yıllık aralık ve USD/EUR/GBP/JPY kapsamını parça parça raporlar. Eksik/şüpheli parça varsa 'tamamı doğrulandı' denmez.
- Örnek olayların UTC saati resmi yayınlarla uyuşur; her etki türü ve DST geçişi test edilir.
- Her işlemde haber giriş/çıkış/taşıma durumu, seans türü, `UNKNOWN` ayrımı ve gerçekleşmiş işlemlerde kayıtlı giriş `lot_size` değeri görünür.
- Grafikte pencere gerçekten 15dk önce/15dk sonradır; mum yuvarlama kaynaklı 0dk/60dk/4saat bandına dönüşmez. Boş günler kenara sahte bant olarak çizilmez.
- Mevcut koşu trade sayısı, giriş/çıkış fiyatları, SL/TP/PnL ve kayıtlı hash'ler değişmez; snapshot karşılaştırmasıyla doğrulanır. UI düğmeleri order endpoint'lerine istek atmaz.
- Özetler tüm filtrelenmiş işlemlerden üretilir; sayfalama toplamları programatik eşleşir.
- UNKNOWN kapsamı olmayan olayla karıştırılmaz; data seti eksikken yeşil '%100 doğrulandı' görünmez.
- Canlı motora yeni network/polling işi eklenmez. Grafik aralığıyla sınırlı okuma/cache; kaynak indirme ayrı düşük öncelikli süreçtir.
- Eski testler korunur; bütün `env -u PYTHONHOME PYTHONPATH=. .venv/bin/pytest tests/ -q` geçer. Değişen JS dosyaları `node --check` ve ilgili Node testlerinden geçer.
- Read-back: onaylı deployment sonrası exact target GET yanıtı ve gerçek browser görünümü doğrulanmadan 'canlıda tamamlandı' denmez.

Rollback sınırı: Sadece yeni context payload/UI bağlantısı devre dışı bırakılır ve dataset sürümü geri alınır; runner/strategy/registry yeniden yazımı yok. Yanlış zaman hizası, mevcut grafikte kayıp geometri, stale selection veya provider kapsam uyuşmazlığı release durdurma sebebidir.

## 13. Kararlar ve önerilen varsayılanlar

| Karar | Öneri | Durum |
|---|---|---|
| Davranış | Önce yalnız analiz/gösterim; işlem engelleme yok | Kullanıcı talebiyle uyumlu, uygulama onayı bekliyor |
| Tarih | Literal son 4 yıl (2022-12-05 → sabit UTC kesim), fiyat örtüşmesi ayrıca | Onayda sabitlenecek |
| Pencere | Görsel ve analitik ±15dk; canlı 45/15 korunur | Kullanıcının açık isteği |
| Etki | Bütün olayları depola, HIGH+MEDIUM görünür; LOW açılabilir | Öneri |
| Veri kaynağı | **Ücretsiz TradingView Public Calendar (`/events`)** — haftalık parçalı, `>=1800` satırda otomatik bölme, 2022-12→2026-12 doğrulandı | Önerilen birincil ücretsiz kaynak; tam çekim onayı bekliyor |
| Ücretsiz alternatif / karşılaştırma | Ehsanrs2 HF (2007→2025-04) veya izinli FF arşivi | Yalnız karşılaştırma; sessiz birleştirme/fallback yok |
| Seans | Broker/ürün kapanışı, nakit seans, tatil, rollover, veri boşluğu ayrı | Öneri |
| Ana ekran | Sinyaller → Backtest önce; Lab aynı modülün adaptörü ayrı gate | Öneri |
| Kaynak tüketimi | Varsayılan kapalı, talep üzerine indeksli disk sorgusu; otomatik tarama/cron/preload yok; toplu analiz ayrı tek seferlik süreç | Kullanıcının açık şartı |
| Eski çalışmalara etkisi | Salt-okunur zenginleştirme; yeni koşu gerektirmez | Öneri |
| Giriş lot değeri | Sinyaller > Backtest ve Geçmiş işlem kartları/detayında kayıtlı `lot_size` gösterilir | Rev 1.3'e eklendi; uygulama onayı bekliyor |
| Mevcut kirli UI | Sahiplik/baseline doğrulaması; kullanıcı onaysız commit yok | Uygulama önkoşulu |

## 14. Kaynaklar

- Trading Economics ülke+tarih: https://docs.tradingeconomics.com/economic_calendar/country/
- Trading Economics alanlar (UTC, DateSpan, Importance): https://docs.tradingeconomics.com/economic_calendar/schema/
- Trading Economics point-in-time ürün dokümanı: https://docs.tradingeconomics.com/economic_calendar/point-in-time/ — ürün iddiası, örnek istemcinin gerçek vintage erişimi pilotta kanıtlanmalı.
- EODHD ekonomik olaylar (erişim planı/kapsam): https://eodhd.com/financial-apis/economic-events-data-api
- FMP güncel ekonomik takvim: https://site.financialmodelingprep.com/developer/docs/economic-calendar-api/?direct=true
- Açık FF snapshot, kapsam/sınırlama: https://huggingface.co/datasets/Ehsanrs2/Forex_Factory_Calendar/raw/main/README.md
- FF bağımsız scraper erişim sınırlamaları: https://github.com/ehsanrs2/forexfactory-scraper
- Nasdaq nakit seansı: https://www.nasdaq.com/market-activity/stock-market-holiday-schedule
- CME ürün/tatil referansı: https://www.cmegroup.com/trading-hours.html — settlement/clearing dosyası işlem saatleri yerine kullanılmamalı; ilgili ürünün işlem takvimi bulunmalı.

Bu turda yalnız mimari plan yazıldı; toplu veri indirme, kurulum, strateji değişikliği, test, sunucu restart, KV/DB/vault değişikliği, commit veya deploy yapılmadı.
