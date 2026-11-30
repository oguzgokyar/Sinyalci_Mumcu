---
title: Backtest koşusu P3B_SWEEP_5M/B
created: 2026-11-30
type: backtest
tags: [backtest, rapor]
---

# Backtest koşusu P3B_SWEEP_5M/B

- kosu_id:: 36
- donem:: 2023-01-01 → 2026-08-01 · semboller: XAUUSD, EURUSD, GBPUSD, USDJPY, NAS100
- mod:: 5 dk karar sıklığı · yalnızca kapanmış mum
- haber_filtresi:: yok (geçmiş takvim yok)

## Özet

| Ölçü | Net (maliyetli) | Brüt (mid) |
|---|---|---|
| İşlem | 157 | 157 |
| Kazanma oranı | %26.11 | %26.11 |
| Beklenti (R/işlem) | -0.246 [-0.436; -0.041] | -0.217 |
| Toplam R | -38.6 | -34.1 |
| Profit factor | 0.6758 | 0.7065 |
| En büyük düşüş (R) | 48.4952 | 45.0636 |
| PnL ($, sabit lot) | -14962.94 | — |

## Rastgele yön tabanı

Net (taban da aynı maliyeti öder): rastgele yön beklentisi -0.073R; fark -0.172R [-0.356; +0.009] (takvim günü bloklu bootstrap).
Brüt (maliyetsiz): fark -0.172R [-0.356; +0.009].

## Maliyet duyarlılığı (net beklenti, R)

×1.0: -0.246 · ×1.5: -0.260 · ×2.0: -0.275

## Sembol kırılımı (net)

| Sembol | n | Kazanma | Beklenti | Toplam R |
|---|---|---|---|---|
| EURUSD | 36 | %16.67 | -0.516 | -18.6 |
| GBPUSD | 34 | %32.35 | -0.058 | -2.0 |
| NAS100 | 26 | %15.38 | -0.557 | -14.5 |
| USDJPY | 26 | %23.08 | -0.322 | -8.4 |
| XAUUSD | 35 | %40.0 | +0.137 | +4.8 |

## Yıl kırılımı (net)

| Yıl | n | Beklenti | Toplam R |
|---|---|---|---|
| 2023 | 29 | +0.091 | +2.6 |
| 2024 | 54 | -0.258 | -13.9 |
| 2025 | 49 | -0.222 | -10.9 |
| 2026 | 25 | -0.656 | -16.4 |

## Engelleme nedenleri

FEED_STALE: 69 · HOLIDAY: 25 · MARKET_CLOSED: 1 · ROLLOVER: 1 · ZONE_USED: 300

Simülatör kontrolü (aynı yön yeniden oynatma ile yön uyumu): 1.0
Döngü sayısı: 266144 · üretilen sinyal: 161
