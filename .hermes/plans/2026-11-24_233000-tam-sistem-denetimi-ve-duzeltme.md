# Tam Sistem Denetimi (6 Ajan) — Sentez ve Düzeltme Planı

> Kaynak raporlar: `/opt/data/cache/scratch/sinyalci_audit/01_kapanis_pnl.md`, `02_yeniden_giris.md`, `03_zamanlama_fiyat.md`, `04_veri_muhasebe.md`, `05_arayuz.md`, `06_strateji_risk_kesitsel.md`
> HEAD: `c62eb23` (+ commit edilmemiş çalışma ağacı). Tarih: 24.11.2026. Bu plan **sadece plandır**; kod değişikliği yapılmadı.
> Önceki planı tamamlar: `2026-11-24_220000-sinyal-yasam-suresi-ttl-rev2.md` (uygulandı).

---

## 1. Doğrulanmış Bulgular (ana ajan tarafından kendisi kontrol edildi)

| # | Bulgu | Önem | Kanıt (kendim doğruladım) |
|---|---|---|---|
| V1 | **Test paketi canlı DB'de PANIC_CLOSE çalıştırıyor.** `tests/test_api.py::test_control_pause_and_panic_close` gerçek `routes.db` (`data/sinyalci.db`) ile `POST /control/panic_close` çağırıyor → açık işlemler pnl=0 ile kapanıyor; soğuma test sürecinin belleğinde kaldığı için canlı sunucu 14 sn sonra yeniden açıyor. | **KRİTİK** | Bugünkü 20 PANIC_CLOSE/WALLET_RESET anından **15'i** bir pytest çalıştırmasının bitişinden 1.6–3.3 sn önce (Hermes `state.db` mesaj zamanları). **20:45:04 olayı benim oturumumun (`20261124_203610_53edc5`) planlama aşamasındaki test çalıştırmasıdır** (sonuç 20:45:05.96). Kullanıcının "+$260 buharlaştı / 14 sn'de yeniden açıldı" gözlemi buydu. |
| V2 | `panic_close` ve `reset_wallet` exit=entry, pnl=0 yazıyor | KRİTİK | `routes.py:357`, `autopilot_engine.py:239`. Ajan 1: #49 XAUUSD SELL 20:45:04'te ≈ **+$216** kârdaydı (M1 uzlaştırma; tepe +$256). #43'teki ≈ −$246 zarar da silinmiş. |
| V3 | "Günlük" devre kesici günlük değil; tüm zamanların (son 200) realize PnL'i | KRİTİK | `autopilot_engine.py:383,401-402`. **Şu an canlıda AKTİF:** realized −1526.79 ≤ −1500 → otopilot yeni işlem açmıyor ve tarih filtresi olmadığı için kendiliğinden hiç açılmayacak. |
| V4 | Bakiye/win-rate son 200 kapalı işlemden hesaplanıyor; `reset_wallet` geçmişi sıfırlamıyor | KRİTİK | `get_closed_trades(limit=200)`; canlı bakiye 48,473.21, win-rate %1.9 (44 yapay 0-PnL paydada; gerçek ≈ %12.5) |
| V5 | API kimlik doğrulamasız + `allow_origins=["*"]`; panic/reset/toggle/settings internete açık | KRİTİK | `main.py:99`, auth/Depends yok |
| V6 | `close_trade` `status='OPEN'` koşulu yok → çift kapanış/üzerine yazma | YÜKSEK | `db_manager.py:186` |
| V7 | SL/BE/TP2 sonrası soğuma yok; aynı 18 sn döngüde yeniden giriş | YÜKSEK | `_manage_open_trades`'te `set_symbol_cooldown` yok; scratch prob + canlı #10→#13 (13 sn) |
| V8 | Elle "Canlıda Aç" soğuma/açık pozisyon/max 5/devre kesici kontrol etmiyor; canlıda 6 çakışan çift pozisyon | YÜKSEK | Ajan 2 (DB'de #4/#5, #11/#12 …) |
| V9 | SL/TP yönetimi 18 sn'de bir; dolum tetik seviyesinden değil anlık fiyattan → BE zarara döner | YÜKSEK | #16 BE_EXIT −$49.8, #53 SL −$70.77 (beklenen −$50) |
| V10 | TP1'de kısmi kâr yok (sadece BE); tasarım %50 diyor | YÜKSEK | `autopilot_engine.py` TP1 dalı |
| V11 | NAS100/USTEC WS abonelik listesinde yok → her fiyat sorgusu event loop'ta senkron REST | YÜKSEK | `live_feed.py:159` listede USTEC yok |
| V12 | Sinyal kartı $ risk/hedef çarpanları yanlış (EURUSD 10.000× eksik, NAS 20× fazla) | YÜKSEK | `ui/index.html:2189` `mult = gold?100: nas?100 : 10` |
| V13 | Otopilotun `NewsGuard`'ı boş (takvim `live_engine.news_guard`'a yükleniyor) → haber kalkanı otopilotta etkisiz | YÜKSEK | yükleme sadece `live_engine.news_guard` |
| V14 | "Duraklat" otopilotu durdurmuyor | YÜKSEK | önceden doğrulandı |

**Ajan bildirimi (henüz kendim doğrulamadım):** `fast_current_price` yaş kontrolü yok (03); `elif` nedeniyle tek döngüde TP2 atlanması (03); `GET /market/state` global sembolü değiştiriyor (03); `with sqlite3.connect` bağlantı kapatmıyor (04); watchlist/reason `innerHTML` XSS (05); screener repaint + kurulum parmak izi yok (02); backtest ≠ canlı strateji (06); sabit lot → XAU $300 vs NAS $50 risk (06).

