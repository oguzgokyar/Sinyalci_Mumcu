from enum import Enum
from typing import Dict, Optional, List, Any, Literal
from pydantic import BaseModel, Field, SecretStr, field_validator, model_validator


class TradeGeometryConfig(BaseModel):
    """Single live/Lab stop-distance and full-close target configuration."""
    model_config = {"extra": "forbid", "allow_inf_nan": False}
    sl_distance_mult: float = Field(default=1.0, ge=0.25, le=4.0)
    tp_r_multiple: float = Field(default=2.0, ge=0.25, le=10.0)

    @field_validator("sl_distance_mult", "tp_r_multiple", mode="before")
    @classmethod
    def numeric_only(cls, value):
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError("Sayısal değer gerekli")
        return value


class WalletConfigUpdate(BaseModel):
    model_config = {"extra": "forbid", "allow_inf_nan": False}
    risk_pct: Optional[float] = Field(default=None, ge=0.1, le=2.0)
    daily_drawdown_limit_pct: Optional[float] = Field(default=None, gt=0, le=100)
    reentry_cooldown_min: Optional[float] = Field(default=None, ge=0.1)

    @field_validator("risk_pct", "daily_drawdown_limit_pct", "reentry_cooldown_min", mode="before")
    @classmethod
    def no_bool_or_null(cls, value):
        if isinstance(value, bool) or value is None:
            raise ValueError("Sayısal değer gerekli")
        return value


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
    broker_type: BrokerType = Field(default=BrokerType.MT5, description="İnfaz Köprüsü (MT5 / cTrader)")
    account_mode: AccountMode = Field(default=AccountMode.DEMO, description="Hesap Modu (DEMO veya LIVE)")
    server_host: str = Field(default="127.0.0.1", description="Broker Terminal Host / IP")
    server_port: int = Field(default=8001, ge=1, le=65535, description="Bağlantı Portu")
    login_id: str = Field(default="", description="Hesap Giriş Numarası")
    password: Optional[SecretStr] = Field(default=None, description="Hesap Şifresi veya API Token")
    server_name: str = Field(default="Demo-Server", description="Broker Sunucu İsmi")
    magic_number: int = Field(default=127201, ge=1000, le=999999, description="Mumcu Emir Magic Numarası")
    max_slippage_pips: float = Field(default=1.5, ge=0.1, le=10.0, description="Maksimum Kabul Edilebilir Kayma (Pip)")


class MarketFeedConfig(BaseModel):
    primary_provider: FeedProvider = Field(default=FeedProvider.BIQUOTE, description="Birincil Piyasa Veri Sağlayıcı")
    secondary_provider: FeedProvider = Field(default=FeedProvider.TWELVEDATA, description="Yedek Veri Sağlayıcı")
    auto_failover_enabled: bool = Field(default=True, description="Bağlantı kesintisinde yedeğe otomatik geçiş")
    failover_timeout_sec: int = Field(default=6, ge=2, le=30, description="Failover için zaman aşımı eşiği (saniye)")
    twelvedata_api_key: Optional[SecretStr] = Field(default=None, description="TwelveData API Anahtarı")
    finnhub_api_key: Optional[SecretStr] = Field(default=None, description="Finnhub API Anahtarı")


class NotificationConfig(BaseModel):
    telegram_enabled: bool = Field(default=False, description="Telegram bildirimleri aktif mi?")
    telegram_bot_token: Optional[SecretStr] = Field(default=None, description="Telegram BotFather Token")
    telegram_chat_id: Optional[str] = Field(default=None, description="Telegram Chat veya Kanal ID")
    discord_webhook_url: Optional[SecretStr] = Field(default=None, description="Discord Webhook URL (Opsiyonel)")

    # Olay bazlı bildirim filtreleri
    notify_trade_entry: bool = Field(default=True, description="Yeni işlem açılış bildirimi")
    notify_partial_tp: bool = Field(default=True, description="TP1 kısmi kâr ve BE taşınma bildirimi")
    notify_sl_hit: bool = Field(default=True, description="Stop Loss gerçekleşme bildirimi")
    notify_news_blackout: bool = Field(default=True, description="Haber karartma kalkanı devreye girdiğinde")
    notify_swap_guard: bool = Field(default=False, description="Swap kalkanı devreye girdiğinde")


