# Sinyalci Mumcu — 12-72h Forex & Emtia AI/SMC Algo-Trading Sistemi Uygulama Planı

> **For Hermes:** Use `subagent-driven-development` skill to implement this plan task-by-task.

**Goal:** 12-72 saatlik vadede Forex (EURUSD, GBPUSD) ve Emtia (XAUUSD) piyasalarında kurumsal Order Block (OB), Fair Value Gap (FVG), İnducement (IDM), SMT Divergence, Gaussian HMM piyasa rejimi ve CatBoost kurulum skorlamasını birleştiren; sıfır lookahead-bias güvenceli, FastAPI/SQLite/DuckDB/Redis tabanlı uçtan uca prodüksiyon seviyesinde algoritmik ticaret sistemi ve web kokpitini inşa etmek.

**Architecture:** Sistem; asenkron olay güdümlü mikro boru hatları (Async Event-Driven Micro-Pipelines) ve paylaşılan durum (Blackboard) deseni üzerinde çalışır. MT5/cTrader üzerinden beslenen barlar kapandıkça (`close[1]`) Polars vektörel SMC/SMT motoru tetiklenir, AI katmanı (HMM + CatBoost) ve haber kalkanı onay verirse 11 aşamalı durum makinesi (FSM) broker tarafında zorunlu Hard Stop-Loss ve 1:2.0R risksizleştirme (Breakeven) ile emirleri yönetir.

**Tech Stack:** Python 3.11+, Polars, FastAPI, Uvicorn, uvloop, Pydantic v2, Redis, SQLite (WAL), DuckDB, CatBoost, hmmlearn, MetaTrader5 API, React, TypeScript, TailwindCSS, TradingView Lightweight Charts v4.

---

## Aşama 1: Temel Veri Modelleri, Konfigürasyon ve Test Altyapısı

### Task 1.1: Temel Tip ve Veri Modellerinin (Pydantic v2) Tanımlanması

**Objective:** Bar, Swing, FVG, Order Block, SMT ve İşlem durumlarını temsil eden katı tipli Pydantic v2 modellerini oluşturmak.

**Files:**
- Create: `src/common/types.py`
- Test: `tests/test_types.py`

**Step 1: Write failing test**
```python
# tests/test_types.py
import pytest
from datetime import datetime, timezone
from src.common.types import OHLCVBar, TimeFrame, OrderBlock, FVG, Direction

def test_ohlcv_bar_validation():
    bar = OHLCVBar(
        symbol="EURUSD",
        timeframe=TimeFrame.H1,
        timestamp=datetime(2026, 11, 24, 10, 0, tzinfo=timezone.utc),
        open=1.0500,
        high=1.0550,
        low=1.0480,
        close=1.0530,
        volume=1250.0
    )
    assert bar.high >= bar.low
    assert bar.symbol == "EURUSD"

def test_fvg_consequent_encroachment():
    fvg = FVG(
        symbol="XAUUSD",
        timeframe=TimeFrame.H1,
        direction=Direction.BULLISH,
        top=2650.0,
        bottom=2640.0,
        created_at=datetime.now(timezone.utc)
    )
    assert fvg.consequent_encroachment == 2645.0
```

**Step 2: Run test to verify failure**
Run: `pytest tests/test_types.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'src.common.types'`

**Step 3: Write minimal implementation**
```python
# src/common/types.py
from enum import Enum
from datetime import datetime
from pydantic import BaseModel, Field, model_validator

class TimeFrame(str, Enum):
    M1 = "M1"
    M5 = "M5"
    M15 = "M15"
    H1 = "H1"
    H4 = "H4"
    D1 = "D1"

class Direction(str, Enum):
    BULLISH = "BULLISH"
    BEARISH = "BEARISH"

class FSMState(str, Enum):
    BOOT = "BOOT"
    SCAN_BIAS = "SCAN_BIAS"
    POI_MAPPING = "POI_MAPPING"
    WAIT_POI_TAP = "WAIT_POI_TAP"
    LTF_CONFIRMATION = "LTF_CONFIRMATION"
    AI_VALIDATION = "AI_VALIDATION"
    ORDER_DISPATCH = "ORDER_DISPATCH"
    PENDING_ACTIVE = "PENDING_ACTIVE"
    IN_POSITION = "IN_POSITION"
    RISK_FREE_SCALE = "RISK_FREE_SCALE"
    RUNNER_TRAIL = "RUNNER_TRAIL"
    POST_TRADE = "POST_TRADE"

class OHLCVBar(BaseModel):
    symbol: str
    timeframe: TimeFrame
    timestamp: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float

    @model_validator(mode="after")
    def validate_high_low(self):
        if self.high < self.low:
            raise ValueError(f"High ({self.high}) cannot be lower than Low ({self.low})")
        return self

class FVG(BaseModel):
    symbol: str
    timeframe: TimeFrame
    direction: Direction
    top: float
    bottom: float
    created_at: datetime
    mitigated: bool = False
    mitigated_at: datetime | None = None

    @property
    def consequent_encroachment(self) -> float:
        return (self.top + self.bottom) / 2.0

class OrderBlock(BaseModel):
    symbol: str
    timeframe: TimeFrame
    direction: Direction
    top: float
    bottom: float
    open_price: float
    close_price: float
    created_at: datetime
    has_swept_liquidity: bool = False
    is_extreme: bool = False
    is_decisional: bool = False
    mitigated: bool = False
    invalidated: bool = False

    @property
    def mean_threshold(self) -> float:
        return (self.open_price + self.close_price) / 2.0
```

