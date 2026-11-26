# SL/TP ve Giriş Yöntemi Backtest Spike'ı (25.11.2026)

Bu klasördeki betikler tek seferlik bir araştırma (spike) içindir; üretim kodu değildir.

- `bt_fetch.py`: Yahoo Finance'ten 15 dakikalık 60 günlük veriyi çeker (EURUSD=X, GBPUSD=X, JPY=X, GC=F) ve H1'e toplar. Çıktı: `/opt/data/cache/scratch/sin/bt_data.pkl`
- `bt_run.py`: Her kapanmış H1 mumunda projenin kendi `ScreenerEngine.analyze_symbol` fonksiyonunu çalıştırarak v1 skorunu üretir. v1 skorunun birebir yeniden üretildiği `assert` ile doğrulanır. Ayrıca v2 skorunu ve filtre bağlamlarını hesaplar. Yöntemler M0–M6 bu dosyadadır.
- `bt_grid.py`, `bt_base.py`, `bt_m6.py`: yöntem/filtre ızgaraları, rastgele yön ve trend-only karşılaştırmaları.

Çalıştırma:
```
cd /opt/data/Sinyalci_Mumcu
PYTHONPATH=. .venv/bin/python "araştırma/Hermes Araştırma/sltp_backtest_2026-11-25/bt_fetch.py"
PYTHONPATH=. .venv/bin/python "araştırma/Hermes Araştırma/sltp_backtest_2026-11-25/bt_run.py"
PYTHONPATH=. .venv/bin/python "araştırma/Hermes Araştırma/sltp_backtest_2026-11-25/bt_grid.py" methods
```
Not: Betikler veri dosyası için `/opt/data/cache/scratch/sin/` yolunu kullanır. Sonuçlar ve yorumu: `vault/04_Gelisme_ve_Hafiza/Arastirma_SLTP_ve_Strateji_Bosluklari_2026-11-25.md`.
