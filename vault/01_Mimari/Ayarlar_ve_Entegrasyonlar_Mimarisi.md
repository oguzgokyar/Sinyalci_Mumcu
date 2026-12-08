---
title: Ayarlar ve Entegrasyonlar (Settings & Integrations) Mimarisi ve Veri Şeması
created: 2026-11-24
type: architecture
tags: [ayarlar, entegrasyonlar, broker, feeds, telegram, risk_yonetimi, api_rotalari, ui_tasarimi]
---

# Ayarlar ve Entegrasyonlar Mimarisi ve Veri Şeması

- katman:: mimari_ve_arayuz
- durum:: teknik_spesifikasyon_onaylandi
- erisim_rotasi:: `https://fvg.atolyehanem.com/settings` & `/api/v1/settings`
- guvenlik_seviyesi:: yuksek (Hassas anahtar maskeleme, Invariant kilitleri, 2-Aşamalı Canlı Mod Onayı)

> **Güncel arayüz (07.12):** Üst menü adı **Ayarlar**; sol menü **Strateji · Sistem · Kullanıcı · Admin**. Strateji = zincirin canlıya bağlı ayarları (kasa/risk, devre kesici, sinyal ömrü, pariteler, piyasa takvimi, **haber karartma dk**) + salt okunur aktif çekirdek kartı. Sistem = broker/feeds/LLM (bağlı değil rozetli), Telegram, kokpit mum sayısı. Uzman yalnız Kullanıcı (aktif oturumlar; giriş geçmişi yalnız admin). Bkz. [[04_Gelisme_ve_Hafiza/Ayarlar_Strateji_Sayfasi_ve_Uzman_Oturumlari_2026-12-07]]. Aşağıdaki şema ilk tasarım spesifikasyonudur.

---

## SL/TP ortak ayarı — kodda, henüz yayınlanmadı
Ayarlar → Strateji yeni SL/TP kartı GET/PUT `/operations/trade-geometry`; varsayılan 1/2R. Kasa riski mevcut alandan ve `paper_risk_pct` üzerinden gelir; ikinci risk alanı yok. Açık işlemler korunur, değişiklikte eski bekleyen sinyaller iptal edilir. [[04_Gelisme_ve_Hafiza/Ortak_SL_TP_Backtest_Risk_Yapilandirmasi_2026-12-08]].

## 1. Mimari Vizyon ve Çalışma Prensibi

Sinyalci Mumcu botunun tüm operasyonel parametrelerinin, harici servis bağlantılarının ve strateji katsayılarının tek bir noktadan, sistem durdurulmadan (**Zero-Downtime Hot-Reload**) güvenle yönetilmesini sağlar.

```
┌────────────────────────────────────────────────────────────────────────┐
│                   Cockpit UI: Ayarlar Sayfası (/settings)              │
│       [Broker]  [Market Feeds]  [Bildirimler]  [Risk/Strateji]  [Kalkan]│
└────────────────────────────────────┬───────────────────────────────────┘
                                     │ REST API (JSON / TLS 1.3)
                                     ▼
┌────────────────────────────────────────────────────────────────────────┐
│                   FastAPI Settings Engine (/api/v1/settings)           │
│  - Pydantic v2 Doğrulama & Invariant Kalkanları                        │
│  - Maskeleme & Hassas Anahtar Çözümleme (Secret Vault)                 │
│  - Test Bağlantısı ve Gecikme (Latency) Ölçer                          │
└──────────────┬───────────────────────────────┬─────────────────────────┘
               │                               │
       (Yazma / Okuma)                 (In-Memory Yayım)
               ▼                               ▼
┌───────────────────────────────┐ ┌──────────────────────────────────────┐
│  Kalıcı Depolama Katmanı     │ │  Çalışan Çekirdek Modüller (Runtime) │
│  - config/config.yaml         │ │  - RiskManager (Canlı risk oranı)    │
│  - config/instruments.yaml    │ │  - LiveMarketEngine (Feed failover)  │
│  - SQLite (app_settings tab.) │ │  - NewsGuard & SwapGuard (Pencereler)│
│  - .env (Şifreli Gizli Veri)  │ │  - OrderDispatcher (MT5/cTrader IP)  │
└───────────────────────────────┘ └──────────────────────────────────────┘
```

