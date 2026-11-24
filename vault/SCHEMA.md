# Sinyalci Mumcu — Bilgi Tabanı ve Obsidian Hafıza Şeması

Bu şema, **Sinyalci Mumcu** (12-72 Saatlik Forex & Emtia OB/FVG Algoritmik Trade Sistemi) projesinin tüm mimari, matematiksel, yapay zeka ve operasyonel hafızasını Obsidian standartlarında ve Karpathy LLM-Wiki desenine uygun olarak yapılandırır.

## Temel Prensipler
- **Atomik Notlar:** Her dosya tek bir sorumluluk, konsept veya mimari katmanı açıklar (<150 satır / <250 KB).
- **Çapraz Bağlantı (Wikilinks):** Her not ilgili kavramlara `[[Not_Adi]]` formatında çift yönlü bağlantı içerir.
- **Dataview Uyumlu Alanlar:** `katman:: mimari`, `durum:: planlandi`, `zaman_dilimi:: H4/H1/M15` gibi satır içi meta veriler kullanılır (Anahtarlar kalınlaştırılmaz: `**key::**` yasaktır).
- **Çift Yönlü Eşzamanlama:** Notlar hem Hermes Agent araçları (`search_files`, `read_file`) hem de Obsidian masaüstü istemcisi tarafından okunup indekslenir.

## Etiket Taksonomisi
- `#mimari` : Sistem mimarisi, zaman dilimi hiyerarşisi ve durum makinesi (FSM)
- `#veri` : Tick/bar senkronizasyonu, QuestDB, DuckDB ve Redis önbellek katmanı
- `#smc` : Order Block (OB), Fair Value Gap (FVG), BOS/CHoCH, OTE matematiksel motoru
- `#inducement` : Tuzak blok tespiti, IDM likidite süpürmeleri, Extreme vs Decisional POI
- `#tetikleyici` : TTrades CISD (Change in State of Delivery) ve Candle 2 Closure giriş kuralları
- `#risk` : Dinamik lot hesabı, 1:2.0R kâr alma (TP1), breakeven ve runner trailing
- `#ai_ml` : Gaussian HMM piyasa rejimi, CatBoost setup skorlama ($P \ge 0.68$)
- `#kalkan` : Makroekonomik haber karartması, XAUUSD 21:00 mola koruması, Çarşamba triple swap kalkanı
- `#otoriteler` : ICT, Photon Trading, Phantom Trading, MentFX, TTrades metodoloji analizleri
- `#tuzaklar` : Lookahead-bias, overfitting, lagging OB ve r/algotrading kantitatif gerçekleri
