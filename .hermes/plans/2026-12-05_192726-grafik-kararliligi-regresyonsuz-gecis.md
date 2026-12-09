# Grafik Kararlılığı — İzole ve Regresyon Kapılı Geliştirme Planı

## Rev 2 — Uygulama kaydı

- Kullanıcı `başla` ile yalnız R1 uygulamasını onayladı; commit/push/restart yok.
- Başlangıç 606 passed; scratch ana RED→GREEN + full suite 607 passed; repo 607 passed / 2 baseline warning. 24 Node testi ayrıca GREEN.
- Task 0–9 uygulandı (green/uncommitted); Task 10–11 Chromium GET-only geçiş/TF/boyut testi PASS ve syntax temiz. Task 12 vault kayıtları güncellendi; bağımsız inceleme bulguları 3 yeni RED→GREEN testle giderildi. Son doğrulama 607 pytest / 24 Node / CDP PASS.
- Plan blokları uygulamada test edilerek düzeltildi: BT tab invalidate export, cache hit TTL korunması, bekleyen seçimde eski WS/layer güncellemesini reddetme eklendi. Kokpit observer watchlist sonrasında bağlandı.
- CDP testindeki ilk TF assertion probe hatasıydı: awaitPromise eski isteği bekliyordu; `void selectTimeframe` ile gerçek eşzamanlı geçiş sağlandı; tekrar PASS.
- Boyut kanıtı: Sinyaller 424/424; Lab mobil 340/340; M15 son bar aralığı 900 sn, eski H4 overwrite yok.
- Mobil yeniden tasarım, backend R2/R3, 30 dk/piyasa açık soak bu çalışmanın tamamlanmış kabulü değildir.

---

> **Uygulayıcı için:** `sinyalci-mumcu-workflow`, `test-driven-development` ve `subagent-dev-orchestration` becerilerini yükle. Değişiklikleri tek sahipli, sıralı uygula; paralel ajanlar yalnızca salt-okunur inceleme yapabilir. Bu belge uygulama/deploy/commit onayı değildir.

**Goal:** Sinyaller ve Kokpit geçişlerinde yanlış/boş grafiğe düşmeyi ve grafiklerin alanına sığmamasını, işlem motorunun davranışını değiştirmeden ortadan kaldırmak.

**Architecture:** İlk sürüm yalnızca tarayıcı katmanına dokunur: ortak bir istek-sırası koruyucusu ve boyut gözlemcisi mevcut modüllere bağlanır. Son seçime ait olmayan cevaplar, hatalar ve otomatik seçimler uygulanmaz; grafikler görünür ve pozitif genişlikte oluşturulur, kapsayıcı değişiminde yeniden boyutlanır. Sunucu optimizasyonları ve işlem/WS mimarisi ayrı sürüm ve ayrı onaydır; bu paketle birleştirilmez.

**Tech Stack:** Mevcut vanilla JavaScript, Lightweight Charts 4.2.1, Node 26 yerleşik `node:test`/`vm`, pytest 9.2, mevcut Chromium + Python `websockets`; yeni paket/servis yok.

## 0. Durum, kanıt ve sınırlar

- Kök: `/opt/data/Sinyalci_Mumcu`; doğrulanan dal `master`, HEAD `148839f`. Önceki 10 commit ve `.hermes/plans/` envanteri incelendi. Mevcut untracked dosyalar başkalarına ait olabilir; stage/overwrite yapılmaz.
- Çalışan servis: PID inceleme anında `431341`, cwd aynı proje, `src.api.main:app`, port `8000`. PID sabit kabul edilmez; uygulama sırasında yeniden keşfedilir.
- **Gerçek baseline:** Bu analiz oturumunda `env -u PYTHONHOME PYTHONPATH=. .venv/bin/pytest tests/ -q` → **606 passed, 2 warnings, 58.33 s**. `tests/test_ui_signals_page.py tests/test_signals_view.py tests/test_signals_bt_view.py` → **11 passed**. Bu sayılar gelecekteki çalıştırmanın sonucu değildir.
- **Tarayıcıyla doğrulandı:** Geciktirilmiş gerçek GET cevabı, seçili EURUSD yerine NAS100 gösterebiliyor; boş GBPUSD cevabı EURUSD mumlarını silebiliyor; Canlı listesiyle BT detayı karışabiliyor; M15 seçimi H4 mumlarıyla ezilebiliyor.
- **Boyut kanıtı:** Sinyaller kapsayıcı 424 px / grafik 790 px; Lab mobil kapsayıcı 340 px / grafik 1126 px. Mobil Sinyaller grafiği 955–1119 px aşağıda; kaydırılınca çiziliyor.
- **Kaynakla doğrulandı:** `ui/signals/signals_page.js:58–98` cevap kimliği kontrolsüz; `signals_bt_panel.js:197–218` geç tamamlanan otomatik seçim kontrolsüz; `ui/index.html:1559–1595` yalnız sembol kontrolü; `signals_chart.js:95–115` yalnız window resize; `ui/bt.js:272–286,347–375` boyut takibi yok.
- `tests/test_ui_signals_page.py` çoğunlukla dosya/ID/string sözleşmesi kontrol ediyor; yeşil olması etkileşim hatasını dışlamıyor.
- Plan yazılırken kullanıcı yalnızca plan markdown'una yazmaya izin verdi. **Aşağıdaki yeni kod/test blokları bu turda çalıştırılmadı; scratch uygulaması/RED-GREEN kanıtı yok.** Beklenen RED/GREEN çıktıları acceptance hedefidir, ölçülmüş sonuç değildir. Uygulama onayından sonra Task 0'da izole doğrulama yapılmadan canlı dosyalara geçilmez. Yeni toplam test sayısı şimdiden ilan edilmez.
- Belgelerden okunan bağlam: `AGENTS.md`, `vault/01_Mimari/Sistem_Mimarisi.md`, `vault/04_Gelisme_ve_Hafiza/Sinyaller_Sayfasi_Ve_Moduler_Yapi_2026-12-05.md`. Eski ana mimari notu hâlâ tasarım hedefleri içeriyor; gerçek davranış için kaynak kod esas.
- Önceki planlar uygulanmış karar sayılmaz. Bu belge onların strateji/yerleşim kararlarını iptal etmez; yalnızca bu denetimdeki grafik kararlılığı kapsamını tanımlar.

## 1. Sürüm ve değişiklik izin matrisi

| Sürüm | İzinli kapsam | Yasak / ayrı onay |
|---|---|---|
| **R1 — önerilen ilk uygulama** | `ui/view_runtime.js` (yeni), `ui/index.html` dar JS bağlantıları, `ui/signals/signals_page.js`, `signals_bt_panel.js`, `signals_chart.js`, `signals_sidebar.js`, `ui/bt.js` boyut bağları, `ui/cockpit_analytics.js` cevap koruması, `tests/` | Bütün `src/`, `config/`, `data/`, broker, strateji, risk, lot, PnL formülü, WS backend, deployment ayarları |
| **R1b — isteğe bağlı mobil UX** | Sadece Sinyaller'e özgü kaydırma yardımcısı; ortak sidebar yerleşimi korunur | Global menü/sidebar redesign, kontrol gizleme, DOM ID kaldırma |
| **R2 — sonraki plan/onay** | Backtest liste okuma optimizasyonu ve salt-okunur read-model | İşlem fiyat kaynağı/caching sırası değişikliği, schema migration |
| **R3 — sonraki plan/onay** | Motor/WS görev izolasyonu ve backpressure | Bu R1 onayına dahil edilmez |

**Dokunulmazlar:** `calculate_trade_metrics` Forex 100.000 / altın 100 oz / endeks 1; taze WS tick önceliği; 15 sn SignalR ping; NAS100/USTEC alias; devre kesici yalnız yeni açılışı kilitler; SL/TP ve radar arayüz kapalıyken de sürer; tek karar zinciri; backtest holdout kilidi ve TP2 semantiği.

## 2. Çalışma ve commit protokolü

Her numaralı görev aşağıdaki beş küçük adıma ayrılır; her adım yaklaşık 2–5 dakikalık odaklı iştir (tam suite/CDP beklemesi bunun dışındadır):
1. Yalnız ilgili test bloğunu ekle.
2. Verilen selector ile RED gör; doğru davranış nedeniyle düştüğünü kontrol et. Import/fixture/syntax hatasını ürün bug'ı diye sayma.
3. Verilen dar kod değişikliğini uygula.
4. Aynı selector GREEN; mevcut ilgili testler ve syntax gate GREEN. Başka görev ekleme.
5. Kullanıcı uygulama sırasında commit yetkisi verirse yalnız o görevin açık yollarıyla commit; yoksa commit atma ve görevi `green/uncommitted` olarak raporla. `git add -A`, reset, stash, broad checkout yok.

Commit komutlarında tam yol listesi kullan; bu belgedeki örnekler gelecek uygulama içindir. Kod değişmeden önce her anchor tekrar okunur; başka oturum aynı bölgeyi değiştirdiyse dur, diff'i birleştir, kör tam dosya kopyalama yapma.

### Task 0 — İzolasyon, baseline ve frenler