### Temel Prensipler:
1. **Zero Downtime Hot-Reload:** Ayar güncellendiğinde FastAPI arka planda `RiskManager`, `NewsGuard` ve `LiveMarketEngine` nesnelerini anında günceller; WebSocket istemcilerine `config_updated` olayı yayını yapılır.
2. **Hassas Veri Maskeleme:** Broker şifreleri, Telegram Bot Token ve API anahtarları UI'a `••••••••abcd` biçiminde döner. Yalnızca kullanıcı yeni bir değer yazarsa güncellenir.
3. **Invariant Tavizsizliği:** Kullanıcı UI üzerinden tek işlem riskini %1.0'ın üzerine (maksimum %2.0'a kadar) çekmek istediğinde sistem doğrudan engellemez ancak **"Invariant İhlali Riski"** uyarısı çıkararak ek teyit alır; %2.0 üzeri değerler Pydantic seviyesinde `ValidationError` ile reddedilir.
4. **Test Odaklı Bağlantı (Interactive Validation):** Her entegrasyon için UI'da "Bağlantıyı Test Et" butonu yer alır. Arka plan servise ping atarak latency ve yanıt kodunu anında gösterir.

---

## 2. Entegrasyon ve Araç Matrisi

### 2.1. Broker & İnfaz (Execution Gateways)
| Parametre | Tip | Örnek / Varsayılan | Açıklama |
|---|---|---|---|
| `broker_type` | Enum | `MT5` (`MT5`, `CTRADER`) | İnfaz köprüsü türü |
| `account_mode` | Enum | `DEMO` (`DEMO`, `LIVE`) | Canlı hesapta "Tehlike Bölgesi" kilidi devrededir |
| `server_host` | String | `127.0.0.1` | MT5 Terminal IPC veya cTrader Open API endpoint |
| `server_port` | Int | `8001` (MT5 Gateway) | Bağlantı portu |
| `login_id` | String | `51029384` | Hesap numarası |
| `password_or_token` | SecretStr | `••••••••••••` | Hesap şifresi veya cTrader Access Token |
| `server_name` | String | `ICMarkets-SC-Demo` | Broker sunucu adı |
| `magic_number` | Int | `127201` | Mumcu emirlerini ayıran özel ID |
| `max_slippage_pips` | Float | `1.5` | İnfaz anında kabul edilebilir maksimum kayma |

### 2.2. Piyasa Veri Akışları (Market Feeds & Failover)
| Katman | Servis | Protokol | Rol ve Failover Koşulu |
|---|---|---|---|
| **Birincil (Primary)** | Biquote.io | WebSocket / REST | Düşük gecikmeli, anlık M1 ve OHLCV akışı. 3 başarısız ping veya 8 sn veri kesilmesinde failover tetiklenir. |
| **Yedek 1 (Secondary)**| TwelveData | REST (API Key) | Birincil kesildiğinde otomatik devreye giren yüksek hassasiyetli Forex/Emtia verisi. |
| **Yedek 2 (Tertiary)** | Finnhub | REST / WebSocket | DXY ve US10Y makro benchmark verileri için ikincil kaynak. |
| **Son Çare (Fallback)**| Yahoo Finance | REST Polling | Acil durum senaryosunda M15/H1 barlarını doğrulamak için son hat. |

### 2.3. Bildirim Kanalları (Alerting Hub)
- **Telegram Bot Entegrasyonu:**
  - `bot_token`: Telegram BotFather token'ı.
  - `chat_id`: Bireysel kullanıcı ID veya Sinyalci Mumcu VIP Kanal ID.
  - `enabled`: Genel bildirim açma/kapatma toggle'ı.
- **Olay Bildirim Matrisi (Event Subscriptions):**
  - `notify_trade_entry`: Yeni işlem açıldığında (Yön, Giriş, SL, TP1, Lot, Kurumsal Tez).
  - `notify_partial_tp`: 1:2.0R seviyesinde %50 kâr alındığında ve SL BE'ye çekildiğinde.
  - `notify_sl_hit`: Stop Loss çalıştığında (R kaybı ve analiz).
  - `notify_news_blackout`: Yüksek etkili haber öncesi (45 dk kala) otomatik karartma devreye girdiğinde.
  - `notify_swap_guard`: Çarşamba 17:00 UTC Gold Long engeli veya 20:45 Rollover tetiklendiğinde.
  - `notify_panic_close`: Acil durum butonuna basıldığında.
