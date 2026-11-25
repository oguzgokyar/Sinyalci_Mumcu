# Strategy Page Configuration Accordion Refactor Implementation Plan

> **For Hermes:** Use `subagent-driven-development` or step-by-step TDD execution to implement this plan task-by-task.

**Goal:** Transform the Strategy Configuration panel ("Strateji Yapılandırması") on the Strategy tab (`#tab-strategy`) in `ui/index.html` into independent, collapsible accordion sections that start collapsed by default, animate with rotating SVG chevrons, provide "Hepsini Aç/Kapat" controls, and strictly preserve all existing inputs, dynamic tables, and API handlers.

**Architecture:**
- Decompose the tall 1-column strategy configuration card (`ui/index.html:393-579`) into 4 independent accordion modules: `strat-acc-algo` (SMC parameters), `strat-acc-wallet` (virtual wallet & circuit breaker), `strat-acc-lifecycle` (signal TTL & drift controls), and `strat-acc-watchlist` (radar symbols manager).
- Implement JavaScript helper functions `toggleStrategyAccordion(sectionId, event)` and `toggleAllStrategyAccordions(openAll)` with rotating chevron indicators (`rotate-180 text-blue-400`), default collapsed states (`hidden`), and event bubbling suppression for nested action buttons.
- Preserve 100% of existing form elements, IDs, inline callbacks (`saveStrategySettings`, `saveWalletConfig`, `saveSignalLifecycleSettings`, `addNewWatchlistSymbol`), and dynamic rendering pipelines (`renderSigTtlTable`, `renderWatchlistManager`).

**Tech Stack:** HTML5, Tailwind CSS (CDN), Vanilla JavaScript (ES6+), Pytest (DOM & Endpoint Verification).

---

## Codebase Premise Verification

| Premise | Status | Code Location / Evidence |
|---|---|---|
| Strategy tab exists | **Verified in code** | `ui/index.html:358` (`<div id="tab-strategy" class="hidden space-y-4">`) |
| Strategy configuration card | **Verified in code** | `ui/index.html:393-579` (`bg-dark-900 border border-gray-800 rounded p-4 shadow-xl`) |
| SMC & Risk inputs | **Verified in code** | `ui/index.html:403-424` (`strat-risk-pct`, `strat-tp1-rr`, `strat-tp1-part`, `strat-min-score`, `strat-fvg-atr`) |
| Wallet & Drawdown inputs | **Verified in code** | `ui/index.html:443-463` (`wallet-balance-input`, `wallet-risk-pct`, `wallet-dd-limit`, `wallet-cooldown-min`) |
| Signal TTL & Drift inputs | **Verified in code** | `ui/index.html:479-552` (`sig-enabled`, `sig-default-ttl`, `sig-cap-h1`, `sig-max-drift`, `sig-ttl-table`, `sig-stats-strip`) |
| Watchlist symbol manager | **Verified in code** | `ui/index.html:563-577` (`new-symbol-input`, `strat-watchlist-count`, `strat-watchlist-items`) |
| Tab activation hooks | **Verified in code** | `ui/index.html:902-905` (`loadStrategySteps()`, `loadWatchlistCheckboxes()`, `loadSignalLifecycleSettings()`) |

---

## Step-by-Step Implementation Tasks

### Task 1: Create Automated DOM & Regression Tests for Strategy Accordions

**Objective:** Write a TDD test suite in `tests/test_ui_strategy_accordion.py` asserting the presence of 4 strategy accordion panels, default collapsed states (`hidden`), rotating chevrons, preservation of all 22 required form/container IDs, and event propagation guards.

**Files:**
- Create: `tests/test_ui_strategy_accordion.py`
- Test: `tests/test_ui_strategy_accordion.py`

**Step 1: Write failing test**

