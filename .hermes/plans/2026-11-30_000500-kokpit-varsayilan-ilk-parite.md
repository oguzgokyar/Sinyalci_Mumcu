# Plan: Canlı Kokpit İlk Ziyarette Etkin Paritelerin İlk Hissesini Açsın

## Goal
Canlı Kokpit sayfası ilk kez ziyaret edildiğinde `currentSymbol` değerinin sabit `"EURUSD"` yerine `/api/v1/strategy/watchlist` üzerinden gelen etkin pariteler listesinin ilk elemanı (`currentWatchlist[0]`) olarak başlatılmasını sağlamak.

## Current Context / Assumptions
Kod incelemesiyle doğrulanmış mevcut davranış (`ui/index.html` ve `src/api/routes.py`):
- `ui/index.html:1170`: `let currentSymbol = "EURUSD";` ile başlangıç sembolü sabit olarak tanımlanmıştır.
- `ui/index.html:147`, `199`, `254`: `#card-symbol`, `#chart-title` ve `#ck-radar-symbol` HTML etiketleri başlangıçta statik `"EURUSD"` metni taşır.
- `ui/index.html:3225-3228`: Uygulama açılışında `initChart()`, `loadWatchlistCheckboxes()`, `loadRadarCards()` ve `fetchLiveMarketData(true)` senkron olarak arka arkaya çağrılır; `loadWatchlistCheckboxes()` beklenmediği (`await` edilmediği) için ilk grafik ve piyasa verisi isteği her zaman `EURUSD` için atılır.
- `ui/index.html:2797-2805`: `loadWatchlistCheckboxes()` fonksiyonu `/api/v1/strategy/watchlist` uç noktasından `currentWatchlist = data.symbols || []` listesini çeker, ancak `currentSymbol` değerini güncellemez.
- `ui/index.html:1205`: `switchTab('strategy')` içinde de `loadWatchlistCheckboxes()` çağrılır; dolayısıyla başlangıç sembolü ataması `loadWatchlistCheckboxes()` içine koşulsuz konmamalı, yalnızca ilk açılış akışında (`startApp()`) yapılmalıdır (aksi hâlde kullanıcı başka bir paritedeyken Strateji sekmesine geçtiğinde seçimi sıfırlanır).
- `src/api/routes.py:376-380`: `GET /api/v1/strategy/watchlist`, `autopilot_engine.get_watchlist()` sıralı listesini `{"symbols": [...], ...}` biçiminde döndürür.
- `src/api/routes.py:416-424`: `GET /api/v1/market/state?symbol=...` farklı bir sembol geldiğinde `live_engine.primary_symbol` değerini otomatik olarak o sembole günceller ve mum verisini döndürür.

## Architecture / Proposed Approach
Uygulama başlangıcını `ui/index.html` sonunda `async function startApp()` içine alıp önce `await loadWatchlistCheckboxes()` çalıştıracağız. `currentWatchlist.length > 0` ise `currentSymbol = currentWatchlist[0]` atanacak, kokpitteki sembol başlıkları (`#card-symbol`, `#chart-title`, `#ck-radar-symbol`) ve kenar çubuğu aktif vurgusu (`updateSidebarActiveState()`) güncellenecek, ardından `initChart()`, `loadRadarCards()` ve `fetchLiveMarketData(true)` çalıştırılacaktır. Watchlist boş dönerse veya istek başarısız olursa mevcut `"EURUSD"` varsayılanı güvenli yedek olarak korunur.

## Decisions

| Karar | Seçenekler | Önerilen Varsayılan |
|---|---|---|
| Başlangıç sembolü atama yeri | (A) `startApp()` içinde ilk açılışta `currentWatchlist[0]` atamak<br>(B) `loadWatchlistCheckboxes()` içinde her çağrıda atamak | **(A) `startApp()` içinde**: Strateji sekmesine geçildiğinde kullanıcının seçtiği pariteyi bozmaz. |
| Watchlist boş / hata durumu | (A) `"EURUSD"` yedeğine düşmek<br>(B) Boş bırakmak | **(A) `"EURUSD"` yedeği**: Grafik ve API çağrılarının `undefined` sembolle hata vermesini önler. |