- **Opsiyonel Discord Webhook:**
  - `discord_webhook_url`: Discord sunucuları için zengin embed bildirim kanalı.

### 2.4. Makro Ekonomik Takvim
- **Sağlayıcı:** ForexFactory (JSON/iCal feed) & TradingEconomics API & Finnhub.
- `api_key`: Harici sağlayıcı anahtarı.
- `min_impact`: `HIGH` (Varsayılan: Sadece Kırmızı Klasör / High Impact - CPI, NFP, FOMC, Faiz Kararları).
- `auto_sync_interval_hours`: 6 saatte bir takvim önbelleğini otomatik tazeleme.
- `relevant_currencies`: `["USD", "EUR", "GBP", "XAU"]` (Gereksiz para birimlerini filtreler).

---

## 3. Strateji ve Risk Parametreleri Spesifikasyonu

| Parametre Kodu | UI Etiketi | İzin Verilen Aralık | Varsayılan | Sistem Invariantı / Davranış |
|---|---|---|---|---|
| `risk_pct_per_trade` | İşlem Başına Sermaye Riski | %0.5 — %2.0 | **%1.0** | **INVARIANT 4:** Normal sınır %1.0. %1.0 üzeri değerlerde UI'da kırmızı kalkan ve "Ek Risk Onayı" gerektirir. |
| `tp1_rr_ratio` | TP1 R:R Çarpanı | 1:1.5R — 1:3.0R | **1:2.0R** | **INVARIANT 5:** Fiyat bu seviyeye ulaştığında kısmi kâr realize edilir. |
| `tp1_partial_pct` | TP1 Kısmi Kâr Oranı | %25 — %75 | **%50** | 1:2.0R'da kapatılacak pozisyon büyüklüğü yüzdesi. |
| `tp2_rr_ratio` | TP2 (Final Runner) R:R | 1:3.0R — 1:6.0R | **1:4.0R** | Runner pozisyonunun nihai hedefi (Extreme Liquidity). |
| `tp2_partial_pct` | TP2 Runner Oranı | %15 — %50 | **%25** | İkinci kademede alınacak kâr (kalan %25 swing runner). |
| `breakeven_offset_pips`| BE Koruma Tamponu | 0.0 — 3.0 pip | **1.0 pip** | Komisyon ve kaymayı karşılamak için giriş fiyatının önüne eklenen pip miktarı. |
| `news_before_min` | Haber Öncesi Karartma | 15 — 90 dakika | **45 dk** | **INVARIANT 6:** Yüksek etkili haber öncesi yeni emir girişini dondurur. |
| `news_after_min` | Haber Sonrası Karartma | 10 — 60 dakika | **15 dk** | **INVARIANT 6:** Volatilite ve spread sakinleşene kadar beklenen süre. |
| `market_calendar_guard` (KV) | Piyasa Takvimi Kalkanı | Strateji › 6 | tatil + kapalı seans açık, `rollover_mode=utc_fixed` (20:50–21:15 UTC) | **INVARIANT 7.** Zaman kurallarının tek ayarı (27.11). Eski `wed_gold_cutoff_utc`, `rollover_window`, `friday_close_hour_utc` alanları hiç bağlanmamıştı; kaldırıldı. |
| `max_correlated_risk` | Maks. Korele Risk Tavanı| %1.5 — %5.0 | **%2.5** | Aynı yönde DXY korelasyonlu eşzamanlı maksimum portföy riski. |

