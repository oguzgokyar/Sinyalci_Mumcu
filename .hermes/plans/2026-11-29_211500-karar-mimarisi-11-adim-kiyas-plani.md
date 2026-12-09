# Sinyalci Mevcut Karar Mimarisi vs Görseldeki 11 Adımlı Karar Mimarisi — Karşılaştırmalı Test Planı

> **Durum:** Plan hazır, kullanıcı onayı ("başla" + karar seçimleri) bekleniyor. Kod değişikliği yapılmadı; canlı `master` (`8d12b28`) çalışmaya devam ediyor.
> **Hedef:** Bugünkü canlı Sinyalci karar zincirinin (BASE koşu 18) ve `smc-v2` dalının (koşu 24) başarısını, görseldeki 11 adımlı FSM tabanlı trade karar mimarisiyle **Backtest Lab** üzerinde aynı tarihsel M1 verisi, aynı maliyet modeli ve aynı istatistiksel ölçütlerle (net R/işlem, %95 takvim günü bloklu bootstrap GA, rastgele yön tabanı, Walk-Forward, K8 kapısı) elma-elma karşılaştırmak.
> **Mimari İlke:** Canlı sisteme (port `:8000`, `master`) dokunulmaz (INVARIANT 8). Tüm geliştirmeler izole git worktree'de (`exp/arch11-benchmark`) yapılır. Görseldeki 11 adımın birbirinin etkisini örtmemesi için deney yalnızca tek dev paket olarak değil, **katmanlı ablasyon (B1 → B2 → B3a/B3b → B_FULL)** biçiminde koşulur.
> **Tech Stack:** Python 3.11 (`.venv`), Polars, DuckDB (`data/backtest.duckdb`), `hmmlearn` (GaussianHMM), `scikit-learn` / opsiyonel `catboost`, `pytest`, Backtest Lab (`src/backtest/`).

---

## 1. Doğrulanmış Mevcut Durum (Kod ve DB Taraması)

Aşağıdaki tüm bulgular doğrudan kaynak koddan ve salt-okunur DB sorgularından doğrulanmıştır (`2026-11-29`):

- **Canlı Çalışan Süreç (*koddan + ps ile doğrulandı*):**
  - `master` @ `8d12b28` (479 test toplanıyor), `uvicorn src.api.main:app --port 8000` (`Sat Nov 28 23:28:17 2026`).
  - Canlı KV (`data/sinyalci.db`, salt okuma): `watchlist_symbols=["XAUUSD"]`, `reentry_cooldown_min=15.0`, `paper_initial_balance=50000.0`, `paper_risk_pct=1.0`, `daily_drawdown_limit_pct=3.0`, `market_calendar_guard.enabled=true` (`block_holidays=true`, `block_closed_sessions=true`, `rollover_mode="utc_fixed"`).
- **Bugünkü Canlı Karar Zinciri (*koddan doğrulandı*):**
  - Tek karar zinciri: `src/execution/decision_chain.py:15-105` + `src/execution/screener_engine.py:78-213` + `src/execution/autopilot_engine.py:828-950`.
  - Yön ve puanlama (`score_bars`, `screener_engine.py:78-213`): H1 mumlarında `SMA50` yönü (20p) + `EMA10` ±%0.8 (15p) + RSI bandı (15p) + son aktif OB teması (25p) + aynı yönlü FVG varlığı (15p) + son 3 mumda yönsüz displacement (10p). Eşik `MIN_SIGNAL_SCORE=75`, yön eşiği `DIRECTION_MIN_SCORE=60`. OB zorunlu değildir (`20+15+15+15+10=75`).
  - Giriş ve çıkış (`autopilot_engine.py:901-906`, `decision_chain.py:91-104`, `autopilot_engine.py:139-153`): Canlı mid fiyattan anlık market girişi; sabit pip SL (`XAU=6.0`, `NAS=50.0`, `JPY=0.35`, `FX=0.0020`), sabit lot (`XAU=0.5`, diğerleri `1.0`), TP1 (`2.0R`)'de **tam (%100) kapanış**.
