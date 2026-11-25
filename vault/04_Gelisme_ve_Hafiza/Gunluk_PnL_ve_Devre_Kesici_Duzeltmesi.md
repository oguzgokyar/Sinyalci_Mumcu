---
title: Günlük PnL ve Devre Kesici Düzeltmesi
created: 2026-11-25
updated: 2026-11-25
type: memory
tags: [devre-kesici, pnl, bugfix, strateji-ayarlari, test]
---

# Günlük PnL ve Devre Kesici Düzeltmesi

- durum:: tamamlandi
- etki_alani:: [src/execution/autopilot_engine.py, src/storage/db_manager.py, src/common/settings_schema.py, src/api/routes.py, ui/index.html]
- toplam_test:: 114_passed

## Belirti
25 Kasım'da hiç yeni sinyal/emir üretilmedi. Servis, WS beslemesi, takvim ve otopilot sağlıklıydı; `/autopilot/scan-now` yanıtı `circuit_breaker_active` idi.

## Kök neden
- `get_operations_summary()` tüm zamanların son 200 kapanmış işlemini topluyor ve bunu "günlük" limitle (-%3) karşılaştırıyordu. 24 Kasım'daki -1526.79 USD zarar gün dönse de kilidi açmadı (kalıcı kilit).
- Kilit aktifken `run_cycle` erken `return` yaptığı için **sinyaller de** üretilmiyordu; invariant yalnız yeni işlem açılışının kilitlenmesini söyler.
- `current_balance` ve win-rate `limit=200` ile kesiliyordu (200+ işlemde yanlış kasa).

## Çözüm
1. **Günlük hesap:** `_daily_totals()` yalnızca gün başından (`compute_day_start`: UTC 00:00 veya broker günü 22:00 UTC) sonra kapanan işlemleri toplar. Devre kesici = `günlük_zarar + günlük_kâr + yüzen <= -(başlangıç × limit%)`.
2. **Limitsiz kasa:** `db.get_closed_trade_stats()` SQL `SUM/COUNT` ile tüm geçmişi hesaplar. Sanal Kasa = başlangıç + toplam gerçekleşen PnL.
3. **`CircuitBreakerConfig`** (`system_kv: circuit_breaker_config`): `enabled`, `generate_signals_when_locked`, `day_boundary`, `override_day`.
   - `enabled=false` → limit aşılsa da işlem açılır (test için).
   - `generate_signals_when_locked=true` → kilitliyken sinyal kaydı sürer, yalnız `record_trade` atlanır (`trades_blocked`).
   - `override_day` bugünün tarihi → kilit o gün atlanır, ertesi gün kendiliğinden biter.
4. SL/TP yönetimi ve sinyal süpürücü kilitten bağımsız çalışmaya devam eder (invariant korundu).

## API
- `GET/PUT /api/v1/operations/circuit-breaker` — ayar + canlı durum.
- `POST /api/v1/operations/circuit-breaker/override-today` — `{"active": true|false}`.
- `/operations/summary` yeni alanlar: `daily_loss_usd`, `daily_profit_usd`, `daily_net_pnl`, `daily_loss_count`, `daily_profit_count`, `daily_loss_limit_usd`, `day_start`, `circuit_breaker_enabled`, `circuit_limit_exceeded`, `circuit_override_active`, `generate_signals_when_locked`. Eski `realized_pnl` / `unrealized_pnl` geriye uyumluluk için kalır.

## UI
- Kokpit KPI: **Sanal Kasa** (bakiye + başlangıç), **Günlük Zarar** (kırmızı, + KİLİTLİ rozeti), **Günlük Kâr** (yeşil, yüzen PnL alt satırda).
- Strateji sekmesi: **5. Devre Kesici & Günlük Limit** akordiyonu (`strat-acc-circuit`). Limit yüzdesi "2. Sanal Kasa" bölümünde düzenlenmeye devam eder.

## Öğrenilen ders
"Günlük" adlı her limit tarih sınırıyla hesaplanmalı; `limit=N` ile kesilmiş listeler toplam/kasa için kullanılmamalı. Hermes ortamında testler `PYTHONPATH=.` olmadan toplanamaz.

## Ek hata: Günlük Kâr kartı 0 ↔ +$X titremesi
- **Belirti:** Günlük Kâr kartı bir $0.00, bir +$153.04 gösteriyordu.
- **Neden:** `renderOperationsPositionsData()` (WebSocket `positions_tick`, ~2 sn) eski kodla `op-floating-pnl` kartını açık pozisyonların yüzen PnL'iyle eziyordu; `loadOperationsSummary()` ise aynı kartı kapanan kârla yazıyordu. İki yazıcı yarışıyordu.
- **Çözüm:** WS işleyicisi artık yalnızca kartın alt satırındaki `op-float-inline` (Yüzen) göstergesini günceller. Kart tek yazıcıya bağlandı. Regresyon testi: `test_daily_pnl_cards_only_written_by_summary_loader`.
- **Ders:** Bir kartın anlamı değiştiğinde ID'yi koruyup başka yazıcıları da tara (`grep getElementById('<id>')`).