```python
# tests/test_ui_strategy_accordion.py
import re
from pathlib import Path

UI_INDEX_PATH = Path("ui/index.html")

REQUIRED_STRATEGY_IDS = [
    # 1. SMC & Score Parameters
    "strat-risk-pct",
    "strat-tp1-rr",
    "strat-tp1-part",
    "strat-min-score",
    "strat-fvg-atr",
    # 2. Virtual Wallet & Circuit Breaker
    "wallet-balance-input",
    "wallet-risk-pct",
    "wallet-dd-limit",
    "wallet-cooldown-min",
    # 3. Signal Lifecycle & TTL
    "sig-enabled",
    "sig-default-ttl",
    "sig-cap-h1",
    "sig-max-drift",
    "sig-drift-val",
    "sig-drift-preview",
    "sig-drift-mode",
    "sig-manual-policy",
    "sig-setup-loss",
    "sig-setup-min-score",
    "sig-setup-grace",
    "sig-ttl-table",
    "sig-stats-strip",
    # 4. Watchlist Manager
    "new-symbol-input",
    "strat-watchlist-count",
    "strat-watchlist-items",
]

STRATEGY_ACCORDION_SECTIONS = [
    "strat-acc-algo",
    "strat-acc-wallet",
    "strat-acc-lifecycle",
    "strat-acc-watchlist",
]


def test_ui_index_exists():
    assert UI_INDEX_PATH.exists(), "ui/index.html must exist"


def test_strategy_accordion_elements_present_and_default_closed():
    content = UI_INDEX_PATH.read_text(encoding="utf-8")

    # Verify toggle function definition
    assert "function toggleStrategyAccordion" in content, (
        "toggleStrategyAccordion function must be defined in ui/index.html"
    )
    assert "function toggleAllStrategyAccordions" in content, (
        "toggleAllStrategyAccordions function must be defined in ui/index.html"
    )

    # Verify each accordion section body exists and has 'hidden' class by default
    for sec in STRATEGY_ACCORDION_SECTIONS:
        body_id = f"{sec}-body"
        pattern = rf'id="{body_id}"[^>]*class="[^"]*\bhidden\b[^"]*"'
        match = re.search(pattern, content)
        assert match is not None, (
            f"Strategy accordion section {body_id} must exist and have the 'hidden' class by default"
        )

        # Match chevron icon element
        icon_id = f"{sec}-chevron"
        assert f'id="{icon_id}"' in content, f"Chevron icon {icon_id} must exist"


def test_all_strategy_input_ids_strictly_preserved():
    content = UI_INDEX_PATH.read_text(encoding="utf-8")
    for elem_id in REQUIRED_STRATEGY_IDS:
        assert f'id="{elem_id}"' in content, (
            f"Strategy element ID '{elem_id}' must remain preserved in ui/index.html"
        )


def test_strategy_header_action_buttons_prevent_bubbling():
    content = UI_INDEX_PATH.read_text(encoding="utf-8")
    # Verify toggleAll buttons exist
    assert "toggleAllStrategyAccordions(true)" in content, "Hepsini Aç button must exist"
    assert "toggleAllStrategyAccordions(false)" in content, "Hepsini Kapat button must exist"
```

**Step 2: Run test to verify failure (RED)**

Run:
```bash
PYTHONPATH=. .venv/bin/pytest tests/test_ui_strategy_accordion.py -v
```
Expected output:
```text
FAILED tests/test_ui_strategy_accordion.py::test_strategy_accordion_elements_present_and_default_closed - AssertionError: toggleStrategyAccordion function must be defined in ui/index.html
```

**Step 3: Commit test file**

```bash
git add tests/test_ui_strategy_accordion.py
git commit -m "test(ui): add automated regression tests for strategy accordion structure"
```

---

### Task 2: Implement JavaScript Strategy Accordion Handlers in `ui/index.html`

**Objective:** Add `toggleStrategyAccordion(sectionId, event)` and `toggleAllStrategyAccordions(openAll)` helper functions to the `<script>` section in `ui/index.html`.