- **Görselde Geçen Ama Canlı Kararda Kullanılmayan/Ölü/Lookahead İçeren Modüller (*koddan doğrulandı*):**
  - `src/execution/state_machine.py:6-93` (11 aşamalı `TradeStateMachine`): Yalnızca `tests/test_state_machine.py` ve `tests/test_e2e_paper_trading.py` içinde çağrılır; canlı `AutopilotEngine` tarafından **hiç kullanılmaz**.
  - `src/smc/cisd_trigger.py:7-87` (`detect_cisd_trigger`): Canlı otopilotta veya backtestte **hiç çağrılmaz**.
  - `src/ml/regime_hmm.py:14-83` (`MarketRegimeHMM`, `hmmlearn` kurulu): Yalnızca `LiveMarketEngine.update_all_timeframes` (`src/ingestion/live_feed.py:242-257`) içinde UI gösterimi için çalışır; `AutopilotEngine` kararını etkilemez.
  - `src/ml/setup_scorer.py:14-59` (`SetupScorer`): Gerçek CatBoost değildir; sabit aritmetik formüldür (`0.45 + (score/12)*0.35 + 0.05*killzone`). Üstelik `.venv` içinde `catboost` paketi **kurulu değildir** (`importlib` kontrolü: `catboost=False`, `lightgbm=False`, `sklearn=True`, `hmmlearn=True`).
  - `src/smc/fvg_engine.py:69-154` ve `src/smc/structure_engine.py:60-166`: `mitigated` ve `invalidated` bayraklarını **tüm seri boyunca geleceğe bakarak** (`range(i+1, n)`) işaretler (lookahead). Ayrıca `detect_swings(..., window=1)` onay gecikmesi olmadan tüm seriyi döndürür.
  - `src/smc/smt_engine.py:9-86`: Yalnızca son 2 barın (`[-2], [-1]`) high/low değerini karşılaştıran basit bir prototiptir; canlı kararda kullanılmaz.
  - `src/execution/risk_manager.py:6-59` (`RiskManager.calculate_lot_size` / `calculate_dynamic_stop`): Dinamik lot ve `0.5*ATR` stop metotları var ama `AutopilotEngine` tarafından kullanılmaz (`chain.fixed_sl_distance` ve `chain.lot_size` kullanılır).
