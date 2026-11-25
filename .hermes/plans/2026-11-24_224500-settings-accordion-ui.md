# Settings Page Accordion Refactor Implementation Plan

> **For Hermes:** Use `subagent-driven-development` or step-by-step TDD execution to implement this plan task-by-task.

**Goal:** Transform the Settings tab (`#tab-settings`) in `ui/index.html` into independent, collapsible accordion sections that start collapsed by default, animate smoothly with rotating chevrons, and strictly preserve all existing form inputs, IDs, and `/api/v1/settings` integrations.

**Architecture:**
- Wrap each of the 4 settings panels (`broker`, `feeds`, `llm`, `shields`) into dedicated accordion card components featuring a clickable header bar, an inline rotating SVG chevron, and an expandable content panel.
- Implement an idempotent JavaScript toggle function `toggleSettingsAccordion(sectionId, event)` in `ui/index.html` that handles isolated state transitions, prevents event bubbling from embedded test buttons, and permits multiple accordions to stay open or closed simultaneously.
- Provide "Tümünü Aç" (Expand All) and "Tümünü Kapat" (Collapse All) quick controls in the settings header for enhanced operator usability.

**Tech Stack:** HTML5, Tailwind CSS (CDN), Vanilla JavaScript (ES6+), Pytest (DOM & Endpoint Verification).

---

## Codebase Premise Verification

| Premise | Status | Code Location / Evidence |
|---|---|---|
| Settings tab container exists | **Verified in code** | `ui/index.html:648` (`<div id="tab-settings" class="hidden space-y-4">`) |
| 4 Settings cards present | **Verified in code** | `ui/index.html:660-786` (Broker, Data Feeds, LLM Provider, Shields/Notifications) |
| Form population logic | **Verified in code** | `ui/index.html:1502-1527` (`loadSettingsForForm()`) uses `document.getElementById('set-*')` |
| Form submission logic | **Verified in code** | `ui/index.html:1529-1570` (`saveAllSettings()`) reads `set-*` and issues `PUT /api/v1/settings` |
| Connection test buttons | **Verified in code** | `ui/index.html:665, 710, 734, 763` (`testTarget('broker' | 'biquote' | 'llm' | 'telegram')`) |
| Settings API endpoints | **Verified in code** | `tests/test_new_endpoints.py:12-42` tests `GET /api/v1/settings`, `PUT /api/v1/settings`, `POST /api/v1/settings/test` |

---

## Step-by-Step Implementation Tasks

### Task 1: Create Automated DOM & Structure Verification Test

**Objective:** Create a TDD regression test in `tests/test_ui_settings_accordion.py` that verifies all 4 accordion sections exist, are collapsed by default, retain all 16 required input IDs, have isolated test buttons, and define the `toggleSettingsAccordion` function.

**Files:**
- Create: `tests/test_ui_settings_accordion.py`
- Test: `tests/test_ui_settings_accordion.py`

**Step 1: Write failing test**