class MacroCalendarConfig(BaseModel):
    provider: str = Field(default="ForexFactory", description="Ekonomik takvim sağlayıcısı")
    api_key: Optional[SecretStr] = Field(default=None, description="Takvim API Anahtarı")
    min_impact_level: str = Field(default="HIGH", description="Filtre eşiği: HIGH, MEDIUM, LOW")
    auto_sync_interval_hours: int = Field(default=6, ge=1, le=24, description="Senkronizasyon periyodu (saat)")
    tracked_currencies: List[str] = Field(
        default=["USD", "EUR", "GBP", "XAU"],
        description="İzlenecek para birimleri listesi"
    )


class LLMConfig(BaseModel):
    provider: str = Field(default="openrouter", description="LLM Sağlayıcı: openrouter, litellm, gemini, openai, groq")
    api_key: Optional[SecretStr] = Field(default=None, description="LLM API Anahtarı")
    model_name: str = Field(default="google/gemini-2.0-flash-exp:free", description="Model adı")
    temperature: float = Field(default=0.2, ge=0.0, le=1.0, description="Çıkarım sıcaklığı")
    enabled: bool = Field(default=True, description="LLM analiz asistanı aktif mi?")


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
    news_blackout_before_min: int = Field(default=45, ge=15, le=120, description="Haber öncesi karartma (dakika)")
    news_blackout_after_min: int = Field(default=15, ge=5, le=60, description="Haber sonrası karartma (dakika)")
    # Rollover/hafta sonu/tatil kuralları burada değil: MarketCalendarGuardConfig (KV market_calendar_guard)


def _default_signal_ttls() -> Dict[str, int]:
    # 24.11.2026 Biquote H1/M15 ölçümü: sabit SL ile ±0.25R bandında kalma oranları
    return {
        "XAUUSD": 15, "NAS100": 15, "USTEC": 15,
        "GBPUSD": 60, "EURUSD": 60, "USDJPY": 90,
    }


class SignalLifecycleConfig(BaseModel):
    """Sinyal yaşam döngüsü (TTL) ayarları — DB KV 'signal_lifecycle_config' içinde saklanır."""
    enabled: bool = Field(default=True, description="Sinyal yaşam döngüsü (TTL) aktif mi?")
    default_ttl_min: int = Field(default=60, ge=5, le=480, description="Tabloda olmayan semboller için TTL (dk)")
    ttl_min_by_symbol: Dict[str, int] = Field(default_factory=_default_signal_ttls, description="Sembol bazlı TTL (dk)")
    cap_at_next_h1_close: bool = Field(default=True, description="Ömür en geç sinyal mumunu izleyen H1 mumunun kapanışında biter")
    max_drift_r: float = Field(default=0.25, ge=0.05, le=1.0, description="Girişten izin verilen maksimum kayma (R)")
    drift_mode: Literal["both", "favorable_only"] = Field(default="both", description="Kayma iki yönde mi, sadece TP yönünde mi ölçülür")
    invalidate_on_setup_loss: bool = Field(default=True, description="Tarayıcı aynı yön/eşiği üretmezse sinyali düşür")
    setup_loss_min_score: int = Field(default=60, ge=0, le=100, description="Kurulumun korunuyor sayılması için min. skor")
    setup_loss_grace_scans: int = Field(default=3, ge=1, le=20, description="Ardışık kayıp tarama toleransı (x18 sn)")
    manual_execute_policy: Literal["reject", "warn"] = Field(default="reject", description="Geçersiz sinyal elle uygulanırsa davranış")

    @field_validator("ttl_min_by_symbol")
    @classmethod
    def _validate_ttls(cls, v: Dict[str, int]) -> Dict[str, int]:
        clean: Dict[str, int] = {}
        for sym, minutes in v.items():
            key = str(sym).strip().upper()
            if not key:
                continue
            m = int(minutes)
            if m < 5 or m > 480:
                raise ValueError(f"{key} için TTL 5-480 dakika aralığında olmalı (girilen: {m})")
            clean[key] = m
        return clean


