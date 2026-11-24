# Sinyalci_Mumcu: 12-72h Swing Algorithmic Trading Architecture

Kurumsal kalitede, Order Block (OB) ve Fair Value Gap (FVG) / Smart Money Concepts (SMC) tabanlı, yapay zeka (AI/ML) destekli 12-72 saatlik Forex ve Emtia Algo-Trading Platformu.

Detaylı teknik mimari ve matematiksel modelleme için: [ARCHITECTURE.md](ARCHITECTURE.md) dosyasını inceleyiniz.

## 📁 Proje Dizin Yapısı

```
Sinyalci_Mumcu/
├── ARCHITECTURE.md          # Uçtan uca detaylı mimari şartname ve diyagramlar
├── README.md                # Proje genel bakışı ve hızlı başlangıç
├── requirements.txt         # Python bağımlılıkları (Polars, CatBoost, NautilusTrader vb.)
├── araştırma/               # Derin araştırma klasörü
│   └── Gemini Araştırması/  # Çoklu ajan analiz dökümanları ve referans motor
├── vault/                   # Obsidian Proje Hafızası (LLM-Wiki / Karpathy Pattern)
│   ├── SCHEMA.md            # Taksonomi ve kurallar
│   ├── 00_Index.md          # Ana indeks ve Dataview sorguları
│   ├── 01_Mimari/           # Sistem mimarisi, depolama ve FSM
│   ├── 02_Cekirdek_Moduller/# SMC motoru, IDM, CISD ve risk
│   ├── 03_AI_ve_Filtreler/  # HMM rejim, CatBoost ve haber kalkanı
│   └── 04_Gelisme_ve_Hafiza/# Otorite matrisi, quant tuzakları ve invariantlar
├── config/
│   ├── config.yaml          # Genel bot ve broker yapılandırması
│   └── instruments.yaml     # Parite/Emtia bazlı risk, spread ve seans ayarları
└── src/
    ├── __init__.py
    ├── common/
    │   ├── __init__.py
    │   ├── types.py         # Pydantic veri modelleri (POI, Setup, Direction)
    │   └── logger.py        # Yapılandırılmış loglama ve telemetri
    ├── ingestion/           # Data Ingestion & Tick/Bar Synthesizer
    │   ├── __init__.py
    │   ├── mt5_connector.py # MetaTrader 5 veri köprüsü
    │   └── bar_builder.py   # Multi-Timeframe bar sentezleyici
    ├── smc/                 # Market Structure & Feature Engine
    │   ├── __init__.py
    │   ├── swings.py        # Fraktal / Zigzag / Likidite süpürme tespiti
    │   ├── order_blocks.py  # OB tespiti ve mitigation yaşam döngüsü
    │   └── fvg.py           # Polars ile FVG tespiti ve Consequent Encroachment
    ├── ml/                  # AI / ML Katmanı
    │   ├── __init__.py
    │   ├── regime_hmm.py    # Hidden Markov Model ile piyasa rejimi
    │   ├── setup_scorer.py  # CatBoost ile kurulum olasılık puanlaması
    │   └── news_llm.py      # LLM / SLM ekonomik haber ve bias analiz modülü
    ├── decision/            # Sinyal & Karar Motoru
    │   ├── __init__.py
    │   └── top_down.py      # HTF (D1/H4) -> MTF (H1/M15) -> LTF (M5/M1) süzgeci
    └── execution/           # Risk, Portföy & State-Machine
        ├── __init__.py
        ├── risk_manager.py  # Dinamik lotlama, Fractional Kelly, korelasyon
        ├── order_executor.py# Broker emir iletimi, slippage koruması, SL/TP
        └── state_machine.py # 12-72h Swing durum makinesi iş akışı
```