### 3.1. Parite Bazlı Spread ve Kayma Tavanları (Instrument Matrix)
| Sembol | Pip Boyutu | Kontrat Büyüklüğü | Maks. Spread Tavanı | Kayma Tavanı | Benchmark | Killzone Saatleri |
|---|---|---|---|---|---|---|
| **EURUSD** | 0.0001 | 100,000 | **1.5 pip** | **1.5 pip** | DXY | Londra (07:00-10:00 UTC) & NY (12:00-15:00 UTC) |
| **GBPUSD** | 0.0001 | 100,000 | **2.0 pip** | **2.0 pip** | DXY | Londra Açılışı (07:00-11:00 UTC) |
| **XAUUSD** | 0.01 | 100 | **3.5 pip (35¢)**| **3.0 pip** | US10Y | LBMA Gold Fix & NY Açılışı (12:30-16:00 UTC) |

---

## 4. Pydantic v2 Veri Şeması Modelleri

```python
# src/common/settings_schema.py
from enum import Enum
from typing import Dict, Optional, List
from pydantic import BaseModel, Field, SecretStr, field_validator, model_validator


class BrokerType(str, Enum):
    MT5 = "MT5"
    CTRADER = "CTRADER"
    PAPER = "PAPER"


class AccountMode(str, Enum):
    DEMO = "DEMO"
    LIVE = "LIVE"


class FeedProvider(str, Enum):
    BIQUOTE = "BIQUOTE"
    TWELVEDATA = "TWELVEDATA"
    FINNHUB = "FINNHUB"
    YAHOO = "YAHOO"


class BrokerConfig(BaseModel):
    broker_type: BrokerType = Field(default=BrokerType.MT5, description="İnfaz Köprüsü")
    account_mode: AccountMode = Field(default=AccountMode.DEMO, description="Hesap Türü (DEMO veya LIVE)")
    server_host: str = Field(default="127.0.0.1", description="Broker Terminal Host / IP")
    server_port: int = Field(default=8001, ge=1, le=65535, description="Bağlantı Portu")
    login_id: str = Field(default="", description="Hesap Giriş Numarası")
    password: Optional[SecretStr] = Field(default=None, description="Hesap Şifresi veya API Token")
    server_name: str = Field(default="Demo-Server", description="Broker Sunucu İsmi")
    magic_number: int = Field(default=127201, ge=1000, le=999999, description="Mumcu Emir Magic Number")
    max_slippage_pips: float = Field(default=1.5, ge=0.1, le=10.0, description="Maksimum Kabul Edilebilir Kayma")


class MarketFeedConfig(BaseModel):
    primary_provider: FeedProvider = Field(default=FeedProvider.BIQUOTE, description="Birincil Veri Sağlayıcı")
    secondary_provider: FeedProvider = Field(default=FeedProvider.TWELVEDATA, description="Yedek Veri Sağlayıcı")
    auto_failover_enabled: bool = Field(default=True, description="Kesintide otomatik yedeğe geçiş")
    failover_timeout_sec: int = Field(default=6, ge=2, le=30, description="Failover için zaman aşımı eşiği (sn)")
    twelvedata_api_key: Optional[SecretStr] = Field(default=None, description="TwelveData API Anahtarı")
    finnhub_api_key: Optional[SecretStr] = Field(default=None, description="Finnhub API Anahtarı")


class NotificationConfig(BaseModel):
    telegram_enabled: bool = Field(default=False, description="Telegram bildirimleri aktif mi?")
    telegram_bot_token: Optional[SecretStr] = Field(default=None, description="Telegram BotFather Token")
    telegram_chat_id: Optional[str] = Field(default=None, description="Telegram Kullanıcı veya Kanal Chat ID")
    discord_webhook_url: Optional[SecretStr] = Field(default=None, description="Discord Webhook URL (Opsiyonel)")
    
    # Olay Seçenekleri
    notify_trade_entry: bool = Field(default=True, description="Yeni işlem açılış bildirimi")
    notify_partial_tp: bool = Field(default=True, description="TP1 kısmi kâr ve BE taşınma bildirimi")
    notify_sl_hit: bool = Field(default=True, description="Stop Loss gerçekleşme bildirimi")
    notify_news_blackout: bool = Field(default=True, description="Haber karartma kalkanı devreye girdiğinde")
    notify_swap_guard: bool = Field(default=False, description="Swap kalkanı devreye girdiğinde")


class MacroCalendarConfig(BaseModel):
    provider: str = Field(default="ForexFactory", description="Ekonomik takvim sağlayıcısı")
    api_key: Optional[SecretStr] = Field(default=None, description="Takvim API Anahtarı")
    min_impact_level: str = Field(default="HIGH", description="Filtre: HIGH, MEDIUM, LOW")
    auto_sync_interval_hours: int = Field(default=6, ge=1, le=24, description="Senkronizasyon aralığı (saat)")
    tracked_currencies: List[str] = Field(
        default=["USD", "EUR", "GBP", "XAU"],
        description="İzlenecek para birimleri"
    )


class RiskStrategyConfig(BaseModel):
    max_risk_per_trade: float = Field(
        default=0.01,
        ge=0.005,
        le=0.02,
        description="Tek işlem risk yüzdesi (0.005 = %0.5, 0.02 = %2.0)"
    )
    tp1_rr_ratio: float = Field(default=2.0, ge=1.5, le=3.0, description="TP1 Risk/Ödül Çarpanı")
    tp1_partial_pct: float = Field(default=0.50, ge=0.25, le=0.75, description="TP1 Kısmi Kâr Oranı (0.50 = %50)")
    tp2_rr_ratio: float = Field(default=4.0, ge=2.5, le=6.0, description="TP2 Runner R:R Oranı")
    tp2_partial_pct: float = Field(default=0.25, ge=0.10, le=0.50, description="TP2 Kısmi Kâr Oranı")
    breakeven_offset_pips: float = Field(default=1.0, ge=0.0, le=5.0, description="Giriş ötesi BE pip payı")
    max_open_correlated_risk: float = Field(default=0.025, ge=0.01, le=0.05, description="Maksimum Korele Risk Tavanı")
    daily_drawdown_limit_pct: float = Field(default=0.03, ge=0.01, le=0.08, description="Günlük Maksimum Zarar Kilidi")


class ShieldsConfig(BaseModel):
    news_blackout_before_min: int = Field(default=45, ge=15, le=120, description="Haber öncesi karartma (dk)")
    news_blackout_after_min: int = Field(default=15, ge=5, le=60, description="Haber sonrası karartma (dk)")
    # zaman kuralları burada değil → MarketCalendarGuardConfig (KV market_calendar_guard)


class InstrumentSetting(BaseModel):
    pip_size: float = Field(..., description="1 Pip Değeri")
    contract_size: float = Field(..., description="Standart Lot Büyüklüğü")
    max_spread_pips: float = Field(..., ge=0.1, le=20.0, description="İzin verilen maksimum spread")
    slippage_cap_pips: float = Field(..., ge=0.1, le=10.0, description="Kabul edilebilir maksimum kayma")
    correlation_partner: str = Field(default="DXY", description="SMT Korelasyon Varlığı")
    primary_killzone: str = Field(default="LONDON_NY", description="Aktif Killzone Seansı")


class AppSettings(BaseModel):
    broker: BrokerConfig = Field(default_factory=BrokerConfig)
    feeds: MarketFeedConfig = Field(default_factory=MarketFeedConfig)
    notifications: NotificationConfig = Field(default_factory=NotificationConfig)
    calendar: MacroCalendarConfig = Field(default_factory=MacroCalendarConfig)
    risk: RiskStrategyConfig = Field(default_factory=RiskStrategyConfig)
    shields: ShieldsConfig = Field(default_factory=ShieldsConfig)
    instruments: Dict[str, InstrumentSetting] = Field(default_factory=dict)
```