class CircuitBreakerConfig(BaseModel):
    """Günlük devre kesici ayarları — DB KV 'circuit_breaker_config' içinde saklanır."""
    enabled: bool = Field(default=True, description="Devre kesici aktif mi? Kapalıysa limit aşılsa da yeni işlem açılır")
    generate_signals_when_locked: bool = Field(default=True, description="Kilitliyken sinyal üretmeye devam et (yalnız işlem açma engellenir)")
    day_boundary: Literal["utc", "broker", "tsi"] = Field(default="tsi", description="Günlük hesabın başlangıcı: UTC 00:00, broker günü (22:00 UTC) veya TSİ 00:00 (21:00 UTC)")
    override_day: Optional[str] = Field(default=None, description="Bu gün (YYYY-MM-DD) için kilit elle açıldı; ertesi gün kendiliğinden biter")
    include_open_stop_risk: bool = Field(default=False, description="Açık işlemlerin SL riskini günlük limite dahil et (E12)")


class MarketCalendarGuardConfig(BaseModel):
    """Piyasa takvimi kalkanı — DB KV 'market_calendar_guard'. Yalnızca YENİ işlem açılışını engeller;
    açık pozisyon yönetimi ve radar sürer. Kapalıyken davranış eskisiyle birebir aynıdır."""
    enabled: bool = Field(default=False, description="Kalkan aktif mi? (A/B ölçümü ve onaydan sonra açılır)")
    block_holidays: bool = Field(default=True, description="İlgili piyasanın tam tatilinde yeni işlem açma (HOLIDAY)")
    block_closed_sessions: bool = Field(default=True, description="Hafta sonu, CME günlük arası ve CME tatil kapanışında açma (MARKET_CLOSED)")
    rollover_mode: Literal["utc_fixed", "ny"] = Field(default="utc_fixed",
                                                      description="Rollover yasağı penceresi: utc_fixed 20:50–21:15 UTC | ny 16:50–17:15 NY (ROLLOVER, her zaman açık)")
    block_early_close: bool = Field(default=False, description="ABD erken kapanış günlerinde (3 Tem, Kara Cuma, 24 Ara) açma (HOLIDAY_EARLY)")
    block_year_end: bool = Field(default=False, description="24.12–02.01 yıl sonu penceresinde açma (YEAR_END)")
    block_weekly_open: bool = Field(default=False, description="Pazar 17:00–19:00 NY haftalık açılışta açma (WEEKLY_OPEN)")
    markets: List[Literal["USD", "GBP", "EUR", "JPY"]] = Field(default_factory=lambda: ["USD", "GBP", "EUR", "JPY"],
                                                               description="Tatil takvimi uygulanacak piyasalar")
    use_ff_holidays: bool = Field(default=True, description="Canlıda ForexFactory 'Holiday' olaylarını da tatil say")

    @model_validator(mode="before")
    @classmethod
    def _migrate_rollover_flag(cls, data):
        # 27.11 öncesi KV/YAML: rollover_ny_time (bool) → rollover_mode
        if isinstance(data, dict) and "rollover_ny_time" in data:
            data = dict(data)
            flag = data.pop("rollover_ny_time")
            data.setdefault("rollover_mode", "ny" if flag else "utc_fixed")
        return data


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
    llm: LLMConfig = Field(default_factory=LLMConfig)
    notifications: NotificationConfig = Field(default_factory=NotificationConfig)
    calendar: MacroCalendarConfig = Field(default_factory=MacroCalendarConfig)
    risk: RiskStrategyConfig = Field(default_factory=RiskStrategyConfig)
    shields: ShieldsConfig = Field(default_factory=ShieldsConfig)
    instruments: Dict[str, InstrumentSetting] = Field(default_factory=dict)

    def mask_secrets(self) -> Dict[str, Any]:
        """Returns safe dictionary for UI/API with masked credentials."""
        data = self.model_dump()
        if self.broker.password:
            data["broker"]["password"] = "••••••••"
        if self.feeds.twelvedata_api_key:
            data["feeds"]["twelvedata_api_key"] = "••••" + self.feeds.twelvedata_api_key.get_secret_value()[-4:]
        if self.feeds.finnhub_api_key:
            data["feeds"]["finnhub_api_key"] = "••••" + self.feeds.finnhub_api_key.get_secret_value()[-4:]
        if self.llm.api_key:
            data["llm"]["api_key"] = "••••" + self.llm.api_key.get_secret_value()[-4:]
        if self.notifications.telegram_bot_token:
            data["notifications"]["telegram_bot_token"] = "••••" + self.notifications.telegram_bot_token.get_secret_value()[-4:]
        if self.notifications.discord_webhook_url:
            data["notifications"]["discord_webhook_url"] = "••••••••"
        if self.calendar.api_key:
            data["calendar"]["api_key"] = "••••••••"
        return data


