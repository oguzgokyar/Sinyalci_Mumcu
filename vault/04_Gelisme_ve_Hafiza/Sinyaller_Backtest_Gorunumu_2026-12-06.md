---
tags: [sinyalci, backtest, sweep_choch, dogruluk_denetimi, ui, izole_modul]
tarih:: 2026-12-06
durum:: tamamlandi
katman:: backtest_gorunumu_ve_dogruluk
ilgili:: [[Sinyaller_Sayfasi_Ve_Moduler_Yapi_2026-12-05]]
toplam_test:: 606_passed
---

# Sinyaller → Backtest (Sweep+CHoCH) Görünümü ve M1 Doğruluk Denetimi (06.12.2026)

> Commitler: `b0fc7c8` (servis + API), `ebc00ec` (UI), `d0824c5` (katman `hidden` düzeltmesi)
> Plan: `.hermes/plans/2026-12-06_sinyaller-backtest-gorunumu-v2.md`

## 1. Amaç ve Kullanıcı Kararları

`data/backtest.duckdb` içindeki backtest koşularının **kâr/zarar işlemlerini** `Sinyaller` sayfasında,
kendi gerçek `HistData/Dukascopy M1` verisiyle yeniden çizip doğruluğunu denetlemek.

| Kod | Karar | Uygulama |
|---|---|---|
| **B1** | Yalnızca `Sweep + CHoCH` testleri | `chain_experiment_config.strategy_core == "sweep_reversal"` → **13 koşu** (`#25, #26, #31–#36, #40–#44`). Legacy koşular `HTTP 400`. |
| **B2** | Kilitli dönem rozeti | `unlock_holdout` veya `end > 2026-08-01` → **`🔒 Kilitli Dönem`** (`#40, #43, #44`). |
| **B3** | Engellenen sinyallere yer verme | `bt_blocked` hiçbir uçta döndürülmez (yön/SL/TP yok, `%88,2`'si `ZONE_USED` tekrarı). |
| **TP2** | Gizle, kalsın | `has_tp2=false` → çizgi + katman butonu + legend + seviye kutusu gizli (`4→3` kolon). Canlı/geçmiş akışta `TP2` korundu. |

### Sıfır Fallback Kuralı (Kullanıcı — Verbatim)

> *"Sistem tam doğrulukla çalışsın, geçici yada fallback istemiyorum, yerine birşey kullan mantığınıda
> kabul etmiyorum. Backtest gerçek ve tutarlı, olması gereken değerler ile görmek istiyorum."*

1. Mumlar **yalnızca** `loader.load_mid()` (HistData BID + Dukascopy ASK → mid). Biquote asla karıştırılmaz.
2. M1 yoksa başka kaynak konmaz: `has_candles=false` + `candle_source="backtest_m1_missing"` ile açık uyarı.
3. `r_min_atr` / `r_max_atr` / `entry_mode` **koşunun kendi** `spec.kv`/`extra.kv` kaydından okunur
   (`#42/#44`: `3.0–5.0 ATR`, `#36`: `retest 1.0–3.0 ATR`, `#41`: `1.0–4.5 ATR`); canlı varsayılan ezberden uygulanmaz.
4. `MFE/MAE/FVG Retest` gerçek M1 barlarıyla (H1 tahmini değil).
5. Pazar açılış gap'i / rollover sahte hata sayılmaz; `GAP_FILL` olarak şeffaf etiketlenir.

## 2. İzole Backend (`src/execution/backtest_view_service.py`, 568 satır)

Mevcut motorlara (`src/backtest/runner.py`, `market.py`, `src/api/bt_routes.py`, `ui/bt.js`,
`src/smc/sweep_reversal.py`) **tek satır dokunulmadı**.

| Fonksiyon | Görev |
|---|---|
| `list_sweep_backtest_runs()` | B1 filtresi + B2 rozeti + koşu metrikleri |
| `get_backtest_run_trades()` | `all/win/loss/open` filtresi, `newest/oldest/best_r/worst_r` sıralama, sayfalama (B3 hariç) |
| `_verify_trade_truth()` | 5 maddelik doğruluk denetimi |
| `build_backtest_trade_detail()` | M1 grafik + `sweep_anatomy` geometrisi + teşhis + denetim (`has_tp2=False`) |

**Yük azaltma (ek arka plan döngüsü yok, tamamı on-demand):** üç katmanlı LRU —
`(market_dir, symbol) → spread_model`, `(market_dir, symbol, start_ms, end_ms) → mid` (maks. `12`),
`run_id → trades` (maks. `8`). İlk işlem `~1–3 s`, sonrakiler `~25–40 ms`.

### 5 Maddelik Doğruluk Denetimi

| # | Denetim | Yöntem |
|---|---|---|
| 1 | Lookahead=0 kurulum | `sr.evaluate(giriş anına kadar kapanmış H1, koşunun kendi Params'ı)` |
| 2 | Yapısal SL birebirliği | `geometry.structural_sl == trade.stop_loss` (sembol bazlı tolerans) |
| 3 | 1:2R hedef geometrisi | `|TP−Entry| / |Entry−SL| == 2.0 ± 0.01` |
| 4 | M1 giriş/çıkış teması | `market.price(as_of=entry)` ve `minute_bar(exit−1dk)`; `DIRECT_TOUCH` / `GAP_FILL` / `MISMATCH` |
| 5 | Spread + ters yön | `r_gross − r_net` ve `r_flip_sim` |

## 3. API Uçları (`src/api/signals_routes.py`)

```
GET /api/v1/signals-view/bt/runs
GET /api/v1/signals-view/bt/runs/{run_id}/trades?outcome=&symbol=&sort_by=&offset=&limit=
GET /api/v1/signals-view/bt/runs/{run_id}/trades/{trade_id}?tf=H1
```

## 4. Frontend (`ui/signals/signals_bt_panel.js`, 258 satır)

7. modül olarak eklendi. `window.SignalsBtPanel`: `ensureRunsLoaded`, `loadRunTrades`,
`renderSidebarList`, `renderAuditHtml`, `setRun`, `setOutcome`, `setSort`, `page`.
`signals_state.js` (`bt` alt durumu + `backtest` sekmesi), `signals_sidebar.js` (3. sekme + kontrol gizleme),
`signals_chart.js` (`has_tp2` korumalı TP2), `signals_inspector.js` (denetim kartı + kilit rozeti + `Lab ↗`),
`signals_page.js` (`selectBtTrade`, `5 dk` detay önbelleği) yamalandı.

## 5. Doğrulama

**TDD:** `3 errors` → `3 passed` (servis), `2 failed` → `2 passed` (UI). Tam paket **`606 passed`** (`603` + `3`), `7/7 node --check`, `<div>` dengeli (`474/474`).

**Gerçek `data/backtest.duckdb` duman testi:** `13` koşu listelendi; kilitli `[44, 43, 40]`; `blocked` anahtarı **yok**.

| Koşu | Sayımlar | Örnek Kâr | Örnek Zarar | Denetim |
|---|---|---|---|---|
| `#44 E19/B` 🔒 | 38 (14 K / 22 Z / 2 A) | `EURUSD` 54 mum | `XAUUSD` 101 mum | `all_ok=True` |
| `#41 E19/A` | 426 (153 K / 271 Z / 2 A) | `USDJPY` 97 mum | `NAS100` 78 mum | `all_ok=True` |
| `#36 P3B_SWEEP_5M/B` | 157 (41 K / 116 Z) | `GBPUSD` 95 mum | `NAS100` 78 mum | `all_ok=True` |

**Canlı CDP (`1440×900` + `390×844`, PID `431341`):**
- `#41` özeti: `OOS | 2023-01-01 → 2026-08-01 | R: 1–4.5 ATR (confirm) | +25.85R | Kâr 153 | Zarar 271 | Açık 2`
- `#44` özeti: `🔒 Kilitli Dönem | 2026-08-01 → 2026-12-04 | R: 3–5 ATR (confirm) | +5.64R | Kâr 14 | Zarar 22`
- Kapalı `USDJPY TP1_HIT` denetimi: `✓ %100 Doğrulandı · 1:2R · M1 163.651 · M1 fitil teması [162.926–163.069] · Brüt→Net +2.00R → +1.99R (Spread 0.0125R) · Ters Yön −1.00R`
- `TP2` gizli (`tp2BtnHidden=true`, `tp2LegendHidden=true`, `grid-cols-3`), `Lab ↗` butonu, `candle_source=histdata_dukascopy_m1`
- Taşma yok (`sidebarOverflow=0`, mobil `bodyOverflow=0`), konsol istisnası yok

## 6. Öğrenilen Ders (`d0824c5`)

`signals_inspector.js` katman çipi döngüsü `el.className`'i **tamamen yeniden yazdığı** için
`has_tp2=false` ile eklenen `hidden` sınıfı siliniyordu → `TP2` butonu backtest modunda görünür kalıyordu.
Çözüm: döngüde `wasHidden` durumunu okuyup yeniden uygula. **Kural:** `className` toptan atayan bir
döngü varsa, o elemente başka yerden eklenen durum sınıfları (`hidden` vb.) korunmalıdır.