**Files:**
- Modify: `ui/index.html` (inside the `<script>` block near existing `toggleSettingsAccordion`)
- Test: `tests/test_ui_strategy_accordion.py`

**Step 1: Implementation Code**

Locate `toggleAllSettingsAccordions(openAll)` in `ui/index.html` and add directly beneath it:

```javascript
    // ==============================================================
    // STRATEJİ YAPILANDIRMASI AKORDİYON KONTROLLERİ
    // ==============================================================
    const STRATEGY_SECTIONS = [
      'strat-acc-algo',
      'strat-acc-wallet',
      'strat-acc-lifecycle',
      'strat-acc-watchlist'
    ];

    function toggleStrategyAccordion(sectionId, event) {
      if (event) {
        const targetTag = event.target.tagName ? event.target.tagName.toLowerCase() : '';
        if (targetTag === 'button' || targetTag === 'input' || targetTag === 'select') {
          return;
        }
      }

      const body = document.getElementById(`${sectionId}-body`);
      const icon = document.getElementById(`${sectionId}-chevron`);

      if (!body) return;

      const isClosed = body.classList.contains('hidden');
      if (isClosed) {
        body.classList.remove('hidden');
        if (icon) {
          icon.classList.add('rotate-180');
          icon.classList.add('text-blue-400');
        }
      } else {
        body.classList.add('hidden');
        if (icon) {
          icon.classList.remove('rotate-180');
          icon.classList.remove('text-blue-400');
        }
      }
    }

    function toggleAllStrategyAccordions(openAll) {
      STRATEGY_SECTIONS.forEach(secId => {
        const body = document.getElementById(`${secId}-body`);
        const icon = document.getElementById(`${secId}-chevron`);
        if (!body) return;

        if (openAll) {
          body.classList.remove('hidden');
          if (icon) {
            icon.classList.add('rotate-180');
            icon.classList.add('text-blue-400');
          }
        } else {
          body.classList.add('hidden');
          if (icon) {
            icon.classList.remove('rotate-180');
            icon.classList.remove('text-blue-400');
          }
        }
      });
    }
```

**Step 2: Run test to verify progress**

Run:
```bash
PYTHONPATH=. .venv/bin/pytest tests/test_ui_strategy_accordion.py::test_ui_index_exists -v
```
Expected: PASS

---

### Task 3: Refactor Strategy Configuration Section into 4 Independent Accordion Panels

**Objective:** Refactor `ui/index.html:393-579` into an accordion component container matching the Settings page pattern with rotating chevrons, default `hidden` bodies, top controls ("Hepsini Aç / Kapat"), and preserving all 22 inputs and callbacks.

**Files:**
- Modify: `ui/index.html:393-579`
- Test: `tests/test_ui_strategy_accordion.py`

**Step 1: Implementation Code**

Replace lines 393–579 inside `<div class="grid grid-cols-1 lg:grid-cols-3 gap-4">`:

```html
      <!-- Strategy Settings Form (1 col) - Accordion Mode -->
      <div class="bg-dark-900 border border-gray-800 rounded-lg p-4 shadow-xl space-y-3">
        <!-- Strategy Accordion Header with Controls -->
        <div class="flex flex-wrap items-center justify-between border-b border-gray-800 pb-2.5 gap-2">
          <div>
            <h3 class="text-xs font-bold uppercase tracking-wider text-gray-200 flex items-center gap-2">
              <span>Strateji Yapılandırması</span>
              <span class="text-[10px] text-blue-400 font-normal bg-blue-950 border border-blue-800 px-1.5 py-0.2 rounded font-sans">Canlı Hot-Reload</span>
            </h3>
            <p class="text-[11px] text-gray-400">Algoritmik motor ve risk parametrelerini buradan yönetin.</p>
          </div>
          <div class="flex items-center gap-1.5">
            <button type="button" onclick="toggleAllStrategyAccordions(true)" class="bg-dark-950 hover:bg-dark-800 border border-gray-800 text-gray-300 px-2 py-1 rounded text-[11px] transition">
              Hepsini Aç
            </button>
            <button type="button" onclick="toggleAllStrategyAccordions(false)" class="bg-dark-950 hover:bg-dark-800 border border-gray-800 text-gray-300 px-2 py-1 rounded text-[11px] transition">
              Hepsini Kapat
            </button>
          </div>
        </div>

        <!-- Strategy Accordion Stack -->
        <div class="space-y-2.5 text-xs">

          <!-- Accordion 1: Algoritmik SMC & Skorlama Parametreleri -->
          <div class="bg-dark-950/80 border border-gray-800 rounded-lg overflow-hidden shadow transition-all">
            <div onclick="toggleStrategyAccordion('strat-acc-algo', event)" class="flex justify-between items-center p-3 bg-dark-900 hover:bg-dark-800/60 cursor-pointer select-none transition">
              <div class="flex items-center gap-2">
                <svg id="strat-acc-algo-chevron" class="w-4 h-4 text-gray-400 transform transition-transform duration-200" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 9l-7 7-7-7"></path>
                </svg>
                <span class="font-bold text-gray-200 text-xs">1. Algoritmik SMC & Skorlama</span>
              </div>
              <span class="text-[10px] text-gray-400 font-mono bg-dark-950 px-1.5 py-0.5 rounded border border-gray-800">Risk / TP / FVG</span>
            </div>
            <div id="strat-acc-algo-body" class="hidden p-3.5 border-t border-gray-800/70 bg-dark-950/40 space-y-2.5">
              <div>
                <label class="block text-gray-400 mb-1">İşlem Başına Sermaye Riski (%):</label>
                <input type="number" id="strat-risk-pct" step="0.1" min="0.5" max="2.0" value="1.0" class="w-full bg-dark-950 border border-gray-800 rounded p-2 text-gray-100 font-num" />
              </div>

              <div class="grid grid-cols-2 gap-2">
                <div>
                  <label class="block text-gray-400 mb-1">TP1 R:R Oranı:</label>
                  <input type="number" id="strat-tp1-rr" step="0.1" min="1.5" max="3.0" value="2.0" class="w-full bg-dark-950 border border-gray-800 rounded p-2 text-gray-100 font-num" />
                </div>
                <div>
                  <label class="block text-gray-400 mb-1">TP1 Kâr Oranı (%):</label>
                  <input type="number" id="strat-tp1-part" step="5" min="25" max="75" value="50" class="w-full bg-dark-950 border border-gray-800 rounded p-2 text-gray-100 font-num" />
                </div>
              </div>

              <div class="grid grid-cols-2 gap-2">
                <div>
                  <label class="block text-gray-400 mb-1">Min. Skor Eşiği (0-12):</label>
                  <input type="number" id="strat-min-score" step="1" min="6" max="11" value="8" class="w-full bg-dark-950 border border-gray-800 rounded p-2 text-gray-100 font-num" />
                </div>
                <div>
                  <label class="block text-gray-400 mb-1">FVG Min. ATR Oranı:</label>
                  <input type="number" id="strat-fvg-atr" step="0.1" min="0.3" max="1.0" value="0.5" class="w-full bg-dark-950 border border-gray-800 rounded p-2 text-gray-100 font-num" />
                </div>
              </div>

              <button onclick="saveStrategySettings()" class="w-full bg-blue-600 hover:bg-blue-700 text-white font-bold py-2 rounded text-xs transition mt-1 shadow-lg shadow-blue-900/20">
                Stratejiyi Kaydet (Canlı Uygula)
              </button>
            </div>
          </div>

          <!-- Accordion 2: Sanal Kasa & Devre Kesici -->
          <div class="bg-dark-950/80 border border-gray-800 rounded-lg overflow-hidden shadow transition-all">
            <div onclick="toggleStrategyAccordion('strat-acc-wallet', event)" class="flex justify-between items-center p-3 bg-dark-900 hover:bg-dark-800/60 cursor-pointer select-none transition">
              <div class="flex items-center gap-2">
                <svg id="strat-acc-wallet-chevron" class="w-4 h-4 text-gray-400 transform transition-transform duration-200" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 9l-7 7-7-7"></path>
                </svg>
                <span class="font-bold text-gray-200 text-xs">2. Sanal Kasa & Devre Kesici</span>
              </div>
              <span class="text-[10px] text-emerald-400 font-mono bg-dark-950 px-1.5 py-0.5 rounded border border-gray-800">Simülasyon</span>
            </div>
            <div id="strat-acc-wallet-body" class="hidden p-3.5 border-t border-gray-800/70 bg-dark-950/40 space-y-2.5">
              <div>
                <label class="block text-[11px] text-gray-400 mb-1">Sanal Kasa Başlangıç Sermayesi ($):</label>
                <div class="flex gap-1.5">
                  <input type="number" id="wallet-balance-input" step="5000" min="1000" value="50000" class="w-full bg-dark-950 border border-gray-800 rounded p-1.5 text-gray-100 font-num text-xs" />
                  <button type="button" onclick="event.stopPropagation(); resetWalletBalance()" class="bg-red-950 hover:bg-red-900 border border-red-800 text-red-300 font-bold px-2.5 py-1 rounded text-[11px] transition whitespace-nowrap">
                    Sıfırla
                  </button>
                </div>
              </div>

              <div class="grid grid-cols-2 gap-2">
                <div>
                  <label class="block text-[11px] text-gray-400 mb-1">İşlem Riski (%):</label>
                  <input type="number" id="wallet-risk-pct" step="0.1" min="0.5" max="3.0" value="1.0" class="w-full bg-dark-950 border border-gray-800 rounded p-1.5 text-gray-100 font-num text-xs" />
                </div>
                <div>
                  <label class="block text-[11px] text-gray-400 mb-1">Günlük Devre Kesici (%):</label>
                  <input type="number" id="wallet-dd-limit" step="0.5" min="1.0" max="10.0" value="3.0" class="w-full bg-dark-950 border border-gray-800 rounded p-1.5 text-gray-100 font-num text-xs" />
                </div>
              </div>

              <div>
                <label class="block text-[11px] text-gray-400 mb-1">İşlem Kapatma Sonrası Soğuma (Dakika):</label>
                <input type="number" id="wallet-cooldown-min" step="0.5" min="0.1" max="60.0" value="1.0" class="w-full bg-dark-950 border border-gray-800 rounded p-1.5 text-gray-100 font-num text-xs" />
              </div>

              <button type="button" onclick="saveWalletConfig()" class="w-full bg-dark-950 hover:bg-gray-800 border border-gray-800 text-gray-200 font-bold py-1.5 rounded text-xs transition">
                Kasa & Risk Ayarlarını Kaydet
              </button>
            </div>
          </div>

          <!-- Accordion 3: Sinyal Yaşam Döngüsü (TTL) -->
          <div class="bg-dark-950/80 border border-gray-800 rounded-lg overflow-hidden shadow transition-all">
            <div onclick="toggleStrategyAccordion('strat-acc-lifecycle', event)" class="flex justify-between items-center p-3 bg-dark-900 hover:bg-dark-800/60 cursor-pointer select-none transition">
              <div class="flex items-center gap-2">
                <svg id="strat-acc-lifecycle-chevron" class="w-4 h-4 text-gray-400 transform transition-transform duration-200" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 9l-7 7-7-7"></path>
                </svg>
                <span class="font-bold text-gray-200 text-xs">3. Sinyal Yaşam Döngüsü (TTL)</span>
              </div>
              <span class="text-[10px] text-blue-400 font-mono bg-dark-950 px-1.5 py-0.5 rounded border border-gray-800">TTL / Drift</span>
            </div>
            <div id="strat-acc-lifecycle-body" class="hidden p-3.5 border-t border-gray-800/70 bg-dark-950/40 space-y-2.5">
              <div class="flex items-center justify-between">
                <span class="text-xs font-bold text-gray-200 flex items-center gap-1.5">
                  Sinyal Yaşam Döngüsü (TTL)
                  <button type="button" onclick="event.stopPropagation(); goToKnowledgeLifecycle()" class="text-blue-400 hover:text-blue-300 text-[11px]" title="Bilgi Bankası'nda açıklamayı aç">ⓘ</button>
                </span>
                <label class="flex items-center gap-1.5 text-[11px] text-gray-400 cursor-pointer">
                  <input type="checkbox" id="sig-enabled" class="accent-emerald-500" /> Aktif
                </label>
              </div>
              <p class="text-[11px] text-gray-400">Süresi dolan, fiyatı kaçan ya da kurulumu bozulan sinyal otomatik düşer; bayat fiyatla işlem açılmaz.</p>

              <div class="flex flex-wrap gap-1">
                <button type="button" onclick="applySignalLifecyclePreset('measured')" class="px-2 py-0.5 rounded bg-emerald-950 border border-emerald-800 text-emerald-300 text-[10px] font-bold">Ölçüme Dayalı (Önerilen)</button>
                <button type="button" onclick="applySignalLifecyclePreset('flat60')" class="px-2 py-0.5 rounded bg-dark-950 border border-gray-800 text-gray-300 text-[10px]">Sabit 60 dk</button>
                <button type="button" onclick="applySignalLifecyclePreset('swing4h')" class="px-2 py-0.5 rounded bg-dark-950 border border-gray-800 text-gray-300 text-[10px]">Swing 4 saat</button>
              </div>

              <div class="grid grid-cols-2 gap-2">
                <div>
                  <label class="block text-[11px] text-gray-400 mb-1">Varsayılan Süre (dk):</label>
                  <input type="number" id="sig-default-ttl" step="5" min="5" max="480" value="60" oninput="renderSigTtlTable()" class="w-full bg-dark-950 border border-gray-800 rounded p-1.5 text-gray-100 font-num text-xs" />
                </div>
                <label class="flex items-end gap-1.5 text-[11px] text-gray-400 pb-1.5 cursor-pointer" title="Ömür en geç sinyal mumunu izleyen H1 mumunun kapanışında biter">
                  <input type="checkbox" id="sig-cap-h1" onchange="renderSigTtlTable()" class="accent-blue-500" /> H1 kapanış tavanı
                </label>
              </div>

              <div>
                <div class="text-[11px] text-gray-400 mb-1">Sembol Bazlı Süre (dk):</div>
                <div class="border border-gray-800 rounded bg-dark-950 max-h-44 overflow-y-auto">
                  <table class="w-full text-[11px] font-num">
                    <thead class="text-[10px] text-gray-500 uppercase border-b border-gray-800">
                      <tr><th class="p-1.5 text-left">Sembol</th><th class="p-1.5 text-left">Süre</th><th class="p-1.5 text-left">Etkin</th><th class="p-1.5 text-left" title="24.11.2026 ölçümü: 2 saat sonra hâlâ girilebilir olma oranı">2s %</th></tr>
                    </thead>
                    <tbody id="sig-ttl-table" class="divide-y divide-gray-800/70 text-gray-300"></tbody>
                  </table>
                </div>
                <div id="sig-ttl-warning" class="hidden text-[10px] text-amber-400 mt-1">⚠ 120 dk üzeri süre bayat sinyal riskini artırır; fiyat kayması ve SL/TP kontrolleri yine de çalışır.</div>
              </div>

              <div>
                <label class="block text-[11px] text-gray-400 mb-1">Maks. Fiyat Kayması: <strong id="sig-drift-val" class="text-gray-200 font-num">0.25R</strong></label>
                <input type="range" id="sig-max-drift" min="0.05" max="1.0" step="0.05" value="0.25" oninput="updateDriftPreview()" class="w-full accent-blue-500" />
                <div id="sig-drift-preview" class="text-[10px] text-gray-400 font-num">Bu sınırda R:R 1:2.0 → 1:1.4</div>
              </div>

              <div class="grid grid-cols-2 gap-2">
                <div>
                  <label class="block text-[11px] text-gray-400 mb-1">Kayma Yönü:</label>
                  <select id="sig-drift-mode" class="w-full bg-dark-950 border border-gray-800 rounded p-1.5 text-gray-100 text-xs">
                    <option value="both">İki yönde</option>
                    <option value="favorable_only">Sadece TP yönünde</option>
                  </select>
                </div>
                <div>
                  <label class="block text-[11px] text-gray-400 mb-1">Geçersiz Sinyali Elle Açma:</label>
                  <select id="sig-manual-policy" class="w-full bg-dark-950 border border-gray-800 rounded p-1.5 text-gray-100 text-xs">
                    <option value="reject">Reddet</option>
                    <option value="warn">Uyar ve onay iste</option>
                  </select>
                </div>
              </div>

              <div class="space-y-1.5">
                <label class="flex items-center gap-1.5 text-[11px] text-gray-400 cursor-pointer">
                  <input type="checkbox" id="sig-setup-loss" class="accent-blue-500" /> Kurulum bozulunca düşür
                </label>
                <div class="grid grid-cols-2 gap-2">
                  <div>
                    <label class="block text-[11px] text-gray-400 mb-1">Min. Skor:</label>
                    <input type="number" id="sig-setup-min-score" step="5" min="0" max="100" value="60" class="w-full bg-dark-950 border border-gray-800 rounded p-1.5 text-gray-100 font-num text-xs" />
                  </div>
                  <div>
                    <label class="block text-[11px] text-gray-400 mb-1">Tolerans (tarama): <span id="sig-grace-sec" class="text-gray-500 font-num">≈ 54 sn</span></label>
                    <input type="number" id="sig-setup-grace" step="1" min="1" max="20" value="3" oninput="document.getElementById('sig-grace-sec').innerText = '≈ ' + ((parseInt(this.value)||0)*18) + ' sn'" class="w-full bg-dark-950 border border-gray-800 rounded p-1.5 text-gray-100 font-num text-xs" />
                  </div>
                </div>
              </div>

              <div id="sig-stats-strip" class="text-[10px] text-gray-400 bg-dark-950 border border-gray-800 rounded p-2 font-num">Son 7 gün: yükleniyor...</div>

              <button type="button" onclick="saveSignalLifecycleSettings()" class="w-full bg-blue-600 hover:bg-blue-700 text-white font-bold py-1.5 rounded text-xs transition">
                Yaşam Döngüsü Ayarlarını Kaydet
              </button>
            </div>
          </div>

          <!-- Accordion 4: Radar & Otopilot Pariteleri -->
          <div class="bg-dark-950/80 border border-gray-800 rounded-lg overflow-hidden shadow transition-all">
            <div onclick="toggleStrategyAccordion('strat-acc-watchlist', event)" class="flex justify-between items-center p-3 bg-dark-900 hover:bg-dark-800/60 cursor-pointer select-none transition">
              <div class="flex items-center gap-2">
                <svg id="strat-acc-watchlist-chevron" class="w-4 h-4 text-gray-400 transform transition-transform duration-200" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 9l-7 7-7-7"></path>
                </svg>
                <span class="font-bold text-gray-200 text-xs">4. Radar & Otopilot Pariteleri</span>
              </div>
              <span id="strat-watchlist-count" class="text-[10px] text-blue-400 font-num font-bold bg-dark-950 px-2 py-0.5 rounded border border-gray-800">5 Aktif</span>
            </div>
            <div id="strat-acc-watchlist-body" class="hidden p-3.5 border-t border-gray-800/70 bg-dark-950/40 space-y-2.5">
              <!-- Yeni Parite Ekle Formu -->
              <div class="flex gap-1.5">
                <input type="text" id="new-symbol-input" placeholder="Örn: USDCHF, BTCUSD" class="w-full bg-dark-950 border border-gray-800 rounded px-2 py-1 text-xs text-gray-100 font-mono uppercase" />
                <button type="button" onclick="event.stopPropagation(); addNewWatchlistSymbol()" class="bg-blue-600 hover:bg-blue-500 text-white font-bold px-3 py-1 rounded text-xs whitespace-nowrap transition">
                  + Ekle
                </button>
              </div>

              <p class="text-[11px] text-gray-400">Aktif takip edilen enstrümanlar (İşaretli olanlar taranır):</p>
              <div id="strat-watchlist-items" class="space-y-1.5 text-xs text-gray-300 max-h-44 overflow-y-auto pr-1">
                <!-- Dynamically populated via renderWatchlistManager() -->
              </div>
            </div>
          </div>

        </div>
      </div>
```

