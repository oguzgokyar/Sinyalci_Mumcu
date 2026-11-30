# Plan: Kokpit ve İşlemler Açık Emirler Alanlarının Tam Yükseklik ve Sadece Etkin Emirleri Gösterecek Şekilde Düzenlenmesi

## Goal
Canlı Kokpit'teki "Algoritmik Pozisyon & Kurulum" panelinin altındaki alt bilgi alanını kaldırarak yukarıdan aşağı yalnızca etkin emirleri göstermesini sağlamak ve "İşlemler & Sinyaller" sekmesindeki "Açık Sanal İşlemler" listesini kaydırma çubuğu (`max-h-[380px] overflow-y-auto`) olmadan tam yükseklikte alt alta görünür hâle getirmek.

## Current Context / Assumptions
Kod incelemesiyle doğrulanmış mevcut yapı (`ui/index.html`):
- **Canlı Kokpit — `Algoritmik Pozisyon & Kurulum` (`ui/index.html:223-243`):**
  - Dış kart `class="bg-dark-900 border border-gray-800 rounded p-3 flex flex-col justify-between shadow-xl"` kullanıyor.
  - `#active-position-card` altında `Otopilot SL/TP1 infaz takibi aktif` ve `Altın: 100oz • FX: 100k` bilgisini gösteren bir alt bilgi (`footer`) `<div>` bloğu (`ui/index.html:239-242`) yer alıyor ve `justify-between` ile kartın en altına itiliyor.
  - Grafik altındaki 3'lü grid (`#cockpit-radar-card`, `#cockpit-poi-card`, `#cockpit-logs-card`) `tests/test_ui_sidebar.py::test_cockpit_three_column_grid_elements` tarafından korunmaktadır ve dokunulmayacaktır.
- **İşlemler & Sinyaller — `Açık Sanal İşlemler` (`ui/index.html:423-439`):**
  - `#op-positions-container` öğesi `class="space-y-2 overflow-y-auto max-h-[380px] text-xs"` sınıflarına sahip; bu nedenle 380px üzerinde dikey kaydırma (`scroll`) açılıyor ve tüm açık emirler tek bakışta alt alta görünmüyor.
- `tests/` altında `op-positions-container`, `active-position-card` veya `Otopilot SL/TP1 infaz takibi aktif` için mevcut bir test bulunmuyor.

## Architecture / Proposed Approach
`ui/index.html` içinde iki hedefli HTML düzenlemesi yapılacaktır: (1) Kokpit sağ pozisyon panelinden alt bilgi (`Otopilot SL/TP1 infaz takibi aktif` / `Altın: 100oz • FX: 100k`) bloğu kaldırılıp kart `flex flex-col` yapısına çevrilerek yukarıdan aşağı yalnızca başlık ve `#active-position-card` (etkin emirler) gösterilecek, (2) İşlemler sekmesindeki `#op-positions-container` üzerinden `overflow-y-auto max-h-[380px]` sınıfları kaldırılarak tüm açık işlemlerin tam yükseklikte alt alta listelenmesi sağlanacaktır.

## Decisions

| Karar | Seçenekler | Önerilen Varsayılan |
|---|---|---|
| Kokpit pozisyon paneli alt alanı | (A) Alt bilgi `<div>` bloğunu tamamen kaldırmak ve `justify-between` yerine `flex flex-col` kullanmak<br>(B) Yalnızca metni gizlemek | **(A) Tamamen kaldırmak**: Altında boş alan veya ayırıcı çizgi kalmaz, yalnızca etkin emirler yukarıdan aşağı sıralanır. |
| İşlemler sekmesi `Açık Sanal İşlemler` yüksekliği | (A) `#op-positions-container`'dan `overflow-y-auto max-h-[380px]` kaldırmak<br>(B) `max-h` değerini büyütmek | **(A) Kaldırmak**: Scroll kaydırmasız tam yükseklik gereksinimini doğrudan karşılar. |