## Step-by-Step Tasks

### Task 1 (RED): UI testine başlangıç sembolü doğrulaması ekle
**Dosya:** `tests/test_ui_sidebar.py`
**Amaç:** İlk açılışta `startApp()` akışının `await loadWatchlistCheckboxes()` sonrası `currentWatchlist[0]` sembolünü `currentSymbol` olarak seçtiğini doğrulayan başarısız testi yazmak.

`tests/test_ui_sidebar.py` dosyasının sonuna aşağıdaki testi ekle:

```python
def test_cockpit_defaults_to_first_active_watchlist_symbol():
    content = UI_INDEX_PATH.read_text(encoding="utf-8")

    assert "async function startApp()" in content, (
        "Başlangıç akışı için async startApp() fonksiyonu tanımlı olmalıdır."
    )
    start_match = re.search(
        r"async function startApp\(\)\s*\{(.*?)\n\s*\}\s*\n\s*startApp\(\);",
        content,
        re.DOTALL,
    )
    assert start_match is not None, "startApp() tanımlanmalı ve hemen çağrılmalıdır."
    boot_block = start_match.group(1)

    assert "await loadWatchlistCheckboxes();" in boot_block, (
        "Başlangıçta etkin pariteler listesi beklenmelidir (await loadWatchlistCheckboxes())."
    )
    assert "currentSymbol = currentWatchlist[0];" in boot_block, (
        "İlk ziyarette currentSymbol varsayılan olarak currentWatchlist[0] olmalıdır."
    )
    assert boot_block.index("currentSymbol = currentWatchlist[0];") < boot_block.index("initChart();"), (
        "initChart() çağrısından önce currentSymbol ilk etkin pariteye ayarlanmalıdır."
    )
    assert boot_block.index("currentSymbol = currentWatchlist[0];") < boot_block.index("fetchLiveMarketData(true);"), (
        "fetchLiveMarketData(true) çağrısından önce currentSymbol ilk etkin pariteye ayarlanmalıdır."
    )
```

**Doğrulama (RED):**
```bash
PYTHONPATH=. .venv/bin/pytest tests/test_ui_sidebar.py -q
```
**Beklenen çıktı:** `test_cockpit_defaults_to_first_active_watchlist_symbol` testinin `AssertionError` ile başarısız olması (`1 failed`).

---

### Task 2 (GREEN): `ui/index.html` başlangıç akışını `startApp()` ile sırala
**Dosya:** `ui/index.html`
**Çapa (anchor):** `// Start App` yorumu ile başlayan açılış bloğu (satır ~3221–3245).

Mevcut bloğu:
```javascript
    // Start App
    logEvent("Sistem başlatıldı. Canlı piyasa verileri taranıyor...");
    loadNewsBadge();
    setInterval(loadNewsBadge, 60000);
    initChart();
    loadWatchlistCheckboxes();
    loadRadarCards();
    fetchLiveMarketData(true);
    fetchPositions();
    connectWS();
    loadOperationsData();
    // Polling Periyotları (WebSocket zaten canlı tick basıyor)
    setInterval(fetchPositions, 5000);
    setInterval(loadRadarCards, 15000);
    setInterval(() => {
      if (activeTab === 'cockpit') {
        fetchLiveMarketData(false);
      }
    }, 4000);
    setInterval(() => {
      if (activeTab === 'operations') {
        loadOperationsData();
      }
    }, 4000);
```