**Step 4: Run test to verify pass**
Run: `pytest tests/test_types.py -v`
Expected: PASS — `2 passed`

**Step 5: Commit**
```bash
git add src/common/types.py tests/test_types.py
git commit -m "feat(core): add core Pydantic data models and enums"
```

---

### Task 1.2: Konfigürasyon Yöneticisi ve YAML Doğrulayıcı

**Objective:** `config.yaml` ve `instruments.yaml` dosyalarını yükleyen, parite bazlı spread/swap sınırlarını ve risk katsayılarını doğrulayan config modülü inşa etmek.

**Files:**
- Create: `src/common/config.py`
- Create: `config/config.yaml`
- Create: `config/instruments.yaml`
- Test: `tests/test_config.py`

**Step 1: Write failing test**
```python
# tests/test_config.py
from src.common.config import load_app_config

def test_load_config():
    config = load_app_config()
    assert config.risk.max_risk_per_trade == 0.01
    assert "XAUUSD" in config.instruments
    assert config.instruments["XAUUSD"].max_spread_pips == 3.5
```

**Step 2: Run test to verify failure**
Run: `pytest tests/test_config.py -v`
Expected: FAIL — `ModuleNotFoundError`

**Step 3: Write minimal implementation**
`src/common/config.py` içinde Pydantic Settings ve PyYAML ile yükleme fonksiyonu yazılır.

**Step 4: Run test to verify pass**
Run: `pytest tests/test_config.py -v`
Expected: PASS

**Step 5: Commit**
```bash
git add src/common/config.py config/ tests/test_config.py
git commit -m "feat(config): add YAML config loaders and instrument settings"
```

---

## Aşama 2: Veri Akışı ve Çoklu Zaman Dilimi Bar Sentezleyici (Lookahead-Free)

### Task 2.1: Deterministik Bar Sentezleyici (BarSynthesizer)

**Objective:** M1 barlarından deterministik olarak M15, H1, H4 ve D1 barlarını inşa eden ve bar ancak tamamlandığında `on_bar_close` sinyali üreten sıfır lookahead motorunu kodlamak.

**Files:**
- Create: `src/ingestion/bar_synthesizer.py`
- Test: `tests/test_bar_synthesizer.py`

**Step 1: Write failing test**
```python
# tests/test_bar_synthesizer.py
from datetime import datetime, timezone, timedelta
from src.common.types import OHLCVBar, TimeFrame
from src.ingestion.bar_synthesizer import BarSynthesizer

def test_m15_synthesis_triggers_only_on_close():
    closed_bars = []
    synthesizer = BarSynthesizer(target_timeframe=TimeFrame.M15, on_close=lambda b: closed_bars.append(b))
    
    start = datetime(2026, 11, 24, 10, 0, tzinfo=timezone.utc)
    for i in range(14):
        synthesizer.feed_m1(OHLCVBar(
            symbol="EURUSD", timeframe=TimeFrame.M1,
            timestamp=start + timedelta(minutes=i),
            open=1.0500, high=1.0510, low=1.0495, close=1.0505, volume=10.0
        ))
    assert len(closed_bars) == 0  # 15. dakika dolmadan bar kapanmamalı!

    # 15. dakika barı gelir
    synthesizer.feed_m1(OHLCVBar(
        symbol="EURUSD", timeframe=TimeFrame.M1,
        timestamp=start + timedelta(minutes=14),
        open=1.0505, high=1.0520, low=1.0500, close=1.0515, volume=15.0
    ))
    # 16. dakikanın ilk tick/barı geldiğinde 10:00-10:15 barı resmen kapatılır
    synthesizer.feed_m1(OHLCVBar(
        symbol="EURUSD", timeframe=TimeFrame.M1,
        timestamp=start + timedelta(minutes=15),
        open=1.0515, high=1.0518, low=1.0510, close=1.0512, volume=8.0
    ))
    assert len(closed_bars) == 1
    assert closed_bars[0].high == 1.0520
    assert closed_bars[0].low == 1.0495
```