---

## 5. REST API Rota Spesifikasyonu

Tüm rotalar `/api/v1/settings` öneki altında toplanır:

### 5.1. `GET /api/v1/settings`
- **Amaç:** Mevcut konfigürasyonu istemciye sunar.
- **Güvenlik / Maskeleme:** `password`, `telegram_bot_token`, `twelvedata_api_key` gibi gizli alanlar `••••••••` veya son 4 karakteri açık bırakılarak (`••••abcd`) maskelenir.
- **Dönüş Kodu:** `200 OK`
- **Örnek Yanıt:**
```json
{
  "status": "success",
  "data": {
    "broker": {
      "broker_type": "MT5",
      "account_mode": "DEMO",
      "server_host": "127.0.0.1",
      "server_port": 8001,
      "login_id": "5109283",
      "password_masked": "••••••••",
      "server_name": "ICMarkets-Demo",
      "magic_number": 127201,
      "max_slippage_pips": 1.5
    },
    "feeds": {
      "primary_provider": "BIQUOTE",
      "secondary_provider": "TWELVEDATA",
      "auto_failover_enabled": true,
      "failover_timeout_sec": 6,
      "twelvedata_api_key_masked": "••••87fa",
      "finnhub_api_key_masked": "••••9021"
    },
    "notifications": {
      "telegram_enabled": true,
      "telegram_bot_token_masked": "••••49fa",
      "telegram_chat_id": "-10023491823",
      "notify_trade_entry": true,
      "notify_partial_tp": true,
      "notify_sl_hit": true,
      "notify_news_blackout": true,
      "notify_swap_guard": false
    },
    "risk": {
      "max_risk_per_trade": 0.01,
      "tp1_rr_ratio": 2.0,
      "tp1_partial_pct": 0.50,
      "tp2_rr_ratio": 4.0,
      "tp2_partial_pct": 0.25,
      "breakeven_offset_pips": 1.0,
      "max_open_correlated_risk": 0.025,
      "daily_drawdown_limit_pct": 0.03
    },
    "shields": {
      "news_blackout_before_min": 45,
      "news_blackout_after_min": 15
    },
    "instruments": {
      "EURUSD": { "pip_size": 0.0001, "contract_size": 100000, "max_spread_pips": 1.5, "slippage_cap_pips": 1.5, "correlation_partner": "DXY" },
      "GBPUSD": { "pip_size": 0.0001, "contract_size": 100000, "max_spread_pips": 2.0, "slippage_cap_pips": 2.0, "correlation_partner": "DXY" },
      "XAUUSD": { "pip_size": 0.01, "contract_size": 100, "max_spread_pips": 3.5, "slippage_cap_pips": 3.0, "correlation_partner": "US10Y" }
    }
  }
}
```

