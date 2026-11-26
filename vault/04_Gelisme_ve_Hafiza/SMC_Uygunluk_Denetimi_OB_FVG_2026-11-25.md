---
title: SMC Uygunluk Denetimi — OB / FVG / Yapı (25.11.2026)
created: 2026-11-25
type: audit
tags: [smc, orderblock, fvg, bos, choch, denetim, screener]
---

# SMC Uygunluk Denetimi — Sinyal Üretme Algoritması

- durum:: analiz_tamam_kod_degismedi
- katman:: smc_cekirdek
- kapsam:: `src/execution/screener_engine.py`, `src/smc/structure_engine.py`, `src/smc/fvg_engine.py`, `autopilot_engine.run_cycle`
- betik:: `araştırma/Hermes Araştırma/sltp_backtest_2026-11-25/smc_audit.py` (veri: `/opt/data/cache/scratch/sin/bt_data.pkl`, Yahoo 15m→H1, 60 gün, EURUSD/GBPUSD/USDJPY/XAU)
- ilgili:: [[02_Cekirdek_Moduller/SMC_Algoritmik_Motor]], [[02_Cekirdek_Moduller/Tuzak_ve_Inducement_Filtresi]], [[Arastirma_SLTP_ve_Strateji_Bosluklari_2026-11-25]]

## Ana bulgu
Karar mantığı SMC değil, **SMA50 trend + EMA/RSI geri çekilme skoru**dur; OB/FVG/displacement yalnızca bonus puandır.
- Yön tamamen `price >= sma50` ile belirlenir (`screener_engine.py:115-180`). BOS/CHoCH `events` hesaplanır ama hiç kullanılmaz (`:104`).
- Trend bileşeni her durumda +20 verir (boğa ya da ayı). EMA10 ≤ %0,8 neredeyse her zaman +15. 75 eşiği pratikte "RSI bandı + OB teması" demektir (canlı DB: 1315 sinyalin 772'si tam 75 puan, %95'inde "Order Block" geçiyor).
- 25 puan alan OB temasının yalnızca **%5,8'i** SMC tanımına uyuyor.

## Ölçümler (4620 H1 penceresi, 50 mum, screener ile birebir)
| Metrik | Değer | Yorum |
|---|---|---|
| Pencere başına OB | 13,4 | Her swing kırılımı bir OB üretir |
| Yinelenen OB | %28 | Aynı mum birden fazla OB olarak kaydediliyor |
| Tek mumda çoklu kırılım | %34 | Biriken eski swing'ler tek mumda topluca kırılıyor |
| Geçersiz (gövde uzak kenarı geçmiş) ama "aktif" OB | %35 | `mitigated/invalidated` hiç güncellenmiyor |
| Teması puanlanan OB'nin yaşı | medyan 4 mum (p25 = 2) | Geri çekilme değil, kırılım bacağının içi |
| Doğru renk (boğa OB = son düşüş mumu) | %39 | OB = aralıktaki en düşük dipli mum; renk kontrolü yok |
| OB sonrası bacakta displacement | %24 | Displacement şartı yok |
| OB sonrası FVG (OB+3 mum) | %6 | FVG ile ilişki kurulmuyor |
| İlk temas değil (daha önce dokunulmuş) | %70 | Mitigasyon hafızası yok |
| Premium/Discount doğru tarafta | %20 | P/D filtresi yok |
| Tüm şartlar (renk + disp/FVG + kırılmamış + ilk temas + outlier değil) | %5,8 (75/1303) | |

## İleri performans (2R, M15 yolu, SL önce, spread dahil)
| Alt küme | M1 (1×ATR SL) | M2 (OB uzak kenar + 0,25 ATR) |
|---|---|---|
| v1 ≥ 75 tümü | −0,081R (n456) | −0,171R (n238) |
| v1 ≥ 75, SMC-uyumlu OB | −0,109R (n46) | −0,347R (n37) |
| v1 ≥ 75, uyumlu + P/D | −0,031R (n14) | −0,447R (n12) |
| v1 ≥ 75, uyumsuz OB | −0,086R (n371) | −0,137R (n222) |

n=46 için standart hata ±0,2R. **SMC uyumu bu veride kenar (edge) üretmiyor.** Düzeltmeler doğruluk düzeltmesidir; performans iddiası Strateji Laboratuvarı'nda (plan Faz 5) ölçülmeden yapılmamalı.

## Kavram bazında uygunluk
| Kavram | Vault tanımı | Kod | Durum |
|---|---|---|---|
| Swing | Dış/iç yapı ayrımı | `window=1` fraktal (3 mum), ayrım yok | ⚠️ |
| BOS/CHoCH | Gövde kapanışı | Gövde kapanışı ✓; başlangıç trendi sabit BULLISH; karara girmiyor | ⚠️ |
| Sweep | Fitille geçip içeride kapanma | Yok; `is_swept` gövde kırılımında True yapılıyor (anlam ters) | ❌ |
| OB tanımı | Kırılım öncesi son ters mum, displacement, outlier < 2 ATR | Aralıktaki en uç dipli/tepeli mum; renk/displacement/outlier yok | ❌ |
| OB yaşam döngüsü | MT mitigasyonu, breaker | Hiç hesaplanmıyor | ❌ |
| IDM / tuzak OB | `swept or extreme or idm_swept` | `has_swept_liquidity=True`, `is_extreme=True` sabit | ❌ |
| FVG | 3 mum, ≥ 0,5 ATR, CE | ✓ Tanıma uygun | ✅ |
| FVG kullanımı | POI / giriş / OB ile örtüşme | "Yöndeki son dolmamış FVG" → +15, mesafe/konum bakılmaz | ⚠️ |
| Displacement | wick ≤ 0,36 × gövde | 0,40; yön bağımsız; oluşan mum dahil | ⚠️ |
| Premium/Discount, OTE | Zorunlu | Yok | ❌ |
| HTF bias (H4/D1) | Zorunlu | H1 SMA50 | ❌ |
| LTF tetik (CISD) | M15 | Modül var, kullanılmıyor (plan: yapılmayacak) | — |
| Kapanmış mum | Sıfır lookahead | Biquote `isOpen=true` mumu atılmıyor → tekrar boyama (repaint) | ❌ |
| SL/TP | OB uzak kenarı + tampon, TP karşı likidite | Sabit pip, 2R | ❌ |

## Plana eklenmesi gereken (mevcut rev3 planında olmayan) maddeler
1. `fetch_biquote_bars` → `isOpen` mumu at (karar yalnızca kapanmış mumda).
2. Yapı motoru: swing dedupe, iç/dış yapı, tek mumda tek kırılım olayı, başlangıç trendi `None`.
3. OB tanımı: son ters mum + displacement/FVG şartı + outlier filtresi; `is_extreme`/`has_swept_liquidity` gerçek hesap.
4. SMC'yi bonus değil **kapı** yap: geçerli POI yoksa skor eşiğe ulaşamaz; yön BOS/CHoCH + HTF'den gelir.
5. FVG puanı konuma bağlansın (fiyat FVG içinde / OB ile örtüşük); displacement yön uyumlu.
6. Premium/Discount, son kırılım bacağının dealing range'ine göre.
