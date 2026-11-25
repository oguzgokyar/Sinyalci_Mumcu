---
title: Sinyal Yaşam Döngüsü (TTL) ve Geçersizleşme Politikası
created: 2026-11-24
updated: 2026-11-24
type: module
tags: [sinyal, ttl, yasam_dongusu, risk, otopilot, strateji]
---

# Sinyal Yaşam Döngüsü (TTL) ve Geçersizleşme Politikası

- katman:: cekirdek
- durum:: uygulandi
- modul:: src/execution/signal_lifecycle.py
- ayar_kaynagi:: system_kv.signal_lifecycle_config
- kaynak:: biquote_olcum_2026-11-24

## 1. Neden Gerekli?
Tarayıcı skoru kısa ömürlü koşullara dayanır: Order Block teması sadece son H1 mumunda aranır (`bars[-1]`), displacement son 3 muma (`tail(3)`) bakar. Sinyal üretildikten sonra fiyat girişten uzaklaştıkça R:R bozulur. Eskiden `signals.status='ACTIVE'` sonsuza dek kalıyordu.

## 2. Ölçüm (24.11.2026, Biquote H1/M15, ±0.25R bandında kalma ve SL/TP mesafesine değmeme)

| Sembol | Sabit SL | SL/ATR(H1) | 15 dk | 1 s | 2 s |
|---|---|---|---|---|---|
| XAUUSD | 6 $ | 0.32 | %12 | %3 | %0 |
| NAS100 | 50 puan | 0.22 | %8 | %2 | %0 |
| GBPUSD | 20 pip | 1.32 | %80 | %48 | %31-39 |
| EURUSD | 20 pip | 1.51 | %81 | %52 | %36-43 |
| USDJPY | 35 pip | 1.87 | %85 | %65 | %44-48 |

Sonuç: Sabit SL bir H1 ATR'den küçük olduğu için altın ve NAS100 sinyalleri dakikalar içinde geçersizleşir. Kalıcı çözüm SL'nin ATR'ye bağlanmasıdır (ayrı karar, uygulanmadı).

## 3. Geçersizleşme Kuralları (öncelik sırasıyla)
1. `SL_TOUCHED` — canlı fiyat SL'ye değdi → "Stop seviyesine değdi"
2. `TP_TOUCHED` — canlı fiyat TP1'e girişsiz ulaştı → "Hedefe girişsiz ulaşıldı"
3. `PRICE_DRIFT` — |kayma| > `max_drift_r` → "Fiyat kaçtı". Kalan R:R = (rr − x)/(1 + x); 1:2'de 0.25R → 1:1.4, 0.5R → 1:1.
4. `TTL_EXPIRED` — `expires_at` geçti → "Süre doldu"
5. `SETUP_INVALIDATED` — tarayıcı art arda N taramada aynı yönü ve min. skoru üretmedi → "Kurulum bozuldu"

`expires_at = min(created_at + TTL(sembol), sinyal mumunun H1 açılışı + 2 saat)` (H1 tavanı açıksa).

## 4. Ayarlanabilir Alanlar (Strateji › Sinyal Yaşam Döngüsü)
| Alan | Varsayılan | Sınır |
|---|---|---|
| enabled | true | — |
| default_ttl_min | 60 | 5–480 |
| ttl_min_by_symbol | XAU/NAS100/USTEC 15 · GBP/EUR 60 · JPY 90 | 5–480 |
| cap_at_next_h1_close | true | — |
| max_drift_r | 0.25 | 0.05–1.0 |
| drift_mode | both | both / favorable_only |
| invalidate_on_setup_loss | true | — |
| setup_loss_min_score | 60 | 0–100 |
| setup_loss_grace_scans | 3 (≈54 sn) | 1–20 |
| manual_execute_policy | reject | reject / warn |