---

### 5.2. `PUT /api/v1/settings`
- **Amaç:** Ayarları günceller, diskteki `config.yaml` ve `instruments.yaml` dosyalarını atomik olarak yazar ve çalışan belleğe (Hot-reload) enjekte eder.
- **İstek Gövdesi:** Kısmi veya tam `AppSettings` nesnesi. Eğer parola/token alanları maskeli string içeriyorsa o alanlar atlanır (mevcut şifre korunur).
- **Invariant Doğrulaması:** Risk %2.0 üzerine çıkamaz; çıkarsa `422 Unprocessable Entity` döner.
- **Dönüş Kodu:** `200 OK`
- **Örnek Yanıt:**
```json
{
  "status": "success",
  "message": "Ayarlar başarıyla kaydedildi ve çalışan modüllere uygulandı (Hot-Reload).",
  "reloaded_modules": ["RiskManager", "LiveMarketEngine", "NewsGuard", "NotificationService"]
}
```

---

### 5.3. `POST /api/v1/settings/test_connection`
- **Amaç:** Ayarlar kaydedilmeden önce veya mevcut ayarlarla bir dış servise anında canlı ping atarak bağlantıyı doğrular.
- **İstek Gövdesi:**
```json
{
  "target": "telegram", // "telegram" | "mt5" | "ctrader" | "biquote" | "twelvedata" | "forexfactory"
  "credentials": {
    "bot_token": "692819283:AAE...",
    "chat_id": "-10023491823"
  }
}
```
- **Dönüş Kodu:** `200 OK`
- **Örnek Başarılı Yanıt:**
```json
{
  "target": "telegram",
  "status": "CONNECTED",
  "latency_ms": 78,
  "message": "Telegram Bot ile başarıyla el sıkışıldı (@SinyalciMumcuBot). Test mesajı gönderildi."
}
```
- **Örnek Başarısız Yanıt:**
```json
{
  "target": "mt5",
  "status": "FAILED",
  "latency_ms": 1240,
  "error": "MT5 Terminal IPC bağlantısı zaman aşımına uğradı (Host: 127.0.0.1:8001). Lütfen EA'nın aktif olduğunu kontrol edin."
}
```

---

