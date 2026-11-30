# Plan: Kokpit Sağ Pozisyon Kolonu, Karar Zinciri Puan Kartı ve POI Kartı Düzeni

## Goal
Canlı Kokpit'te sağ kolonu (`Algoritmik Pozisyon & Kurulum`) altında hiçbir alan olmadan yalnızca etkin emirlere ayırmak, sol kolondaki grafik altına `Teknik Analiz & Fırsat Radarı` yanına canlı bölüm puanlarını gösteren `Karar Zinciri Kartı` eklemek ve `Aktif POI & FVG Havuzu` kartını alt satıra almak.

## Current Context / Assumptions
Kod incelemesiyle doğrulanmış mevcut durum:
- `ui/index.html:194-335`:
  - Üst satırda `grid-cols-1 lg:grid-cols-3`: sol 2 kolon grafik, sağ 1 kolon `Algoritmik Pozisyon & Kurulum`.
  - Alt satırda `grid-cols-1 lg:grid-cols-3`: `cockpit-radar-card`, `cockpit-poi-card` ve `cockpit-logs-card` tam genişliğe yayılıyor; bu nedenle `cockpit-logs-card` sağdaki `Algoritmik Pozisyon & Kurulum` bölümünün hemen altında kalıyor.
- `src/execution/screener_engine.py:16`:
  - `SCORE_WEIGHTS = {"trend": 20, "pullback": 15, "rsi": 15, "order_block": 25, "fvg": 15, "displacement": 10}`.
  - `score_bars()` toplam `score` (0-100) değerini hesaplıyor ancak bölüm bazlı kırılımı (`score_breakdown`) `ScreenerCandidate` modelinde dışa aktarmıyor.
- `src/api/routes.py:97-108`: `/api/v1/screener/radar` tüm adayları `[c.model_dump() for c in candidates]` olarak döndürür; `ScreenerCandidate` üzerine eklenen `score_breakdown` alanı ek endpoint gerektirmeden canlı radara ve `cachedRadarData` nesnesine otomatik yansır.
- `tests/test_ui_sidebar.py:55-71`: `#cockpit-radar-card`, `#cockpit-poi-card`, `#cockpit-logs-card`, `#poi-list`, `#poi-count`, `#event-logs` öğelerinin `#tab-cockpit` içinde bulunmasını zorunlu kılar.

## Architecture / Proposed Approach
1. **Tek Kaynaktan Puan Kırılımı (`src/execution/screener_engine.py`):** `ScreenerCandidate` modeline `score_breakdown: Dict[str, int] = Field(default_factory=dict)` alanı eklenecek ve `score_bars()` içinde her puan adımı (`trend`, `pullback`, `rsi`, `order_block`, `fvg`, `displacement`) gerçek karar anında kaydedilecektir.
2. **Kokpit Grid & Yeni Kart (`ui/index.html`):** `#tab-cockpit` ana gövdesi `grid-cols-1 lg:grid-cols-3 gap-4 items-start` yapısına çevrilecektir:
   - **Sol 2 kolon (`lg:col-span-2 space-y-4`):** Üstte grafik, orta satırda yan yana `Teknik Analiz & Fırsat Radarı` (`#cockpit-radar-card`) + `Karar Zinciri Puanlama` (`#cockpit-chain-card`), alt satırda yan yana `Aktif POI & FVG Havuzu` (`#cockpit-poi-card`) + `Canlı Olay Logları` (`#cockpit-logs-card`).
   - **Sağ 1 kolon (`#cockpit-positions-panel`):** Yalnızca `Algoritmik Pozisyon & Kurulum` (`#active-position-card`), altında hiçbir kart veya alt alan olmadan yukarıdan aşağı etkin emirleri gösterir.

## Decisions