```python
# tests/test_ui_settings_accordion.py
import re
from pathlib import Path

UI_INDEX_PATH = Path("ui/index.html")

REQUIRED_INPUT_IDS = [
    # Broker
    "set-broker-type",
    "set-account-mode",
    "set-server-host",
    "set-server-port",
    "set-login-id",
    "set-password",
    # Feeds
    "set-primary-feed",
    "set-twelvedata-key",
    "set-finnhub-key",
    # LLM
    "set-llm-provider",
    "set-llm-model",
    "set-llm-key",
    # Shields & Telegram
    "set-tg-token",
    "set-tg-chat",
    "set-news-before",
    "set-news-after",
]

ACCORDION_SECTIONS = [
    "acc-broker",
    "acc-feeds",
    "acc-llm",
    "acc-shields",
]


def test_ui_index_exists():
    assert UI_INDEX_PATH.exists(), "ui/index.html must exist"


def test_settings_accordion_elements_present_and_default_closed():
    content = UI_INDEX_PATH.read_text(encoding="utf-8")

    # Verify toggle function definition
    assert "function toggleSettingsAccordion" in content, (
        "toggleSettingsAccordion function must be defined in ui/index.html"
    )

    # Verify each accordion section body exists and has 'hidden' class by default
    for sec in ACCORDION_SECTIONS:
        body_id = f"{sec}-body"
        # Match <div id="acc-broker-body" class="... hidden ...">
        pattern = rf'id="{body_id}"[^>]*class="[^"]*\bhidden\b[^"]*"'
        match = re.search(pattern, content)
        assert match is not None, (
            f"Accordion section {body_id} must exist and have the 'hidden' class by default"
        )

        # Match chevron icon element
        icon_id = f"{sec}-chevron"
        assert f'id="{icon_id}"' in content, f"Chevron icon {icon_id} must exist"


def test_all_settings_input_ids_strictly_preserved():
    content = UI_INDEX_PATH.read_text(encoding="utf-8")
    for input_id in REQUIRED_INPUT_IDS:
        assert f'id="{input_id}"' in content, (
            f"Input ID '{input_id}' must remain preserved in ui/index.html"
        )


def test_test_target_buttons_prevent_event_propagation():
    content = UI_INDEX_PATH.read_text(encoding="utf-8")
    # Buttons calling testTarget must stop event propagation so the accordion does not toggle
    targets = ["broker", "biquote", "llm", "telegram"]
    for t in targets:
        pattern = rf'testTarget\([\'"]{t}[\'"]\)'
        assert re.search(pattern, content), f"testTarget('{t}') button must exist"
        # Verify event.stopPropagation() is attached to the button
        stop_prop_pattern = rf'testTarget\([\'"]{t}[\'"]\);\s*event\.stopPropagation\(\)'
        alt_pattern = rf'event\.stopPropagation\(\);\s*testTarget\([\'"]{t}[\'"]\)'
        assert re.search(stop_prop_pattern, content) or re.search(alt_pattern, content), (
            f"testTarget('{t}') button must call event.stopPropagation() to prevent accordion toggle"
        )
```

**Step 2: Run test to verify failure**

Run:
```bash
.venv/bin/pytest tests/test_ui_settings_accordion.py -v
```
Expected output:
```text
FAILED tests/test_ui_settings_accordion.py::test_settings_accordion_elements_present_and_default_closed - AssertionError: toggleSettingsAccordion function must be defined in ui/index.html
```

**Step 3: Commit test file**

```bash
git add tests/test_ui_settings_accordion.py
git commit -m "test(ui): add automated regression tests for settings accordion structure"
```

---

### Task 2: Implement JavaScript Accordion Helper Functions in `ui/index.html`

**Objective:** Add `toggleSettingsAccordion(sectionId, event)` and `toggleAllSettingsAccordions(openAll)` JavaScript functions to `ui/index.html` to toggle visibility, rotate chevrons, and support expand/collapse all.

**Files:**
- Modify: `ui/index.html` (inside the `<script>` block, near `saveAllSettings` around line 1570)
- Test: `tests/test_ui_settings_accordion.py`

**Step 1: Code to insert**

Locate `saveAllSettings()` or `loadSettingsForForm()` in `ui/index.html` and add:

```javascript
    // ==============================================================
    // AYARLAR AKORDİYON KONTROLLERİ (INDEPENDENT COLLAPSIBLE)
    // ==============================================================
    const SETTINGS_SECTIONS = ['acc-broker', 'acc-feeds', 'acc-llm', 'acc-shields'];

    function toggleSettingsAccordion(sectionId, event) {
      if (event) {
        // Prevent toggle if clicking on interactive child elements like buttons or links
        const targetTag = event.target.tagName.toLowerCase();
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

    function toggleAllSettingsAccordions(openAll) {
      SETTINGS_SECTIONS.forEach(secId => {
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
.venv/bin/pytest tests/test_ui_settings_accordion.py::test_ui_index_exists -v
```
Expected: PASS

---

### Task 3: Refactor `#tab-settings` DOM into Collapsible Accordion Panels

**Objective:** Replace the static grid container in `ui/index.html` (`#tab-settings`, lines 660-786) with 4 independent accordion panels that start closed (`hidden`), have animated chevrons, preserve all inputs, and stop propagation on test buttons.

