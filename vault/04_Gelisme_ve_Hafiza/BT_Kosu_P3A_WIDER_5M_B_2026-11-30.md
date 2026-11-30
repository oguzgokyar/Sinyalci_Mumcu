---
title: Backtest koşusu P3A_WIDER_5M/B
created: 2026-11-30
type: backtest
tags: [backtest, rapor]
---

# Backtest koşusu P3A_WIDER_5M/B

- kosu_id:: 35
- donem:: 2023-01-01 → 2026-08-01 · semboller: XAUUSD, EURUSD, GBPUSD, USDJPY, NAS100
- mod:: 5 dk karar sıklığı · yalnızca kapanmış mum
- haber_filtresi:: yok (geçmiş takvim yok)

## Özet

| Ölçü | Net (maliyetli) | Brüt (mid) |
|---|---|---|
| İşlem | 424 | 424 |
| Kazanma oranı | %36.08 | %36.08 |
| Beklenti (R/işlem) | +0.061 [-0.070; +0.194] | +0.076 |
| Toplam R | +25.8 | +32.1 |
| Profit factor | 1.093 | 1.1172 |
| En büyük düşüş (R) | 19.9834 | 19.3075 |
| PnL ($, sabit lot) | 15263.86 | — |

## Rastgele yön tabanı

Net (taban da aynı maliyeti öder): rastgele yön beklentisi -0.003R; fark +0.063R [-0.059; +0.174] (takvim günü bloklu bootstrap).
Brüt (maliyetsiz): fark +0.063R [-0.059; +0.174].

## Maliyet duyarlılığı (net beklenti, R)

×1.0: +0.061 · ×1.5: +0.054 · ×2.0: +0.046

## Sembol kırılımı (net)

| Sembol | n | Kazanma | Beklenti | Toplam R |
|---|---|---|---|---|
| EURUSD | 101 | %29.7 | -0.131 | -13.2 |
| GBPUSD | 93 | %36.56 | +0.081 | +7.5 |
| NAS100 | 68 | %41.18 | +0.206 | +14.0 |
| USDJPY | 73 | %34.25 | +0.020 | +1.4 |
| XAUUSD | 89 | %40.45 | +0.181 | +16.1 |

## Yıl kırılımı (net)

| Yıl | n | Beklenti | Toplam R |
|---|---|---|---|
| 2023 | 103 | +0.052 | +5.4 |
| 2024 | 136 | -0.002 | -0.2 |
| 2025 | 119 | +0.079 | +9.4 |
| 2026 | 66 | +0.171 | +11.3 |

## Engelleme nedenleri

FEED_STALE: 160 · HOLIDAY: 203 · MARKET_CLOSED: 94 · NO_LIVE_PRICE: 58 · ROLLOVER: 60 · ZONE_USED: 4301

Simülatör kontrolü (aynı yön yeniden oynatma ile yön uyumu): 0.9953
Döngü sayısı: 266144 · üretilen sinyal: 621