**Düzeltme:** Ajan 2'nin "panik sonrası 14 sn = eski kodda soğuma yoktu" açıklaması eksik; asıl neden V1 (panik test sürecinden geldi, soğuma o süreçte kaldı).

---

## 2. Fazlar

### Faz 0 — Para güvenliği (önce bunlar; ~4 s)
| İş | Dosya | Test |
|---|---|---|
| 0.1 Testleri canlı DB'den izole et: `tests/conftest.py` autouse fixture → `routes.db`, `routes.autopilot_engine`, `SETTINGS_FILE` geçici yollara; `test_api.py` panic testi geçici DB ile. Ek emniyet: `DatabaseManager` `SINYALCI_TEST=1` iken `data/sinyalci.db` açarsa hata. | tests/conftest.py, db_manager.py | test sonrası canlı DB satır sayısı/hash değişmiyor |
| 0.2 Panik + kasa sıfırlama canlı fiyatla PnL (`close_position_at_market` ortak fonksiyonu); canlı fiyat yoksa işlem kapatılmaz, hata döner | autopilot_engine.py, routes.py | panic PnL = calculate_trade_metrics |
| 0.3 `close_trade` atomik: `WHERE id=? AND status='OPEN'`, etkilenen satır 0 ise False | db_manager.py | çift kapanış testi |
| 0.4 Devre kesici gerçekten günlük (UTC gün başından realize + açık), bakiye tüm geçmişten (limit yok); `reset_wallet` `wallet_epoch` yazar ve hesaplar epoch sonrası işlemleri kullanır | autopilot_engine.py, db_manager.py | 205 işlem, gün sınırı, reset testleri |
| 0.5 API koruması: yazan uç noktalar için `X-API-Key` (env `SINYALCI_API_KEY`) + CORS'u kendi domaine daralt; UI anahtarı ayarlardan alır | main.py, routes.py, index.html | anahtarsız POST → 401 |
| 0.6 Geçmiş 44 yapay kayıt: `pnl_reliable=0` bayrağı; win-rate/istatistik bunları hariç tutar (veri silinmez) | db_manager.py | migrasyon testi |

### Faz 1 — Giriş/çıkış doğruluğu (~5 s)
- 1.1 Tek giriş kapısı `can_open_position(symbol, now)` (soğuma, aynı sembolde açık, max 5, devre kesici, haber, rollover, duraklatma) → otopilot + elle execute.
- 1.2 Her kapanış türünde soğuma; kalıcı (system_kv) ve süre = max(ayar, bir sonraki H1 kapanışı) — **D2**.
- 1.3 `_manage_open_trades` 2 sn tick döngüsüne; SL/BE dolumu tetik seviyesinden (kağıt işlemde); TP1→TP2 aynı döngüde ardışık kontrol.
- 1.4 Duraklat gerçekten durdurur (yeni işlem açılışı; yönetim sürer — invariant #2).
- 1.5 Otopilot `news_guard` = `live_engine.news_guard`.
- 1.6 USTEC'i WS aboneliğine ekle; `fast_current_price` yaş kontrolü.

### Faz 2 — Strateji (onay gerektirir; ~6 s)
- 2.1 TP1'de %50 kısmi kapanış (`partial_close`, kalan lot, realize kısmi PnL) — **D3**.
- 2.2 SL'yi ATR'ye bağla + %1 risk lotu — **D4** (simülasyon: win-rate %31→%39, DD %4.8→%7.9; örneklem 57 işlem, kanıt sınırlı).
- 2.3 Kurulum parmak izi (aynı H1 mumunda aynı kurulum bir kez).

### Faz 3 — UI ve hijyen (~4 s)
- 3.1 Sinyal kartı $ hesabı backend'den gelsin (`/signals` yanıtına `risk_usd`, `tp1_usd`).
- 3.2 Ölü "Strateji Yapılandırması" formunu kaldır veya gerçek uç noktaya bağla; genel `/settings` maske çözümünü tüm sırlar için düzelt.
- 3.3 `innerHTML` kaçışlama + sembol regex `^[A-Z0-9]{3,12}$`.
- 3.4 DB bağlantılarını `closing()` ile kapat.

### Faz 4 — Backtest'i canlı kurallarla hizala + kasa tam senkronu (~6 s)

**MVP kesimi:** Faz 0 + Faz 1 (≈ 9 saat).

---

## 3. Kararlar

| # | Karar | Öneri |
|---|---|---|
| D1 | Faz 0'a hemen başlanması (testler bu düzeltilene kadar canlı DB'yi kirletmeye devam eder) | **Evet, önce 0.1** |
| D2 | Kapanış sonrası soğuma süresi | Bir sonraki H1 kapanışına kadar (min. ayar değeri) |
| D3 | TP1'de %50 kısmi kâr | Evet (tasarımla uyumlu) |
| D4 | ATR tabanlı SL + %1 risk lotu | Ayrı onay; önce Faz 4 backtest hizalaması ile doğrula |
| D5 | API anahtarı | Evet, env değişkeni; UI'da tek seferlik giriş |
| D6 | Şu an aktif devre kesici (tüm zamanlar −$1527) | 0.4 ile otomatik çözülür; o zamana kadar otopilot yeni işlem açmaz |
| D7 | Geçmiş PANIC_CLOSE PnL'lerini M1 verisiyle yeniden hesaplayıp yazmak | Hayır — sadece `pnl_reliable=0` işaretle (tahmini değer gerçek kayıt değildir) |