### 5.4. `POST /api/v1/settings/reset_defaults`
- **Amaç:** Tüm ayarları fabrika değerlerine ve Invariant kurallarına geri döndürür.
- **Dönüş:** `200 OK` ile varsayılan `AppSettings` nesnesi.

### 5.5. `GET /api/v1/settings/schema`
- **Amaç:** UI form doğrulayıcılarının dinamik render edilmesi için Pydantic modelinin OpenAPI / JSON Schema formatını döner.

---

## 6. UI Bileşen ve Sayfa Tasarımı (Cockpit UI)

Sinyalci Mumcu'nun mevcut `#0b0f19` monospaced dark-mode tasarım diline uygun olarak `/settings` rotasında çalışan modern bir paneldir.

### 6.1. Sayfa Düzeni (Layout Yapısı)
```
┌──────────────────────────────────────────────────────────────────────────────────┐
│  ← Kokpite Dön   SİNYALCİ MUMCU — SİSTEM AYARLARI & ENTEGRASYONLAR               │
├─────────────────┬────────────────────────────────────────────────────────────────┤
│  SEKMELER       │  SEÇİLİ SEKME İÇERİK ALANI                                     │
│                 │                                                                │
│  🌐 Broker &    │  [Broker Seçimi: MT5 / cTrader]                                │
│     İnfaz       │  [Mod: DEMO ──●── CANLI] (Canlıya geçişte kırmızı modal)       │
│                 │  Host: [ 127.0.0.1 ]  Port: [ 8001 ]                           │
│  📡 Piyasa Veri │  Login: [ 5109283 ]   Şifre: [ •••••••• ] 👁                   │
│     Akışları    │  Sunucu: [ ICMarkets-Demo ]  Magic No: [ 127201 ]              │
│                 │  Maks Kayma: [ 1.5 ] pip                                       │
│  📢 Bildirimler │  [ ⚡ BAĞLANTIYI TEST ET ]  🟢 Bağlı (24ms)                    │
│     & Uyarılar  │                                                                │
│                 │                                                                │
│  📅 Makro       │                                                                │
│     Takvim      │                                                                │
│                 │                                                                │
│  ⚙️ Strateji &  │                                                                │
│     Risk Motoru │                                                                │
│                 │                                                                │
│  📊 Parite      │                                                                │
│     Profilleri  │                                                                │
├─────────────────┴────────────────────────────────────────────────────────────────┤
│  ⚠️ Kaydedilmemiş değişiklikler var!               [ VAZGEÇ ]  [ KAYDET & UYGULA]│
└──────────────────────────────────────────────────────────────────────────────────┘
```

### 6.2. Sekme Detayları ve Etkileşimler

#### Sekme 1: 🌐 Broker & İnfaz
- **Demo / Canlı Toggle:** `DEMO` yeşil renkte güvenli görünür. `LIVE` seçildiğinde ekran koyu kırmızı kenarlık alır ve **"CANLI HESAP UYARISI"** modali açılır (Kullanıcıdan `"CANLI İŞLEM ONAYLIYORUM"` yazması istenir).
- **Hassas Bilgi Koruma:** Şifre inputunda göz ikonu bulunur; varsayılan olarak kapalıdır.
- **Canlı Test:** `[⚡ MT5 Bağlantısını Test Et]` butonu tıklandığında buton içinde mini spinner döner, ardından yeşil `28ms ping - Terminal v5.0 build 4150` rozeti belirir.

#### Sekme 2: 📡 Piyasa Veri Akışları (Data Feeds)
- **Primary / Secondary Seçici:** Biquote (Varsayılan Birincil) ve TwelveData (Yedek).
- **Auto-Failover Anahtarı:** Birincil feed çöktüğünde 6 saniye içinde otomatik yedeğe geçiş toggle'ı.
- **Canlı Ping Göstergesi:** Her veri sağlayıcısının yanında anlık gecikme süresi (örn. `Biquote: 34ms`, `TwelveData: 110ms`).