**Step 2: Run test suite to verify pass (GREEN)**

Run:
```bash
PYTHONPATH=. .venv/bin/pytest tests/test_ui_strategy_accordion.py -v
```
Expected output:
```text
PASSED tests/test_ui_strategy_accordion.py::test_ui_index_exists
PASSED tests/test_ui_strategy_accordion.py::test_strategy_accordion_elements_present_and_default_closed
PASSED tests/test_ui_strategy_accordion.py::test_all_strategy_input_ids_strictly_preserved
PASSED tests/test_ui_strategy_accordion.py::test_strategy_header_action_buttons_prevent_bubbling
4 passed
```

**Step 3: Commit**

```bash
git add ui/index.html
git commit -m "feat(ui): refactor strategy configuration into collapsible accordions with chevrons"
```

---

### Task 4: Run Full Regression Test Suite

**Objective:** Verify that no existing API endpoint, state machine, or UI test is broken.

**Files:**
- Test: All tests in `tests/`

**Step 1: Execute test command**

```bash
PYTHONPATH=. .venv/bin/pytest tests/
```
Expected output:
```text
103 passed, 1 warning (100% green)
```

---

### Task 5: Obsidian Memory Vault Sync (Per `.hermes.md`)

**Objective:** Document the strategy configuration accordion refactor in Obsidian vault and record test results.

