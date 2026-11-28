---
title: Tam Sistem Analizi ve Başarı Puanlaması (26.11.2026)
created: 2026-11-26
type: audit
tags: [denetim, sinyal, puanlama, smc, backtest]
---

# Sinyal Üretme Algoritması — Tam Sistem Analizi ve Puanlama

- durum:: analiz_tamam_plan_onay_bekliyor
- katman:: sistem
- plan:: `.hermes/plans/2026-11-26_000752-smc-simulasyon-mimarisi.md`
- ilgili:: [[SMC_Uygunluk_Denetimi_OB_FVG_2026-11-25]], [[Kaynak_Dogrulama_SMC_2026-11-26]], [[01_Mimari/SMC_Simulasyon_Mimarisi]]

## Katman bazında eksikler

> **Güncelleme 26.11 10:25:** A1–A8 acil düzeltmeleri uygulandı ([[Acil_Duzeltmeler_2026-11-26]]). Çözülenler: canlı mid ile giriş ve bayat veri reddi, OB gövde kapanışıyla geçersizlik ve bölge başına tek işlem, sabit `True` sweep/extreme bayraklarının kaldırılması, tek haber kaynağı. Açık kalanlar: oluşan mum, SMA50 yönü, OB tanımı, HTF/PD/killzone, sabit pip SL, sabit lot, `/backtest/run`. Güncel "şimdi" puanı ≈ **29/100** (yürütme 6, risk 8, veri 5, sadakat 5).

| Katman | Bulgu | Kanıt (dosya:satır) |
|---|---|---|
| Veri | Oluşan (`isOpen`) H1 mumu kararda; yalnızca 50 H1 mum (~2 gün); H4/D1 yok; tarihsel depo yok | `live_feed.py:77-106`, `screener_engine.py:77` |
| Veri | Killzone sabit UTC, DST yok | `live_feed.py:18-28` |
| SMC | OB tanımı/yaşam döngüsü, sweep/IDM sabit, swing k=1, tekrar eden OB | `structure_engine.py:60-157` |
| Karar | Yön = SMA50; BOS/CHoCH kullanılmıyor; skor = trend + EMA + RSI + bonus | `screener_engine.py:104-182` |
| Karar | `SetupScorer` "CatBoost" değil, sabit formül (0,45 + skor/12·0,35); yalnızca kokpitte | `setup_scorer.py:45-53` |
| Karar | `ml_prob = skor/100` (olasılık değil) | `autopilot_engine.py:626` |
| Filtre | Killzone, HMM rejimi, SMT kararda yok; autopilot haber kalkanı yüklenmiyor | `live_feed.py:282-318`, skill notu |
| Filtre | Rollover iki farklı pencere (20:50–21:15 ve 20:45–22:15); Çarşamba XAU / Cuma kapanış fonksiyonları kullanılmıyor | `live_feed.py:31`, `risk_manager.py:60-100` |
| Yürütme | Giriş bar kapanışından; sabit pip SL; bölge hafızası yok | `autopilot_engine.py:592-607` |
| Risk | Sabit lot → işlem başı $ risk sembole göre farklı (EUR ≈ $200, XAU ≈ $300, NAS ≈ $50); `calculate_lot_size` kullanılmıyor | `autopilot_engine.py:636` |
| FSM | `TradeStateMachine` canlı akışta kullanılmıyor (yalnızca `fsm_state` metni) | `state_machine.py` |
| Backtest | `/backtest/run`: 50 mum veya sentetik veri; tüm veri üzerinde tespit (lookahead: OB kırılımdan önce "görünür", FVG mitigasyonu gelecekten); HTF/SMT/killzone `True` sabit; zarar yoksa PF = 2,5 | `backtest_engine.py:82-216`, `routes.py:548-560` |
| Doğrulama | Ürün içinde rastgele taban, OOS, maliyet modeli yok; 140 test mekaniği doğruluyor, strateji geçerliliğini veya lookahead'i değil | `tests/` |

**Güçlü yanlar:** WS tick'leriyle 2 sn pozisyon yönetimi, devre kesici ayrımı, sinyal TTL yaşam döngüsü, sıcak ayar yükleme, FVG tanımı doğru, test disiplini, vault.

## Puanlama (100 üzerinden)
| Boyut (ağırlık) | Şimdi | Geliştirme sonrası (beklenen) |
|---|---|---|
| SMC yöntem sadakati (20) | 4 | 17 |
| Kanıtlanmış kenar / sinyal kalitesi (25) | 3 | 5–15 (ölçüme bağlı) |
| Giriş-SL-TP geometrisi ve yürütme (15) | 4 | 12 |
| Risk yönetimi (15) | 7 | 12 |
| Veri bütünlüğü (10) | 4 | 9 |
| Simülasyon / doğrulama kabiliyeti (15) | 2 | 14 |
| **Sistem toplamı** | **24** | **69–79** |

**Kârlı işlem yapabilme (kanıta dayalı):**
- Şimdi: **10/100**. Ölçüm: −0,08R/işlem (rastgele yön −0,06R); canlıda kapanan 42 OB'li işlemin 7'si kârlı, toplam −1402 $.
- Geliştirme sonrası taban beklenti: **25–35/100**. Literatür maliyet sonrası ≈ 0 ya da negatif gösteriyor. İyileşmenin büyük kısmı kayıpların önlenmesinden geliyor: kanıt kapısını geçmeyen model işlem açmaz, yani −0,08R → 0R.
- Bir model kapıyı OOS'ta geçerse üst sınır **45–55/100**. Aday hipotezler: H4 OB + trend uyumu, süpürme-devam, CHoCH+FVG fade.