**Files:**
- Modify: `ui/index.html:648-787`
- Test: `tests/test_ui_settings_accordion.py`

**Step 1: Implementation Code**

Replace lines 659–786 inside `<div id="tab-settings" class="hidden space-y-4">` with:

```html
    <!-- Header with Quick Expand/Collapse & Save All -->
    <div class="flex flex-wrap items-center justify-between border-b border-gray-800 pb-2 gap-2">
      <div>
        <h2 class="text-sm font-bold text-gray-100 flex items-center gap-2">
          <span>Uygulama, API & Entegrasyon Ayarları</span>
          <span class="text-[10px] text-gray-400 bg-dark-800 px-2 py-0.5 rounded border border-gray-700">Akordiyon Modu</span>
        </h2>
        <p class="text-xs text-gray-400">Tüm harici servisler, API anahtarları ve çalışma parametreleri buradan yönetilir.</p>
      </div>
      <div class="flex items-center gap-2">
        <button type="button" onclick="toggleAllSettingsAccordions(true)" class="bg-dark-800 hover:bg-dark-700 border border-gray-700 text-gray-300 px-2.5 py-1.5 rounded text-xs transition">
          Hepsini Aç
        </button>
        <button type="button" onclick="toggleAllSettingsAccordions(false)" class="bg-dark-800 hover:bg-dark-700 border border-gray-700 text-gray-300 px-2.5 py-1.5 rounded text-xs transition">
          Hepsini Kapat
        </button>
        <button type="button" onclick="saveAllSettings()" class="bg-blue-600 hover:bg-blue-700 text-white font-bold px-4 py-1.5 rounded text-xs transition shadow-lg shadow-blue-900/30">
          Tüm Ayarları Kaydet
        </button>
      </div>
    </div>

    <!-- Accordion Stack (Independent Collapsible Panels) -->
    <div class="space-y-3 text-xs">
      
      <!-- Accordion 1: Broker & Execution -->
      <div class="bg-dark-900 border border-gray-800 rounded-lg shadow-xl overflow-hidden transition-all">
        <div onclick="toggleSettingsAccordion('acc-broker', event)" class="flex justify-between items-center p-3.5 bg-dark-900 hover:bg-dark-800/60 cursor-pointer select-none transition">
          <div class="flex items-center gap-2.5">
            <svg id="acc-broker-chevron" class="w-4 h-4 text-gray-400 transform transition-transform duration-200" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 9l-7 7-7-7"></path>
            </svg>
            <div class="flex items-center gap-2">
              <span class="font-bold text-gray-200 text-sm">1. Broker & İnfaz Köprüsü</span>
              <span class="text-[10px] text-gray-400 font-mono bg-dark-950 px-2 py-0.5 rounded border border-gray-800">MT5 / cTrader / Paper</span>
            </div>
          </div>
          <div class="flex items-center gap-2">
            <button type="button" onclick="event.stopPropagation(); testTarget('broker')" class="text-[11px] bg-dark-950 hover:bg-gray-800 border border-gray-700 text-blue-400 px-2.5 py-1 rounded transition">
              Bağlantıyı Test Et
            </button>
          </div>
        </div>
        <div id="acc-broker-body" class="hidden p-4 border-t border-gray-800/70 bg-dark-950/40 space-y-3">
          <div class="grid grid-cols-1 md:grid-cols-2 gap-3">
            <div>
              <label class="text-gray-400 block mb-1">Broker Türü:</label>
              <select id="set-broker-type" class="w-full bg-dark-950 border border-gray-800 rounded p-1.5 text-gray-200">
                <option value="MT5">MetaTrader 5 (MT5)</option>
                <option value="CTRADER">cTrader Open API</option>
                <option value="PAPER">Paper Trading (Simülatör)</option>
              </select>
            </div>
            <div>
              <label class="text-gray-400 block mb-1">Hesap Modu:</label>
              <select id="set-account-mode" class="w-full bg-dark-950 border border-gray-800 rounded p-1.5 text-gray-200">
                <option value="DEMO">DEMO</option>
                <option value="LIVE">LIVE (Canlı)</option>
              </select>
            </div>
          </div>
          <div class="grid grid-cols-1 md:grid-cols-2 gap-3">
            <div>
              <label class="text-gray-400 block mb-1">Host / IP:</label>
              <input type="text" id="set-server-host" value="127.0.0.1" class="w-full bg-dark-950 border border-gray-800 rounded p-1.5 font-num" />
            </div>
            <div>
              <label class="text-gray-400 block mb-1">Port:</label>
              <input type="number" id="set-server-port" value="8001" class="w-full bg-dark-950 border border-gray-800 rounded p-1.5 font-num" />
            </div>
          </div>
          <div class="grid grid-cols-1 md:grid-cols-2 gap-3">
            <div>
              <label class="text-gray-400 block mb-1">Login ID:</label>
              <input type="text" id="set-login-id" placeholder="51029384" class="w-full bg-dark-950 border border-gray-800 rounded p-1.5 font-num" />
            </div>
            <div>
              <label class="text-gray-400 block mb-1">Şifre / Token:</label>
              <input type="password" id="set-password" placeholder="••••••••" class="w-full bg-dark-950 border border-gray-800 rounded p-1.5 font-num" />
            </div>
          </div>
        </div>
      </div>

      <!-- Accordion 2: Market Feeds -->
      <div class="bg-dark-900 border border-gray-800 rounded-lg shadow-xl overflow-hidden transition-all">
        <div onclick="toggleSettingsAccordion('acc-feeds', event)" class="flex justify-between items-center p-3.5 bg-dark-900 hover:bg-dark-800/60 cursor-pointer select-none transition">
          <div class="flex items-center gap-2.5">
            <svg id="acc-feeds-chevron" class="w-4 h-4 text-gray-400 transform transition-transform duration-200" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 9l-7 7-7-7"></path>
            </svg>
            <div class="flex items-center gap-2">
              <span class="font-bold text-gray-200 text-sm">2. Piyasa Veri Akışları (Data Feeds)</span>
              <span class="text-[10px] text-gray-400 font-mono bg-dark-950 px-2 py-0.5 rounded border border-gray-800">Biquote / TwelveData / Finnhub</span>
            </div>
          </div>
          <div class="flex items-center gap-2">
            <button type="button" onclick="event.stopPropagation(); testTarget('biquote')" class="text-[11px] bg-dark-950 hover:bg-gray-800 border border-gray-700 text-blue-400 px-2.5 py-1 rounded transition">
              Piyasa Akışını Test Et
            </button>
          </div>
        </div>
        <div id="acc-feeds-body" class="hidden p-4 border-t border-gray-800/70 bg-dark-950/40 space-y-3">
          <div>
            <label class="text-gray-400 block mb-1">Birincil Veri Sağlayıcı:</label>
            <select id="set-primary-feed" class="w-full bg-dark-950 border border-gray-800 rounded p-1.5 text-gray-200">
              <option value="BIQUOTE">Biquote.io (Gerçek Zamanlı WebSocket/REST)</option>
              <option value="TWELVEDATA">TwelveData API</option>
              <option value="FINNHUB">Finnhub Market Data</option>
            </select>
          </div>
          <div>
            <label class="text-gray-400 block mb-1">TwelveData API Anahtarı:</label>
            <input type="password" id="set-twelvedata-key" placeholder="••••••••" class="w-full bg-dark-950 border border-gray-800 rounded p-1.5 font-num" />
          </div>
          <div>
            <label class="text-gray-400 block mb-1">Finnhub API Anahtarı (DXY Benchmark):</label>
            <input type="password" id="set-finnhub-key" placeholder="••••••••" class="w-full bg-dark-950 border border-gray-800 rounded p-1.5 font-num" />
          </div>
        </div>
      </div>

      <!-- Accordion 3: LLM & AI Engine -->
      <div class="bg-dark-900 border border-gray-800 rounded-lg shadow-xl overflow-hidden transition-all">
        <div onclick="toggleSettingsAccordion('acc-llm', event)" class="flex justify-between items-center p-3.5 bg-dark-900 hover:bg-dark-800/60 cursor-pointer select-none transition">
          <div class="flex items-center gap-2.5">
            <svg id="acc-llm-chevron" class="w-4 h-4 text-gray-400 transform transition-transform duration-200" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 9l-7 7-7-7"></path>
            </svg>
            <div class="flex items-center gap-2">
              <span class="font-bold text-gray-200 text-sm">3. Yapay Zeka & LLM Sağlayıcı</span>
              <span class="text-[10px] text-gray-400 font-mono bg-dark-950 px-2 py-0.5 rounded border border-gray-800">OpenRouter / Gemini / Groq</span>
            </div>
          </div>
          <div class="flex items-center gap-2">
            <button type="button" onclick="event.stopPropagation(); testTarget('llm')" class="text-[11px] bg-dark-950 hover:bg-gray-800 border border-gray-700 text-blue-400 px-2.5 py-1 rounded transition">
              LLM Test Et
            </button>
          </div>
        </div>
        <div id="acc-llm-body" class="hidden p-4 border-t border-gray-800/70 bg-dark-950/40 space-y-3">
          <div class="grid grid-cols-1 md:grid-cols-2 gap-3">
            <div>
              <label class="text-gray-400 block mb-1">LLM Sağlayıcı:</label>
              <select id="set-llm-provider" class="w-full bg-dark-950 border border-gray-800 rounded p-1.5 text-gray-200">
                <option value="openrouter">OpenRouter (Önerilen)</option>
                <option value="litellm">LiteLLM Proxy</option>
                <option value="gemini">Google Gemini API</option>
                <option value="openai">OpenAI</option>
                <option value="groq">Groq High-Speed</option>
              </select>
            </div>
            <div>
              <label class="text-gray-400 block mb-1">Model Adı:</label>
              <input type="text" id="set-llm-model" value="google/gemini-2.0-flash-exp:free" class="w-full bg-dark-950 border border-gray-800 rounded p-1.5 font-num" />
            </div>
          </div>
          <div>
            <label class="text-gray-400 block mb-1">LLM API Anahtarı:</label>
            <input type="password" id="set-llm-key" placeholder="••••••••" class="w-full bg-dark-950 border border-gray-800 rounded p-1.5 font-num" />
          </div>
          <div class="text-[11px] text-gray-400">Ekonomik haber duygu analizi ve strateji onay katmanında kullanılır.</div>
        </div>
      </div>

      <!-- Accordion 4: Notifications & Blackout Shields -->
      <div class="bg-dark-900 border border-gray-800 rounded-lg shadow-xl overflow-hidden transition-all">
        <div onclick="toggleSettingsAccordion('acc-shields', event)" class="flex justify-between items-center p-3.5 bg-dark-900 hover:bg-dark-800/60 cursor-pointer select-none transition">
          <div class="flex items-center gap-2.5">
            <svg id="acc-shields-chevron" class="w-4 h-4 text-gray-400 transform transition-transform duration-200" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 9l-7 7-7-7"></path>
            </svg>
            <div class="flex items-center gap-2">
              <span class="font-bold text-gray-200 text-sm">4. Bildirimler & Piyasa Kalkanları</span>
              <span class="text-[10px] text-gray-400 font-mono bg-dark-950 px-2 py-0.5 rounded border border-gray-800">Telegram / News Blackout</span>
            </div>
          </div>
          <div class="flex items-center gap-2">
            <button type="button" onclick="event.stopPropagation(); testTarget('telegram')" class="text-[11px] bg-dark-950 hover:bg-gray-800 border border-gray-700 text-blue-400 px-2.5 py-1 rounded transition">
              Test Bildirimi Gönder
            </button>
          </div>
        </div>
        <div id="acc-shields-body" class="hidden p-4 border-t border-gray-800/70 bg-dark-950/40 space-y-3">
          <div class="grid grid-cols-1 md:grid-cols-2 gap-3">
            <div>
              <label class="text-gray-400 block mb-1">Telegram Bot Token:</label>
              <input type="password" id="set-tg-token" placeholder="••••••••" class="w-full bg-dark-950 border border-gray-800 rounded p-1.5 font-num" />
            </div>
            <div>
              <label class="text-gray-400 block mb-1">Telegram Chat ID:</label>
              <input type="text" id="set-tg-chat" placeholder="123456789" class="w-full bg-dark-950 border border-gray-800 rounded p-1.5 font-num" />
            </div>
          </div>
          <div class="grid grid-cols-1 md:grid-cols-2 gap-3">
            <div>
              <label class="text-gray-400 block mb-1">Haber Öncesi Karartma (Dk):</label>
              <input type="number" id="set-news-before" value="45" class="w-full bg-dark-950 border border-gray-800 rounded p-1.5 font-num" />
            </div>
            <div>
              <label class="text-gray-400 block mb-1">Haber Sonrası Karartma (Dk):</label>
              <input type="number" id="set-news-after" value="15" class="w-full bg-dark-950 border border-gray-800 rounded p-1.5 font-num" />
            </div>
          </div>
        </div>
      </div>

    </div>
```

