# Plan — Backtest Lab: saatlik analiz ve saat penceresi deneyi

- durum:: taslak (onay bekliyor — "başla")
- tarih:: 2026-12-09
- tetikleyen:: Koşu #53 zarar analizi (06–11 UTC girişleri n=44, −0,276R, iki yarıda negatif)
- kapsam:: yalnız Backtest Lab (ölçüm + deney). Canlı motor, canlı KV, `sweep_reversal` kuralı DEĞİŞMEZ.

## 1. Bugünkü durum (kodla doğrulandı)

| Konu | Durum | Yer |
|---|---|---|
| Saatlik kırılım hesabı | VAR ama görünmüyor: `summarize()` `by_hour_utc` üretiyor (yalnız n/WR/E[R]), UI yalnız Sembol + Yıl tablosu gösteriyor | `src/backtest/eval/metrics.py:42-51`, `ui/bt.js:652-653,674-675` |
| Saat dilimine göre GA / iki yarı / rastgele taban | YOK | — |
| Gün (haftanın günü), seans kırılımı | YOK | — |
| Saat yasağı motoru | VAR (canlı ve Lab aynı kod): `block_hours_utc` giriş anının UTC saatinde yeni işlemi `SESSION_HOUR` koduyla engeller | `src/execution/autopilot_engine.py:893`, `settings_schema.py:273` |
| Saat yasağını Lab formundan denemek | YOK: katalogda bayraklı uygun kod yok (E09 `flag: None` → 400; P2 üç değişkeni birden değiştirir ve seçilirse P2 kaydının üzerine yazar) | `src/backtest/catalog.py:36,56`, `src/api/bt_routes.py:235` |
| Kısmi `chain_experiment_config` tuzağı | `kv.update()` tüm JSON'u değiştirir; yalnız `{"block_hours_utc":[...]}` gönderilirse çekirdek `legacy`'ye döner (şema varsayılanı) | `bt_routes.py:242`, `runner.py:152`, `settings_schema.py:258` |
| Engellenen sayımları | `bt_blocked` zaten saatli (`time`) ve sebepli tutuluyor → SESSION_HOUR otomatik sayılır | `runner.py:230` |

Not: Çalışma ağacında başka oturuma ait commit'lenmemiş `src/backtest/spec.py` değişikliği (reference_id/candidate_patch alanları) ve `tests/backtest/test_reference_identity.py` var. Bu plan `spec.py`'ye dokunmaz; uygulamada önce `git status` ile tekrar kontrol edilir, onların dosyaları commit'e katılmaz.

## 2. Hedef (kullanıcının göreceği)