**Dosyalar:** başlangıçta değişiklik yok; izin sonrası yeni testler `tests/` altında. `tests/conftest.py:16–37` DB/settings/calendar/journal/market izolasyonunu zaten sağlıyor; değiştirme.

Uygulama onayından sonra:
```bash
git status --short
git branch --show-current
git log --oneline -10
env -u PYTHONHOME PYTHONPATH=. .venv/bin/pytest tests/ -q
node --version
```
Beklenen: dal/HEAD tekrar doğrulanır; önceki baseline'dan farklı test sayısı varsa gerçek sayı kaydedilir. Her yeni hata açıklanmadan devam edilmez. `PYTHONHOME` temizlenmeden test çalıştırma.

Önce scratch altında **kullanıcı verisi taşımayan** kod/test snapshot'ında her görevin yeni testini eski kodla RED, yeni kodla GREEN doğrula. Canlı DB'yi kopyalayarak test fikstürü yapma; `tests/conftest.py` izolasyonunu koru. Bu belgeye kanıtlanan komut/sonuçlar revizyon olarak eklenir. Bu turda snapshot oluşturulmaz.

R1 kabul diff'i yalnız izinli UI/test dosyalarını içermeli. Başlangıç dirty dosyası varsa onu ayrı iş say; kullanıcının çalışmasını sahiplenme. `src/`, `config/`, `data/`, `requirements.txt` değişmişse R1 incelemesi FAIL.

## 3. R1 uygulama görevleri

### Task 1 — Ortak istek-sırası koruyucusu ve test koşucusu

**Create:** `ui/view_runtime.js`, `tests/ui_chart_stability.test.cjs`, `tests/test_ui_chart_stability.py`.
**Modify:** `ui/index.html` — `<script src="/static/lightweight-charts.js"></script>` satırının hemen sonuna `<script src="/static/view_runtime.js"></script>` ekle. Diğer script yollarını/sırasını değiştirme.

Önce `tests/ui_chart_stability.test.cjs` dosyasını aşağıdaki ortak harness ve ilk testle oluştur. Sonraki görevlerde yeni testleri bu dosyaya tek tek ekle; bütün testleri peşinen yığıp implementasyonu topluca yapma.

```javascript
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
function deferred() {
  let resolve, reject;
  const promise = new Promise((a, b) => { resolve = a; reject = b; });
  return { promise, resolve, reject };
}
const settle = () => new Promise(resolve => setImmediate(resolve));
function environment() {
  const nodes = new Map();
  function node(id) {
    if (!nodes.has(id)) {
      const classes = new Set();
      nodes.set(id, {
        id, innerText: '', innerHTML: '', className: '', dataset: {},
        clientWidth: 800, isConnected: true, style: {},
        classList: {
          add: x => classes.add(x), remove: x => classes.delete(x),
          contains: x => classes.has(x),
          toggle(x, on) {
            const yes = on === undefined ? !classes.has(x) : on;
            if (yes) classes.add(x); else classes.delete(x);
            return yes;
          },
        },
      });
    }
    return nodes.get(id);
  }
  const ctx = vm.createContext({
    console, URLSearchParams, AbortController, setTimeout, clearTimeout,
    setInterval, clearInterval, Map, Set, Date, Promise,
    document: {
      getElementById: node, hidden: false,
      createElement: () => ({ innerText:'', innerHTML:'', className:'' }),
    },
    localStorage: { getItem: () => null, setItem() {} },
    addEventListener() {}, removeEventListener() {},
    requestAnimationFrame: fn => setTimeout(fn, 0),
    cancelAnimationFrame: clearTimeout,
    activeTab: 'signals',
  });
  ctx.window = ctx;
  function load(path) {
    vm.runInContext(fs.readFileSync(path, 'utf8'), ctx, { filename: path });
  }
  load('ui/view_runtime.js');
  return { ctx, node, load };
}
test('latest gate invalidates old ticket including repeated key', () => {
  const { ctx } = environment();
  const gate = ctx.ViewRuntime.latest();
  const a = gate.begin('A'), b = gate.begin('B');
  assert.equal(gate.current(a), false);
  assert.equal(gate.current(b), true);
  assert.equal(a.signal.aborted, true);
  gate.begin('B');
  assert.equal(gate.current(b), false);
  gate.invalidate();
});
```

RED: `node --test --test-name-pattern='latest gate' tests/ui_chart_stability.test.cjs` → eksik `ui/view_runtime.js` nedeniyle henüz koşamaz; dosyayı aşağıdaki implementasyondan önce yalnız `window.ViewRuntime = {};` içeriğiyle oluştur ve tekrar koş → **1 davranış testi FAIL** (`latest is not a function`). Bu minimal iskelet test seam'idir, ürün implementasyonu değildir.

GREEN implementasyon — `ui/view_runtime.js` tamamı:

```javascript
(function () {
  function latest() {
    let generation = 0;
    let controller = null;
    return {
      begin(key) {
        if (controller) controller.abort();
        controller = new AbortController();
        return { generation: ++generation, key, signal: controller.signal };
      },
      current(ticket) {
        return Boolean(ticket && ticket.generation === generation && !ticket.signal.aborted);
      },
      invalidate() {
        generation += 1;
        if (controller) controller.abort();
        controller = null;
      },
    };
  }
  window.ViewRuntime = { latest };
})();
```