**Step 2: Run tests to verify pass**

Run:
```bash
.venv/bin/pytest tests/test_ui_settings_accordion.py -v
```
Expected output:
```text
PASSED tests/test_ui_settings_accordion.py::test_ui_index_exists
PASSED tests/test_ui_settings_accordion.py::test_settings_accordion_elements_present_and_default_closed
PASSED tests/test_ui_settings_accordion.py::test_all_settings_input_ids_strictly_preserved
PASSED tests/test_ui_settings_accordion.py::test_test_target_buttons_prevent_event_propagation
4 passed
```

**Step 3: Commit**

```bash
git add ui/index.html
git commit -m "feat(ui): refactor settings view into independent collapsible accordions with rotating chevrons"
```

---

### Task 4: Verify Settings API End-to-End Compatibility

**Objective:** Run the full existing backend test suite to ensure that neither settings loading, settings saving, nor test connections have suffered regressions.

**Files:**
- Test: `tests/test_new_endpoints.py`
- Test: `tests/test_ui_settings_accordion.py`

**Step 1: Run comprehensive tests**

```bash
.venv/bin/pytest tests/test_ui_settings_accordion.py tests/test_new_endpoints.py -v
```
Expected output:
```text
All tests PASSED (0 failures)
```

---

### Task 5: Obsidian Memory Vault Documentation Sync (Per `.hermes.md`)