| Karar | Seçenekler | Önerilen Varsayılan |
|---|---|---|
| Bölüm puanı veri kaynağı | (A) `ScreenerCandidate.score_breakdown` alanını `score_bars()` içinden beslemek<br>(B) UI'da `reason` metnini regex ile ayrıştırmak | **(A) `score_bars()` içinden beslemek**: Tek karar zinciri kuralına uyar, sıfır sapma ve test edilebilir sözleşme sağlar. |
| Alt satır kart yerleşimi | (A) `lg:col-span-2` içinde 2x2 alt grid (Üst: Radar + Karar Zinciri, Alt: POI + Loglar)<br>(B) Logları sağ kolona almak | **(A) 2x2 alt grid**: Sağ kolonda pozisyonların altında hiçbir alan kalmaz; POI alta alınmış ve Radar yanında Karar Zinciri yer almış olur. |

## Step-by-Step Tasks

### Task 1 (RED): `score_breakdown` için birim testi yaz
**Dosya:** `tests/core/test_score_bars.py`
**Amaç:** `score_bars()` çıktısının `score_breakdown` alanında 6 `SCORE_WEIGHTS` anahtarını döndürdüğünü ve kırılım değerlerinin `SCORE_WEIGHTS` üst sınırları içinde olduğunu doğrulayan başarısız testi eklemek.

Önce `tests/core/test_score_bars.py` sonunu oku ve şu testi ekle:

```python
def test_score_bars_populates_score_breakdown():
    c = se.score_bars(
        "XAUUSD",
        load_bars("XAUUSD")[:50],
        TimeFrame.H1,
        now=datetime(2026, 11, 27, tzinfo=timezone.utc),
    )
    assert set(c.score_breakdown.keys()) == set(se.SCORE_WEIGHTS.keys())
    for k, max_w in se.SCORE_WEIGHTS.items():
        assert 0 <= c.score_breakdown[k] <= max_w
```

**Doğrulama (RED):**
```bash
PYTHONPATH=. .venv/bin/pytest tests/core/test_score_bars.py -q
```
**Beklenen çıktı:** `AttributeError: 'ScreenerCandidate' object has no attribute 'score_breakdown'` ile test başarısız olur (`1 failed`).

---

### Task 2 (GREEN): `ScreenerCandidate.score_breakdown` ve `score_bars()` güncellemesi
**Dosya:** `src/execution/screener_engine.py`

1. `ScreenerCandidate` sınıfına (satır ~41, `ob_created_at` altına) ekle:
```python
    # Bölüm bazlı canlı puan kırılımı (Kokpit Karar Zinciri kartı için)
    score_breakdown: Dict[str, int] = Field(default_factory=dict)
```
2. `score_bars()` içinde `score = 0` satırının hemen altına `breakdown = {k: 0 for k in SCORE_WEIGHTS}` ekle; her `score += SCORE_WEIGHTS[key]` satırında `breakdown[key] = SCORE_WEIGHTS[key]` ata ve `ScreenerCandidate(..., score_breakdown=breakdown)` olarak döndür (yetersiz veri dönüşünde de `score_breakdown={k: 0 for k in SCORE_WEIGHTS}`).

**Doğrulama (GREEN):**
```bash
PYTHONPATH=. .venv/bin/pytest tests/core/test_score_bars.py tests/core/test_characterization.py -q
```
**Beklenen çıktı:** Tüm testler yeşil.

---

### Task 3 (RED): Kokpit düzeni ve Karar Zinciri Kartı UI testini yaz
**Dosya:** `tests/test_ui_sidebar.py`
**Amaç:**
1. Sağdaki `#cockpit-positions-panel` altında `#cockpit-logs-card` veya başka kart olmadığını,
2. Sol `lg:col-span-2` konteyneri içinde üstte grafik, altında `#cockpit-radar-card` + `#cockpit-chain-card` ve onun altında `#cockpit-poi-card` + `#cockpit-logs-card` bulunduğunu,
3. `renderCockpitChainCard` fonksiyonu ve 6 bölüm (`ck-chain-trend`, `ck-chain-pullback`, `ck-chain-rsi`, `ck-chain-ob`, `ck-chain-fvg`, `ck-chain-disp`) kimliklerinin tanımlı olduğunu doğrulayan başarısız testi eklemek.

