# Sinyaller Sayfası → Backtest (Sweep+CHoCH) Görünümü ve Doğruluk Denetimi

> **Plan Rev 1 (model değişimi sonrası yeniden hazırlandı) — 2026-12-06**
> Önceki plan dosyası: `.hermes/plans/2026-12-05_152500-sinyaller-backtest-gorunumu.md` (bu dosya onun yerini alır).

## Goal

`Sinyaller` sayfasına izole bir **`Backtest`** sekmesi ekleyerek `data/backtest.duckdb` içindeki **13 adet `Sweep+CHoCH` koşusunun** kâr/zarar işlemlerini, kendi gerçek `HistData/Dukascopy M1` verisiyle grafikte yeniden çizmek ve her işlem için 5 maddelik deterministik doğruluk denetimi göstermek.

---

## Kullanıcı Tarafından Onaylanmış Kararlar (Bağlayıcı)

| Kod | Karar | Uygulama |
|---|---|---|
| **B1** | *"sadece Sweep + CHoCH testleri yer alsın"* | Yalnızca `spec.kv`/`extra.kv` içindeki `chain_experiment_config.strategy_core == "sweep_reversal"` olan koşular listelenir. Legacy/v2 koşuları (`#1–#24`, `#27–#30`, `#37–#39`) listede **yok**. |
| **B2** | *"kilitli dönem rozeti ile görünsün"* | `unlock_holdout=True` veya `spec.end > "2026-08-01"` olan koşular (`#40, #43, #44`) **`🔒 Kilitli Dönem`** rozetiyle gösterilir. |
| **B3** | *"B3 lere yer verme"* | `bt_blocked` kayıtları (yön/SL/TP içermez, %88,2'si `ZONE_USED` tekrarı) **hiçbir uçta ve listede döndürülmez**. |
| **TP2** | *"TP2 yi gizle, kalsın"* | Backtest detayı `has_tp2: false` ve `levels.tp2: null` döner. Frontend `TP2` çizgisini, katman butonunu, legend'ı ve seviye kutusunu gizler. Canlı/geçmiş akışta `TP2` **aynen korunur** (kod silinmez). |

### Sıfır Fallback Kuralı (Kullanıcı — Verbatim)

> *"Sistem tam doğrulukla çalışsın, geçici yada fallback istemiyorum, yerine birşey kullan mantığınıda kabul etmiyorum. Backtest gerçek ve tutarlı, olması gereken değerler ile görmek istiyorum."*

Uygulamaya çevrilmiş hâli:

1. **Veri kaynağı tekliği:** Backtest mumları **yalnızca** `src/backtest/loader.py::load_mid()` (HistData BID + Dukascopy ASK → mid) üzerinden gelir. Biquote (canlı/arşiv) **asla** karıştırılmaz.
2. **Eksik veri gizlenmez:** M1 verisi yoksa başka kaynak konmaz; `has_candles=false` + `candle_source="backtest_m1_missing"` ile açık uyarı döner.
3. **Koşuya özgü parametre:** `r_min_atr` / `r_max_atr` / `entry_mode` her koşunun kendi `chain_experiment_config`'inden okunur. Canlı varsayılanlar (`1.0–4.5 ATR`) **ezberden uygulanmaz** (ör. `#42/#44` → `3.0–5.0 ATR`, `#36` → `retest 1.0–3.0 ATR`, `#41` → `1.0–4.5 ATR`).
4. **M1 çözünürlüğünde ölçüm:** `MFE / MAE / FVG Retest` teşhisleri H1 tahmini değil, gerçek 1 dakikalık barlarla hesaplanır.
5. **Gap/rollover dürüstlüğü:** Pazar açılış boşluğu veya `MAX_QUOTE_AGE_MIN=5` rollover'ı sahte hata olarak gösterilmez; `GAP_FILL` durumu olarak açıkça etiketlenir.

---

## Current Context (Doğrulanmış Gerçekler)

- **Repo:** `/opt/data/Sinyalci_Mumcu`, dal `master`, son commit **`b444bd2`**, `origin/master` ile senkronize.
- **Test tabanı:** `env -u PYTHONHOME PYTHONPATH=. .venv/bin/pytest tests -q --tb=line` → **`603 passed`**.
- **Canlı sunucu:** `uvicorn src.api.main:app` → `127.0.0.1:8000` (`İşlemler` + `Sinyaller` sekmeleri canlıda).
- **Veritabanı:** `data/backtest.duckdb` → `44` koşu; bunlardan **13'ü `Sweep+CHoCH`**:

| Run | Exp/Arm | n | Win Rate | Kilitli? |
|---|---|---|---|---|
| `#44` | `E19/B` | 36 | %38,89 | 🔒 |
| `#43` | `E19/A` | 42 | %38,10 | 🔒 |
| `#42` | `E19/B` | 384 | %37,50 | — |
| `#41` | `E19/A` | 424 | %36,08 | — |
| `#40` | `P3A_WIDER_5M/B` | 42 | %38,10 | 🔒 |
| `#36` | `P3B_SWEEP_5M/B` | 157 | %26,11 | — |
| `#35` | `P3A_WIDER_5M/B` | 424 | %36,08 | — |
| `#34` | `P3A_WIDER_P2_F/B` | 268 | %35,45 | — |
| `#33` | `P3A_P2_F/B` | 80 | %35,00 | — |
| `#32` | `P3A_WIDER_F/B` | 402 | %36,32 | — |
| `#31` | `P3A_SWEEP_F/B` | 114 | %30,70 | — |
| `#26` | `SMOKE_P3B/B` | 5 | %20,00 | — |
| `#25` | `SMOKE_P3A/B` | 5 | %40,00 | — |

- **Önceki oturumda kanıtlanmış doğruluk:** `#44`, `#42`, `#41`, `#36` koşularındaki **1.007 işlemin tamamı** `load_mid()` + `HistoricalMarket` + `sr.evaluate()` ile yeniden kuruldu → `sr.evaluate` eşleşmesi **%100,0**, `structural_sl` birebirliği **%100,0**, `1:2R` oranı **%100,0**, M1 mum teması `999/1.007` doğrudan + `8` kayıt gap/rollover ile tam açıklanabilir.

### Kritik Ortam Değişkenleri (`src/backtest/paths.py`)

| Değişken | Varsayılan | Not |
|---|---|---|
| `SINYALCI_BT_DUCKDB` | `data/backtest.duckdb` | **Dikkat:** `SINYALCI_BACKTEST_DB` **değil**. Testlerde bunu `monkeypatch` et. |
| `SINYALCI_MARKET_DIR` | `data/market` | M1 parquet deposu. |

---

## Architecture / Proposed Approach

Mevcut çalışan motorlara (`src/backtest/runner.py`, `market.py`, `src/api/bt_routes.py`, `ui/bt.js`, `src/smc/sweep_reversal.py`, `src/execution/signals_view_service.py`) **tek satır dokunulmaz**. Yeni mantık izole `src/execution/backtest_view_service.py` + `ui/signals/signals_bt_panel.js` dosyalarına yazılır; uçlar mevcut `src/api/signals_routes.py` altında `/api/v1/signals-view/bt/...` olarak açılır.

---

## Hazır Kod Varlıkları (Kopyala-Yapıştır)

Bu planın tüm kodu `.hermes/plans/assets_2026-12-06_bt/` altında **tam ve çalışır** hâlde hazırdır. Implementer bu dosyaları doğrudan kopyalar:

| Varlık dosyası | Hedef konum | Satır |
|---|---|---|
| `assets_2026-12-06_bt/backtest_view_service.py` | `src/execution/backtest_view_service.py` | ~568 |
| `assets_2026-12-06_bt/signals_bt_panel.js` | `ui/signals/signals_bt_panel.js` | ~262 |
| `assets_2026-12-06_bt/test_signals_bt_view.py` | `tests/test_signals_bt_view.py` | ~215 |

---

## Step-by-Step Tasks

### Task 1 — RED: Test dosyasını yerleştir ve kırmızı olduğunu doğrula

```bash
cd /opt/data/Sinyalci_Mumcu
cp .hermes/plans/assets_2026-12-06_bt/test_signals_bt_view.py tests/test_signals_bt_view.py
env -u PYTHONHOME PYTHONPATH=. .venv/bin/pytest tests/test_signals_bt_view.py -q --tb=line
```

**Beklenen çıktı:** `3 errors` — her biri `ImportError` / `ModuleNotFoundError: src.execution.backtest_view_service`.
Eğer `3 passed` görürsen dur: dosya zaten uygulanmış demektir.

---

### Task 2 — GREEN: Servisi ve API uçlarını ekle

**2a.** Servisi kopyala:

```bash
cp .hermes/plans/assets_2026-12-06_bt/backtest_view_service.py src/execution/backtest_view_service.py
```

**2b.** `src/api/signals_routes.py` dosyasının **2–4. satırlarındaki** import bloğunu bul:

```python
from fastapi import APIRouter, HTTPException, Query

from src.execution import signals_view_service as svc
```

Şununla değiştir:

```python
from fastapi import APIRouter, HTTPException, Query

from src.execution import backtest_view_service as bt_svc
from src.execution import signals_view_service as svc
```

**2c.** Aynı dosyanın **sonuna** (mevcut `get_live_symbol_chart_detail` fonksiyonundan sonra, dosya sonu) şunu ekle:

```python


def _bt_registry():
    """Backtest kayıt defterini istek başına açar (DuckDB bağlantısı paylaşılmaz)."""
    from src.backtest.registry import Registry
    return Registry()


@signals_router.get("/bt/runs")
def get_bt_sweep_runs():
    """B1 + B2: Sadece Sweep+CHoCH koşuları, kilitli dönem rozetiyle."""
    return bt_svc.list_sweep_backtest_runs(_bt_registry())


@signals_router.get("/bt/runs/{run_id}/trades")
def get_bt_sweep_run_trades(
    run_id: int,
    outcome: str = Query("all", pattern="^(all|win|loss|open)$"),
    symbol: str = Query("ALL"),
    sort_by: str = Query("newest", pattern="^(newest|oldest|best_r|worst_r)$"),
    offset: int = Query(0, ge=0),
    limit: int = Query(80, ge=1, le=200),
):
    """B3: Yalnızca gerçekleşen işlemler; engellenen adaylar döndürülmez."""
    try:
        res = bt_svc.get_backtest_run_trades(
            _bt_registry(), run_id,
            outcome=outcome, symbol=symbol, sort_by=sort_by, offset=offset, limit=limit,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    if res is None:
        raise HTTPException(status_code=404, detail=f"Koşu #{run_id} bulunamadı.")
    return res


@signals_router.get("/bt/runs/{run_id}/trades/{trade_id}")
def get_bt_sweep_trade_detail(run_id: int, trade_id: int, tf: str = Query("H1")):
    """Tek işlemin M1 grafiği, geometrisi ve 5 maddelik doğruluk denetimi."""
    try:
        res = bt_svc.build_backtest_trade_detail(_bt_registry(), run_id, trade_id, tf=tf)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    if res is None:
        raise HTTPException(status_code=404, detail=f"Koşu #{run_id} / İşlem #{trade_id} bulunamadı.")
    return res
```

**2d.** Doğrula ve commit et:

```bash
env -u PYTHONHOME PYTHONPATH=. .venv/bin/pytest tests/test_signals_bt_view.py -v
```

**Beklenen çıktı:** `3 passed`

```bash
git add src/execution/backtest_view_service.py src/api/signals_routes.py tests/test_signals_bt_view.py
git commit -m "feat(signals,bt): add zero-fallback Sweep+CHoCH backtest view and M1 truth audit API"
```

---

### Task 3 — RED: UI sözleşme testini genişlet

**3a.** `tests/test_ui_signals_page.py` içindeki `SIGNAL_MODULES` listesine `signals_bt_panel.js` ekle (`signals_sidebar.js` ile `signals_chart.js` arasına):

```python
SIGNAL_MODULES = [
    "signals_state.js",
    "signals_chart_overlays.js",
    "signals_sidebar.js",
    "signals_bt_panel.js",
    "signals_chart.js",
    "signals_inspector.js",
    "signals_page.js",
]
```

**3b.** Aynı dosyadaki `elem_id` döngüsünde `"sig-tab-history",` satırından sonra yeni DOM kimliklerini ekle:

```python
        "sig-tab-history",
        "sig-tab-bt",
        "sig-bt-controls",
        "sig-bt-run-select",
        "sig-bt-outcome-filter",
        "sig-bt-sort",
        "sig-bt-run-summary",
        "sig-sym-filter",
```

**3c.** Kırmızı olduğunu doğrula:

```bash
env -u PYTHONHOME PYTHONPATH=. .venv/bin/pytest tests/test_ui_signals_page.py -q --tb=line
```

**Beklenen çıktı:** `2 failed` (biri eksik modül, biri eksik DOM kimlikleri).

---

### Task 4 — GREEN: Frontend panelini ve yamaları uygula

**4a.** Paneli kopyala:

```bash
cp .hermes/plans/assets_2026-12-06_bt/signals_bt_panel.js ui/signals/signals_bt_panel.js
```

**4b.** `ui/signals/signals_state.js` — `73–78`. satırlardaki blok:

```javascript
  window.SignalsState = {
    sidebarTab: 'live',        // 'live' | 'history'
    filterMode: 'meaningful',  // 'meaningful' | 'smc' | 'all'
    symbolFilter: 'ALL',
    tf: 'H1',
    selected: null,            // { kind: 'open_order'|'active_signal'|'history_signal'|'live_radar', signalId, tradeId, symbol }
```

Şununla değiştir:

```javascript
  window.SignalsState = {
    sidebarTab: 'live',        // 'live' | 'history' | 'backtest'
    filterMode: 'meaningful',  // 'meaningful' | 'smc' | 'all'
    symbolFilter: 'ALL',
    tf: 'H1',
    bt: {
      runs: [],
      runId: null,
      outcome: 'all',          // 'all' | 'win' | 'loss' | 'open'
      sortBy: 'newest',        // 'newest' | 'oldest' | 'best_r' | 'worst_r'
      offset: 0,
      limit: 80,
      feed: null,
    },
    selected: null,            // { kind: 'open_order'|'active_signal'|'history_signal'|'live_radar'|'bt_trade', ... }
```

**4c.** `ui/signals/signals_sidebar.js` — `5–10`. satırlardaki `itemKey`:

```javascript
  function itemKey(it) {
    if (!it) return '';
    if (it.kind === 'open_order') return `trade:${it.trade_id}`;
```

Şununla değiştir:

```javascript
  function itemKey(it) {
    if (!it) return '';
    if (it.kind === 'bt_trade') return `bt:${it.runId ?? it.run_id}:${it.tradeId ?? it.trade_id}`;
    if (it.kind === 'open_order') return `trade:${it.trade_id}`;
```

**4d.** `ui/signals/signals_sidebar.js` — `160–173`. satırlardaki sekme render bloğu:

```javascript
    const tabLive = document.getElementById('sig-tab-live');
    const tabHist = document.getElementById('sig-tab-history');
    const histBar = document.getElementById('sig-hist-filter-row');
    if (tabLive) {
      tabLive.className = st.sidebarTab === 'live'
        ? 'flex-1 py-1.5 rounded text-xs font-bold bg-blue-600 text-white transition'
        : 'flex-1 py-1.5 rounded text-xs font-semibold text-gray-400 hover:text-white transition';
    }
    if (tabHist) {
      tabHist.className = st.sidebarTab === 'history'
        ? 'flex-1 py-1.5 rounded text-xs font-bold bg-blue-600 text-white transition'
        : 'flex-1 py-1.5 rounded text-xs font-semibold text-gray-400 hover:text-white transition';
    }
    if (histBar) histBar.classList.toggle('hidden', st.sidebarTab !== 'history');
```

Şununla değiştir:

```javascript
    const tabLive = document.getElementById('sig-tab-live');
    const tabHist = document.getElementById('sig-tab-history');
    const tabBt = document.getElementById('sig-tab-bt');
    const histBar = document.getElementById('sig-hist-filter-row');
    const btControls = document.getElementById('sig-bt-controls');
    const activeCls = 'flex-1 py-1.5 rounded text-xs font-bold bg-blue-600 text-white transition';
    const idleCls = 'flex-1 py-1.5 rounded text-xs font-semibold text-gray-400 hover:text-white transition';
    if (tabLive) tabLive.className = st.sidebarTab === 'live' ? activeCls : idleCls;
    if (tabHist) tabHist.className = st.sidebarTab === 'history' ? activeCls : idleCls;
    if (tabBt) tabBt.className = st.sidebarTab === 'backtest' ? activeCls : idleCls;
    if (histBar) histBar.classList.toggle('hidden', st.sidebarTab !== 'history');
    if (btControls) btControls.classList.toggle('hidden', st.sidebarTab !== 'backtest');

    if (st.sidebarTab === 'backtest') {
      if (window.SignalsBtPanel) window.SignalsBtPanel.renderSidebarList();
      return;
    }
```

**4e.** `ui/signals/signals_chart.js` — **iki** TP2 koşulunu `has_tp2` ile kapat.

`80`. satır:

```javascript
            if (ly.tp2 && lv.tp2 != null) pts.push(Number(lv.tp2));
```
→
```javascript
            if (activeDetail.has_tp2 !== false && ly.tp2 && lv.tp2 != null) pts.push(Number(lv.tp2));
```

`318`. satır:

```javascript
      if (layers.tp2 && lv.tp2 != null) {
```
→
```javascript
      if (detail.has_tp2 !== false && layers.tp2 && lv.tp2 != null) {
```

**4f.** `ui/signals/signals_inspector.js` — `117–123`. satırlardaki `levelsGrid`:

```javascript
    const levelsGrid = `
      <div class="grid grid-cols-4 gap-2 bg-dark-950 border border-gray-800 rounded p-2.5 text-center font-num text-[11px]">
        <div><div class="text-[9px] text-gray-500 uppercase">Giriş</div><div class="font-bold text-blue-300">${st.fmtPrice(lv.entry, sym)}</div></div>
        <div><div class="text-[9px] text-gray-500 uppercase">SL (-1R)</div><div class="font-bold text-red-400">${st.fmtPrice(lv.sl, sym)}</div></div>
        <div><div class="text-[9px] text-gray-500 uppercase">TP1 (+2R)</div><div class="font-bold text-emerald-400">${st.fmtPrice(lv.tp1, sym)}</div></div>
        <div><div class="text-[9px] text-gray-500 uppercase">TP2 (+4R)</div><div class="font-bold text-purple-300">${st.fmtPrice(lv.tp2, sym)}</div></div>
      </div>`;
```

Şununla değiştir (TP2 yoksa 3'lü ızgaraya düşer):

```javascript
    const hasTp2 = d.has_tp2 !== false;
    const levelsGrid = `
      <div class="grid ${hasTp2 ? 'grid-cols-4' : 'grid-cols-3'} gap-2 bg-dark-950 border border-gray-800 rounded p-2.5 text-center font-num text-[11px]">
        <div><div class="text-[9px] text-gray-500 uppercase">Giriş</div><div class="font-bold text-blue-300">${st.fmtPrice(lv.entry, sym)}</div></div>
        <div><div class="text-[9px] text-gray-500 uppercase">SL (-1R)</div><div class="font-bold text-red-400">${st.fmtPrice(lv.sl, sym)}</div></div>
        <div><div class="text-[9px] text-gray-500 uppercase">TP1 (+2R)</div><div class="font-bold text-emerald-400">${st.fmtPrice(lv.tp1, sym)}</div></div>
        ${hasTp2 ? `<div><div class="text-[9px] text-gray-500 uppercase">TP2 (+4R)</div><div class="font-bold text-purple-300">${st.fmtPrice(lv.tp2, sym)}</div></div>` : ''}
      </div>`;
```

> **Not:** Bu fonksiyonda detay nesnesinin değişken adı `d`'dir. Eğer farklıysa `d.has_tp2` yerine o adı kullan.

**4g.** `ui/signals/signals_inspector.js` — doğruluk kartını `innerHTML` zincirine ekle. Şu satırı bul:

```javascript
    el.innerHTML = `<div class="space-y-2">${levelsGrid}${liveHtml}${diagGrid}${resultRow}</div>`;
```

Şununla değiştir:

```javascript
    const auditHtml = d.kind === 'bt_trade' && window.SignalsBtPanel
      ? window.SignalsBtPanel.renderAuditHtml(d)
      : '';

    el.innerHTML = `<div class="space-y-2">${levelsGrid}${liveHtml}${diagGrid}${resultRow}${auditHtml}</div>`;
```

**4h.** `ui/signals/signals_inspector.js` — `196–199`. satırlardaki alt başlık bloğu:

```javascript
    if (subEl) {
      const tag = d.kind === 'open_order' ? `Açık Emir #${d.trade?.id}` : (d.kind === 'active_signal' ? `Aktif Sinyal ${d.signal?.signal_uid || ''}` : (d.kind === 'live_radar' ? 'Canlı Strateji İzleme' : `Geçmiş ${d.signal?.signal_uid || ''}`));
      subEl.innerText = `${tag} · ${strat} · ${d.timeframe}`;
    }
```

Şununla değiştir (koşu kimliği + kilit rozeti + TP2 katman butonu/legend gizleme):

```javascript
    if (subEl) {
      let tag;
      if (d.kind === 'bt_trade') {
        const rm = d.run_meta || {};
        tag = `${rm.holdout_locked ? '🔒 ' : ''}BT #${rm.id} ${rm.experiment || ''}/${rm.arm || ''} · ${d.trade?.signal_uid || ('#' + d.trade?.id)}`;
      } else {
        tag = d.kind === 'open_order' ? `Açık Emir #${d.trade?.id}` : (d.kind === 'active_signal' ? `Aktif Sinyal ${d.signal?.signal_uid || ''}` : (d.kind === 'live_radar' ? 'Canlı Strateji İzleme' : `Geçmiş ${d.signal?.signal_uid || ''}`));
      }
      subEl.innerText = `${tag} · ${strat} · ${d.timeframe}`;
    }

    const tp2Btn = document.getElementById('sig-layer-tp2');
    const tp2Legend = document.getElementById('sig-legend-tp2');
    const showTp2 = d.has_tp2 !== false;
    if (tp2Btn) tp2Btn.classList.toggle('hidden', !showTp2);
    if (tp2Legend) tp2Legend.classList.toggle('hidden', !showTp2);
```

**4i.** `ui/signals/signals_inspector.js` — `209`. satırdaki "Kokpit ↗" butonu (backtest işleminde canlı kokpite atlamak anlamsızdır):

```javascript
      btns += `<button type="button" onclick="goToCockpitSymbol('${st.esc(d.symbol)}')" class="px-2.5 py-1 rounded bg-dark-950 hover:bg-gray-800 border border-gray-700 text-blue-300 text-xs">Kokpit ↗</button>`;
```

Şununla değiştir:

```javascript
      if (d.kind === 'bt_trade') {
        btns += `<button type="button" onclick="switchTab('btlab')" class="px-2.5 py-1 rounded bg-dark-950 hover:bg-gray-800 border border-gray-700 text-purple-300 text-xs">Lab ↗</button>`;
      } else {
        btns += `<button type="button" onclick="goToCockpitSymbol('${st.esc(d.symbol)}')" class="px-2.5 py-1 rounded bg-dark-950 hover:bg-gray-800 border border-gray-700 text-blue-300 text-xs">Kokpit ↗</button>`;
      }
```

**4j.** `ui/signals/signals_page.js` — `63–74`. satırlardaki URL seçimi:

```javascript
    let url = '';
    if (sel.kind === 'open_order' && sel.tradeId) {
      url = `/api/v1/signals-view/trade/${sel.tradeId}?tf=${st.tf}`;
    } else if (sel.kind === 'live_radar') {
      url = `/api/v1/signals-view/live/${encodeURIComponent(sel.symbol)}?tf=${st.tf}`;
    } else if (sel.signalId) {
      url = `/api/v1/signals-view/signal/${sel.signalId}?tf=${st.tf}`;
    }
    if (!url) return;

    const cached = !forceRefresh && st.detailCache.get(url);
    const ttlMs = sel.kind === 'history_signal' ? 300000 : 8000;
```

Şununla değiştir (backtest verisi değişmez → 5 dk önbellek):

```javascript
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

    const cached = !forceRefresh && st.detailCache.get(url);
    const ttlMs = (sel.kind === 'history_signal' || sel.kind === 'bt_trade') ? 300000 : 8000;
```

**4k.** `ui/signals/signals_page.js` — `118–132`. satırlardaki sekme/filtre fonksiyonları:

```javascript
  function setSidebarTab(tab) {
    S().sidebarTab = tab === 'history' ? 'history' : 'live';
    window.SignalsSidebar.render();
    pickDefaultItem();
  }

  function setFilterMode(mode) {
    S().filterMode = mode;
    loadFeed(true);
  }

  function setSymbolFilter(sym) {
    S().symbolFilter = sym || 'ALL';
    loadFeed(true);
  }
```

Şununla değiştir:

```javascript
  function selectBtTrade(runId, tradeId, symbol) {
    S().selected = { kind: 'bt_trade', runId: Number(runId), tradeId: Number(tradeId), symbol };
    window.SignalsSidebar.render();
    loadSelectedDetail();
  }

  function setSidebarTab(tab) {
    const allowed = ['live', 'history', 'backtest'];
    S().sidebarTab = allowed.includes(tab) ? tab : 'live';
    window.SignalsSidebar.render();
    if (S().sidebarTab === 'backtest') {
      if (window.SignalsBtPanel) window.SignalsBtPanel.loadRunTrades(true);
      return;
    }
    pickDefaultItem();
  }

  function setFilterMode(mode) {
    S().filterMode = mode;
    loadFeed(true);
  }

  function setSymbolFilter(sym) {
    S().symbolFilter = sym || 'ALL';
    if (S().sidebarTab === 'backtest' && window.SignalsBtPanel) {
      S().bt.offset = 0;
      window.SignalsBtPanel.loadRunTrades(true);
      return;
    }
    loadFeed(true);
  }
```

**4l.** `ui/signals/signals_page.js` — `190–194`. satırlardaki `onTabActivated`:

```javascript
  function onTabActivated() {
    window.SignalsChart.resize();
    loadFeed(!S().selected);
    if (S().selected) loadSelectedDetail(true);
  }
```

Şununla değiştir:

```javascript
  function onTabActivated() {
    window.SignalsChart.resize();
    if (window.SignalsBtPanel) window.SignalsBtPanel.ensureRunsLoaded().catch(() => {});
    if (S().sidebarTab === 'backtest' && window.SignalsBtPanel) {
      window.SignalsBtPanel.loadRunTrades(!S().selected || S().selected.kind !== 'bt_trade');
      if (S().selected && S().selected.kind === 'bt_trade') loadSelectedDetail(true);
      return;
    }
    loadFeed(!S().selected);
    if (S().selected) loadSelectedDetail(true);
  }
```

**4m.** `ui/signals/signals_page.js` — `236`. satırdaki dışa aktarım listesi:

```javascript
    selectRadar,
    setSidebarTab,
```
→
```javascript
    selectRadar,
    selectBtTrade,
    setSidebarTab,
```

---

### Task 5 — HTML kabuğu: sekme, kontroller ve script yüklemesi

**5a.** `ui/index.html` — `1321–1328`. satırlardaki sekme bloğu:

```html
        <div class="flex items-center gap-1 bg-dark-950 border border-gray-800 rounded p-1">
          <button id="sig-tab-live" type="button" onclick="SignalsPage.setSidebarTab('live')" class="flex-1 py-1.5 rounded text-xs font-bold bg-blue-600 text-white transition">
            Canlı (<span id="sig-live-count">0</span>)
          </button>
          <button id="sig-tab-history" type="button" onclick="SignalsPage.setSidebarTab('history')" class="flex-1 py-1.5 rounded text-xs font-semibold text-gray-400 hover:text-white transition">
            Geçmiş (<span id="sig-history-count">0</span>)
          </button>
        </div>
```

Şununla değiştir:

```html
        <div class="flex items-center gap-1 bg-dark-950 border border-gray-800 rounded p-1">
          <button id="sig-tab-live" type="button" onclick="SignalsPage.setSidebarTab('live')" class="flex-1 py-1.5 rounded text-xs font-bold bg-blue-600 text-white transition">
            Canlı (<span id="sig-live-count">0</span>)
          </button>
          <button id="sig-tab-history" type="button" onclick="SignalsPage.setSidebarTab('history')" class="flex-1 py-1.5 rounded text-xs font-semibold text-gray-400 hover:text-white transition">
            Geçmiş (<span id="sig-history-count">0</span>)
          </button>
          <button id="sig-tab-bt" type="button" onclick="SignalsPage.setSidebarTab('backtest')" class="flex-1 py-1.5 rounded text-xs font-semibold text-gray-400 hover:text-white transition">
            Backtest (<span id="sig-bt-count">0</span>)
          </button>
        </div>

        <div id="sig-bt-controls" class="hidden space-y-1.5 text-[11px]">
          <select id="sig-bt-run-select" onchange="SignalsBtPanel.setRun(this.value)" class="w-full bg-dark-950 border border-gray-800 rounded px-2 py-1 text-gray-200 font-num"></select>
          <div class="flex items-center gap-1.5">
            <select id="sig-bt-outcome-filter" onchange="SignalsBtPanel.setOutcome(this.value)" class="flex-1 min-w-0 bg-dark-950 border border-gray-800 rounded px-2 py-1 text-gray-200">
              <option value="all">Tümü</option>
              <option value="win">Kâr (+)</option>
              <option value="loss">Zarar (-)</option>
              <option value="open">Açık</option>
            </select>
            <select id="sig-bt-sort" onchange="SignalsBtPanel.setSort(this.value)" class="flex-1 min-w-0 bg-dark-950 border border-gray-800 rounded px-2 py-1 text-gray-200">
              <option value="newest">En Yeni</option>
              <option value="oldest">En Eski</option>
              <option value="best_r">En Yüksek R</option>
              <option value="worst_r">En Kötü R</option>
            </select>
          </div>
          <div id="sig-bt-run-summary" class="bg-dark-950 border border-gray-800/80 rounded p-2 space-y-1"></div>
        </div>
```

**5b.** `ui/index.html` — `1388`. satırdaki TP2 legend'ına kimlik ver:

```html
            <span class="flex items-center gap-1"><span class="h-2 w-2 rounded-full bg-purple-400"></span> TP2 (+4R)</span>
```
→
```html
            <span id="sig-legend-tp2" class="flex items-center gap-1"><span class="h-2 w-2 rounded-full bg-purple-400"></span> TP2 (+4R)</span>
```

**5c.** `ui/index.html` — `4065`. satırdan sonra script yüklemesini ekle (`signals_sidebar.js` sonrası, `signals_chart.js` öncesi):

```html
  <script src="/static/signals/signals_sidebar.js"></script>
  <script src="/static/signals/signals_bt_panel.js"></script>
  <script src="/static/signals/signals_chart.js"></script>
```

**5d.** Doğrula ve commit et:

```bash
for f in ui/signals/*.js; do node --check "$f" && echo "OK $f"; done
env -u PYTHONHOME PYTHONPATH=. .venv/bin/pytest tests -q --tb=line
```

**Beklenen çıktı:** `7/7 OK` ve **`606 passed`** (`603` mevcut + `3` yeni).

```bash
git add ui/signals/ ui/index.html tests/test_ui_signals_page.py
git commit -m "feat(ui): add modular Backtest (Sweep+CHoCH) tab with truth audit to Sinyaller page"
```

---

### Task 6 — Gerçek veritabanı üzerinde duman testi (kritik)

```bash
cd /opt/data/Sinyalci_Mumcu
cp data/backtest.duckdb /opt/data/cache/scratch/bt_probe.duckdb
env -u PYTHONHOME PYTHONPATH=. \
  SINYALCI_BT_DUCKDB=/opt/data/cache/scratch/bt_probe.duckdb \
  .venv/bin/python -c "
from src.backtest.registry import Registry
from src.execution import backtest_view_service as bvs
reg = Registry()
runs = bvs.list_sweep_backtest_runs(reg)
print('Sweep kosu sayisi:', runs['total'])
for rid in (44, 41, 36):
    feed = bvs.get_backtest_run_trades(reg, rid, outcome='all', limit=5)
    print(f'#{rid}', feed['counts'])
    for oc in ('win', 'loss'):
        t = bvs.get_backtest_run_trades(reg, rid, outcome=oc, limit=1)['trades'][0]
        d = bvs.build_backtest_trade_detail(reg, rid, t['trade_id'], tf='H1')
        print('   ', oc, t['symbol'], 'tp2:', d['has_tp2'], 'mum:', len(d['candles']), 'audit:', d['audit']['all_ok'])
"
rm -f /opt/data/cache/scratch/bt_probe.duckdb*
```

**Beklenen çıktı (önceki oturumda doğrulanmış):**

```
Sweep kosu sayisi: 13
#44 {'all': 38, 'win': 14, 'loss': 22, 'open': 2}
    win EURUSD tp2: False mum: 54 audit: True
    loss XAUUSD tp2: False mum: 101 audit: True
#41 {'all': 426, 'win': 153, 'loss': 271, 'open': 2}
    win USDJPY tp2: False mum: 97 audit: True
    loss NAS100 tp2: False mum: 78 audit: True
#36 {'all': 157, 'win': 41, 'loss': 116, 'open': 0}
    win GBPUSD tp2: False mum: 95 audit: True
    loss NAS100 tp2: False mum: 78 audit: True
```

`audit: True` değerlerinden biri `False` dönerse **dur ve bildir** — fallback ekleyerek maskeleme yapılmayacak.

---

### Task 7 — Canlıya alma ve görsel doğrulama

```bash
ps aux | grep '[u]vicorn src.api.main' | awk '{print $2}'   # PID bul
kill <PID> && sleep 4
curl -s -o /dev/null -w "%{http_code}\n" http://127.0.0.1:8000/api/v1/signals-view/bt/runs
```

**Beklenen çıktı:** `200`

Ardından Headless Chromium CDP ile `1440×900` ve `390×844` görünümlerinde `Sinyaller → Backtest` sekmesini aç ve şunları doğrula:
- `console` istisnası yok (`exceptions.length === 0`)
- `#sig-bt-audit-box` görünür ve `Backtest Doğruluk Denetimi` başlığını taşıyor
- `TP2` çizgisi/butonu/legend'ı **gizli**, seviye ızgarası **3 kolon**
- `Kâr (+)` / `Zarar (-)` filtreleri liste sayısını değiştiriyor
- Yatay taşma yok (`#sig-sidebar.scrollWidth <= clientWidth`)

---

### Task 8 — Obsidian Vault senkronizasyonu (`.hermes.md` zorunluluğu)

1. `vault/04_Gelisme_ve_Hafiza/Sinyaller_Sayfasi_Ve_Moduler_Yapi_2026-12-05.md` → `Backtest` sekmesi bölümü, `/bt/*` uçları, B1–B3/TP2 kararları ve 5 maddelik denetim.
2. `vault/04_Gelisme_ve_Hafiza/Uygulama_Fazi_ve_Test_Raporu.md` → `toplam_test:: 606_passed` ve yeni modül listesi.
3. `vault/00_Index.md` → yeni/güncellenen notların `[[wikilink]]`leri.

```bash
git add vault/ && git commit -m "docs(vault): sync Sinyaller Backtest tab, truth audit, and test report (606 passed)"
```

---

## Tests / Validation Özeti

| Test | Doğruladığı karar | Beklenen |
|---|---|---|
| `test_bt_runs_lists_only_sweep_choch_and_marks_holdout_badge` | **B1 + B2** | Legacy koşu yok; `holdout_locked` doğru |
| `test_bt_trades_filter_win_loss_and_excludes_blocked` | **B3** | `blocked` anahtarı yok; sayımlar tutarlı; legacy → `400` |
| `test_bt_trade_detail_verifies_truth_m1_and_hides_tp2` | **TP2 + Sıfır Fallback** | `has_tp2=False`, `tp2=None`, `audit.all_ok=True` |
| `test_ui_signals_page.py` (2 test) | UI sözleşmesi | 7 modül yüklü; tüm DOM kimlikleri var |

---

## Risks, Tradeoffs & Open Questions

| Risk | Etki | Önlem |
|---|---|---|
| **DuckDB eşzamanlı yazım kilidi** | Arka planda backtest yazılırken okuma bloklanabilir | `Registry._conn()` zaten 30 sn retry yapar; ek olarak `_RUN_TRADES_CACHE` aynı koşuda tekrar diske gitmeyi önler |
| **İlk `spread_model` kurulumu yavaş** | İlk işlem açılışı ~1–3 sn sürebilir | Sembol başına bir kez hesaplanıp `_SPREAD_MODEL_CACHE`'te tutulur; sonraki işlemler ~25–40 ms |
| **Bellek kullanımı** | 12 mid penceresi × ~150K satır | `_MID_CACHE_MAX=12` ve `_RUN_CACHE_MAX=8` ile sınırlı; LRU tahliyesi var |
| **`switchTab('btlab')` adı farklı olabilir** | "Lab ↗" butonu sessizce çalışmaz | Task 7'de konsol istisnası kontrol edilir; ad farklıysa `ui/index.html` içindeki gerçek Backtest Lab sekme adıyla değiştir |
| **Eski koşularda `r_flip_sim` olmayabilir** | Ters yön kutusu `--` gösterir | Bilinçli: uydurma değer üretilmez (sıfır fallback) |

**Açık soru (uygulamayı engellemez):** `#25/#26` (`SMOKE`, n=5) gibi 5 işlemli duman koşuları listede kalsın mı, yoksa `n < 10` olanlar gizlensin mi? Varsayılan: **hepsi kalır** (B1 "sadece Sweep+CHoCH" dedi, işlem sayısı filtresi istenmedi).