`tests/test_ui_chart_stability.py` tamamı (yeni Node testleri full pytest'in dışında unutulmasın):

```python
import os
import subprocess
from pathlib import Path


def test_ui_chart_runtime_regressions():
    root = Path(__file__).resolve().parents[1]
    result = subprocess.run(
        ["node", "--test", "tests/ui_chart_stability.test.cjs"],
        cwd=root, text=True, capture_output=True, timeout=30,
        env={**os.environ, "TZ": "UTC"},
    )
    assert result.returncode == 0, result.stdout + result.stderr
```

GREEN: aynı Node selector → **1 pass / 0 fail**, `node --check ui/view_runtime.js` → exit 0. `env -u PYTHONHOME PYTHONPATH=. .venv/bin/pytest tests/test_ui_chart_stability.py -q` → **1 passed**. Commit yetkisi varsa: `git add ui/view_runtime.js ui/index.html tests/ui_chart_stability.test.cjs tests/test_ui_chart_stability.py && git commit -m "test(ui): add isolated runtime regression harness"`.

### Task 2 — Sinyal detayı: son seçim kazanır, geç hata da yok sayılır

**Modify:** `ui/signals/signals_page.js`. IIFE içindeki `const S = () => window.SignalsState;` hemen sonuna:

```javascript
  const detailGate = window.ViewRuntime.latest();
  const feedGate = window.ViewRuntime.latest();
  function selectionKey() {
    const st = S();
    const s = st.selected || {};
    return JSON.stringify([st.sidebarTab, st.tf, s.kind, s.signalId, s.tradeId, s.runId, s.symbol]);
  }
```

Önce test dosyasına bu ortak page harness'ini ve **yalnız ilk testi** ekle:

```javascript
function pageEnvironment() {
  const e = environment();
  e.load('ui/signals/signals_state.js');
  e.renders = [];
  e.ctx.SignalsSidebar = { render() {} };
  e.ctx.SignalsInspector = { renderAll() {}, renderMetricsCard() {} };
  e.ctx.SignalsChart = { renderDetail: d => e.renders.push(d.symbol), resize() {}, onWsPrice() {} };
  e.load('ui/signals/signals_page.js');
  return e;
}
test('detail ignores late empty previous selection', async () => {
  const e = pageEnvironment(), a = deferred(), b = deferred();
  e.ctx.SignalsState.apiJson = url => url.includes('/signal/1?') ? a.promise : b.promise;
  e.ctx.SignalsPage.selectSignal(1, 'GBPUSD');
  e.ctx.SignalsPage.selectSignal(2, 'EURUSD');
  b.resolve({ symbol: 'EURUSD', has_candles: true }); await settle();
  a.resolve({ symbol: 'GBPUSD', has_candles: false }); await settle();
  assert.equal(e.ctx.SignalsState.detail.symbol, 'EURUSD');
  assert.deepEqual(e.renders, ['EURUSD']);
});
```

RED: `node --test --test-name-pattern='detail ignores late empty' tests/ui_chart_stability.test.cjs` → **1 fail** (GBPUSD yerine EURUSD bekleniyor).

`loadSelectedDetail` fonksiyonunun tamamını aşağıdakiyle değiştir. HTTP yolları, TTL, cache sınırı, render fonksiyonları korunur. Abort optimizasyon, `current()` ise doğruluk garantisidir; AbortController tek başına yeterli değildir.

```javascript
  async function loadSelectedDetail(forceRefresh = false) {
    const st = S();
    const key = selectionKey();
    const ticket = detailGate.begin(key);
    const sel = st.selected;
    if (!sel) return;
    const valid = () => detailGate.current(ticket) && selectionKey() === key;
    let url = '';
    if (sel.kind === 'bt_trade' && sel.runId && sel.tradeId) {
      url = `/api/v1/signals-view/bt/runs/${sel.runId}/trades/${sel.tradeId}?tf=${st.tf}`;
    } else if (sel.kind === 'open_order' && sel.tradeId) {
      url = `/api/v1/signals-view/trade/${sel.tradeId}?tf=${st.tf}`;
    } else if (sel.kind === 'live_radar') {
      url = `/api/v1/signals-view/live/${encodeURIComponent(sel.symbol)}?tf=${st.tf}`;
    } else if (sel.signalId) {
      url = `/api/v1/signals-view/signal/${sel.signalId}?tf=${st.tf}`;
    }
    if (!url) return;
    const noticeEl = document.getElementById('sig-chart-notice');
    const container = document.getElementById('sig-chart-container');
    const cached = !forceRefresh && st.detailCache.get(url);
    const ttlMs = (sel.kind === 'history_signal' || sel.kind === 'bt_trade') ? 300000 : 8000;
    if (container) container.setAttribute('aria-busy', 'true');
    if (noticeEl) {
      noticeEl.innerText = 'Seçilen kaydın grafiği yükleniyor…';
      noticeEl.classList.remove('hidden');
    }
    try {
      const data = cached && Date.now() - cached.ts < ttlMs
        ? cached.data
        : await st.apiJson(url, { signal: ticket.signal });
      if (!valid()) return;
      st.detailCache.set(url, { ts: Date.now(), data });
      if (st.detailCache.size > 40) st.detailCache.delete(st.detailCache.keys().next().value);
      st.detail = data;
      window.SignalsInspector.renderAll(data);
      window.SignalsChart.renderDetail(data);
    } catch (e) {
      if (!valid() || e.name === 'AbortError') return;
      if (noticeEl) {
        noticeEl.innerText = `Detay yüklenemedi: ${e.message}`;
        noticeEl.classList.remove('hidden');
      }
    } finally {
      if (valid() && container) container.setAttribute('aria-busy', 'false');
    }
  }
```

Harness `node()` nesnesine `setAttribute(name, value) { this[name] = value; }` ekle (sahte DOM'da gerçek metodun karşılığı). GREEN → aynı selector **1 pass**.

Sonra aşağıdaki testi ekleyip RED/GREEN'i bağımsız doğrula. Yukarıdaki implementasyon nedeniyle baştan GREEN ise bunu **koruyucu test** olarak kaydet; sahte RED uydurma.

```javascript
test('detail ignores late error after newer successful selection', async () => {
  const e = pageEnvironment(), a = deferred();
  e.ctx.SignalsState.apiJson = url => url.includes('/signal/1?') ? a.promise : Promise.resolve({ symbol: 'EURUSD' });
  e.ctx.SignalsPage.selectSignal(1, 'GBPUSD');
  e.ctx.SignalsPage.selectSignal(2, 'EURUSD'); await settle();
  const before = e.node('sig-chart-notice').innerText;
  a.reject(new Error('old network failure')); await settle();
  assert.equal(e.node('sig-chart-notice').innerText, before);
  assert.equal(e.ctx.SignalsState.detail.symbol, 'EURUSD');
});
```

Bu testleri eski kod snapshot'ında çalıştırırken notice/render test fake'lerinin aynı kaldığını doğrula. Commit: `git add ui/signals/signals_page.js tests/ui_chart_stability.test.cjs && git commit -m "fix(ui): reject stale signal detail responses"`.

### Task 3 — Feed ve sekme aktivasyonunun eski otomatik seçimlerini durdur

**Modify:** yine `ui/signals/signals_page.js`. `loadFeed` tamamı:

```javascript
  async function loadFeed(autoSelect = false) {
    const st = S();
    const requestKey = JSON.stringify([st.filterMode, st.symbolFilter]);
    const ticket = feedGate.begin(requestKey);
    const tabAtStart = st.sidebarTab;
    const selectionAtStart = selectionKey();
    const qs = new URLSearchParams({ filter_mode: st.filterMode, symbol: st.symbolFilter, limit: '120' });
    const valid = () => feedGate.current(ticket)
      && JSON.stringify([st.filterMode, st.symbolFilter]) === requestKey;
    try {
      const data = await st.apiJson(`/api/v1/signals-view/feed?${qs.toString()}`, { signal: ticket.signal });
      if (!valid()) return;
      st.feed = data;
      window.SignalsSidebar.render();
      if (st.sidebarTab !== 'backtest' && st.sidebarTab === tabAtStart
          && selectionKey() === selectionAtStart && (autoSelect || !st.selected)) {
        pickDefaultItem();
      }
    } catch (e) {
      if (!valid() || e.name === 'AbortError' || st.sidebarTab !== tabAtStart) return;
      const el = document.getElementById('sig-list-container');
      if (el) el.innerHTML = `<div class="text-xs text-red-400 p-3">Yüklenemedi: ${st.esc(e.message)}</div>`;
    }
  }
```

`setSidebarTab` tamamı (BT Promise rejection yakalanır):

```javascript
  function setSidebarTab(tab) {
    const st = S();
    detailGate.invalidate();
    feedGate.invalidate();
    st.sidebarTab = ['live', 'history', 'backtest'].includes(tab) ? tab : 'live';
    window.SignalsSidebar.render();
    if (st.sidebarTab === 'backtest') {
      if (window.SignalsBtPanel) window.SignalsBtPanel.loadRunTrades(true).catch(console.error);
      return;
    }
    if (st.feed) pickDefaultItem();
    else loadFeed(true);
  }
```

`onTabActivated` tamamı:

```javascript
  function onTabActivated() {
    window.SignalsChart.resize();
    if (S().sidebarTab === 'backtest' && window.SignalsBtPanel) {
      window.SignalsBtPanel.loadRunTrades(!S().selected || S().selected.kind !== 'bt_trade').catch(console.error);
      if (S().selected && S().selected.kind === 'bt_trade') loadSelectedDetail(true);
      return;
    }
    loadFeed(!S().selected);
    if (S().selected) loadSelectedDetail(true);
  }
```

Ek test:
```javascript
test('feed cannot autoselect after user changes selection', async () => {
  const e = pageEnvironment(), pending = deferred();
  e.ctx.SignalsState.apiJson = url => url.includes('/feed?') ? pending.promise : Promise.resolve({ symbol: 'EURUSD' });
  const loading = e.ctx.SignalsPage.loadFeed(true);
  e.ctx.SignalsPage.selectSignal(2, 'EURUSD'); await settle();
  pending.resolve({ open_orders: [], active_signals: [], radar_pairs: [{ symbol: 'XAUUSD' }] });
  await loading;
  assert.equal(e.ctx.SignalsState.selected.signalId, 2);
});
```
RED selector: `node --test --test-name-pattern='feed cannot autoselect' tests/ui_chart_stability.test.cjs` → eski kod **1 fail**; GREEN → **1 pass**. `node --check ui/signals/signals_page.js` exit 0. Commit yalnız bu dosya ve test yolu; mesaj `fix(ui): guard feed auto-selection across navigation`.

### Task 4 — Backtest yüklemesini sekme/run/filtre kimliğine bağla

**Modify:** `ui/signals/signals_bt_panel.js`. `const S` altına:
```javascript
  const tradesGate = window.ViewRuntime.latest();
  let runsPromise = null;
  let runsLoadedAt = 0;
  function btKey() {
    const st = S(), bt = st.bt;
    return JSON.stringify([st.sidebarTab, bt.runId, bt.outcome, st.symbolFilter, bt.sortBy, bt.offset, bt.limit]);
  }
```

Önce test:
```javascript
test('backtest cannot overwrite live tab after late trades response', async () => {
  const e = pageEnvironment(), delayed = deferred();
  const st = e.ctx.SignalsState;
  st.sidebarTab = 'backtest'; st.bt.runId = 41;
  st.apiJson = url => url.endsWith('/bt/runs')
    ? Promise.resolve({ runs: [] }) : delayed.promise;
  e.load('ui/signals/signals_bt_panel.js');
  const pending = e.ctx.SignalsBtPanel.loadRunTrades(true);
  await settle();
  st.sidebarTab = 'live';
  st.selected = { kind: 'live_radar', symbol: 'XAUUSD' };
  delayed.resolve({ trades: [{ run_id: 41, trade_id: 1, symbol: 'EURUSD', outcome: 'open' }] });
  await pending;
  assert.equal(st.selected.kind, 'live_radar');
  assert.equal(st.bt.feed, null);
});
```
RED: `node --test --test-name-pattern='backtest cannot overwrite' tests/ui_chart_stability.test.cjs` → **1 fail** (geç BT seçimi). GREEN implementasyonu: `loadRunTrades` tamamı:

```javascript
  async function loadRunTrades(autoSelect = false) {
    const st = S(), bt = st.bt;
    if (st.sidebarTab !== 'backtest') return;
    const startingKey = btKey();
    const ticket = tradesGate.begin(startingKey);
    const selectionAtStart = JSON.stringify(st.selected);
    let key = startingKey;
    const valid = () => tradesGate.current(ticket) && st.sidebarTab === 'backtest' && btKey() === key;
    try {
      await ensureRunsLoaded();
      // İlk koşu listesi varsayılan runId atayabilir; diğer filtreler değişmişse devam etme.
      const before = JSON.parse(startingKey), after = JSON.parse(btKey());
      const assignedDefault = before[1] == null;
      if (assignedDefault) before[1] = after[1];
      if (!tradesGate.current(ticket) || st.sidebarTab !== 'backtest'
          || JSON.stringify(before) !== JSON.stringify(after)) return;
      key = btKey();
      if (!bt.runId) {
        bt.feed = null;
        renderSidebarList();
        return;
      }
      const qs = new URLSearchParams({ outcome: bt.outcome, symbol: st.symbolFilter,
        sort_by: bt.sortBy, offset: String(bt.offset), limit: String(bt.limit) });
      const data = await st.apiJson(`/api/v1/signals-view/bt/runs/${bt.runId}/trades?${qs.toString()}`,
        { signal: ticket.signal });
      if (!valid()) return;
      bt.feed = data;
      renderSidebarList();
      if (autoSelect && JSON.stringify(st.selected) === selectionAtStart && data.trades?.length) {
        const first = data.trades[0];
        window.SignalsPage.selectBtTrade(first.run_id, first.trade_id, first.symbol);
      }
    } catch (e) {
      if (!valid() || e.name === 'AbortError') return;
      const el = document.getElementById('sig-list-container');
      if (el) el.innerHTML = `<div class="text-xs text-red-400 p-3">Backtest yüklenemedi: ${st.esc(e.message)}</div>`;
    }
  }
```
GREEN aynı selector **1 pass**. Sonra ikinci koruyucu test:

```javascript
test('backtest latest filter wins out of order', async () => {
  const e=pageEnvironment(), old=deferred(), fresh=deferred(), st=e.ctx.SignalsState;
  st.sidebarTab='backtest'; st.bt.runId=41;
  st.apiJson=url=>url.endsWith('/bt/runs') ? Promise.resolve({runs:[]})
    : url.includes('outcome=win') ? fresh.promise : old.promise;
  e.load('ui/signals/signals_bt_panel.js');
  const a=e.ctx.SignalsBtPanel.loadRunTrades(false); await settle();
  st.bt.outcome='win';
  const b=e.ctx.SignalsBtPanel.loadRunTrades(false); await settle();
  fresh.resolve({trades:[],marker:'win'}); await b;
  old.resolve({trades:[],marker:'all'}); await a;
  assert.equal(st.bt.feed.marker,'win');
});
```
RED/GREEN selector `backtest latest filter`: eski snapshot **1 fail**, yeni **1 pass**. Testte boş listeler, özel kart render fixture gerektirmeden gerçek async orchestrator'ı sınar.

Commit: `git add ui/signals/signals_bt_panel.js tests/ui_chart_stability.test.cjs && git commit -m "fix(ui): isolate backtest responses by view identity"`.

### Task 5 — Backtest koşu listesini tek uçuşta ve kısa TTL ile yükle

**Modify:** aynı BT modülünde `ensureRunsLoaded` tamamı; yeni backend cache/DB değişikliği yapma. Mevcut tercih (kilitsiz E19/A, yoksa ilk koşu) aynen kalır.

Önce test:
```javascript
test('runs catalog shares inflight request and short cache', async () => {
  const e = pageEnvironment(), pending = deferred(); let calls = 0;
  e.ctx.SignalsState.apiJson = () => { calls += 1; return pending.promise; };
  e.load('ui/signals/signals_bt_panel.js');
  const a = e.ctx.SignalsBtPanel.ensureRunsLoaded();
  const b = e.ctx.SignalsBtPanel.ensureRunsLoaded();
  pending.resolve({ runs: [] }); await Promise.all([a, b]);
  await e.ctx.SignalsBtPanel.ensureRunsLoaded();
  assert.equal(calls, 1);
});
```
RED selector `runs catalog` → **1 fail** (3 yerine 1 istek). GREEN:
```javascript
  async function ensureRunsLoaded() {
    const st = S();
    if (runsLoadedAt && Date.now() - runsLoadedAt < 60000) return st.bt.runs;
    if (runsPromise) return runsPromise;
    runsPromise = (async () => {
      const res = await st.apiJson('/api/v1/signals-view/bt/runs');
      st.bt.runs = res.runs || [];
      const el = document.getElementById('sig-bt-count');
      if (el) el.innerText = st.bt.runs.length;
      if (!st.bt.runId && st.bt.runs.length) {
        st.bt.runId = (st.bt.runs.find(r => !r.holdout_locked && r.experiment === 'E19' && r.arm === 'A')
          || st.bt.runs[0]).id;
      }
      runsLoadedAt = Date.now();
      return st.bt.runs;
    })();
    try { return await runsPromise; }
    finally { runsPromise = null; }
  }
```
GREEN aynı selector **1 pass**. Hata olunca `runsPromise` serbest kalır, başarı zamanı güncellenmez. Task 3 gereği Canlı açılışında katalog istenmez. Yeni kaydedilen koşu en geç 60 sn sonra görünür; otomatik yeni timer ekleme. Commit mesajı `perf(ui): coalesce backtest catalog loads`.

### Task 6 — Kokpit zaman dilimi ve analitik cevap yarışları

**Modify:** `ui/index.html`, `ui/cockpit_analytics.js`. Endpoint ve symbol POST yoluna dokunma.

`ui/index.html` içinde `let rolloverRefreshTimer = null;` altına `const marketViewGate = ViewRuntime.latest();` ekle. `fetchLiveMarketData` başını aşağıdakiyle değiştir; **geri kalan mevcut mum/metrik/SMC çizim gövdesini aynen bırak**:
```javascript
    async function fetchLiveMarketData(isFullReset = false) {
      const symbolAtStart = currentSymbol;
      const tfAtStart = currentTimeframe;
      const ticket = marketViewGate.begin(JSON.stringify([symbolAtStart, tfAtStart]));
      try {
        const res = await fetch(`/api/v1/market/state?symbol=${symbolAtStart}&timeframe=${tfAtStart}`,
          { signal: ticket.signal });
        const data = await res.json();
        if (!marketViewGate.current(ticket) || symbolAtStart !== currentSymbol || tfAtStart !== currentTimeframe) return;
        if (!data || !data.candles || data.candles.length === 0) return;
        if (data.symbol && data.symbol !== currentSymbol) return;
```
`console.error("Market fetch error:", err);` öncesine:
```javascript
        if (!marketViewGate.current(ticket) || err.name === 'AbortError') return;
```
`selectSymbol` ve `selectTimeframe` başına `marketViewGate.invalidate();` ekle. `fetchLiveMarketData` diğer çağrıları korunur. Aynı sembol eski timeframe cevabını artık çizemez.

Gerçek inline fonksiyonun testte çalıştırılması (yeniden yazılmış kopya test edilmez):
```javascript
function loadCockpitFetch(e) {
  const html = fs.readFileSync('ui/index.html', 'utf8');
  const start = html.indexOf('    async function fetchLiveMarketData(');
  const end = html.indexOf('    function renderPositionsData(', start);
  assert.ok(start >= 0 && end > start);
  vm.runInContext(`let currentSymbol='EURUSD', currentTimeframe='H4';
    const marketViewGate=ViewRuntime.latest();
    let isChartInitialized=false, lastCandleCount=0, lastChartBar=null, lastPrice=null;
    let activePriceLines=[];
    function isTwoDecSymbol(){return false;}
    function normalizeSidebarSymbol(s){return s;}
    function sidebarDecimals(){return 5;}
    const livePrices={};
    const chart={timeScale:()=>({fitContent(){}})};
    const candleSeries={setData:d=>window.drawn.push(d),update(){},removePriceLine(){},createPriceLine(){}};
  `, e.ctx);
  vm.runInContext(html.slice(start, end), e.ctx);
}
test('cockpit rejects late same symbol old timeframe', async () => {
  const e = environment(), a = deferred(), b = deferred();
  e.ctx.drawn = [];
  e.ctx.fetch = url => url.includes('timeframe=H4') ? a.promise : b.promise;
  loadCockpitFetch(e);
  const p = vm.runInContext('fetchLiveMarketData(true)', e.ctx);
  const q = vm.runInContext("currentTimeframe='M15';fetchLiveMarketData(true)", e.ctx);
  const payload = step => ({ symbol: 'EURUSD', candles: [
    {time:step,open:1,high:2,low:1,close:1.5}], current_price:1.5,
    fvgs:[],obs:[],regime:'RANGE',guards:null });
  b.resolve({ json: async () => payload(900) }); await q;
  a.resolve({ json: async () => payload(14400) }); await p;
  assert.equal(e.ctx.drawn.length, 1);
  assert.equal(e.ctx.drawn[0][0].time % 3600, 900);
});
```
Harness node nesnesine `prepend() {}, appendChild() {}` ekle; tüm testlerde DOM classList/string eşleştirmesinden ziyade çizilen veri doğrulanır. UTC test bağımsızlığı için bu selector'ı `TZ=UTC node --test --test-name-pattern='cockpit rejects' tests/ui_chart_stability.test.cjs` ile çalıştır. RED eski kod **1 fail**; GREEN **1 pass**. Loglanan exception varsa fake'i gerçek DOM API'sine göre düzelt; bunu geçiş kuralını gevşeterek geçirme.

Analitik modülünde IIFE başına `const analyticsGate = window.ViewRuntime.latest();`; `loadCockpitAnalytics` içinde `dayToUse` hesaplandıktan sonra `const ticket = analyticsGate.begin(JSON.stringify([sym, dayToUse]));`. Fetch'e `{ signal: ticket.signal }` ver. `const d = await res.json();` hemen sonra:
```javascript
      if (!analyticsGate.current(ticket)
          || (typeof currentSymbol !== 'undefined' && currentSymbol && currentSymbol !== sym)) return;
```
Catch başına `if (!analyticsGate.current(ticket) || e.name === 'AbortError') return;` ekle. `lastAnalyticsToday`, tarih seçimi ve render gövdeleri korunur.

Koruyucu test: aynı `environment()` üzerinde gerçek `ui/cockpit_analytics.js` yükle; `loadCockpitAnalytics('2026-11-30')` ve sonra `loadCockpitAnalytics('2026-12-01')` çağır, iki fetch cevabını ters sırada döndür. Her payload `{symbol:'EURUSD', day, today:'2026-12-05', is_today:false, can_go_next:true}` olsun. `ck-an-date-picker.value` son gün `2026-12-01` olmalı. Detay render'larının ihtiyaç duyduğu payload alanları için gerçek modüldeki varsayılanları izle; sahte engine import etme. Bu testin selector'ı `analytics rejects late day` olur; eski snapshot FAIL / yeni PASS gerekir.

GREEN kapısı: Node suite + inline syntax kapısı (Task 10) + `tests/test_cockpit_analytics.py`. Commit: `git add ui/index.html ui/cockpit_analytics.js tests/ui_chart_stability.test.cjs && git commit -m "fix(ui): enforce latest cockpit view response"`.

### Task 7 — Tek, temizlenebilir kapsayıcı boyut gözlemcisi

**Modify:** `ui/view_runtime.js` içine `latest` fonksiyonundan sonra aşağıdaki fonksiyonu ekle; export'u `window.ViewRuntime = { latest, observeWidth };` yap. Observer chart instance'ını değil callback'i tutar; Lab chart değişiminde observer yeniden üretilmez.

Önce test:
```javascript
test('width observer skips zero and deduplicates positive widths', async () => {
  const e = environment(); let callback, disconnected = false;
  e.ctx.ResizeObserver = class {
    constructor(fn) { callback = fn; }
    observe() {} disconnect() { disconnected = true; }
  };
  const el = { clientWidth: 0, isConnected: true }, seen = [];
  const stop = e.ctx.ViewRuntime.observeWidth(el, w => seen.push(w));
  await new Promise(r => setTimeout(r, 10));
  el.clientWidth = 340; callback();
  await new Promise(r => setTimeout(r, 10));
  callback(); await new Promise(r => setTimeout(r, 10));
  el.clientWidth = 0; callback();
  await new Promise(r => setTimeout(r, 10));
  el.clientWidth = 340; callback();
  await new Promise(r => setTimeout(r, 10));
  stop(); assert.equal(disconnected, true);
  assert.deepEqual(seen, [340, 340]);
});
```
RED `width observer` → **1 fail**, GREEN → **1 pass**.
```javascript
  function observeWidth(element, onWidth) {
    let last = 0, frame = null, disposed = false;
    function measure() {
      frame = null;
      if (disposed || !element.isConnected) return;
      const width = Math.floor(element.clientWidth);
      if (width <= 0) { last = 0; return; }
      if (width === last) return;
      last = width;
      onWidth(width);
    }
    function schedule() {
      if (!disposed && frame === null) frame = requestAnimationFrame(measure);
    }
    const observer = typeof ResizeObserver === 'undefined' ? null : new ResizeObserver(schedule);
    if (observer) observer.observe(element);
    else window.addEventListener('resize', schedule);
    schedule();
    return function dispose() {
      disposed = true;
      if (observer) observer.disconnect();
      else window.removeEventListener('resize', schedule);
      if (frame !== null) cancelAnimationFrame(frame);
      frame = null;
    };
  }
```
`ResizeObserver` yoksa fallback yalnız pencere resize'dır; desteklenen Chromium'da observer kullanılır. Sonsuz RAF/polling yok. Commit mesajı `feat(ui): add scoped chart width observer`.

### Task 8 — Sinyaller grafik görünürlük ve veri durumları

**Modify:** `ui/signals/signals_chart.js`; overlay matematiğini, zaman dönüşümünü ve autoscale hesaplamasını değiştirme.

1. `let activeDetail = null;` altına `let pendingDetail = null;` ekle.
2. `ensureChart` içinde container/kütüphane kontrolünden hemen sonra `if (container.clientWidth <= 0) return null;` ekle. `width: ... ? ... : 720` satırını `width: container.clientWidth` yap. `window.addEventListener('resize', resize);` satırını kaldır; observer tek olsun.
3. `renderDetail` başını aşağıdakiyle değiştir; mevcut offset/mum/overlay gövdesi devam eder:
```javascript
  function renderDetail(detail) {
    const noticeEl = document.getElementById('sig-chart-notice');
    if (!detail) return;
    activeDetail = detail;
    pendingDetail = detail;
    const series = ensureChart(detail.symbol);
    if (!series) return;
    pendingDetail = null;
```
4. `resize` tamamı:
```javascript
  function resize() {
    const container = document.getElementById('sig-chart-container');
    if (!container || container.clientWidth <= 0) return;
    if (pendingDetail) { renderDetail(pendingDetail); return; }
    if (chart) chart.applyOptions({ width: container.clientWidth });
  }
```
5. Export'tan hemen önce:
```javascript
  const chartContainer = document.getElementById('sig-chart-container');
  if (chartContainer) window.ViewRuntime.observeWidth(chartContainer, resize);
```
6. **Mevcut boş veri davranışı korunur:** Yalnız gerçekten seçilmiş kaydın `has_candles:false` cevabı `setData([])` yapabilir; eski seçim Task 2'de elenir. Boş veri geldiğinde önceki enstrümanı grafikte bırakma. HTTP hata durumunda önceki grafik korunabilir ama yükleniyor/hata uyarısı görünür olmalı; eski grafik yeni seçimmiş gibi sunulmaz.

Önce yazılacak davranış testi — fake chart API sınırlı ve açık:
```javascript
test('signals chart waits for visible width and follows container resize', async () => {
  const e = environment(); e.load('ui/signals/signals_state.js');
  let callback, creates = 0, applied = 0, data = [];
  e.ctx.ResizeObserver = class { constructor(fn) { callback = fn; } observe() {} disconnect() {} };
  e.node('sig-chart-container').clientWidth = 0;
  const series = { applyOptions() {},setData(d){data=d;},setMarkers(){},
    removePriceLine(){},detachPrimitive(){} };
  const fakeChart = { addCandlestickSeries: () => series,
    applyOptions(o){applied=o.width;},timeScale:()=>({fitContent(){}}) };
  e.ctx.LightweightCharts = { CrosshairMode:{Normal:0},
    createChart(el,o){creates++;applied=o.width;return fakeChart;} };
  e.ctx.SignalsOverlays = {};
  e.load('ui/signals/signals_chart.js');
  e.ctx.SignalsChart.renderDetail({symbol:'EURUSD',timeframe:'H1',has_candles:true,
    candles:[{time:3600,open:1,high:2,low:1,close:1.5}]});
  assert.equal(creates, 0);
  e.node('sig-chart-container').clientWidth=340; callback();
  await new Promise(r=>setTimeout(r,10));
  assert.equal(creates,1); assert.equal(applied,340); assert.equal(data.length,1);
  e.node('sig-chart-container').clientWidth=424; callback();
  await new Promise(r=>setTimeout(r,10));
  assert.equal(applied,424); assert.equal(creates,1);
});
```
RED selector `signals chart waits` eski kod **1 fail** (gizliyken create); GREEN **1 pass**. Sonra aynı fikstürde `has_candles:false,candles:[]` vererek `data.length===0` ve notice görünür olmasını koruyucu testle doğrula. Gerçek seçili boş kaydı önceki grafikle doldurma, başka provider fallback ekleme.

Commit: `git add ui/signals/signals_chart.js tests/ui_chart_stability.test.cjs && git commit -m "fix(ui): defer hidden charts and observe layout width"`.

### Task 9 — Kokpit/Lab boyut bağları ve seçili kart anahtarları

Bu görev **9a/9b/9c** olarak üç ayrı küçük RED-GREEN/commit döngüsüdür.

**9a — Kokpit:** `ui/index.html` içindeki `initChart` başında container bulunduğunda `if (chart || container.clientWidth <= 0) return;` ekle. `initChart` içindeki mevcut `window.addEventListener('resize', ...)` anonymous bloğunu kaldır; onun yerine aşağıdaki tek observer kullanılacak. Yeni `ViewRuntime.observeWidth` bağlantısını `initChart` fonksiyonunun içine veya `startApp` öncesine koyma: o zaman observer ilk RAF'ta watchlist yüklenmeden EURUSD grafiğini oluşturup başlangıç sembolü sözleşmesini bozar. Bağlantıyı **`startApp` içindeki mevcut `initChart();` satırından hemen sonraya**, yalnız bir kez koy:
```javascript
      ViewRuntime.observeWidth(document.getElementById('chart-container'), width => {
        if (!chart) {
          initChart();
          if (chart) fetchLiveMarketData(true);
        } else {
          chart.applyOptions({ width });
        }
      });
```
`startApp` erken sekme değişiminde hâlâ `initChart()` çağırabilir; artık gizliyse oluşturmaz. Bu yüzden Task 6 `fetchLiveMarketData` kontrolünü **data shape doğrulamalarından sonra ve ilk candleSeries kullanımından önce** `if (!candleSeries) return;` ile genişlet. Observer görünür olunca yeniden fetch eder. Kod sırasından bağımsız tek init ve tek observer şart. `switchTab` / `switchCockpitSubtab` mevcut pozitif genişlik guard'ları korunur.

RED/GREEN testi `cockpit hidden initialization` adıyla gerçek `initChart` fonksiyonunu `ui/index.html` içinden `// Initialize Chart` ile `function logEvent` arasından VM'e yükler: fake container width=0 → create sayısı 0; width=740 → initChart → 1; initChart tekrar → hâlâ 1. Eski kodda ilk assert FAIL. Task 8'in fakeChart pattern'i ve gerçek `isTwoDecSymbol` sonucu sabit false ile yeterli. Otomatik bir API çağrısını test double ile say; gerçek backend yok. GREEN → **1 pass**; `node` syntax kapısı ve full UI sözleşme testleri zorunlu.

**9b — Lab:** `ui/bt.js` IIFE'de `const st = ...;` tanımından sonra değil, `$` yardımcı tanımından sonra tek tek bağla:
```javascript
  const equityElement = $('btlab-equity');
  const replayElement = $('btlab-replay-chart');
  if (equityElement) ViewRuntime.observeWidth(equityElement, width => {
    if (st.eqChart) st.eqChart.applyOptions({ width });
  });
  if (replayElement) ViewRuntime.observeWidth(replayElement, width => {
    if (st.rpChart) st.rpChart.applyOptions({ width });
  });
```
Yeni grafik oluşturulurken `width: el.clientWidth > 0 ? el.clientWidth : 1` ekle (equity/replay iki yerde); 1 px yalnız gizli hazırlık için, görünürlük observer'ı gerçek boyutu uygular. Chart'ın eski `.remove()` temizliği korunur; her render'da yeni observer yaratılmaz. `.fitContent()` sadece veri seçimi sırasında kalsın, resize sırasında çağırma; kullanıcının zoom/pan'ini bozma.

RED testi `lab container resize` adıyla gerçek `ui/bt.js`'i VM'de yükle; `btLabShowRun(41)` için `/runs/41`, `/equity`, `/trades` GET'lerini sabit minimal fixture ile besle; fake createChart chart width kaydını tutar; ilgili ResizeObserver callback'i 1126→340 geçişinde çağrılır ve son `applyOptions.width===340` doğrulanır. Bu görevde Lab verisi/replay seviyeleri değiştirilmez. Entegrasyon CDP gate Task 10'daki tam tarayıcı ölçümüdür. Eski kod FAIL, yeni PASS olmalı.

**9c — Kart anahtarı:** `ui/signals/signals_sidebar.js` içinde `itemKey` fonksiyonunu aşağıdakiyle değiştir:
```javascript
  function itemKey(it) {
    if (!it) return '';
    if (it.kind === 'bt_trade') return `bt:${it.runId ?? it.run_id}:${it.tradeId ?? it.trade_id}`;
    if (it.kind === 'open_order') return `trade:${it.tradeId ?? it.trade_id}`;
    if (it.kind === 'live_radar') return `radar:${it.symbol}`;
    return `sig:${it.signalId ?? it.signal_id}`;
  }
```
Test tam bloğu:
```javascript
test('sidebar selection keys match state and feed rows', () => {
  const e=environment(); e.load('ui/signals/signals_state.js');
  e.load('ui/signals/signals_sidebar.js');
  const key=e.ctx.SignalsSidebar.itemKey;
  assert.equal(key({kind:'history_signal',signalId:1621}),key({kind:'history_signal',signal_id:1621}));
  assert.equal(key({kind:'open_order',tradeId:117}),key({kind:'open_order',trade_id:117}));
});
```
RED selector `sidebar selection keys` **1 fail**; GREEN **1 pass**.

Her alt görevden sonra ilgili Node selector, `node --check` ve `pytest tests/test_ui_sidebar.py tests/test_ui_bt.py tests/test_ui_signals_page.py -q` yeşil olmadan ilerleme. Üç ayrı commit, yollar yalnız değişen dosya + test dosyası: `fix(ui): avoid hidden cockpit initialization`, `fix(ui): resize lab charts with their containers`, `fix(ui): normalize signal selection keys`.

### Task 10 — Otomatik etkileşim ve koruma kapıları

**Create:** `scripts/verify_chart_stability.py` (yalnız uygulama izninden sonra). Bu dosya geliştirme sırasında localhost'a GET yapar; page `fetch` içindeki bütün POST/PUT/DELETE isteklerini tarayıcı belleğinde engeller. Yeni strateji koşusu, emir, ayar değişikliği veya fiyat sembol POST'u çalıştırmaz. Gerçek veride test edilecek sinyalleri `/feed`'den keşfeder; sabit canlı ID'lere dayanmaz. Yeterli fikstür/veri yoksa test SKIP'i başarı sayılmaz: izole HTTP fikstürlü tarayıcı testine geç veya deploy'u beklet.

Bu tur çalıştırılmamış **tam referans CDP koşucusu**:
```python
import asyncio
import base64
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import urllib.request

import websockets

ROOT = Path(__file__).resolve().parents[1]
OUT = Path('/opt/data/cache/scratch/chart_stability_proof')


async def main():
    OUT.mkdir(parents=True, exist_ok=True)
    profile = tempfile.mkdtemp(prefix='chart_proof_', dir='/opt/data/cache/scratch')
    process = subprocess.Popen([
        '/opt/data/bin/chromium', '--headless=new', '--no-sandbox', '--disable-gpu',
        '--disable-dev-shm-usage', '--no-first-run', '--remote-debugging-port=0',
        f'--user-data-dir={profile}', 'about:blank',
    ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        port_file = Path(profile) / 'DevToolsActivePort'
        for _ in range(100):
            if port_file.exists():
                break
            await asyncio.sleep(.1)
        port = int(port_file.read_text().splitlines()[0])
        with urllib.request.urlopen(f'http://127.0.0.1:{port}/json/list', timeout=5) as r:
            tabs = json.load(r)
        url = next(t['webSocketDebuggerUrl'] for t in tabs if t['type'] == 'page')
        async with websockets.connect(url, max_size=32 * 1024 * 1024) as ws:
            pending, events = {}, []
            counter = 0

            async def receive():
                async for raw in ws:
                    message = json.loads(raw)
                    if 'id' in message:
                        future = pending.pop(message['id'], None)
                        if future and not future.done():
                            future.set_result(message)
                    elif message.get('method') == 'Runtime.exceptionThrown':
                        events.append(message)

            reader = asyncio.create_task(receive())

            async def send(method, params=None):
                nonlocal counter
                counter += 1
                future = asyncio.get_running_loop().create_future()
                pending[counter] = future
                await ws.send(json.dumps({'id': counter, 'method': method, 'params': params or {}}))
                answer = await asyncio.wait_for(future, 30)
                assert 'error' not in answer, answer
                return answer.get('result', {})

            async def evaluate(expression):
                result = await send('Runtime.evaluate', {
                    'expression': expression, 'returnByValue': True, 'awaitPromise': True,
                })
                assert 'exceptionDetails' not in result, result
                return result.get('result', {}).get('value')

            async def wait(expression):
                for _ in range(150):
                    if await evaluate(expression):
                        return
                    await asyncio.sleep(.1)
                raise AssertionError(f'timeout: {expression}')

            for domain in ('Page', 'Runtime'):
                await send(domain + '.enable')
            await send('Page.addScriptToEvaluateOnNewDocument', {'source': '''
              window.proofErrors=[]; window.proofPosts=[];
              window.addEventListener('unhandledrejection', e=>proofErrors.push(String(e.reason)));
              const original=window.fetch;
              window.proofDelay='';
              window.fetch=async (url,opts={})=>{
                const method=String(opts.method||'GET').toUpperCase();
                if(!['GET','HEAD'].includes(method)){
                  proofPosts.push({url:String(url),method}); throw new Error('proof rejects mutation');
                }
                const response=await original(url,opts);
                if(window.proofDelay && String(url).includes(window.proofDelay))
                  await new Promise(resolve=>setTimeout(resolve,1500));
                return response;
              };
            '''})
            await send('Emulation.setDeviceMetricsOverride', {
                'width': 1440, 'height': 1000, 'deviceScaleFactor': 1, 'mobile': False,
            })
            await send('Page.navigate', {'url': 'http://127.0.0.1:8000/'})
            await wait('Boolean(window.SignalsPage)')
            await evaluate("switchTab('signals')")
            await wait('Boolean(SignalsState.detail && SignalsState.feed)')
            ids = await evaluate('''SignalsState.feed.history_signals.slice(0,2)
              .map(s=>({id:s.signal_id,symbol:s.symbol}))''')
            assert len(ids) == 2, 'requires two real history records'
            first, second = ids
            await evaluate("SignalsState.detailCache.clear();SignalsPage.setSidebarTab('history')")
            await asyncio.sleep(.3)
            await evaluate(f"proofDelay='/signal/{first['id']}?';SignalsPage.selectSignal({first['id']},{json.dumps(first['symbol'])})")
            await asyncio.sleep(.1)
            await evaluate(f"SignalsPage.selectSignal({second['id']},{json.dumps(second['symbol'])})")
            await asyncio.sleep(2.5)
            assert await evaluate('SignalsState.detail.signal.id') == second['id']
            await evaluate("proofDelay='/trades?';SignalsPage.setSidebarTab('backtest')")
            await asyncio.sleep(.2)
            await evaluate("SignalsPage.setSidebarTab('live')")
            await asyncio.sleep(3)
            assert await evaluate("SignalsState.selected.kind !== 'bt_trade'")
            await evaluate("proofDelay='';switchTab('btlab');btLabShowRun(41)")
            await wait("Boolean(document.querySelector('#btlab-equity table'))")
            # Run 41 is a display-only known audit sample, not a new experiment.
            for width, height in ((1440,1000),(390,844)):
                await send('Emulation.setDeviceMetricsOverride', {
                    'width': width, 'height': height, 'deviceScaleFactor': 1, 'mobile': width < 500,
                })
                await asyncio.sleep(.3)
                dimensions = await evaluate('''(()=>{const e=document.getElementById('btlab-equity');
                  return {container:e.clientWidth,chart:e.querySelector('table').getBoundingClientRect().width};})()''')
                assert abs(dimensions['container'] - dimensions['chart']) <= 2, dimensions
                await evaluate("switchTab('signals');SignalsPage.setSidebarTab('history')")
                await asyncio.sleep(.4)
                await evaluate("document.getElementById('sig-chart-container').scrollIntoView({block:'center'})")
                screenshot = await send('Page.captureScreenshot', {'format':'png'})
                (OUT / f'signals_{width}.png').write_bytes(base64.b64decode(screenshot['data']))
                await evaluate("switchTab('btlab')")
            assert not events, events
            assert not await evaluate('proofErrors'), await evaluate('proofErrors')
            assert not await evaluate('proofPosts'), await evaluate('proofPosts')
            print('PASS: stale detail, cross-tab selection, desktop/mobile chart widths; no JS errors or mutation attempts')
            reader.cancel()
    finally:
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
        shutil.rmtree(profile, ignore_errors=True)


if __name__ == '__main__':
    asyncio.run(main())
```

**Koşucu adaptasyonu:** `btLabShowRun(41)` mevcut incelemede doğrulanmış, yalnız görüntüleme çağrısıdır. Uygulama sırasında katalogda bu run yoksa en yeni kilitsiz run ID'sini `SignalsState.bt.runs` üzerinden keşfet; holdout açma. HTTP cevap gecikmesi wrapper'ının AbortSignal nedeniyle `AbortError` üretmesi başarı davranışıdır; uygulama catch'i bunu yutmalı. Koşucuya yeni kurulum veya başsız test servisi eklemeden önce izin al.

**Önemli:** yukarıdaki CDP testinde Task 4 geçişi, gerçek ağ hızına bağlı olarak trade isteği başlamadan sekme değiştirebilir. Deterministik ana kanıt Node deferred testidir; CDP'yi güçlendirmek için browser wrapper'da `/trades?` isteğinin başladığına boolean koyup `wait` ile bunu bekle, sonra Canlı'ya geç. Aşağıdaki küçük farkı uygulayıcı koşucuya eklemelidir:
```javascript
// init script içinde original fetch'ten önce:
if (String(url).includes('/trades?')) window.proofTradesStarted = true;
```
Python akışında `proofDelay='/trades?'` ayarından önce `proofTradesStarted=false` yap; `.2 sn sleep` yerine `await wait('window.proofTradesStarted === true')` kullan. Sinyaller ilk geçişi sonrası ilk iki ID'nin detayı geldiğini `detail.signal.id` ile bekle; sabit süreyle geçmiş seçimi yarışını maskeleme.

### Task 11 — Sözdizimi, tüm ürün regresyonları ve kapsam diff'i

Yeni kod testi eklemeden doğrulama görevidir. Her komut exit 0 olmalı; test hatasını xfail/skip veya assertion silerek geçme.
```bash
TZ=UTC node --test tests/ui_chart_stability.test.cjs
node --check ui/view_runtime.js
node --check ui/signals/signals_page.js
node --check ui/signals/signals_bt_panel.js
node --check ui/signals/signals_chart.js
node --check ui/signals/signals_sidebar.js
node --check ui/cockpit_analytics.js
node --check ui/bt.js
node -e 'const fs=require("node:fs"),vm=require("node:vm"); const h=fs.readFileSync("ui/index.html","utf8");let n=0;for(const m of h.matchAll(/<script\b([^>]*)>([\s\S]*?)<\/script>/gi)){if(!/\bsrc\s*=/.test(m[1])){new vm.Script(m[2]);n++;}}console.log("inline syntax OK:",n);'
env -u PYTHONHOME PYTHONPATH=. .venv/bin/pytest tests/ -q
env -u PYTHONHOME PYTHONPATH=. .venv/bin/python scripts/verify_chart_stability.py
git diff --check
git diff -- src config requirements.txt
git status --short
```
Beklenen: Node **0 fail**, inline syntax OK, full pytest **bütün eski 606 test + yeni testler PASS**, son sayı gerçek çıktıyla kaydedilir; CDP **PASS**; `src/config/requirements` diff'i boş. Önceden gelen iki warning baseline'dır; yeni warning ayrıca incelenir.

Özellikle korunacak test kümeleri (full suite bunları içerir):
```bash
env -u PYTHONHOME PYTHONPATH=. .venv/bin/pytest tests/test_isolation.py tests/test_pnl_and_positions.py tests/test_lot_and_atr_sl.py tests/test_exit_rules.py tests/test_fast_tick_and_cache.py tests/test_breaker_open_risk.py tests/test_breaker_recheck.py tests/test_cooldown.py tests/test_sweep_integration.py tests/core/test_characterization.py tests/test_ui_sidebar.py tests/test_ui_strategy_accordion.py tests/test_ui_settings_accordion.py tests/test_ui_bt.py tests/test_signals_view.py tests/test_signals_bt_view.py -q
```

**Elle değil, ölçülebilir acceptance matrisi:**

| Senaryo | Ölçüm / zorunlu sonuç |
|---|---|
| Sayfa yüklenirken hızlı sekme geçişi | Görünmeyen Kokpit için sıfır genişlikte create yok; geri dönünce tek chart ve mumlar var |
| Geç gelen dolu/boş/hatalı detay | Son seçilen ID = detail ID = başlık ID/UID; önceki cevap çizim/notice değiştiremez |
| Canlı → Geçmiş → BT → Canlı | Son sekme ile seçimin `kind`ı tutarlı; geç BT listesi/autoSelect yok |
| Aynı filtreye A→B→A | Generation kontrolü sayesinde ilk A da eski sayılır; yalnız son A uygulanır |
| H4→M15, aynı sembol | Son setData mum aralığı 900 sn; H4 cevap 14.400 sn ile ezemez |
| Görünür→gizli→görünür, aynı genişlik | Sıfır ölçümü last width'i sıfırlar; tekrar görünürlük resize/render tetikler |
| Container-only 790→424 / 1126→340 | Chart table width farkı ≤2 px; pencere resize şart değil |
| Seçili gerçek boş arşiv | Mumlar temiz, gerekçe görünür; başka feed'e gizli fallback yok |
| API hatası / abort | Eski hata yeniyi örtemez; yeni HTTP hatası görünür, promise rejection yok |
| TP2 ve katmanlar | BT'de TP2 çizgisi/chip/legend yok; geçmiş/canlı sözleşmesi korunur |
| Zoom/pan + boyut değişimi | Resize sonrası fitContent çağrılmaz, kullanıcının aralığı korunur |
| İşlemler/Strateji/Ayarlar/Bilgi Bankası | ID/input/handler korunur, JS exception 0; emir/ayar mutation çağrısı yapılmaz |
| Gözlemci/istek sayısı | Her grafik container'ı için tek observer, yeni timer yok; Canlı açılışında BT katalog GET=0; eşzamanlı katalog GET=1 |

**Görsel gate:** `signals_1440.png` ve `signals_390.png` gerçek Chromium screenshot'larını `vision_analyze` ile gör. DOM ölçüsü doğru diye etiketlerin kırpılmasını geçerli sayma. Mobilde grafiğin aşağıda oluşu R1b onayı olmadan global sidebar'ı taşıma sebebi değildir.

### Task 12 — Vault senkronizasyonu ve R1 teslimi

Bu görev **yalnız uygulama onayından sonra**, kod ve testler yeşilken:
- Yeni atomik not: `vault/04_Gelisme_ve_Hafiza/Grafik_Kararliligi_ve_Istek_Yarislari_2026-12-05.md`: eski/yeni mekanizma, RED/GREEN seçicileri, CDP ölçümleri, kapsam dışı backend riskleri.
- `vault/04_Gelisme_ve_Hafiza/Uygulama_Fazi_ve_Test_Raporu.md`: gerçek full-suite sayısı ve Node/CDP testlerinin ayrı sayımı; 606'ya tahmini sayı ekleme. Node testleri pytest wrapper içinde tek pytest testi sayılır; iki sayımı karıştırma.
- `vault/00_Index.md`: yeni nota wikilink; başka oturumun satırlarını değiştirme.
- `vault/01_Mimari/Sistem_Mimarisi.md`: yalnız UI kararlılık alt bölümü; eski strateji/mimari iddialarını bu göreve yayıp düzenleme.
- Bu planın başına revizyon/uygulama tablosu: her görevin gerçek RED, GREEN, commit veya `uncommitted`, CDP sonucu.
- Commit yetkisi varsa dokümanları yalnız bu yollarla ayrı commit et. Bu plan turunda vault dosyası değiştirilmez.

## 4. Ayrı onay bekleyen sonraki paketler

### R1b — Sinyaller'e özgü mobil grafik erişimi

Önerilen düşük riskli yaklaşım: `sig-detail-header` içine yalnız görünür mobilde bir `Grafiğe Git ↓` butonu; tıklayınca `sig-chart-container.scrollIntoView({block:'start',behavior:'smooth'})`. Mevcut global sidebar/menü yerleşimi değişmez; otomatik her WS mesajında scroll yok. Kullanıcı otomatik sinyal seçimi sonrası kaydırma isterse bu ayrı UX kararıdır. Bu paketin tam RED/GREEN planı kullanıcı kararı sonrası yazılır; R1'in kabulüne karıştırılmaz.

### R2 — Salt-okunur veri erişimi (bu planla uygulanmaz)

- `src/backtest/registry.py` ve `src/execution/backtest_view_service.py`: koşu listesindeki N+1 yerine tek proje edilmiş SELECT; eski `get_run` varsayılan API'si korunur; `with_trades=True` çağrısından `blocked` okumasını ayırmak için geriye uyumlu parametre veya özel read method. Tablo/sequence migration'ı istek yolundan ayırmak ayrıca tasarlanır.
- `src/execution/signals_view_service.py`: `/feed` görünümlerini ağsız snapshot'tan üretmek; tazelik alanı açıkça gösterilir. **`AutopilotEngine.get_realtime_price` sırasını değiştirerek yapılmaz.** Aynı fiyat fonksiyonu işlem kararlarında da kullanılıyor; bu yüzden UI optimizasyonu için canlı doğruluğu düşürülemez.
- Cache thread güvenliği ve single-flight ölçülür. Önce read-only davranış eşitliği (tüm JSON alanları), sonra performans hedefi konur; test fikstürlü old/new parity olmadan taşıma yapılmaz.
- Kapı: aynı veriyle JSON eşitliği, query/connection sayısı ölçümü, 60 örnekte p50/p95/max ve eşzamanlı yük; sayı uydurma veya sadece tek curl ile hız iddiası yok.

### R3 — İşlem motoru / event-loop / WS izolasyonu (bu planla uygulanmaz)

- `src/api/main.py`, `src/ingestion/live_feed.py`, `src/execution/autopilot_engine.py`, `src/api/websocket_hub.py` için ayrı implementer-grade plan gerekir.
- `_exit_lock` altında ağ I/O'su ve event-loop'ta thread lock bekleme yolu izole edilir; pozisyon yönetiminin tek yazarlı sahipliği tasarlanır. Kör `to_thread` eklemek yeterli değildir; paylaşılan mutable state yarışını artırabilir.
- Bar güncelleme snapshot'ı atomik publish edilmeli; symbol+generation bağı doğrulanmalı; eski cache'i önce clear edip canlı okuyucuyu boş bırakmamalı.
- Tarama, bar hesabı, SL/TP güvenlik ağı bağımsız görevler; duplicate order/close önleyici mevcut kapılar korunur.
- WS per-client sınırlı kuyruk + timeout; quote coalescing yalnız görüntü tick'lerine uygulanır. Sinyal/pozisyon/audit olayları kayıpsızlık ve resync semantiği tasarlanmadan drop edilmez.
- Uvicorn workers sayısı artırılmaz: engine ownership, RAM cache ve WS bağlantıları süreç yerelidir. Redis/Kafka/Postgres/React ekleme yok; ölçüm ve ayrı onay olmadan yeni altyapı yok.
- Kabul: taklit yavaş REST/socket altında event-loop lag, SL/TP gecikmesi ve duplicate kapanış testleri; eski/yeni aynı journal replay çıktısı; piyasa açık soak testi. Bunlar olmadan genel istikrar sorunu tamamen çözüldü denmez.

## 5. Deploy, gözlem ve geri alma

- **Deploy ayrı kullanıcı onayı gerektirir.** R1 sadece statik UI dosyalarıdır; otomatik motor restart'ı yapma. Mevcut FastAPI static mount dosyaları diskten verir; tarayıcı tam yenileme ile paket doğrulanır.
- Ortak `view_runtime.js` tüm kullananlardan önce yüklenmeli. Kısmi yükleme/cached eski-yeni dosya karışması kontrol edilir. Tek yayın paketi/hard reload tercih edilir; testlerin pinlediği mevcut signals script src yollarını sessizce query string ile değiştirme.
- Yayın öncesi `git diff --name-only`, full suite, Node syntax, desktop/mobil CDP ve ekran görüntüleri kaydedilir. Settings/token içeriği veya DB dökümü loglanmaz.
- Önce tek test tarayıcısında yeni bundle; ardından kullanıcının tarayıcısında zorunlu tam yenileme. İşlem kontrol butonlarına deneme amacıyla basılmaz. Piyasa kapalıysa canlı tick/SLTP soak doğrulanmadı diye açık yazılır.
- **Rollback tetikleri:** JS exception/unhandled rejection, boş-olmayan seçime boş seri, yanlış ID/TF, observer loop hatası, HTTP istek sayısında belirgin artış, PnL/pozisyon/ayar UI sözleşmesinde değişim.
- Geri alma yalnız R1'in açık commit listesiyle `git revert <R1-commit>` biçiminde, ters sırada ve kullanıcı onayıyla; shared dirty tree'de önce dur. `reset --hard`, `checkout .`, DB restore, çalışan motoru rastgele kill yok. R1'i geri alırken helper ve consumer dosyaları tek paket olarak geri alınır.
- R1 30 dk açık-kapalı sekme/filtre/resize gözlemi ve sonraki piyasa açık oturumda salt-okunur kullanım kontrolü. R1 backend değişmediği için ölçülmemiş motor gecikmesine iyileşti denmez.

## 6. Riskler, tercihler ve açık kararlar

| Karar | Önerilen varsayılan | Gerekçe / kapı |
|---|---|---|
| D1 İlk uygulama kapsamı | Yalnız R1 | Doğrulanan grafik hatalarını motoru değiştirmeden çözer |
| D2 Mobil | R1b sonra, isteğe bağlı buton | Global sidebar sözleşmesini bozmaz; otomatik scroll sürprizi yok |
| D3 Framework / altyapı | Mevcut yapı, yeni bağımlılık yok | Yeniden yazım riski ve RAM yükü yok |
| D4 Commit | Uygulama sırasında açık izinle küçük commitler | Bu plan isteği tek başına commit yetkisi değildir |
| D5 Yayın | Testler sonrası ayrı onay | Diğer oturum/dal ve canlı süreç durumu yeniden keşfedilir |
| D6 Backend | R2/R3 için ayrı ayrıntılı plan/onay | Fiyat doğruluğu ve SL/TP sahipliği yüksek riskli |
| D7 Veri yok / hata | Dürüst boş durum veya görünür hata | Eski veriyi canlı/doğru seçim gibi gösterme; gizli fallback yok |

**Bilinen tradeoff'lar:** Abort tarayıcı cevabını iptal eder, başlamış sync FastAPI handler'ını durdurmayabilir; R2 backend maliyetini ayrıca çözer. Gate aynı URL'nin eski cevabını da reddeder; doğruluk için bilinçli seçimdir. Katalog TTL 60 sn yeni run görünürlüğünü geciktirir. ResizeObserver callback'i RAF ile birleşir; zoom'u resetlemez. R1 global mobil dikey alan sorununu yeniden tasarlamaz. Kesin “hiçbir şey bozulmaz” garantisi verilemez; kapsam, otomatik regresyonlar, insan incelemesi ve dar rollback ile risk sınırlandırılır.

**Başlama koşulu:** R1 kapsamına kullanıcı onayı; Task 0 baseline ve scratch doğrulaması. **Bitiş koşulu:** Tüm R1 acceptance satırları kanıtlanmış, eski suite yeşil, yeni Node/CDP testleri yeşil, sınır dışı dosya değişikliği yok, gerçek test raporu/vault senkron, deploy durumu dürüstçe belirtilmiş.