## Step-by-Step Tasks

### Task 1 (RED): UI testine Kokpit ve İşlemler pozisyon listesi doğrulamalarını ekle
**Dosya:** `tests/test_ui_sidebar.py`
**Amaç:** Kokpit `Algoritmik Pozisyon & Kurulum` altında alt bilgi alanı bulunmadığını ve İşlemler sekmesindeki `#op-positions-container` üzerinde `overflow-y-auto` / `max-h-[380px]` olmadığını doğrulayan başarısız testi yazmak.

`tests/test_ui_sidebar.py` dosyasının sonuna aşağıdaki testi ekle:

```python
def test_cockpit_and_operations_positions_full_height_without_footer_or_scroll():
    content = UI_INDEX_PATH.read_text(encoding="utf-8")

    # 1. Kokpit 'Algoritmik Pozisyon & Kurulum' altında ekstra alt bilgi alanı olmamalı
    assert "Otopilot SL/TP1 infaz takibi aktif" not in content, (
        "Algoritmik Pozisyon & Kurulum altında alt bilgi alanı bulunmamalıdır."
    )
    assert "Altın: 100oz • FX: 100k" not in content, (
        "Algoritmik Pozisyon & Kurulum altında sözleşme boyutu alt alanı bulunmamalıdır."
    )

    # 2. İşlemler & Sinyaller 'Açık Sanal İşlemler' scroll kısıtı olmadan tam yükseklik olmalı
    op_pos_match = re.search(
        r'<div\s+id="op-positions-container"\s+class="([^"]*)"',
        content,
    )
    assert op_pos_match is not None, "#op-positions-container elementi bulunmalıdır."
    op_pos_classes = op_pos_match.group(1)
    assert "overflow-y-auto" not in op_pos_classes, (
        "#op-positions-container üzerinde dikey scroll (overflow-y-auto) olmamalıdır."
    )
    assert "max-h-" not in op_pos_classes, (
        "#op-positions-container üzerinde sabit max-h kısıtı olmamalıdır."
    )
```

**Doğrulama (RED):**
```bash
PYTHONPATH=. .venv/bin/pytest tests/test_ui_sidebar.py -q
```
**Beklenen çıktı:** `test_cockpit_and_operations_positions_full_height_without_footer_or_scroll` testinin `AssertionError` ile başarısız olması (`1 failed`).

---

### Task 2 (GREEN): `ui/index.html` içinde Kokpit ve İşlemler açık emirler alanlarını güncelle
**Dosya:** `ui/index.html`

1. **Çapa 1 (`<!-- Active Trades & Position Card (1 col) -->`):**
Mevcut bloğu:
```html
      <!-- Active Trades & Position Card (1 col) -->
      <div class="bg-dark-900 border border-gray-800 rounded p-3 flex flex-col justify-between shadow-xl">
        <div>
          <div class="flex items-center justify-between border-b border-gray-800 pb-2 mb-3">
            <h3 class="text-xs font-bold uppercase tracking-wider text-gray-300">Algoritmik Pozisyon & Kurulum</h3>
            <span class="text-[11px] text-emerald-400 bg-emerald-950 border border-emerald-800 px-2 py-0.5 rounded font-bold">12-72h Swing</span>
          </div>

          <div id="active-position-card" class="space-y-2.5">
            <div class="bg-dark-950 border border-gray-800 p-3 rounded text-center text-xs text-gray-400">
              <div class="text-blue-400 font-bold mb-1">Açık İşlem Yok</div>
              <div class="text-[11px] text-gray-400">Piyasa taranıyor, onaylanan kurulum bekleniyor.</div>
            </div>
          </div>
        </div>

        <div class="pt-2 border-t border-gray-800/80 flex items-center justify-between text-[10px] text-gray-500 mt-3">
          <span>Otopilot SL/TP1 infaz takibi aktif</span>
          <span class="text-blue-400 font-num">Altın: 100oz • FX: 100k</span>
        </div>
      </div>
```