**Objective:** Document the UI accordion refactor in the Obsidian vault and update test logs according to the mandatory `.hermes.md` protocol.

**Files:**
- Modify: `vault/01_Mimari/01_Genel_Mimari_ve_Port_Haritasi.md` (or UI component architecture notes)
- Modify: `vault/04_Gelisme_ve_Hafiza/Uygulama_Fazi_ve_Test_Raporu.md`

**Step 1: Document in Vault**
Record:
- UI component: `#tab-settings` Accordion refactoring.
- Behavior: Default collapsed, independent toggle, chevron rotation.
- Updated total passed test count.

**Step 2: Run full regression test suite**
```bash
.venv/bin/pytest tests/
```

**Step 3: Commit**
```bash
git add vault/
git commit -m "docs(vault): record settings accordion UI architecture and test suite update"
```

---

## Risks, Tradeoffs, and Mitigations

1. **Risk:** Clicking "Bağlantıyı Test Et" triggers the parent accordion header click, collapsing the panel while waiting for test results.
   - **Mitigation:** Applied `event.stopPropagation()` directly on the button inline handler, plus an explicit tag-name check (`button`, `input`, `select`) in `toggleSettingsAccordion()`.
2. **Risk:** `loadSettingsForForm()` or `saveAllSettings()` fails if any input ID is altered.
   - **Mitigation:** Strict automated test in Task 1 asserts the exact presence of all 16 input element IDs.
3. **Risk:** User wants to quickly review all settings without opening each card one by one.
   - **Mitigation:** Added "Hepsini Aç" and "Hepsini Kapat" global helper buttons in the `#tab-settings` top bar.
