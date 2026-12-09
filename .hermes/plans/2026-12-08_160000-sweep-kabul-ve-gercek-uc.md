# Sweep kabul (acceptance) ve gerçek uç — analiz + öneri (rev 1)

Durum: ÖNERİ. Onay ("başla") bekleniyor. Bu turda kod/KV/vault değişmedi.

## Tetikleyen vaka
Koşu #54 (E19/B, R bandı 3,6–5,0 ATR), `#BT-GBP-000259` GBPUSD BUY, giriş 11.06.2026 19:00 UTC @ 1.33976,
SL 1.33192, TP 1.35544, SL_HIT −1,01R. `sr.find_setup` ile kapalı H1 mumlarından birebir yeniden üretildi.

| UTC (TSİ) | O/H/L/C | Not |
|---|---|---|
| 12:00 (15:00) | 1.33654/1.33679/1.33404/1.33613 | SSL 1.33499 (10.06 23:00) fitille geçildi, üstte kapandı → **Sweep** olarak işaretlenen mum |
| 13:00 (16:00) | …/1.33392/1.33531 | seviyenin (1.33499) hâlâ **üstünde** kapandı |
| 14:00 (17:00) | …/1.33251/1.33277 | seviyenin altında gövde kapanışı (kabul) |
| 15:00 (18:00) | …/1.33246/1.33356 | **gerçek dip** 1.33246, yine altta kapanış |
| 16:00 (19:00) | …/1.33279/1.33333 | altta kapanış |
| 17:00 (20:00) | …/1.34042/1.33888 | sert dönüş, CHoCH seviyesi 1.33917 kapanışla geçilmedi |
| 18:00 (21:00) | …/1.34077/1.33976 | CHoCH (kapanış > 1.33917) |

SL 1.33192 = gerçek dip 1.33246 − 0,25 × ATR14 (0.00215). Ön BSL 1.34234 girişten yalnızca 1,2 ATR (0,33R) yukarıda.

## Kodda doğrulanan mekanizma (`src/smc/sweep_reversal.py`)
- `detect_sweeps` (:107–141): fitil seviyeyi geçip ters tarafta kapanınca Sweep kaydeder ve swing'i listeden siler; sonraki gövde kapanışları o sweep'i **geçersiz kılmaz**.
- `find_setup` (:214–224): SL çapası `sweep_ext` = sweep mumundan CHoCH mumuna kadarki en uç low/high → SL doğru taşınır. Ancak geçersizlik kontrolü yalnız `choch_idx + 1`'den sonra çalışır; sweep ile CHoCH arasında seviye ötesi gövde kapanışı (kabul/breakdown) kontrol edilmez.
- Aynı fonksiyon canlı (`screener_engine.py:104`), backtest (`backtest_view_service.py:340`) ve grafik (`sweep_anatomy.extract_sweep_geometry`) tarafından kullanılıyor → tek zincir, davranış her yerde aynı (INVARIANT 8 sağlam).
- Gösterim hatası: `extract_sweep_geometry` `sweep_time`'ı ilk fitil mumundan, `sweep_extreme`/`sweep_depth_atr`'yi gerçek dipten alıyor; inspector "15:00 · Fitil 1.33246 (1,18 ATR)" yazıyor ama 15:00 mumunun fitili 1.33404 (0,44 ATR). Gerçek dip mumu grafikte hiç işaretlenmiyor.

## Ölçüm (2023-01 → 2026-07, holdout kapalı; kabul = sweep ile CHoCH arasında seviye ötesi ≥1 gövde kapanışı)
| Koşu | Grup | n | E[R] | 2023-24 | 2025-26 |
|---|---|---|---|---|---|
| #41 (canlı bant 1,0–4,5) | kabul var | 110 | −0,01 | −0,14 | +0,21 |
| | temiz sweep | 221 | +0,09 | +0,17 | −0,03 |
| #54 (3,6–5,0) | kabul var | 49 | +0,40 | +0,32 | +0,49 |
| | temiz sweep | 89 | +0,22 | +0,01 | +0,55 |

İki yarıda ve iki koşuda işaret tutarsız; GA'lar sıfırı kapsıyor. 9+ hücreye bakıldı. Bu veriyle canlı filtre önerilmez.
Canlı: #117 NAS100 (03.12) aynı desen — sweep 10:00, 11:00/12:00 seviye altı kapanış, gerçek dip 12:00, SL_HIT. #116 EURUSD temiz sweep. #114/#115 incelenmedi.
Not: #41'de 424 işlemin 331'i H1 yeniden oynatmada eşleşti (5 dk kadans farkı); #53/#54 tamamı eşleşti.

## Öneriler
### F1 — Gösterim düzeltmesi (karar değişmez, düşük risk)
- `extract_sweep_geometry`: `sweep_wick` (sweep mumunun kendi fitili), `extreme_time` (gerçek uç mumu), `acceptance_bars` (seviye ötesi gövde kapanış zamanları), `sweep_depth_atr` sweep mumu fitilinden; mevcut alanlar korunur.
- `signals_chart.js`: "Sweep" oku sweep mumunda; ayrı "Dip/Tepe · SL çapası" işareti `extreme_time`'da; kabul varsa SSL/BSL çizgisi kesik kırmızı + "Kabul: N mum".
- `signals_inspector.js`: adım 1 satırı fitil = sweep mumu fitili; ⚠ "Sweep sonrası N gövde seviye ötesinde kapandı".
- Testler: `tests/test_sweep_anatomy_extreme.py::test_extreme_time_differs_from_sweep_time`, `::test_acceptance_bars_listed`, `::test_depth_uses_sweep_bar_wick`; GBP #259 sabit mumlarıyla altın test; Node: `sweep marker and extreme marker on different bars`.

### F2 — Lab deneyi E22 (ön kayıtlı, canlıya dokunmaz)
Kontrol = canlı KV (1,0–4,5). Kollar:
- B: sweep ile CHoCH arasında seviye ötesi ≥1 gövde kapanışı → kurulum geçersiz.
- C: ≥2 kapanış → geçersiz.
- D: kabul varsa gerçek uç mumunun kendisi başka bir sağlam swing'i süpürmüş olmalı (yeniden çapalama); yoksa geçersiz.
Karar kuralı K8: iki yarıda da Δ>0 ve day-block GA alt sınırı > −0,05R, WF ≥ 5/8; aksi halde reddet.

### F3 — Lab deneyi E23 (kullanıcının "Ön BSL çok yakın" gözlemi)
Kollar: karşı likidite < 1R ise atla / TP'yi karşı likiditeye çek. #41'de iki yarıda da hafif lehte (+0,08 vs +0,06; +0,13 vs −0,00), #54'te tutarsız → yalnızca deney.

## Kararlar
| # | Karar | Önerilen varsayılan |
|---|---|---|
| 1 | F1 gösterim düzeltmesi yapılsın mı | Evet (karar zinciri değişmez) |
| 2 | E22 kolları | B+C+D, 5 sembol, 2023-01→2026-07 |
| 3 | E23 ayrı deney mi | Evet, E22'den sonra |
| 4 | Canlı filtre | Hayır, Lab K8 geçmeden yok |

## Kabul ölçütleri (F1)
- Tam test paketi yeşil; `score_bars`/`evaluate` çıktısı değişmez (journal replay 0 fark).
- #259 detayında Sweep oku 12:00 UTC, uç işareti 15:00 UTC, "Kabul: 3 mum" görünür.
