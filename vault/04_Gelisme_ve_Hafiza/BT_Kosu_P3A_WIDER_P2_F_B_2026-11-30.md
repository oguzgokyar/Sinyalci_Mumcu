---
title: Backtest koşusu P3A_WIDER_P2_F/B
created: 2026-11-30
type: backtest
tags: [backtest, rapor]
---

# Backtest koşusu P3A_WIDER_P2_F/B

- kosu_id:: 34
- donem:: 2023-01-01 → 2026-08-01 · semboller: XAUUSD, EURUSD, GBPUSD, USDJPY, NAS100
- mod:: hızlı (H1 kapanışı) · yalnızca kapanmış mum
- haber_filtresi:: yok (geçmiş takvim yok)

## Özet

| Ölçü | Net (maliyetli) | Brüt (mid) |
|---|---|---|
| İşlem | 268 | 268 |
| Kazanma oranı | %35.45 | %35.45 |
| Beklenti (R/işlem) | +0.044 [-0.132; +0.202] | +0.059 |
| Toplam R | +11.8 | +15.7 |
| Profit factor | 1.0666 | 1.0901 |
| En büyük düşüş (R) | 14.5426 | 13.0457 |
| PnL ($, sabit lot) | 6927.73 | — |

## Rastgele yön tabanı

Net (taban da aynı maliyeti öder): rastgele yön beklentisi +0.026R; fark +0.018R [-0.130; +0.163] (takvim günü bloklu bootstrap).
Brüt (maliyetsiz): fark +0.018R [-0.130; +0.163].

## Maliyet duyarlılığı (net beklenti, R)

×1.0: +0.044 · ×1.5: +0.037 · ×2.0: +0.029

## Sembol kırılımı (net)

| Sembol | n | Kazanma | Beklenti | Toplam R |
|---|---|---|---|---|
| EURUSD | 68 | %30.88 | -0.101 | -6.9 |
| GBPUSD | 63 | %31.75 | -0.063 | -3.9 |
| NAS100 | 41 | %36.59 | +0.090 | +3.7 |
| USDJPY | 45 | %37.78 | +0.125 | +5.6 |
| XAUUSD | 51 | %43.14 | +0.261 | +13.3 |

## Yıl kırılımı (net)

| Yıl | n | Beklenti | Toplam R |
|---|---|---|---|
| 2023 | 68 | +0.041 | +2.8 |
| 2024 | 74 | -0.005 | -0.4 |
| 2025 | 79 | +0.112 | +8.9 |
| 2026 | 47 | +0.011 | +0.5 |

## Engelleme nedenleri

DAILY_SYM_CAP: 1 · FRIDAY_BLOCK: 74 · HOLIDAY: 18 · MARKET_CLOSED: 9 · NO_LIVE_PRICE: 12 · ROLLOVER: 10 · SESSION_HOUR: 108 · ZONE_USED: 10

Simülatör kontrolü (aynı yön yeniden oynatma ile yön uyumu): 0.9925
Döngü sayısı: 22188 · üretilen sinyal: 301
