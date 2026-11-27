---
title: Backtest Mimarisi — Araştırma ve Veri Doğrulaması (27.11.2026)
created: 2026-11-27
type: research
tags: [backtest, parite, dukascopy, lookahead, istatistik]
---

# Backtest Mimarisi — Araştırma ve Veri Doğrulaması

- durum:: plan_onay_bekliyor
- katman:: dogrulama
- plan:: `.hermes/plans/2026-11-27_123000-backtest-mimarisi.md`
- ilgili:: [[Islem_Analizi_2026-11-27]]

## Karar
Önceki plan dosyaları (Lab, B fazı) karar kaynağı değil; hiçbiri onaylanmadı. Yeni geliştirmeler, önce kurulacak backtest altyapısında tek değişkenli A/B ile ölçülecek.

## Doğrulanan gerçekler
- Canlı karar: yalnızca H1, 50 mum, oluşan mum dahil; döngü ≈ 18 sn, SL/TP 2 sn (`screener_engine.py:86`, `live_feed.py:77-106`).
- Dukascopy M1 BID ve ASK iniyor; kayıt sırası zaman, open, close, low, high, hacim; ay 0 tabanlı; nokta FX 1e5, XAU 1e3, NAS (`USATECHIDXUSD`) 1e3. Sık 503 → üstel bekleme.
- Parite 26.11 EURUSD H1: Dukascopy BID − Biquote ≈ −0,3 pip (yarım spread, Biquote = mid); hiza UTC. XAU/NAS paritesi henüz doğrulanmadı.
- Kurulu paketler: polars 2.1, duckdb 2.0, numpy, scipy, sklearn. pandas/pyarrow yok. Sunucu 2 çekirdek, 3 GB RAM, 8,2 GB boş disk.

## Mimari ilkeler (kaynaklı)
- **Aynı kod, farklı port:** NautilusTrader backtest ve canlıda aynı çekirdeği çalıştırır; yalnızca veri/yürütme istemcisi değişir. https://nautilustrader.io/blog/why-nautilustrader-exists/
- **Oluşan mum ve mum içi yol:** kapanmış mum backtest'i oluşan mumla verilen canlı kararları göremez (repaint); alt zaman dilimiyle yol çözümü gerekir ama tick değildir. https://tickerly.net/pine-script-strategy-tester-limitations/
- **Aşırı uydurma:** PBO/CSCV (Bailey, Borwein, López de Prado, Zhu) https://www.davidhbailey.com/dhbpapers/backtest-prob.pdf ; deneme sayısı ve Deflated Sharpe https://papers.ssrn.com/sol3/papers.cfm?abstract_id=2460551 ; purging/embargo (AFML).

## Planın omurgası
Karar çekirdeği (`src/core`) → Dukascopy M1 mid deposu → M1'den oluşan mum kurucu + M1 yol çözücü → gerçek spread maliyeti → rastgele taban, bloklu bootstrap, eşleştirilmiş A/B, walk-forward, holdout, DSR, PBO → doğrulama paketi V1–V8 (lookahead, karakterizasyon, muhasebe, canlı mutabakat, karar günlüğü paritesi, kalibrasyon, kadans, determinizm).