Aşağıdaki ile değiştir:
```html
      <!-- Active Trades & Position Card (1 col) -->
      <div class="bg-dark-900 border border-gray-800 rounded p-3 flex flex-col shadow-xl">
        <div class="flex items-center justify-between border-b border-gray-800 pb-2 mb-3">
          <h3 class="text-xs font-bold uppercase tracking-wider text-gray-300">Algoritmik Pozisyon & Kurulum</h3>
          <span class="text-[11px] text-emerald-400 bg-emerald-950 border border-emerald-800 px-2 py-0.5 rounded font-bold">12-72h Swing</span>
        </div>

        <div id="active-position-card" class="space-y-2.5">
          <div class="bg-dark-950 border border-gray-800 p-3 rounded text-center text-xs text-gray-400">
            <div class="text-blue-400 font-bold mb-1">Açık İşlem Yok</div>
            <div class="text-[11px] text-gray-400">Piyasa taranıyor, onaylanan kurulum bekleniyor.</div>
          </div>
        </div>
      </div>
```

2. **Çapa 2 (`id="op-positions-container"`):**
Mevcut satırı:
```html
        <div id="op-positions-container" class="space-y-2 overflow-y-auto max-h-[380px] text-xs">
```
Aşağıdaki ile değiştir:
```html
        <div id="op-positions-container" class="space-y-2 text-xs">
```

**Doğrulama (GREEN + HTML Tag Dengesi):**
```bash
PYTHONPATH=. .venv/bin/pytest tests/test_ui_sidebar.py tests/test_ui_strategy_accordion.py -q
.venv/bin/python -c "s=open('ui/index.html').read(); print('div open/close:', s.count('<div'), s.count('</div>'))"
```
**Beklenen çıktı:** Tüm UI testleri yeşil (`17 passed`), `<div` ve `</div>` sayıları birbirine eşit.

---

### Task 3: Tam test paketi ve Vault senkronizasyonu
1. Tüm test paketini çalıştır:
   ```bash
   PYTHONPATH=. .venv/bin/pytest tests -q
   ```
   **Beklenen çıktı:** Tüm testler hatasız geçer (`485 passed`).
2. Vault güncellemesi:
   - `vault/04_Gelisme_ve_Hafiza/Uygulama_Fazi_ve_Test_Raporu.md` (`toplam_test:: 485_passed`) ve `vault/04_Gelisme_ve_Hafiza/Etkin_Pariteler_Kenar_Cubugu_ve_Kokpit_Grid_2026-11-27.md` dosyalarını güncelle.

## Acceptance Criteria
1. Canlı Kokpit'te "Algoritmik Pozisyon & Kurulum" kartının altında herhangi bir alt bilgi alanı yoktur; kart yukarıdan aşağı yalnızca başlık ve etkin emirleri gösterir.
2. "İşlemler & Sinyaller" sekmesinde "Açık Sanal İşlemler" bölümü sabit yükseklik/scroll olmadan tam yüksekliktedir ve tüm açık emirler alt alta görünür.
3. `tests/test_ui_sidebar.py` ve tam `pytest` paketi yeşil geçer, `ui/index.html` `<div>` açılış/kapanış sayıları eşittir.

## Deploy & Verification Steps
1. `curl -s http://127.0.0.1:8000/ | grep -n "op-positions-container"` ile canlı HTML'de `overflow-y-auto` ve `max-h-[380px]` olmadığını doğrula.
2. `curl -s http://127.0.0.1:8000/ | grep -c "Otopilot SL/TP1 infaz takibi aktif"` çıktısının `0` olduğunu doğrula.

## Risks, Tradeoffs, and Open Questions
- **Çok sayıda açık emir durumu:** Her iki alanda da scroll kaldırıldığı için aynı anda çok sayıda açık pozisyon olursa sayfa dikey olarak uzar (kullanıcı isteği doğrultusunda beklenen davranış budur).