```python
def test_cockpit_layout_positions_only_right_and_chain_card_beside_radar():
    content = UI_INDEX_PATH.read_text(encoding="utf-8")

    cockpit_match = re.search(
        r'<div\s+id="tab-cockpit"[^>]*>(.*?)<div\s+id="tab-operations"',
        content,
        re.DOTALL,
    )
    assert cockpit_match is not None
    cockpit = cockpit_match.group(1)

    # Sağ pozisyon paneli en sonda (altında başka kart yok)
    pos_idx = cockpit.index('id="cockpit-positions-panel"')
    assert pos_idx > cockpit.index('id="cockpit-radar-card"')
    assert pos_idx > cockpit.index('id="cockpit-chain-card"')
    assert pos_idx > cockpit.index('id="cockpit-poi-card"')
    assert pos_idx > cockpit.index('id="cockpit-logs-card"')

    # Radar ve Karar Zinciri aynı satırda, POI onların altında
    assert cockpit.index('id="cockpit-radar-card"') < cockpit.index('id="cockpit-chain-card"')
    assert cockpit.index('id="cockpit-chain-card"') < cockpit.index('id="cockpit-poi-card"')

    # Karar Zinciri Kartı bölüm puanı alanları ve JS render fonksiyonu
    for elem_id in (
        "ck-chain-symbol",
        "ck-chain-total-score",
        "ck-chain-trend",
        "ck-chain-pullback",
        "ck-chain-rsi",
        "ck-chain-ob",
        "ck-chain-fvg",
        "ck-chain-disp",
    ):
        assert f'id="{elem_id}"' in cockpit, f"{elem_id} Karar Zinciri kartında bulunmalıdır."

    assert "function renderCockpitChainCard" in content
```

**Doğrulama (RED):**
```bash
PYTHONPATH=. .venv/bin/pytest tests/test_ui_sidebar.py -q
```
**Beklenen çıktı:** `test_cockpit_layout_positions_only_right_and_chain_card_beside_radar` testinin `ValueError`/`AssertionError` ile başarısız olması (`1 failed`).

---

### Task 4 (GREEN): `ui/index.html` Kokpit Grid'ini yeniden düzenle ve Karar Zinciri Kartını ekle
**Dosya:** `ui/index.html`

1. **HTML Düzeni (`<!-- Chart & SMC Visualizer Grid -->` bloğundan `<!-- 3. Kolon: Canlı Olay Logları -->` bitimine kadar):**
   - Dış sarmalayıcıyı `<div class="grid grid-cols-1 lg:grid-cols-3 gap-4 items-start">` yap.
   - Sol `lg:col-span-2 space-y-4` içine:
     - Mevcut Grafik kutusu (`<!-- Chart Box -->`)
     - Satır 1 (`<div class="grid grid-cols-1 md:grid-cols-2 gap-4">`):
       - Mevcut `#cockpit-radar-card`
       - Yeni `#cockpit-chain-card`: başlıkta `⛓️ Karar Zinciri Puanlama` + `#ck-chain-symbol` + `#ck-chain-total-score`, gövdede 6 bölüm satırı (`Trend (50 SMA)` `#ck-chain-trend`, `10 EMA Pullback` `#ck-chain-pullback`, `RSI Bölgesi` `#ck-chain-rsi`, `Order Block (OB)` `#ck-chain-ob`, `FVG Dengesizliği` `#ck-chain-fvg`, `Displacement` `#ck-chain-disp`), RSI tavan uyarı alanı (`#ck-chain-cap-note`) ve alt satırda `#ck-chain-verdict`.
     - Satır 2 (`<div class="grid grid-cols-1 md:grid-cols-2 gap-4">`):
       - Mevcut `#cockpit-poi-card`
       - Mevcut `#cockpit-logs-card`
   - Sağ `lg:col-span-1` (sütunun kendisi):
     - `<div id="cockpit-positions-panel" class="bg-dark-900 border border-gray-800 rounded p-3 flex flex-col shadow-xl">` içinde yalnızca `Algoritmik Pozisyon & Kurulum` başlığı ve `#active-position-card` (altında başka hiçbir alan yok).