**Step 2: Run test to verify failure**
Run: `pytest tests/test_bar_synthesizer.py -v`
Expected: FAIL

**Step 3: Write minimal implementation**
`src/ingestion/bar_synthesizer.py` dosyasında `BarSynthesizer` sınıfını kodlamak.

**Step 4: Run test to verify pass**
Run: `pytest tests/test_bar_synthesizer.py -v`
Expected: PASS

**Step 5: Commit**
```bash
git add src/ingestion/bar_synthesizer.py tests/test_bar_synthesizer.py
git commit -m "feat(ingestion): implement lookahead-free bar synthesizer"
```

---

### Task 2.2: Katmanlı Depolama Entegrasyonu (Redis Cache + SQLite WAL + DuckDB)

**Objective:** Redis'te anlık son 1000 barı tutan, gerçekleşen işlemleri SQLite'a kaydeden ve tarihi barları DuckDB Parquet olarak arşivleyen depolama adaptörünü yazmak.

**Files:**
- Create: `src/storage/db_manager.py`
- Test: `tests/test_storage.py`

**Step 1: Write failing test & Step 2-4 TDD cycle:**
SQLite WAL modunda tablo oluşturma, Redis test mock'u ve DuckDB append sorgularını doğrula.

**Step 5: Commit:**
```bash
git add src/storage/db_manager.py tests/test_storage.py
git commit -m "feat(storage): implement Redis, SQLite WAL and DuckDB storage tiering"
```

---

## Aşama 3: Polars Destekli SMC ve SMT Çekirdek Motoru

### Task 3.1: Displacement ve Adaptif Fair Value Gap (FVG) Tespiti

**Objective:** 3 mumlu dengesizlik formülünü ve $GapSize \ge 0.5 \times ATR$ adaptif boyut filtresini Polars ile hesaplayan modülü yazmak.

**Files:**
- Create: `src/smc/fvg_engine.py`
- Test: `tests/test_fvg_engine.py`

**Step 1: Write failing test**
`tests/test_fvg_engine.py` içinde sentetik veriyle Bullish ve Bearish FVG, Consequent Encroachment (%50) ve mitigasyon durumlarını doğrula.

**Step 2-4: TDD implementasyonu ve doğrulaması.**

**Step 5: Commit:**
```bash
git add src/smc/fvg_engine.py tests/test_fvg_engine.py
git commit -m "feat(smc): implement adaptive FVG detection and mitigation engine"
```

---

### Task 3.2: Swing Fraktalları, BOS, CHoCH ve İnducement (IDM) Tespiti

**Objective:** N-bar fraktal swingleri, sadece mum gövde kapanışıyla tetiklenen BOS/CHoCH kırılımlarını ve Photon Trading'in "ilk iç tepe/dip tuzaktır" İnducement (IDM) kuralını kodlamak.

**Files:**
- Create: `src/smc/structure_engine.py`
- Test: `tests/test_structure_engine.py`

**Step 1: Write failing test & Step 2-4 TDD cycle:**
Fitil ile delme (Sweep) durumunda BOS oluşmadığını, sadece gövde kapanışında BOS üretildiğini ve ilk OB'nin IDM olarak işaretlendiğini doğrula.

**Step 5: Commit:**
```bash
git add src/smc/structure_engine.py tests/test_structure_engine.py
git commit -m "feat(smc): implement mechanical BOS/CHoCH and Inducement filter"
```

---

### Task 3.3: TTrades CISD (Change in State of Delivery) Tetikleme Motoru

**Objective:** M15 zaman diliminde fiyat POI'ye dokunduğunda ardışık ters renkli mum serisi üzerine gövdeyle kapanan CISD mumunu tespit eden modülü kodlamak.

**Files:**
- Create: `src/smc/cisd_trigger.py`
- Test: `tests/test_cisd_trigger.py`

**Step 1-4 TDD cycle:** CISD boolean tetikleyicisini doğrula.

**Step 5: Commit:**
```bash
git add src/smc/cisd_trigger.py tests/test_cisd_trigger.py
git commit -m "feat(smc): implement TTrades CISD execution trigger"
```

---

### Task 3.4: SMT Divergence (Çapraz Varlık Uyumsuzluğu) Motoru