## 5. Akış
- `AutopilotEngine.manage_positions` (2 sn tick, `main.py`) → `_manage_open_trades()` (TP1 tam kapanış `TP1_HIT`, SL). `run_cycle` (18 sn) → `_manage_open_trades()` → **`_sweep_active_signals()`** → devre kesici kontrolü → yeni sinyaller. Süpürme ve pozisyon yönetimi devre kesiciden bağımsızdır (invariant #2). Bkz. [[04_Gelisme_ve_Hafiza/TP1_Tam_Kapanis_ve_2sn_Yonetim]].
- Değerlendirme sadece canlı tick ile yapılır: `get_realtime_price(..., fallback_price=None, allow_cache=False)`. Tick yoksa sinyal öldürülmez; yalnız süre dolunca düşer (invariant #1).
- Otopilot işlem açtığında sinyal `EXECUTED` olur.
- Elle uygulama: ACTIVE değilse `SIGNAL_NOT_ACTIVE`; canlı fiyat yoksa `NO_LIVE_PRICE`; geçersizse `reject` → `SIGNAL_INVALID` + EXPIRED, `warn` → `confirm_required` (`?force=true`). Geçerliyse giriş canlı fiyattan, SL/TP mutlak seviyelerde korunur.
- Mükerrer kontrolü yalnız süresi dolmamış ACTIVE sinyali dikkate alır; süresi dolmuş kayıt önce `EXPIRED/TTL_EXPIRED` yapılır.
- Ayar kaydı: `PUT /api/v1/signals/lifecycle/config` → `system_kv` + `autopilot_engine.signal_cfg` (anında). Genel `/settings` yolu bilinçli olarak kullanılmadı (bkz. [[01_Mimari/Dinamik_Konfigurasyon_ve_HotReload]]).
- Motor açılışında ve ayar kaydında `expires_at` değeri olmayan eski ACTIVE sinyallere **sembol kuralına göre** (`compute_expires_at`) bitiş zamanı yazılır. İlk sürüm varsayılan 60 dk yazıyordu; bu yüzden 20:29'daki XAUUSD sinyali 15 dk yerine 60 dk yaşıyordu. Düzeltildi ve canlı DB'deki etkilenen 2 kayıt yeniden hesaplandı.

## 6. Veri Modeli
`signals` tablosuna eklenen kolonlar: `expires_at TEXT`, `invalidation_reason TEXT`, `setup_miss_count INTEGER DEFAULT 0`. Durumlar: `ACTIVE`, `EXECUTED`, `EXPIRED`, `CANCELLED`.

## 7. API ve WebSocket
- `GET /api/v1/signals` → ACTIVE için `valid`, `remaining_sec`, `drift_r`, `live_price`, `pending_reason`; tümü için `expires_at`, `ttl_min`, `invalidation_reason`, `invalidation_label`. `status=CLOSED` = ACTIVE dışındaki tüm durumlar.
- `GET /api/v1/signals/lifecycle` → ayarlar, son 7 gün istatistiği (`by_reason`, `executed`, `avg_life_sec`), sembol bazlı etkin ömür.
- `GET/PUT /api/v1/signals/lifecycle/config`
- WS `signals_tick` → düşen veya yeni sinyal ya da açılan işlem olduğunda yayınlanır.
- Bilgi Bankası `signal_lifecycle` bölümü (8 kart) güncel ayarlardan üretilir: `build_knowledge_section(cfg)`.

## 8. Testler
`tests/test_signal_lifecycle.py` (saf politika), `tests/test_autopilot_lifecycle.py` (süpürücü, devre kesici, KV), `tests/test_signal_api.py` (API, elle uygulama, bilgi bankası), `tests/test_storage.py` (DB). API testleri `routes.db` ve `routes.autopilot_engine` nesnelerini geçici DB ile değiştirir; gerçek `data/sinyalci.db` dosyasına dokunmaz.

## İlgili Notlar
- [[01_Mimari/Durum_Makinesi_FSM]] — Tasarım FSM'i ve sinyal katmanı.
- [[02_Cekirdek_Moduller/Risk_ve_Yurutme_Motoru]] — SL/TP ve R:R disiplini.
- [[02_Cekirdek_Moduller/CISD_Giris_Tetikleyicisi]] — Tasarımdaki limit emirli giriş akışı.
- [[04_Gelisme_ve_Hafiza/Sinyal_Yasam_Dongusu_Hata_Cozumleri]] — Bu geliştirmede çözülen hatalar.