class TestConnectionRequest(BaseModel):
    target: str = Field(..., description="'telegram', 'mt5', 'ctrader', 'biquote', 'twelvedata', 'forexfactory'")
    credentials: Optional[Dict[str, Any]] = Field(default=None, description="Test edilecek dinamik kimlik bilgileri")


class TestConnectionResponse(BaseModel):
    target: str
    status: str = Field(..., description="'CONNECTED' veya 'FAILED'")
    latency_ms: Optional[float] = None
    message: str
    details: Optional[Dict[str, Any]] = None


class ChartDisplayConfig(BaseModel):
    """Canlı kokpit grafik mum sayısı ayarı — DB KV 'chart_display_config' içinde saklanır."""
    candle_count: int = Field(default=200, ge=50, le=500, description="Canlı kokpit grafiğinde gösterilecek mum sayısı")


class ChainExperimentConfig(BaseModel):
    """Lab deney bayrakları (varsayılanı bugünkü canlı master davranışıdır)."""
    strategy_core: Literal["legacy", "sweep_reversal"] = "legacy"
    closed_only: bool = False
    require_ob: bool = False
    directional_disp: bool = False
    fvg_in_zone: bool = False
    fvg_pad_atr: float = 0.25
    ema_atr_max: Optional[float] = None
    sl_mode: Literal["fixed", "atr", "structural"] = "fixed"
    sl_atr_mult: float = 2.0
    r_min_atr: float = 0.5
    r_max_atr: float = 3.0
    lot_mode: Literal["fixed", "risk_pct"] = "fixed"
    zone_overlap_ratio: float = 0.0
    fallback_zone_key: bool = False
    block_friday_intraday: bool = False
    block_hours_utc: List[int] = Field(default_factory=list)
    max_trades_per_symbol_day: Optional[int] = None
    entry_mode: Literal["confirm", "retest"] = "confirm"

    @field_validator("block_hours_utc")
    @classmethod
    def _hours_0_23(cls, v: List[int]) -> List[int]:
        """UTC giriş saati yasağı: 0–23, sıralı ve tekil (aynı ayar tek biçimde saklanır)."""
        bad = [h for h in v if not 0 <= int(h) <= 23]
        if bad:
            raise ValueError(f"block_hours_utc 0–23 olmalı: {bad}")
        return sorted({int(h) for h in v})