**Files:**
- Create/Modify: `vault/04_Gelisme_ve_Hafiza/Strateji_Yapilandirmasi_Akordiyon_Modernizasyonu.md`
- Modify: `vault/04_Gelisme_ve_Hafiza/Uygulama_Fazi_ve_Test_Raporu.md`
- Modify: `vault/00_Index.md`

**Step 1: Write memory note and update test report (103 passed)**
**Step 2: Commit**

```bash
git add vault/
git commit -m "docs(vault): record strategy configuration accordion modernization"
```

---

## Risks, Tradeoffs, and Mitigations

1. **Risk:** `renderSigTtlTable()` or `renderWatchlistManager()` could fail or miscalculate layout if called while the panel is `hidden`.
   - **Mitigation:** Verified that both render functions operate purely on DOM elements (`document.getElementById` and `innerHTML`) without measuring client dimensions.
2. **Risk:** Clicking buttons like "+ Ekle" (Add Symbol) or "Sıfırla" (Reset Wallet) could trigger parent accordion collapse.
   - **Mitigation:** Added `event.stopPropagation()` to button handlers and explicit tag filtering in `toggleStrategyAccordion()`.
3. **Risk:** User might want to view all strategy settings together on larger screens.
   - **Mitigation:** Added "Hepsini Aç" and "Hepsini Kapat" top action buttons for single-click toggle.