1. Backtest Lab → sonuç ekranında **"Saatlik analiz"** kartı: 24 saat × (n, kazanma %, E[R], %95 GA, keşif/doğrulama E[R], rastgele yön farkı), sembol filtresiyle birlikte çalışır, saat gösterimi **UTC / TSİ** seçilebilir. A/B deneyde A, B ve Δ yan yana.
2. **Seans ve gün tabloları**: Asya 00–06, Londra 06–11, Londra-NY 11–16, Geç 16–24 UTC; Pzt…Cum.
3. **"Zarar saati tarayıcısı"**: bitişik 1–6 saatlik tüm blokları tarar, iki yarıda da negatif olanları listeler ve **kaç bloğa bakıldığını + çoklu-test düzeltmesini (Benjamini–Hochberg)** yanına yazar → "sonradan seçim" tuzağı ekranda görünür.
4. Yeni deney formunda **"Saat yasağı" seçici**: 24 kutucuk; işaretleyince B kolu canlı zincir ayarının TAM kopyası + yalnız `block_hours_utc` farkıyla ön kayda girer (kısmi JSON tuzağı ortadan kalkar). Katalogda yeni kod **E22 "Saat penceresi yasağı"**.
5. CLI: `scripts/bt_hourly.py <run_id> [--symbols ...] [--tz tsi]` aynı raporu terminale basar (koşu #53 betiğinin kalıcı hali).

## 3. Tasarım

### 3.1 Hesap modülü — `src/backtest/eval/hourly.py` (yeni, saf fonksiyonlar)
```
hour_of(t, tz="utc") -> int                      # entry_time → saat (TSİ = UTC+3 sabit; DST yok)
hourly_table(trades, tz, split="2025-01-01") -> {hour: {n, win_rate, expectancy_r, ci_lo, ci_hi,
                                                 e_discovery, n_discovery, e_validation, n_validation,
                                                 vs_random}}
session_table(trades) / weekday_table(trades)    # aynı alanlar
block_scan(trades, min_len=1, max_len=6, min_n=20, split=...) -> {cells_tested, blocks:[{start,end,n,e,
                                                 e_discovery,e_validation,p_le_zero,bh_significant}]}
hourly_delta(a_trades, b_trades, tz) -> {hour: {n_a,n_b,e_a,e_b,delta}}   # A/B
```
- GA: mevcut `stats.bootstrap_mean_ci` (gün-blok); p: `stats.paired_day_delta`/bootstrap `p_le_zero`; düzeltme: mevcut `stats.benjamini_hochberg`. Yeni istatistik kodu yazılmaz.
- Yalnız `status == CLOSED` ve sayısal `r_net`; maliyet çarpanı `apply_cost_mult` ile mevcut yol.
- Saat = **giriş** anı (karar saati). Tutma süresi boyunca saat maruziyeti bu fazda yok (bkz. sonraki fazlar).

### 3.2 API — `GET /api/v1/bt/runs/{rid}/hourly` ve `GET /api/v1/bt/experiments/{code}/hourly`
- Sorgu: `symbol` (çoklu, result-view ile aynı), `tz=utc|tsi`, `split` (varsayılan 2025-01-01).
- Saklı `bt_trades`'ten hesaplanır, motor yeniden çalışmaz; `run_id+symbols+tz` anahtarlı küçük LRU (≤16). Ölçülen beklenti: 400 işlem ≈ 0,1–0,3 s (2000 bootstrap × 24 hücre); blok taraması 6×24=144 hücre ≈ 1 s → yalnız istekte, arka plan döngüsü yok.
- Yetki: `/api/v1/bt/` öneki zaten `PAGE_API_MAP['btlab']` içinde → yeni GET otomatik `btlab` sayfasına düşer; `test_every_api_get_route_is_classified` yeşil kalmalı.

### 3.3 Deney desteği
- `catalog.py`: `{"code":"E22","title":"Saat penceresi yasağı (giriş saati, UTC)","kind":"performance","flag":"chain_experiment_config"}` — hazır `b_kv` YOK (saatler kullanıcıdan gelir; boş seçimde 400).
- `bt_preregister`: B kolunun `kv.chain_experiment_config`'i **kısmi** ise A'nın (canlı anlık görüntü) zincir ayarının üzerine birleştirilir; birleşim `ChainExperimentConfig.model_validate` ile doğrulanır; A ve B'ye **aynı** canlı zincir ayarı açıkça yazılır (bugün A boş `kv` ile koşuyor ve canlıyı koşu anında okuyor → ön kayıt ile koşu arasında canlı değişirse iki kol farklı tabana kayar). Bu düzeltme bütün `chain_experiment_config` deneylerine yarar.
- UI formu (`ui/bt.js` + `ui/index.html`, `#btlab-new` içinde): kod E22 seçilince `#btlab-hours` (24 kutucuk, UTC + yanında TSİ etiketi) görünür; gönderimde `b_overrides.kv = {chain_experiment_config: JSON.stringify({block_hours_utc:[...]})}` — birleştirme sunucuda.
- Sembol alanı formda zaten var; E22 için öneri metni: "Bulgu yalnız XAU/GBP/NAS'ta; EUR/JPY'de tersine".

### 3.4 UI — sonuç ekranı
- `#btlab-break-hour` (yeni) `#btlab-break-symbol`/`#btlab-break-year` ile aynı satırda: ısı-tablo (24 sütun; renk = E[R], hücre başlığında n ve GA; n<10 soluk). Üstte `UTC | TSİ` anahtarı. Deney modunda üç satır: A, B, Δ.
- `#btlab-break-session`, `#btlab-break-weekday`: mevcut `breakdownTable` biçimi.
- `#btlab-hour-scan`: "İki yarıda da negatif bloklar" listesi + "Bakılan blok: 144 · BH sonrası anlamlı: k" satırı + sabit uyarı: "Sonradan seçilen saat bir hipotezdir; ön kayıtlı E22 deneyi ve kilitli dönem ile doğrulanmadan canlıya alınmaz."
- Sembol filtresi değişince saatlik kart da aynı seçimle yeniden çekilir (mevcut result-view nesil/iptal korumasını kullanır; eski yanıt yenisini ezmez).
- Paylaşılabilir adres: mevcut `AppRouter` btlab durumu yeterli (yeni alt görünüm yok; tz seçimi `localStorage`).

### 3.5 CLI — `scripts/bt_hourly.py`
`env -u PYTHONHOME PYTHONPATH=. .venv/bin/python scripts/bt_hourly.py 53 --symbols XAUUSD GBPUSD NAS100 --tz utc` → saat tablosu, seans, gün, blok taraması. DB salt okunur (`SINYALCI_BT_DUCKDB` ile kopyaya yönlendirilebilir).

## 4. Yapılmayacaklar
- Canlı `block_hours_utc` değişikliği, Ayarlar → Strateji'ye saat düğmesi (deney sonucu + kilitli dönem onayı olmadan yok).
- Sembol başına saat yasağı, Londra/NY yerel saat (yaz saati) modu — ölçüm gerekçesi yok (Londra yerel 07–12: −0,106R; UTC 06–11 daha belirgin −0,276R). Sonraki faz adayı.
- Yeni arka plan döngüsü, yeni DB tablosu, mevcut koşu kayıtlarının yeniden yazılması.
- `sweep_reversal.py`, `AutopilotEngine` karar akışı, `spec.py` (başka oturumun açık işi).

## 5. Görevler ve TDD testleri (sırayla, her görev ayrı commit)

| # | Görev | Testler (önce KIRMIZI) |
|---|---|---|
| T1 | `eval/hourly.py` | `tests/backtest/test_hourly.py`: `test_hour_of_utc_and_tsi_offset` · `test_hourly_table_counts_closed_only` (OPEN/None r_net hariç) · `test_hourly_table_split_halves` · `test_hourly_ci_uses_day_blocks` (aynı gün 2 işlem tek blok) · `test_session_and_weekday_buckets` · `test_block_scan_reports_cells_tested_and_bh` · `test_block_scan_wraps_midnight` · `test_hourly_delta_ab` · `test_cost_mult_applied` |
| T2 | API iki uç + LRU | `tests/test_bt_hourly_api.py`: `test_run_hourly_200_and_shape` · `test_hourly_symbol_filter_matches_result_view_counts` · `test_hourly_tz_tsi_shifts_by_3` · `test_experiment_hourly_has_ab_delta` · `test_hourly_unknown_run_404` · `test_hourly_requires_btlab_permission` (auth_env) · mevcut `test_every_api_get_route_is_classified` yeşil |
| T3 | Kısmi zincir ayarı birleştirme + E22 katalog | `tests/test_bt_api.py`: `test_prereg_partial_chain_cfg_merges_onto_live` (B'de `strategy_core=sweep_reversal` korunur, yalnız `block_hours_utc` farklı) · `test_prereg_pins_same_chain_cfg_in_both_arms` · `test_prereg_e22_requires_hours` (boş → 400) · `test_prereg_invalid_hour_rejected` (24, −1) · `test_prereg_rejects_unimplemented_flag` E09 ile yeşil kalır |
| T4 | Runner uçtan uca | `tests/backtest/test_runner.py`: `test_block_hours_utc_blocks_entry_and_logs_session_hour` (sentetik M1, 07:00 UTC kurulumu → işlem yok, `bt_blocked` `SESSION_HOUR`) · `test_block_hours_empty_is_parity` (aynı işlem hash'i) |
| T5 | UI kartları + form | `tests/test_ui_bt.py`: id'ler `btlab-break-hour`, `btlab-break-session`, `btlab-break-weekday`, `btlab-hour-scan`, `btlab-hours`, `btlab-hour-tz` · Node VM (`tests/ui_bt_hourly.test.cjs`): `renders 24 cells and n<10 faded` · `tz toggle relabels without refetch` · `stale symbol response ignored` · `E22 form builds partial chain kv from checked hours` · `E22 with no hours shows error, no POST` |
| T6 | CLI `scripts/bt_hourly.py` | `tests/backtest/test_hourly_cli.py`: `test_cli_prints_table_for_tmp_registry` |
| T7 | Vault | `vault/01_Mimari/Backtest_Lab_Mimarisi.md` (saatlik analiz bölümü), `vault/04_Gelisme_ve_Hafiza/Backtest_Saatlik_Analiz_<tarih>.md`, test raporu sayısı, `00_Index.md` wikilink |

## 6. Kabul kriterleri
1. Koşu #53 için `/runs/53/hourly?symbol=XAUUSD&symbol=GBPUSD&symbol=NAS100` → 06–10 UTC saatlerinin birleşimi n=44, E[R]=−0,276 (±0,001); toplam n=205 = result-view n. Blok taraması 06–11'i listeler ve `cells_tested` değerini verir.
2. `tz=tsi` aynı işlemleri 3 saat kaydırır (06 UTC → 09 TSİ), toplamlar değişmez.
3. E22 ön kaydında A ve B YAML'larında `chain_experiment_config` yalnız `block_hours_utc` alanında farklı; `strategy_core=sweep_reversal`, `r_min/max 1.0/4.5`, `entry_mode=confirm` ikisinde de aynı.
4. `block_hours_utc=[]` ile koşu, mevcut koşu ile aynı işlem hash'ini verir (parite).
5. Saatlik uç tek istekte < 1,5 s (koşu #41, 424 işlem), ikinci istek önbellekten < 50 ms. Lab sekmesi kapalıyken ek CPU yok.
6. Tam suite yeşil (bugünkü taban: başlangıçta ölçülür, rapora yazılır) + Node testleri yeşil.
7. Uzman (expert, `btlab` izinli) kullanıcı kartı görür; ön kayıt düğmesi uzmanda gizli kalır (mevcut `EXPERT_HIDE`).

## 7. Uygulama sırası ve doğrulama
1. `git status` → başka oturum dosyalarını listele; tam suite tabanını al.
2. T1 → T2 → T3 → T4 (backend, her biri commit) → canlı sunucu yeniden başlatma GEREKİR (yeni rota). Öncesinde açık işlemler/aktif sinyaller salt okunur kontrol edilir, başka oturumların commit'lenmemiş `src/` değişiklikleri raporlanır (`spec.py`!) — yeniden başlatma onları da canlıya alır; bu yüzden **yeniden başlatma öncesi kullanıcıya sorulur**.
3. T5 (UI, statik dosya — yeniden başlatma gerekmez) → gerçek Chromium'da admin + uzman ile ekran görüntüsü (koşu #53, sembol filtresi, TSİ anahtarı, E22 formu; masaüstü + mobil).
4. T6, T7.
5. Son: E22 deneyini kullanıcı formdan başlatır (önerilen: XAU/GBP/NAS, 2023-01→2026-08, 5 dk, saatler 6–10). Bu plan deneyi otomatik başlatmaz.

## 8. Kararlar (önerilen varsayılan ilk sırada)

| # | Karar | Önerilen | Alternatif |
|---|---|---|---|
| K1 | Saat gösterimi | UTC + TSİ anahtarı (motor UTC'dir) | Yalnız UTC |
| K2 | Kısmi zincir ayarı birleştirme | Sunucuda canlı zincire birleştir, A/B'ye aynı tabanı yaz (tüm deneyler) | Yalnız E22 için birleştir |
| K3 | E22 kapsamı | Yalnız giriş saati yasağı (`block_hours_utc`) | + sembol başına saat (yeni bayrak, ayrı faz) |
| K4 | Bölme tarihi | 2025-01-01 (koşu #52/#53 analizleriyle aynı) | Formdan seçilebilir |
| K5 | Çoklu test düzeltmesi | BH (mevcut fonksiyon), sonucu yanında göster | Düzeltme yok, yalnız hücre sayısı |
| K6 | Sunucu yeniden başlatma | T4 sonrası, kullanıcı onayıyla | Gece/işlem yokken |

## 9. Sonraki fazlar (bu planda yok)
- Tutma süresince saat maruziyeti (hangi saatlerde SL'ye gidiyor; haber saatleriyle kesişim).
- Londra/NY yerel saat modu (yaz saati uyumlu) — ancak UTC bulgusu E22'de tutarsa.
- Sembol başına saat yasağı bayrağı.
- Kilitli dönem (2026-08→) E22 doğrulaması — kullanıcı onayıyla, bir kez.
