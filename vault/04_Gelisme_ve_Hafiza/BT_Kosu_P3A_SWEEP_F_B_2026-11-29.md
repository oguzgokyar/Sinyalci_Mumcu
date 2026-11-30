---
title: Backtest koşusu P3A_SWEEP_F/B
created: 2026-11-29
type: backtest
tags: [backtest, rapor]
---

# Backtest koşusu P3A_SWEEP_F/B

- kosu_id:: 31
- donem:: 2023-01-01 → 2026-08-01 · semboller: XAUUSD, EURUSD, GBPUSD, USDJPY, NAS100
- mod:: hızlı (H1 kapanışı) · yalnızca kapanmış mum
- haber_filtresi:: yok (geçmiş takvim yok)

## Özet

| Ölçü | Net (maliyetli) | Brüt (mid) |
|---|---|---|
| İşlem | 114 | 114 |
| Kazanma oranı | %30.7 | %30.7 |
| Beklenti (R/işlem) | -0.098 [-0.351; +0.170] | -0.079 |
| Toplam R | -11.2 | -9.0 |
| Profit factor | 0.8615 | 0.886 |
| En büyük düşüş (R) | 25.9373 | 24.9991 |
| PnL ($, sabit lot) | -4875.39 | — |

## Rastgele yön tabanı

Net (taban da aynı maliyeti öder): rastgele yön beklentisi -0.103R; fark +0.005R [-0.208; +0.215] (takvim günü bloklu bootstrap).
Brüt (maliyetsiz): fark +0.005R [-0.208; +0.215].

## Maliyet duyarlılığı (net beklenti, R)

×1.0: -0.098 · ×1.5: -0.107 · ×2.0: -0.117

## Sembol kırılımı (net)

| Sembol | n | Kazanma | Beklenti | Toplam R |
|---|---|---|---|---|
| EURUSD | 20 | %25.0 | -0.262 | -5.2 |
| GBPUSD | 34 | %41.18 | +0.217 | +7.4 |
| NAS100 | 17 | %35.29 | +0.045 | +0.8 |
| USDJPY | 20 | %15.0 | -0.562 | -11.2 |
| XAUUSD | 23 | %30.43 | -0.123 | -2.8 |

## Yıl kırılımı (net)

| Yıl | n | Beklenti | Toplam R |
|---|---|---|---|
| 2023 | 21 | +0.403 | +8.5 |
| 2024 | 31 | -0.442 | -13.7 |
| 2025 | 40 | -0.115 | -4.6 |
| 2026 | 22 | -0.059 | -1.3 |

## Engelleme nedenleri

HOLIDAY: 3 · MARKET_CLOSED: 1 · NO_LIVE_PRICE: 1 · ROLLOVER: 6 · ZONE_USED: 2

Simülatör kontrolü (aynı yön yeniden oynatma ile yön uyumu): 1.0
Döngü sayısı: 22188 · üretilen sinyal: 118