**Objective:** EURUSD vs DXY ve XAUUSD vs US10Y tepe/dip ayrışmalarını tespit ederek A+ sinyal çarpanı üreten motoru kodlamak.

**Files:**
- Create: `src/smc/smt_engine.py`
- Test: `tests/test_smt_engine.py`

**Step 1-4 TDD cycle:** DXY yeni tepe yaparken EURUSD yeni dip yapamadığında SMT Bullish sinyalinin üretildiğini doğrula.

**Step 5: Commit:**
```bash
git add src/smc/smt_engine.py tests/test_smt_engine.py
git commit -m "feat(smc): implement SMT divergence correlation engine"
```

---

## Aşama 4: AI Rejim Tespiti, Makro Karartma ve Setup Skorlama

### Task 4.1: Gaussian HMM Piyasa Rejim Sınıflandırıcı (`hmmlearn`)

**Objective:** Volatilite ve getiriler üzerinden piyasayı 3 rejime (Range, Trend, Şok) ayıran ve Şok rejiminde sinyal bloklayan HMM modülünü yazmak.

**Files:**
- Create: `src/ml/regime_hmm.py`
- Test: `tests/test_regime_hmm.py`

**Step 1-4 TDD cycle:** Sentetik volatilite sıçramasında durum 2 (Şok) üretildiğini ve işlem izninin False döndüğünü doğrula.

**Step 5: Commit:**
```bash
git add src/ml/regime_hmm.py tests/test_regime_hmm.py
git commit -m "feat(ml): implement Gaussian HMM market regime classifier"
```

---

### Task 4.2: Makroekonomik Takvim ve Haber Karartma Kalkanı (News Guard)

**Objective:** ForexFactory / TradingEconomics API'sinden yüksek etkili kırmızı haberleri çeken, haberden 45 dk önce ve 15 dk sonra işlem alımını donduran modülü kodlamak.

**Files:**
- Create: `src/ml/news_guard.py`
- Test: `tests/test_news_guard.py`

**Step 1-4 TDD cycle:** Kırmızı haber penceresinde `is_blackout_active == True` döndüğünü doğrula.

**Step 5: Commit:**
```bash
git add src/ml/news_guard.py tests/test_news_guard.py
git commit -m "feat(guards): implement high-impact news blackout guard"
```

---

### Task 4.3: CatBoost Setup Skorlama Modeli Entegrasyonu

**Objective:** SMC kurulumlarını 12 faktör üzerinden puanlayıp $P(\text{Win} \ge 1:2R) \ge 0.68$ koşulunu denetleyen modeli bağlamak.

**Files:**
- Create: `src/ml/setup_scorer.py`
- Test: `tests/test_setup_scorer.py`

**Step 1-4 TDD cycle:** Model çıktısının eşik kontrolünü doğrula.

**Step 5: Commit:**
```bash
git add src/ml/setup_scorer.py tests/test_setup_scorer.py
git commit -m "feat(ml): implement CatBoost setup scoring engine"
```

---

## Aşama 5: 11 Aşamalı Durum Makinesi (FSM) ve Risk Yürütme Motoru

### Task 5.1: Finite State Machine (FSM) Çekirdeği

**Objective:** `SCAN_BIAS` $\to$ `WAIT_POI_TAP` $\to$ `LTF_CONFIRMATION` $\to$ `IN_POSITION` $\to$ `RISK_FREE_SCALE` geçişlerini yöneten durum makinesini kodlamak.

**Files:**
- Create: `src/execution/state_machine.py`
- Test: `tests/test_state_machine.py`

**Step 1-4 TDD cycle:** Sentetik fiyat akışıyla durum makinesi adımlarını uçtan uca simüle et.

**Step 5: Commit:**
```bash
git add src/execution/state_machine.py tests/test_state_machine.py
git commit -m "feat(execution): implement 11-step trading finite state machine"
```

---

### Task 5.2: Risk Motoru, Dinamik ATR Stop ve Kademeli Kâr Alımı

**Objective:** Sabit %0.75-1.0 sermaye riski ile dinamik lot hesaplayan, 1:2.0R seviyesinde pozisyonun %50'sini kapatıp Stop-Loss'u `Giriş + 1 pip (BE)` seviyesine çeken ve XAUUSD Çarşamba Triple Swap / Cuma 20:00 UTC kalkanlarını yöneten risk yöneticisini kodlamak.

**Files:**
- Create: `src/execution/risk_manager.py`
- Test: `tests/test_risk_manager.py`

**Step 1-4 TDD cycle:** Lot hesabı, partial TP, breakeven ve Cuma kalkanı fonksiyonlarını doğrula.