2. **JS Render (`renderCockpitChainCard(symbol)`):**
   - `renderCockpitRadarAnalysis(symbol)` sonuna `renderCockpitChainCard(sym);` çağrısını ekle.
   - `startApp()` içinde `currentSymbol = currentWatchlist[0]` atamasının ardından `#ck-chain-symbol` metnini de güncelle.
   - `renderCockpitChainCard(symbol)` fonksiyonu `cachedRadarData[sym]` içindeki `score_breakdown` (`trend/20`, `pullback/15`, `rsi/15`, `order_block/25`, `fvg/15`, `displacement/10`) değerlerini canlı renklendirme (puan aldıysa yeşil/mavi bar & yazı, 0 ise gri) ile basar; `sum(breakdown) > cand.score` ise RSI aşırı bölge tavanı (`#ck-chain-cap-note`) bilgisini gösterir ve `lastPipeline` varsa sembolün canlı zincir adımını (`#ck-chain-verdict`) yazar.

**Doğrulama (GREEN + HTML Tag Dengesi):**
```bash
PYTHONPATH=. .venv/bin/pytest tests/test_ui_sidebar.py tests/test_ui_strategy_accordion.py tests/core/test_score_bars.py -q
.venv/bin/python -c "s=open('ui/index.html').read(); print('div open/close:', s.count('<div'), s.count('</div>'))"
```
**Beklenen çıktı:** Tüm testler yeşil, `<div` ve `</div>` sayıları eşit.

---

### Task 5: Tam test paketi ve Vault senkronizasyonu
1. `PYTHONPATH=. .venv/bin/pytest tests -q` çalıştır (`487 passed`).
2. `vault/04_Gelisme_ve_Hafiza/Uygulama_Fazi_ve_Test_Raporu.md` (`toplam_test:: 487_passed`) ve `vault/04_Gelisme_ve_Hafiza/Etkin_Pariteler_Kenar_Cubugu_ve_Kokpit_Grid_2026-11-27.md` dosyalarını güncelle.

## Acceptance Criteria
1. Sağdaki `Algoritmik Pozisyon & Kurulum` kolonunun altında hiçbir kart/alan bulunmaz; yukarıdan aşağı yalnızca etkin emirler listelenir.
2. `Teknik Analiz & Fırsat Radarı` kartının hemen yanında `Karar Zinciri Puanlama` kartı yer alır ve 6 bölümün canlı puanını (`Trend 20`, `Pullback 15`, `RSI 15`, `OB 25`, `FVG 15`, `Displacement 10`) tek tek gösterir.
3. `Aktif POI & FVG Havuzu` ve `Canlı Olay Logları` grafik altındaki 2. satırda yer alır.
4. Tüm testler (`487 passed`) yeşil geçer.

## Deploy & Verification Steps
1. `uvicorn` sürecini yeniden başlat (`kill <pid>`, `run_server.sh` yeniden başlatır) çünkü `src/execution/screener_engine.py` değişti.
2. `curl -sf http://127.0.0.1:8000/api/v1/screener/radar?scan_now=true` çıktısında `score_breakdown` alanının geldiğini doğrula.
3. Headless Chromium ile `http://127.0.0.1:8000/` üzerinde `#cockpit-chain-card` puanlarının canlı dolduğunu ve `#cockpit-positions-panel` altında başka alan kalmadığını doğrula.

## Risks, Tradeoffs, and Open Questions
- **Eski önbellek tarama verisi:** `uvicorn` yeniden başlatıldıktan hemen sonra ilk `/api/v1/screener/radar` çağrısı `score_breakdown` üretir; önceki bellek önbelleği restart ile temizlenmiş olacağı için tüm semboller taze `score_breakdown` ile dolar.
