---
title: Backtest koşusu P3A_P2_F/B
created: 2026-11-29
type: backtest
tags: [backtest, rapor]
---

# Backtest koşusu P3A_P2_F/B

- kosu_id:: 33
- donem:: 2023-01-01 → 2026-08-01 · semboller: XAUUSD, EURUSD, GBPUSD, USDJPY, NAS100
- mod:: hızlı (H1 kapanışı) · yalnızca kapanmış mum
- haber_filtresi:: yok (geçmiş takvim yok)

## Özet

| Ölçü | Net (maliyetli) | Brüt (mid) |
|---|---|---|
| İşlem | 80 | 80 |
| Kazanma oranı | %35.0 | %35.0 |
| Beklenti (R/işlem) | +0.032 [-0.270; +0.349] | +0.050 |
| Toplam R | +2.6 | +4.0 |
| Profit factor | 1.0485 | 1.0769 |
| En büyük düşüş (R) | 13.6136 | 12.9991 |
| PnL ($, sabit lot) | 1558.43 | — |

## Rastgele yön tabanı

Net (taban da aynı maliyeti öder): rastgele yön beklentisi -0.024R; fark +0.056R [-0.217; +0.323] (takvim günü bloklu bootstrap).
Brüt (maliyetsiz): fark +0.056R [-0.217; +0.323].

## Maliyet duyarlılığı (net beklenti, R)

×1.0: +0.032 · ×1.5: +0.023 · ×2.0: +0.014

## Sembol kırılımı (net)

| Sembol | n | Kazanma | Beklenti | Toplam R |
|---|---|---|---|---|
| EURUSD | 15 | %33.33 | -0.011 | -0.2 |
| GBPUSD | 29 | %37.93 | +0.119 | +3.5 |
| NAS100 | 9 | %44.44 | +0.323 | +2.9 |
| USDJPY | 15 | %20.0 | -0.413 | -6.2 |
| XAUUSD | 12 | %41.67 | +0.212 | +2.5 |

## Yıl kırılımı (net)

| Yıl | n | Beklenti | Toplam R |
|---|---|---|---|
| 2023 | 17 | +0.393 | +6.7 |
| 2024 | 19 | -0.235 | -4.5 |
| 2025 | 27 | +0.096 | +2.6 |
| 2026 | 17 | -0.131 | -2.2 |

## Engelleme nedenleri

FRIDAY_BLOCK: 21 · HOLIDAY: 3 · MARKET_CLOSED: 1 · NO_LIVE_PRICE: 1 · ROLLOVER: 6 · SESSION_HOUR: 17 · ZONE_USED: 1

Simülatör kontrolü (aynı yön yeniden oynatma ile yön uyumu): 1.0
Döngü sayısı: 22188 · üretilen sinyal: 81