- **Alternatif SMC v2 Taslak Kolu (*koddan + DuckDB'den doğrulandı*):**
  - `/opt/data/Sinyalci_Mumcu_smc2` (`smc-v2` dalı @ `fe6128f`, master'a birleştirilmedi): `src/smc/v2.py` (lookahead-safe H4 kırılım yönü + H1 OB/FVG + FVG içi giriş + OB ötesi 0.1 ATR SL + 2R tam kapanış).
  - Son 1 yıl (2025-08 → 2026-08) Lab sonucu (koşu 24 vs koşu 18 kırpılmış): 102 işlem, net **−0,286R** [−0,537; −0,033], WR %24,5 vs bugünkü zincir **−0,073R**.
- **Backtest Lab Altyapısı ve Tarihsel Veri (*koddan + `bt.py status` + DuckDB ile doğrulandı*):**
  - `src/backtest/market.py` (`HistoricalMarket`): M1 verisinden yalnızca H1 (`bars()`) üretir; D1/H4/M15/M5 için henüz `resample` portu yoktur (H4 yalnızca `smc-v2` worktree'sinde eklenmiştir).
  - `src/backtest/runner.py` (`BacktestRunner`): Canlı `AutopilotEngine`'i SimClock ile dakika dakika yürütür; ancak çıkışı `AutopilotEngine._manage_open_trades` (`evaluate_exit`) üzerinden **tek aşamalı tam kapanış** olarak yapar. Kısmi TP1 (%50 kapatma + BE+1 pip) ve Trailing SL ile TP2 (1:4R) muhasebesi henüz yoktur.
  - Tarihsel M1 kapsamı: 5 sembol (`EURUSD`, `GBPUSD`, `USDJPY`, `XAUUSD`, `NAS100`) için `2023-01` → `2026-10` HistData M1 BID (`HDBID`) tam + `2026-11` Dukascopy BID/ASK (24 BID / 10 ASK gün) + `2026-03`–`2026-10` arası ayda 2 gün ASK spread örneği.
  - **Eksik Veriler (Önemli Kısıtlar):**
    1. `data/market/m1` altında **DXY / USDX M1 verisi yoktur**.
    2. **Tarihsel haber takvimi (FF Red Folder 2023–2026)** yoktur (`news_filter="none"`).
    3. **Gerçek ASK spread** yalnızca ~26 gün vardır; geri kalan aylar saatlik medyan spread modelidir (`src/backtest/market_data/resample.py:25-35`).

---

## 2. Mevcut Sinyalci vs Görseldeki 11 Adımlı Mimari — Eşleme ve Test Edilebilirlik Matrisi

| Adım | Görseldeki Mimari (11 Adım) | Bugünkü Canlı (`master @ 8d12b28`) | `smc-v2` (`fe6128f`) | Backtest Lab'da Test Edilebilirlik & Eksikler |
|---|---|---|---|---|
| **1. `SCAN_BIAS` (`H4/D1`)** | H4 fraktal swing high/low + **20-SMA** + kurumsal Order Flow yönü | Yok (`H1 SMA50` kullanıyor; `live_feed.py:291` UI için `H4 20-SMA` hesaplar) | Kısmen (yalnızca H4 kırılım yönü; `20-SMA` ve D1 yok) | **Tam test edilebilir.** M1'den sıfır-lookahead D1 & H4 kapanmış mum üretilir. |
| **2. `POI_MAPPING` (`H1`)** | Unmitigated Extreme OB + FVG %50 CE havuzu | Zayıf (`structure_engine` & `fvg_engine` lookahead'li; OB zorunlu değil; FVG "var mı" kontrolü) | H1 son kırılım OB + en yakın FVG (lookahead'siz) | **Tam test edilebilir.** Prefix-safe H1 Extreme OB + FVG (%50 CE) havuzu yazılır. |
| **3. `WAIT_POI_TAP` (`H1/M15`)** | Fiyatın OB/FVG kutusuna ilk temasında fitil/gövde derinliği izleme | Sadece son H1 barda `low <= ob.top` (FVG tap kontrolü yok) | Canlı mid fiyat `fvg_bottom <= p <= fvg_top` | **Tam test edilebilir.** H1/M15 kapalı mumları + 1/5 dk kadansta ilk temas takibi. |
| **4. `LTF_CONFIRMATION` (`M15/M5`)** | M15/M5 **CISD** teyidi (gövdeli hacimli kırılım + fitil tepkisi) → giriş & SL sabitlenir | **Yok** (`cisd_trigger.py` ölü kod; anlık H1 giriş) | **Yok** (M15/M5 alt zaman dilimi yok) | **Tam test edilebilir.** M1'den M15/M5 sentezi + lookahead-safe `detect_cisd_trigger`. Not: HistData'da `volume=0` olduğundan "hacimli kırılım" mum gövde/ATR oranıyla (`body >= k*ATR`) temsil edilmelidir. |
| **5. `AI_VALIDATION` (`Sistem`)** | Gaussian HMM (`!= SHOCK`) + **CatBoost** 12 Confluence skoru (`>= 8/12`) | **Yok** (`SetupScorer` yalnızca UI; CatBoost yok) | **Yok** | **Kısmen / Çift Kolla Test Edilebilir.** (a) Kuralsal 12-skor + rolling HMM fit (sıfır yeni paket). (b) Gerçek Walk-Forward ML (`CatBoost` kurulumu veya `sklearn.HistGradientBoostingClassifier`). |
| **6. `ORDER_DISPATCH` (`İnfaz`)** | Dinamik lot (`Kasa * %1.0 / Stop`) + **DXY korelasyon tavanı** + Limit/Piyasa emir | Sabit lot (XAU 0.5, diğer 1.0) + Sabit pip SL; korelasyon tavanı yok | Plan K1 risk bazlı lot (henüz koşturulmadı); korelasyon yok | **Lot tam test edilebilir.** **DXY korelasyonu için karar gerekir:** depoda DXY yok; ya HistData'dan `USDX` çekilir ya da 4 pariteden USD-beta/eşzamanlı USD maruziyet limiti uygulanır. |
| **7. `PENDING_ACTIVE` (`İnfaz`)** | Spread tavanı + **maks. 1.5 pip kayma** + süre aşımı iptali | Anlık market emri (`open_paper_trade`); `PENDING_ACTIVE` ve spread tavanı yok | Market emri | **Yakınsanabilir.** M1/saatlik spread modeliyle `spread <= tavan` kapısı ve bekleyen limit emir (`trade-through` dolumu + TTL timeout) simüle edilir; gerçek broker slippage/red logu olmadığı için maks 1.5 pip eşiği spread/M1 açılış boşluğu (gap) üzerinden modellenir. |
| **8. `IN_POSITION` (`12–72 Saat`)** | Haber Karartması (`News Guard`) + Gece Rollover izleme | Canlıda `NewsService` + `market_calendar` var; BT'de `news=none` | Aynı | **Kısmi.** Rollover (`20:50–21:15 UTC`) ve piyasa takvimi tam test edilir. **2023–2026 tarihsel FF haber arşivi olmadığı için News Guard test edilemez** (ayrı kısıt olarak raporlanır). |
| **9. `RISK_FREE_SCALE` (`Canlı Fiyat`)** | **1:2.0R'da %50 kısmi kapanış** (+1.0R) + SL → **Breakeven + 1 pip** | **Yok** (TP1 2.0R'da %100 tam kapanış) | Yok (2.0R tam kapanış) | **Tam test edilebilir.** İki ayaklı pozisyon muhasebesi (M1 bar içinde TP1 → %50 realizasyon + SL=BE+1 pip) `BacktestRunner` içine eklenir. |
| **10. `RUNNER_TRAIL` (`H4/H1`)** | Kalan %50 lotla **TP2: 1:4.0R**'a kadar **Trailing SL** | **Yok** | Yok | **Tam test edilebilir.** H1/H4 swing trailing SL tanımı netleştirilip M1 yolunda yürütülür. |
| **11. `POST_TRADE` (`Veritabanı`)** | SQLite + DuckDB kayıt, FSM sıfırlama | SQLite + `daily_pnl` + DuckDB (`bt_runs`/`bt_trades`) | Aynı | **Tam test edilebilir.** V3 muhasebe denkliği + DuckDB registry. |

> **Geçmişte Reddedilen Öneriler Notu (`sinyalci-mumcu-workflow`):** Kullanıcı daha önce `CISD`, `spread shield`, `portfolio correlation shield` ve `ask/bid` konularını canlı sistem için reddetmiş, `risk-based lot sizing`'i ise backlog'a almıştır. Bu plandaki tüm bileşenler **canlıya alınmak üzere değil**, yalnızca **kullanıcının kendi sağladığı görseldeki mimariyi Lab'da bilimsel olarak ölçmek amacıyla** izole deney dalında çalıştırılacaktır. Risk bazlı lotlamada sembol başı dolar risk değişimi (ör. NAS 60$'dan kasa %1 = 500$'a, XAU sabit 300$'dan 500$'a değişir) ayrı raporlanacaktır.

---

## 3. Bilimsel Test Tasarımı: Kontrol Kolları ve Katmanlı Deney Matrisi

Tek bir "11 adım vs mevcut" koşusu yerine, hangi katmanın değer katıp hangisinin bozduğunu izole eden **tek değişkenli/katmanlı kıyas** kurulur.

### Dönemler ve Kontrol Kolları
- **In-Sample / OOS Test Penceresi:** `2023-01-01` → `2026-08-01` (5 sembol: `XAUUSD`, `EURUSD`, `GBPUSD`, `USDJPY`, `NAS100`; ~3,5 yıl, ~930 işlem günü).
  - *Not:* Kilitli Holdout dönemi (`2026-08-01` → bugün) **kesinlikle kilitli kalır** (`RunSpec.check_holdout()`). Yalnızca K8 kapısını geçen mimari için ayrıca kullanıcı onayıyla tek seferlik açılır.
- **Mevcut Kontrol Kolları (Yeniden koşmaya gerek yok — `data/backtest.duckdb` içinde kayıtlı):**
  - **Kol `A0` (Canlı Master `BASE`, Run 18):** 8.346 işlem, WR %32,9, net **−0,065R** [−0,096; −0,034], rastgeleye göre **−0,032R**, max DD 555,6R, maliyet 0,042R.
  - **Kol `A1` (`SMC v2`, Run 24, `2025-08 → 2026-08` alt penceresi):** 102 işlem, WR %24,5, net **−0,286R** [−0,537; −0,033], vs BASE kırpılmış (**−0,073R**).

### Yeni Test Kolları (Görseldeki Mimari — Kademeli Ablasyon)
| Deney Kodu | Kapsadığı Görsel Adımları | Sabit Tutulanlar / Fark | Amaç |
|---|---|---|---|
| **`ARCH11_B1`** | **Adım 1–4** (H4/D1 Bias + H1 OB/FVG %50 CE + POI Tap + M15/M5 CISD) | Sabit 2.0R tam çıkış (TP1), anlık giriş, AI yok, risk bazlı lot opsiyonel (R bağımsızdır) | Görseldeki **saf SMC + CISD sinyal çekirdeğinin** kalitesini A0 ve A1 ile elma-elma kıyaslamak |
| **`ARCH11_B2`** | `B1` + **Adım 6, 7, 9, 10** (Risk bazlı %1 lot, spread/slippage/limit kapısı, **1:2R %50 kısmi + BE+1 pip + 1:4R Trailing Runner**) | AI yok (Adım 5 kapalı) | Çıkış yönetimi (partial+BE+trailing) ve limit infaz kalkanının beklenti ve düşüşe (DD) etkisini ölçmek |
| **`ARCH11_B3a`** | `B2` + **Adım 5 (Kural/HMM tabanlı)** | Gerçek `MarketRegimeHMM` (`!= SHOCK`, her H4/H1 kapanışında geçmiş pencerede fit) + deterministik 12 Confluence (`>= 8/12`) | Yeni ML paketi kurmadan ve eğitmeden kural + HMM süzgecinin etkisini ölçmek |
| **`ARCH11_B3b`** | `B2` + **Adım 5 (Walk-Forward ML)** | Expanding-window OOS: 2023–2024 verisinden B1/B2 kurulumları + 12 özellik + gerçekleşen sonuç çıkarılır → model eğitilir → **yalnız 2025-01 → 2026-08 OOS** üzerinde `P >= 0.68` ve `>= 8/12` ile test edilir | Görseldeki "CatBoost ML" katmanının aşırı uyum (overfitting) olmadan gerçek OOS kenarı olup olmadığını ölçmek |
| **`ARCH11_FULL`** | Tüm 11 adım (en iyi validasyonlu AI + infaz + çıkış + DXY korelasyon limiti) | Tam mimari vs `A0` (Run 18) | Nihai sistem karşılaştırması + maliyet `×1.0 / ×1.5 / ×2.0` + `vs_random` + 6 aylık Walk-Forward |

### Ölçüm ve Karar Metrikleri (K8 Kapısı + Birebir Kıyas)
Her kol için `src/backtest/pipeline.py` metrikleri üretilir:
1. **Net R/işlem** (`r_net`) ve **%95 Takvim Günü Bloklu Bootstrap Güven Aralığı** (`ci_lo`, `ci_hi`).
2. **Rastgele Yön Tabanına Göre Fark (`vs_random` net↔net)** — aynı giriş zamanı ve aynı SL/TP geometrisinde rastgele yönden iyi mi? (Not: 2-bacaklı 2R/4R+BE çıkışında rastgele taban da **aynı 2-bacaklı çıkış geometrisiyle** hesaplanmalıdır ki taban karşılaştırması adil olsun!)
3. **Eşleştirilmiş Günlük Fark (`Δ = B − A0`)**:
   - **K8 Performans Kapısı:** `Δ CI alt > 0` **ve** 6 aylık Walk-Forward pencerelerinin `≥ %60`'ında `Δ > 0`.
   - **Maliyet Dayanıklılığı:** `cost_mult ∈ {1.0, 1.5, 2.0}` altında `expectancy_r`.
   - **Risk & Operasyon Metrikleri:** Max DD (R ve $), Profit Factor, günlük işlem frekansı, medyan tutma süresi (görsel hedefi 12–72s), sembol/yıl/saat kırılımı, en uzun kayıp serisi, kasa %1 risk altında $ PnL.

---

## 4. Görseldeki Kuralların Matematiksel Netleştirilmesi (Ön-Kayıt Sözleşmesi)

Görselde sözel kalan 5 kural, **kodlanmadan ve sonuç görülmeden önce** kesin formüle bağlanmalıdır (aksi halde sonradan ayar yapma / data-snooping olur):

1. **Adım 1 (`SCAN_BIAS`, H4/D1):**
   - D1 ve H4 kapanmış mumlarda `20-SMA` yönü (`close > SMA20` → BULL) + son onaylanmış fraktal swing kırılımı (`k=2`, gövde kapanışı, `confirmed_idx = idx + k`) aynı yöndeyse bias mühürlenir; D1 ve H4 çelişirse `NO_BIAS` (ya da karar K2'ye göre yalnızca H4 esas alınır).
2. **Adım 2–3 (`POI_MAPPING` & `WAIT_POI_TAP`, H1):**
   - Yalnızca `as_of`'a kadar mitigate/invalidate olmamış H1 Extreme OB (kırılım bacağının en uç ters renkli mumu, `ob_lookback=3`) ve FVG (`gap >= 0.3 * ATR14`, CE %50 seviyesi).
   - Tap şartı: Fiyatın H1/M15 kapalı mumu veya canlı fiyatının `[ob_bottom, ob_top]` veya `[fvg_bottom, fvg_top]` (CE %50 dahil) içine ilk girişi.
3. **Adım 4 (`LTF_CONFIRMATION`, M15/M5):**
   - POI tap olduktan sonraki en fazla `N=16` M15 mumu (4 saat) içinde POI yönünde `detect_cisd_trigger` (`body >= 0.8 * ATR14(M15)`, fitil tepkisi `close` yönünde gövde oranı `>= 0.50`).
   - Giriş & SL sabitleme: Giriş `trigger_price` (veya M15 FVG sınırına limit — Karar K4), SL = CISD `extreme_wick` ± `0.25 * ATR14(H1)` (veya OB uzak kenarı; `r_min_atr=0.5`, `r_max_atr=3.0`).
4. **Adım 9–10 (`RISK_FREE_SCALE` + `RUNNER_TRAIL`):**
   - Pozisyon 2 parçaya bölünür: `lot_tp1 = 0.5 * lot`, `lot_runner = 0.5 * lot` (0.01 lot yuvarlama kuralı belirlenir; örn. min `0.02` lot veya sanal kısmi R muhasebesi).
   - `1:2.0R` (TP1) görüldüğünde ilk %50 kapanır (`+2.0R * 0.5 = +1.0R` brüt), kalan %50'nin SL'i `entry ± 1 pip`'e çekilir (`RISK_FREE_SCALE`).
   - Kalan %50 için Trailing SL: Her yeni kapanan H1 (veya H4) fraktal swing low/high (`k=2`) gerisine taşınır (sadece kâr yönünde güncellenir, asla geri açılmaz), tavan hedef `1:4.0R` (TP2) veya maks tutma `72 saat` (Adım 8'deki `12-72 Saat` penceresi).
5. **Adım 5 (`12 Confluence Skoru` — Düzgün Ağırlıklar):**
   - Görsel `CatBoost ile 12 Confluence skoru (>= 8/12)` diyor. `src/ml/setup_scorer.py:18-23`'deki mevcut ağırlıklar (`HTF +3`, `Sweep +3`, `Displacement +2`, `FVG/OB +2`, `SMT/DXY +2` = toplam 12) ya da genişletilmiş 12-ikili kontrol listesi sabitlenir ve tüm bileşenler **gerçek veriden hesaplanır** (hardcoded `True` yok!).

---

## 5. Adım Adım Uygulama Planı (İzole Worktree: `exp/arch11-benchmark`)

> **Not:** Tüm görevler TDD döngüsüyle ilerler (önce kırmızı test → minimum kod → yeşil test → tam paket doğrulama). Canlı `master` ağacına dokunulmaz.

### Faz 0: İzole Worktree ve Ortam Kurulumu
- **Görev 0.1 — Worktree oluşturma:**
  - Komut: `git worktree add -b exp/arch11-benchmark /opt/data/Sinyalci_Mumcu_arch11 master`
  - `.venv` ve `data/` sembolik bağları bağlanır (`ln -s /opt/data/Sinyalci_Mumcu/.venv .venv`, `ln -s /opt/data/Sinyalci_Mumcu/data data`).
  - Baz doğrulama: `PYTHONPATH=. .venv/bin/pytest -q tests` → **479 passed** (veya güncel baseline).

### Faz 1: Sıfır-Lookahead MTF Veri Portu ve İki Aşamalı Çıkış Simülatörü
- **Görev 1.1 — `HistoricalMarket.bars_tf` (D1, H4, H1, M15, M5 kapalı mum sentezi)**
  - **Dosyalar:** `src/backtest/market.py`, `tests/backtest/test_market_mtf.py` (yeni)
  - **Ne yapılır:** `_Series` içinde `resample` veya önceden hesaplı M5/M15/H4/D1 dizileri tutulur; `bars_tf(symbol, as_of, tf_minutes, limit, include_forming=False)` yalnızca `ts + tf_minutes <= as_of` olan kapanmış mumları döndürür.
  - **TDD Testleri:**
    - `test_bars_tf_excludes_forming_bar_strictly` (M5/M15/H4/D1 için sınır dakikada dahil edilmemeli, 1 dk sonra edilmeli)
    - `test_bars_tf_matches_resample_values` (`resample.py` çıktısıyla OHLC birebir eşitlik)
    - `test_bars_tf_prefix_no_lookahead` (`as_of` anındaki çıktı gelecek mumlar eklenince değişmez)
- **Görev 1.2 — İki Aşamalı Çıkış & Trailing SL + Limit Emir (`PENDING_ACTIVE`) Desteği**
  - **Dosyalar:** `src/backtest/runner.py`, `src/backtest/eval/baselines.py`, `src/execution/autopilot_engine.py` (yalnız deney dalında veya saf çıkış strateji portu üzerinden), `src/storage/db_manager.py`, `tests/backtest/test_partial_exit_and_trailing.py` (yeni)
  - **Ne yapılır:**
    - Tek `TP1_HIT` tam kapanışın yanında **kısmi çıkış + BE+1 pip + Trailing SL + TP2 (4R)** modu deney bayrağıyla (`exit_mode: "tp1_full" | "partial_be_trail"`) eklenir.
    - `trades` şemasına (veya runner iç izleme tablosuna) `initial_risk_usd`, `tp1_hit`, `tp1_pnl`, `runner_lot`, `be_price`, `trailing_sl`, `r_gross` (ağırlıklı gerçekleşen R = `(pnl_part1 + pnl_part2) / initial_risk_usd`) eklenir.
    - **V3 Muhasebe Garantisi:** `Σ (tp1_pnl + runner_pnl) == balance_change == daily_ledger_sum`.
    - **Adil Rastgele Taban (`baselines.py`):** `bracket_outcome_2stage(...)` eklenerek 2R %50 + BE+1 + 4R trailing mimarisi için aynı çıkış geometrisiyle rastgele yön tabanı da hesaplanır.
    - `PENDING_ACTIVE` (limit emir + `max_wait_min` zaman aşımı + spread tavanı + gap slippage kontrolü) simülatöre eklenir.
  - **TDD Testleri:**
    - `test_partial_tp1_moves_sl_to_be_plus_1pip_and_scales_half`
    - `test_same_m1_bar_sl_before_tp1_and_be_check_conservative`
    - `test_trailing_sl_only_ratchets_in_profit_direction_to_tp2`
    - `test_v3_accounting_holds_with_partial_closes`
    - `test_pending_limit_order_fill_and_timeout_cancellation`
    - `test_baseline_2stage_matches_simulator_on_single_trade`

### Faz 2: Görseldeki 11 Adımlı Karar Motorunun Saf (Pure) İmplementasyonu
- **Görev 2.1 — Lookahead-Safe POI + M15/M5 CISD + 12-Confluence Modülü**
  - **Dosyalar:** `src/smc/arch11.py` (yeni, saf modül — I/O ve saat yok), `tests/test_arch11_fsm.py` (yeni)
  - **Ne yapılır:**
    - Adım 1 (`SCAN_BIAS`): H4/D1 fraktal swing + 20-SMA + yapı yönü.
    - Adım 2 (`POI_MAPPING`): H1 unmitigated Extreme OB + FVG %50 CE (yalnız `as_of`'a kadar mitigate olmamış — `fvg_engine.py`'deki gelecek tarama bug'ı olmadan).
    - Adım 3 (`WAIT_POI_TAP`): Fiyatın kutuya ilk girişi (fitil/gövde).
    - Adım 4 (`LTF_CONFIRMATION`): M15 (veya M5) üzerinde `cisd_trigger` + gövdeli/ATR teyidi → giriş fiyatı ve SL sabitleme.
    - Adım 5 (`AI_VALIDATION` kural/HMM kısmı): Her saat/H4 kapanışında yalnızca geçmiş pencereye fit edilen `MarketRegimeHMM` (`!= SHOCK`) + gerçek 12-Confluence skoru (`>= 8/12`).
    - Adım 6–7 (Risk & İnfaz kapıları): Dinamik risk bazlı lot (`calculate_trade_metrics` çarpanlarıyla `1_lot_risk` hesabı), DXY/USD korelasyon limiti, spread tavanı.
  - **TDD Testleri:**
    - `test_arch11_no_lookahead_prefix_equivalence` (tüm adımlar için rastgele yürüyüş üzerinde önek eşitliği — INVARIANT 1)
    - `test_arch11_bias_requires_h4_structure_and_sma20`
    - `test_arch11_cisd_confirmation_sets_structural_sl`
    - `test_arch11_risk_based_lot_and_correlation_cap`
    - `test_arch11_hmm_never_fits_on_future_bars`

### Faz 3: Walk-Forward Tabular ML Hattı (Adım 5 — CatBoost / HistGB)
- **Görev 3.1 — Lookahead-Safe Özellik Çıkarımı & Expanding Walk-Forward Eğitim**
  - **Dosyalar:** `src/ml/arch11_trainer.py` (yeni), `tests/test_arch11_ml.py` (yeni)
  - **Ne yapılır:**
    - `2023-01 → 2024-12` (veya kayan 6 aylık genişleyen pencerelerle) `ARCH11_B1` kurulum sinyalleri çıkarılır.
    - Her sinyal anında (`as_of`) bilinen özellikler (HTF bias uyumu, OB/FVG mesafesi, CISD gövde/ATR oranı, fitil oranı, RSI, H1/H4 ATR oranı, HMM rejimi, killzone saati, korelasyon/SMT, son 24s volatilite) kaydedilir.
    - Etiket: `y = 1` eğer işlem M1 yolunda TP1 (2R)'ye SL'den önce ulaşırsa, `y = 0` aksi halde (etiket yalnızca gelecekte oluştuğu için eğitim penceresi `train_end + max_hold_72h < test_start` boşluğu ile izole edilir — **sıfır sızıntı**).
    - Karar K1'e göre `CatBoostClassifier` (veya `HistGradientBoostingClassifier`) eğitilir ve OOS (`2025-01 → 2026-08`) üzerinde olasılık tahmini (`P >= 0.68`) uygulanır.
  - **TDD Testleri:**
    - `test_walkforward_purge_gap_prevents_label_leakage`
    - `test_ml_predictor_deterministic_given_seed`

### Faz 4: Deney Ön-Kayıtları, Koşular ve İstatistiksel Kıyas Raporu
- **Görev 4.1 — Ön-kayıt YAML dosyaları & Çalıştırma (`nice -n 15`)**
  - **Dosyalar:** `bt/experiments/ARCH11_B1.yaml`, `ARCH11_B2.yaml`, `ARCH11_B3a.yaml`, `ARCH11_B3b.yaml`, `ARCH11_FULL.yaml` (deney dalında commit edilir).
  - **Koşu sırası (5 sembol × 2023-01 → 2026-08, `B3b` için 2025-01 → 2026-08; BASE Run 18 ilgili pencereye kırpılarak kıyaslanır):**
    1. Smoke test (1 aylık pencere, 2025-03): hata yok, >0 işlem, V3 muhasebe `ok=True`, `sim_agreement == 1.0`.
    2. `ARCH11_B1` vs `A0` (Run 18) ve `A1` (`SMC v2`, 2025-08→2026-08).
    3. `ARCH11_B2` vs `ARCH11_B1` (çıkış & limit infaz katkısı) ve vs `A0`.
    4. `ARCH11_B3a` ve `ARCH11_B3b` vs `B2` (AI/HMM katmanı katkısı; **not:** `trial_count_total` Benjamini-Hochberg / DSR düzeltmesiyle raporlanır!).
    5. `ARCH11_FULL` vs `A0` (K8 kapısı kontrolü + `vs_random` + maliyet ×1.0/×1.5/×2.0 + sembol/yıl/saat kırılımı).
- **Görev 4.2 — Karşılaştırma Raporu ve Vault Kaydı**
  - **Dosyalar:** `vault/04_Gelisme_ve_Hafiza/BT_Kiyas_Mevcut_vs_Arch11_2026-11-29.md` (ve `vault/00_Index.md`), `araştırma/Hermes Araştırma/arch11_compare.py`.
  - Eğer ve **yalnızca** K8 kapısı geçilirse (`Δ CI alt > 0` ve `WF ≥ %60` ve `vs_random CI alt > 0`), kilitli dönem (`2026-08 → 2026-11`) için ayrıca kullanıcıdan Holdout açma onayı istenir.

---

## 6. Kabul Kriterleri & Doğrulama Adımları

1. **Test İzolasyonu & Mevcut Suite:** Tüm testler `PYTHONPATH=. .venv/bin/pytest tests -q` ile yeşil kalır; canlı `data/sinyalci.db` ve canlı `:8000` servisi hiçbir aşamada değiştirilmez.
2. **Lookahead Yokluğu (V1):** Önek eşitliği testi (`test_arch11_no_lookahead_prefix_equivalence`) + MTF bar kapanış testleri %100 geçer.
3. **Muhasebe & Determinizm (V3, V8):** `RunResult.accounting["ok"] == True` (`Σ PnL == Δ Bakiye == DailyLedger`); aynı seed ile tekrar koşuda `trades_hash` birebir aynıdır.
4. **Adil Kıyas:** Her yeni kol aynı M1 veri seti (`data/market/m1`), aynı saatlik medyan + Dukascopy ASK spread modeli ve kendi geometrisine uygun `vs_random` net↔net tabanıyla ölçülür.
5. **Şeffaf Sınırlar:** Haber karartmasının (tarihsel FF verisi yok) ve gerçek broker slippage/emrin broker havuzunda dolma detayının tam simüle edilemediği raporda açıkça belirtilir.

---

## 7. Açık Kararlar Tablosu (Başlamadan Önce Yanıt Bekleyenler)

| # | Karar | Seçenekler | Önerilen Varsayılan | Neden |
|---|---|---|---|---|
| **K1** | **Adım 5 ML Motoru (`CatBoost`)** | **(A)** Mevcut `.venv` içine `catboost` kurup kullanmak / **(B)** Yeni paket kurmadan kurulu `scikit-learn` (`HistGradientBoostingClassifier`) + `hmmlearn` kullanmak / **(C)** İlk fazda yalnızca kural/HMM (`B3a`) koşup, eğer `B1/B2` pozitif sinyali yakalarsa sonra ML eklemek | **(C) Önce `B1 → B2 → B3a` (paket kurmadan), ardından onaylanırsa `catboost` veya `sklearn` ile `B3b`** | `requirements.txt:23`'te `catboost` yazsa da kurulu değildir. Üstelik önce alt katmanların (MTF + CISD + 2-kademeli çıkış) tek başına ne ürettiğini görmeden ML eklemek sinyalsiz veriye gürültü uydurur. |
| **K2** | **Adım 1 HTF Bias (`H4 / D1`) & `20-SMA`** | **(A)** D1 + H4 aynı yönde olmalı (ikisinden biri tersse işlem yok) / **(B)** H4 ana yön (fraktal yapı + 20-SMA), D1 yalnızca karşıt güçlü kırılım yoksa onaylar | **(B) H4 yapı + 20-SMA esas, D1 uyumu ek confluence skoru** | D1 + H4 katı `AND` filtresi işlem sayısını yıllık 20–30'a düşürüp istatistiksel gücü öldürebilir (`SMC v2` H4-tek başına bile yılda 102 işlem üretti). |
| **K3** | **Adım 6 DXY Korelasyon Tavanı (Veri Eksikliği)** | **(A)** HistData'dan `USDX` (`DXY`) M1 verisi indirip gerçek DXY serisini kullanmak / **(B)** İndirmeden mevcut 4 USD paritesi (`EURUSD`, `GBPUSD`, `USDJPY`, `XAUUSD`) üzerinde eşzamanlı net USD yönü tavanı (örn. aynı USD yönünde en fazla 1 veya 2 pozisyon) kullanmak | **(B) İlk koşuda parite-içi net USD pozisyon tavanı (+ isteğe bağlı `USDX` verisi kontrolü)** | `data/market/m1` içinde DXY yoktur; parite-içi USD küme tavanı ekstra veri bağımlılığı olmadan aynı korelasyon riskini ölçer. |
| **K4** | **Adım 4–7 Giriş Emri Türü (`CISD` sonrası)** | **(A)** CISD mumu kapandığı anda piyasa emri + spread tavanı / **(B)** CISD sonrası oluşan M15 FVG/OB sınırına bekleyen limit emir (`PENDING_ACTIVE`, maks N saat TTL, `trade-through` dolumu) | **(A) `B1/B2`'de CISD kapanışında piyasa/yakın limit, `FULL`'da limit emir seçeneği (ya da ikisini tek değişkenle A/B ölçmek)** | Görsel Adım 6'da "limit veya piyasa emri", Adım 7'de `PENDING_ACTIVE` diyor. Limit emir olumsuz seçim (adverse selection) riski taşır; ayrı ölçülmesi doğru olur. |
| **K5** | **Adım 10 Trailing Stop (`RUNNER_TRAIL`) Kuralı** | **(A)** Kapanmış H1 fraktal swing (`k=2`) gerisine iz sürme / **(B)** Kapanmış H4 fraktal swing (`k=2`) gerisine iz sürme / **(C)** ATR tabanlı trailing (ör. zirveden `1.5 × H1 ATR14`) | **(A) H1 fraktal swing (`k=2`, onaylı) gerisi, 1:4.0R tavan TP2 ve 72 saat maksimum süre** | Görselde `H4 / H1` yazıyor ve vade `12-72 Saat`. H4 swing 72 saat içinde çoğu zaman oluşmadan süre dolar; H1 swing (`k=2`) 12–72 saatlik vadeye uygundur. |
| **K6** | **Deney Kapsamı & Reddedilen Öğeler Politikası** | **(A)** Sadece izole `exp/arch11-benchmark` worktree'sinde Lab ölçümü (canlı `master`'a **hiçbir** değişiklik önerilmez; reddedilen CISD/korelasyon/spread öğeleri yalnızca deney raporunda kalır) / **(B)** K8 kapısını geçerse canlıya geçiş için ayrı karar | **(A) Yalnızca izole Lab ölçümü & karşılaştırma raporu** | Kullanıcının "başarısını test edebilir misin?" talebiyle ve `sinyalci-mumcu-workflow` "canlıya ancak kanıt + açık onayla" kuralıyla %100 uyumludur. |
