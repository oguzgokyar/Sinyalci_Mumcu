---
title: Dinamik Konfigürasyon ve Hot-Reload Mimarisi
created: 2026-11-24
type: architecture
tags: [mimari, konfigurasyon, hot_reload, guvenlik, observer, sqlite, encryption]
---

# Dinamik Konfigürasyon ve Hot-Reload Mimarisi

- katman:: mimari
- durum:: tasarim_uygulanmadi
- guvenlik_seviyesi:: aes_256_fernet
- senkronizasyon:: cift_yonlu_sqlite_yaml
- dogrulama:: 2026-11-24_kodla_karsilastirildi

> [!warning] Uygulamadaki Gerçek Durum (24.11.2026, kod okunarak doğrulandı)
> Bu notta anlatılan **ConfigHub / Observer kaydı, Fernet şifreleme, SQLite `system_settings` + audit log ve atomik YAML senkronu kodda YOKTUR.**
> - `src/common/settings_manager.py` yalnız `config/app_settings.json` dosyasını okur/yazar. `PUT /api/v1/settings` dosyaya yazar, **çalışan motora aktarmaz**; bu dosyayı `GET /settings` dışında okuyan motor yoktur.
> - Maskeli GET→PUT döngüsünde TwelveData, Finnhub, Discord ve takvim anahtarları `"••••abcd"` olarak yazılabilir (yalnız broker şifresi, LLM anahtarı ve Telegram token'ı korunuyor).
> - **Gerçekten canlı uygulanan ayar yolları:** `system_kv` + motor alanına doğrudan atama: `POST /operations/wallet/config` (risk %, devre kesici, soğuma), `PUT /operations/circuit-breaker` (devre kesici aç/kapa, kilitliyken sinyal, gün sınırı; bkz. [[04_Gelisme_ve_Hafiza/Gunluk_PnL_ve_Devre_Kesici_Duzeltmesi]]) ve `PUT /signals/lifecycle/config` (sinyal yaşam döngüsü, bkz. [[02_Cekirdek_Moduller/Sinyal_Yasam_Dongusu_TTL]]).
> - Ayrıntı: [[04_Gelisme_ve_Hafiza/Sinyal_Yasam_Dongusu_Hata_Cozumleri]]. Aşağıdaki bölümler **hedef tasarımdır**.

## 1. Mimari Genel Bakış
Sinyalci Mumcu platformunda çalışan servislerin (RiskManager, LiveMarketEngine, NewsGuard, StateMachine) kesintisiz 12-72 saatlik swing pozisyonları yönetirken, web arayüzünden veya API üzerinden yapılan parametre değişikliklerini **sunucuyu yeniden başlatmadan (zero-downtime hot-reload)** ve **tavizsiz güvenlik** ile anında bünyelerine almasını sağlar.

```
 [ Web UI Kokpit / API Client ]
              │  PATCH /api/v1/settings
              ▼
    ┌───────────────────────────────────────────────┐
    │          FastAPI Settings Endpoint            │
    └──────────────────────┬────────────────────────┘
                           │
                           ▼
    ┌───────────────────────────────────────────────┐
    │           ConfigHub (Dynamic Engine)          │
    │  - Pydantic Şema Doğrulama                    │
    │  - Invariant Kuralları (INVARIANT 4, 5, 6, 7) │
    │  - Secret Maskeleme & Fernet Şifreleme        │
    └──────────────┬─────────────────┬──────────────┘
                   │                 │
         [1. Dual Sync]       [2. In-Memory Atomic Swap]
                   │                 │
     ┌─────────────┴───────────┐     ▼
     ▼                         ▼   ┌────────────────────────────────────────┐
┌──────────────┐      ┌──────────┐ │ Observer Registry (Publish / Subscribe)│
│ SQLite DB    │      │ Atomic   │ └────┬──────────┬──────────┬───────────┬─┘
│ system_      │      │ config.  │      │          │          │           │
│ settings     │      │ yaml.tmp │      ▼          ▼          ▼           ▼
│ + audit_log  │      │ replace  │ [RiskManager] [NewsGuard] [LiveEngine] [FSM]
└──────────────┘      └──────────┘      │
                                        ▼
                            [ WebSocket Hub Broadcast ]
                            wss://fvg.atolyehanem.com/ws
```

## 2. Dört Temel Sütun

### Sütun 1: Observer / Event-Driven Dynamic Injection
- **ConfigHub:** Merkezi tekil (Singleton) yönetim birimi.
- Servisler (`RiskManager`, `LiveMarketEngine`, `NewsGuard`, `TradeStateMachine`) `ConfigHub.register_observer()` ile sisteme abone olur.
- Yapılandırma güncellendiğinde `ConfigUpdateEvent(old_config, new_config, modified_keys)` nesnesi oluşturulur ve tüm gözlemcilere atomik olarak iletilir.
- **Invariant Koruması:** `max_risk_per_trade > 0.01` veya `news_blackout_before_min < 30` gibi sistemsel kural ihlalleri daha gözlemcilere ulaşmadan Pydantic/Validator seviyesinde engellenir ve HTTP 422/400 ile geri çevrilir.

### Sütun 2: Hassas Veri Güvenliği (Fernet AES-256 + Akıllı Maskeleme)
- **Şifreleme (At-Rest):** Broker şifreleri ve API anahtarları diskte `enc:v1:<base64>` formatında Fernet (AES-128-CBC + HMAC-SHA256) ile şifrelenir.
- **Anahtar Yönetimi:** `SINYALCI_MASTER_KEY` çevre değişkeninden veya `config/.secret_key` (chmod 600) dosyasından okunur.
- **API & Log Maskeleme:** UI ve API üzerinden dışarı sızmaması için `••••••••abcd` formatında maskelenir. `repr()` ve `str()` doğrudan maskeli döner.
- **Akıllı Form Güncelleme:** UI üzerinden ayar kaydedilirken maskeli değer geri gelirse mevcut şifre üzerine yazılmaz, korunur.

### Sütun 3: Çift Yönlü Kalıcı Depolama (SQLite + Atomic YAML)
- **SQLite (SSOT):** `system_settings` tablosu operasyonel gerçeğin tek kaynağıdır (ACID). Her değişiklik `settings_audit_log` tablosuna tarihçe olarak yazılır.
- **Atomic YAML Sync:** Değişiklikler önce `config/config.yaml.tmp` dosyasına yazılır, `fsync` edilir ve `os.replace` ile hedef dosyaya atomik taşınır. Elektrik kesintisi veya ani çökmede dosya bozulması imkansızdır.

### Sütun 4: Canlı WebSocket Bildirimi
- Yapılandırma uygulandığı anda WebSocket üzerinden `config_updated` olayı yayınlanır; açık olan tüm istemciler UI kokpitlerini anında senkronize eder.

## İlgili Notlar
- [[01_Mimari/Sistem_Mimarisi]] — Genel sistem şeması ve MTF hiyerarşisi.
- [[01_Mimari/Veri_ve_Depolama_Plani]] — SQLite WAL ve DuckDB depolama katmanı.
- [[02_Cekirdek_Moduller/Risk_ve_Yurutme_Motoru]] — Risk ve Stop-Loss yürütme motoru.
- [[04_Gelisme_ve_Hafiza/Gelistirme_Kurallari_ve_Invariantlar]] — Asla çiğnenmeyecek kurallar.
- [[02_Cekirdek_Moduller/Sinyal_Yasam_Dongusu_TTL]] — KV tabanlı, gerçekten canlı uygulanan ayar örneği.