Aşağıdaki ile değiştir:
```javascript
    // Start App
    async function startApp() {
      logEvent("Sistem başlatıldı. Canlı piyasa verileri taranıyor...");
      loadNewsBadge();
      setInterval(loadNewsBadge, 60000);

      await loadWatchlistCheckboxes();
      if (currentWatchlist.length > 0) {
        currentSymbol = currentWatchlist[0];
        const cardSymEl = document.getElementById('card-symbol');
        if (cardSymEl) cardSymEl.innerText = currentSymbol;
        const chartTitleEl = document.getElementById('chart-title');
        if (chartTitleEl) chartTitleEl.innerText = currentSymbol;
        const ckRadarSymEl = document.getElementById('ck-radar-symbol');
        if (ckRadarSymEl) ckRadarSymEl.innerText = currentSymbol;
        updateSidebarActiveState();
      }

      initChart();
      loadRadarCards();
      fetchLiveMarketData(true);
      fetchPositions();
      connectWS();
      loadOperationsData();

      // Polling Periyotları (WebSocket zaten canlı tick basıyor)
      setInterval(fetchPositions, 5000);
      setInterval(loadRadarCards, 15000);
      setInterval(() => {
        if (activeTab === 'cockpit') {
          fetchLiveMarketData(false);
        }
      }, 4000);
      setInterval(() => {
        if (activeTab === 'operations') {
          loadOperationsData();
        }
      }, 4000);
    }

    startApp();
```

**Doğrulama (GREEN):**
```bash
PYTHONPATH=. .venv/bin/pytest tests/test_ui_sidebar.py tests/test_ui_strategy_accordion.py -q
```
**Beklenen çıktı:** Tüm testler yeşil (`16 passed`).

---

### Task 3: Tam test paketi ve Vault senkronizasyonu
1. Tüm test paketini çalıştır:
   ```bash
   PYTHONPATH=. .venv/bin/pytest tests -q
   ```
   **Beklenen çıktı:** Tüm mevcut testler + yeni 1 UI testi hatasız geçer.
2. Vault güncellemesi:
   - `vault/04_Gelisme_ve_Hafiza/Etkin_Pariteler_Kenar_Cubugu_ve_Kokpit_Grid_2026-11-27.md` veya kısa atomik bir not ekleyerek ilk ziyarette etkin paritelerin ilk sembolünün açıldığını kaydet.
   - `vault/04_Gelisme_ve_Hafiza/Uygulama_Fazi_ve_Test_Raporu.md` içindeki test sayısını ve tablo satırını güncelle.

## Acceptance Criteria
1. Etkin paritelerin ilk elemanı örneğin `XAUUSD` (veya kullanıcının sıraladığı ilk hisse) olduğunda, Canlı Kokpit ilk kez açıldığında `EURUSD` yerine doğrudan o paritenin grafiği, fiyatı, kart başlığı ve radar analizi açılır.
2. Kenar çubuğunda (`#sidebar-symbol-cards`) ilk sıradaki hisse aktif (mavi kenarlıklı) olarak işaretlenir.
3. Kullanıcı başka bir pariteye geçtikten sonra `Strateji` sekmesine tıklayıp geri döndüğünde seçili paritesi bozulmaz.
4. `tests/test_ui_sidebar.py` ve tam `pytest` paketi yeşil geçer.

## Deploy & Verification Steps
1. Çalışan `uvicorn` sürecini yeniden başlat (`ps aux | grep [u]vicorn` ile PID alıp `kill <pid>`; `run_server.sh` ~3 saniyede yeniden ayağa kaldırır).
2. `curl -s http://127.0.0.1:8000/ | grep -n "async function startApp"` ile canlı sunulan HTML'de değişikliğin yer aldığını doğrula.
3. `curl -s http://127.0.0.1:8000/api/v1/strategy/watchlist` çıktısındaki ilk sembol ile tarayıcıda açılan kokpit başlığının eşleştiğini doğrula.

## Risks, Tradeoffs, and Open Questions
- **İlk boyama gecikmesi (FOUC):** `loadWatchlistCheckboxes()` yanıtı gelene kadar (~10–50 ms) HTML'deki statik `EURUSD` yazısı çok kısa süre görünebilir; gerekirse statik `EURUSD` yerine `--` placeholder kullanılabilir, ancak mevcut akışta hızlı yerel API olduğu için fark edilmez.
- **Aktif hisse listeden silinirse:** Kullanıcı `removeWatchlistSymbol(symbol)` ile o an kokpitte açık olan sembolü silerse mevcut sayfada kalır; bu kapsam dışı bırakılmıştır (talep yalnızca ilk ziyaret varsayılanıdır).