**Step 5: Commit:**
```bash
git add src/execution/risk_manager.py tests/test_risk_manager.py
git commit -m "feat(execution): implement risk manager with breakeven, partial TP and swap shield"
```

---

## Aşama 6: FastAPI Backend Servisi ve WebSocket Hub

### Task 6.1: FastAPI REST Rotaları ve WebSocket Canlı Yayın Motoru

**Objective:** Port `:8000` üzerinde çalışan, frontend ve dış istemciler için REST uçlarını (`/api/v1/strategy`, `/api/v1/positions`, `/api/v1/analytics`, `/api/v1/panic_close`) ve anlık POI/durum güncellemelerini yayan WebSocket hub'ını inşa etmek.

**Files:**
- Create: `src/api/main.py`
- Create: `src/api/routes.py`
- Create: `src/api/websocket_hub.py`
- Test: `tests/test_api.py`

**Step 1-4 TDD cycle:** `TestClient` ile REST yanıtlarını ve WebSocket bağlantı yaşam döngüsünü doğrula.

**Step 5: Commit:**
```bash
git add src/api/ tests/test_api.py
git commit -m "feat(api): implement FastAPI REST endpoints and event-driven WebSocket hub"
```

---

## Aşama 7: Frontend Web Kokpiti (React + Vite + Lightweight Charts)

### Task 7.1: React / Vite Proje Yapısı ve Tailwind Entegrasyonu

**Objective:** `ui/` dizininde hafif, yüksek performanslı bir React + Vite + TypeScript kokpit paneli iskeletini oluşturmak.

**Files:**
- Create: `ui/package.json`
- Create: `ui/src/App.tsx`
- Create: `ui/src/components/CockpitDashboard.tsx`

**Step 1-4: Kurulum ve component render testi.**

**Step 5: Commit:**
```bash
git add ui/
git commit -m "feat(ui): initialize React Vite dashboard scaffold"
```

---

### Task 7.2: TradingView Lightweight Charts SMC Görselleştirici

**Objective:** H4/H1/M15 grafiklerini senkronize eden, unmitigated OB kutularını, FVG alanlarını ve CISD seviyelerini dinamik çizen grafik bileşenini kodlamak.

**Files:**
- Create: `ui/src/components/SMCChartViewer.tsx`
- Create: `ui/src/services/websocket.ts`

**Step 1-4: Canvas rendering ve veri bağlama doğrulaması.**

**Step 5: Commit:**
```bash
git add ui/src/components/SMCChartViewer.tsx ui/src/services/websocket.ts
git commit -m "feat(ui): implement Lightweight Charts SMC visualizer"
```

---

## Aşama 8: Entegrasyon, Paper Trading ve Uçtan Uca Doğrulama

### Task 8.1: Uçtan Uca Simülasyon ve Paper Trading Testi

**Objective:** MetaTrader 5 Demo / Simüle edilmiş geçmiş tick verisi üzerinden sistemin 12-72 saatlik tam bir işlem döngüsünü (`SCAN_BIAS` $\to$ `POI_TAP` $\to$ `CISD_TRIGGER` $\to$ `ORDER` $\to$ `PARTIAL_TP` $\to$ `POST_TRADE`) hatasız tamamladığını doğrulamak.

**Files:**
- Create: `tests/test_e2e_paper_trading.py`
- Modify: `src/main.py`

**Step 1: Write E2E Integration test:**
Tam simülasyonu çalıştır, DB kayıtlarını, Redis durumlarını ve kâr realizasyonunu doğrula.

**Step 2: Run test:**
Run: `pytest tests/test_e2e_paper_trading.py -v -s`
Expected: PASS — `1 passed (Simulated 12-72h trade execution complete)`

**Step 3: Commit:**
```bash
git add tests/test_e2e_paper_trading.py src/main.py
git commit -m "test(e2e): verify end-to-end paper trading execution cycle"
```

---

## Riskler, Kısıtlılıklar ve Açık Noktalar

1. **Broker Tick Gecikmesi & Bağlantı Kopması:** MT5 IPC soketi koptuğunda FSM durumu dondurulur; yeniden bağlanıldığında pozisyonlar anında mutabakat (reconciliation) ile doğrulanır.
2. **Kırmızı Haber Anında Kayma (Slippage):** Haber kalkanı 45 dk önceden emirleri dondurarak haber volatilitesine maruz kalmayı engeller.
3. **Overfitting Kontrolü:** SMC parametreleri 4 ana filtreden fazla serbest değişken içermez; düzenli out-of-sample testler yapılır.