#### Sekme 3: 📢 Bildirimler & Uyarılar
- **Telegram Entegrasyonu:** Bot Token ve Chat ID girişleri.
- **Hızlı Test Butonu:** `[✈️ Telegram Test Mesajı Gönder]` tıklandığında anında kullanıcının Telegram'ına *"Sinyalci Mumcu test bildirimi başarıyla alındı!"* mesajı iletilir.
- **Olay Matrisi (Checkbox Grid):**
  - [x] Yeni İşlem Girişi (Entry)
  - [x] TP1 Alındı & Stop Breakeven'a Çekildi
  - [x] Stop-Loss Tetiklendi
  - [x] Yüksek Etkili Haber Karartması Aktif
  - [ ] Swap Kalkanı Aktif

#### Sekme 4: 📅 Makro Takvim & Kalkanlar
- **ForexFactory / TradingEconomics API Key girişi.**
- **Haber Karartması Süreleri:** 
  - `Haber Öncesi:` Number input (varsayılan 45 dk).
  - `Haber Sonrası:` Number input (varsayılan 15 dk).
- **Zaman Kalkanları:** bu sekmede yok. Tek yer Strateji › "6. Piyasa Takvimi Kalkanı" (KV `market_calendar_guard`). 27.11'de tekilleştirildi.

#### Sekme 5: ⚙️ Strateji & Risk Motoru
- **Risk Slider'ı (%0.5 - %2.0):**
  - Slider hareket ettirildikçe yanında hesap simülasyonu güncellenir:  
    *$50,000 hesapta işlem başı maksimum risk: **$500.00** (%1.0)*
  - %1.0 üstüne çekildiğinde slider rengi mavi'den turuncuya döner ve sarı ünlem ikonu çıkar.
- **Kısmi Kâr (Scale-Out) Dağılım Grafiği:**
  - TP1 (1:2.0R): %50
  - TP2 (1:4.0R): %25
  - Runner (Trend Takip): %25
  - Bu dağılım görsel bir yatay stacked bar chart olarak anlık render edilir.
- **Breakeven Offset:** 1.0 pip (kayma ve broker komisyonunu sıfırlayan tampon).

#### Sekme 6: 📊 Parite Profilleri
- `EURUSD`, `GBPUSD`, `XAUUSD` kartları.
- Her parite için:
  - Maksimum İzin Verilen Spread (Pips)
  - Maksimum Kayma Tavanı (Slippage Cap Pips)
  - SMT Korelasyon Partneri (EUR/GBP için `DXY`, Altın için `US10Y`)
  - Birincil Killzone Seansı seçimi.

### 6.2b. Uygulanan Kalıp: Ayarlardan Beslenen Bilgi Bankası ve KV Tabanlı Ayar (24.11.2026)
- `GET /api/v1/knowledge` statik bölümlerin yanında **dinamik** `signal_lifecycle` bölümünü `build_knowledge_section(autopilot_engine.signal_cfg)` ile üretir; Strateji'den yapılan değişiklik açıklama metnine anında yansır. Ayarlanabilir kartlar `tunable: true` taşır.
- Canlı motora gerçekten uygulanan ayarlar `system_kv` + motor alanı kalıbını kullanır (`/operations/wallet/config`, `/signals/lifecycle/config`). Bu notta tarif edilen genel `/settings` akışı motora aktarılmıyor; bkz. [[01_Mimari/Dinamik_Konfigurasyon_ve_HotReload]] uyarı kutusu.
- İlgili: [[02_Cekirdek_Moduller/Sinyal_Yasam_Dongusu_TTL]]

### 6.3. Kullanıcı Deneyimi (UX) Prensipleri
1. **Dirty Form Detection:** Kullanıcı herhangi bir inputu değiştirdiğinde sayfanın en altında kayan (floating) bir bildirim çubuğu belirir:  
   *"Kaydedilmemiş değişiklikleriniz var! [Vazgeç] [Kaydet & Uygula]"*
2. **Kritik Hata Koruması:** Form gönderilmeden önce istemci tarafında Pydantic kuralları doğrulanır; hatalı input kırmızı çerçeve ile odaklanır.
3. **Toasts / Bildirim Rozetleri:** Kaydetme işlemi bittiğinde ekranın sağ üstünde 3 saniyelik yeşil toast bildirimi çıkar: *"Ayarlar güncellendi ve çalışma motoruna uygulandı."*
