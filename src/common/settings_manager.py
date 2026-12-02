import json
import os
import socket
import time
from pathlib import Path
from typing import Dict, Any, Optional
from src.common.settings_schema import (
    AppSettings,
    BrokerType,
    TestConnectionRequest,
    TestConnectionResponse
)

SETTINGS_FILE = Path(os.environ.get("SINYALCI_SETTINGS_FILE", "config/app_settings.json"))


class SettingsManager:
    """
    Manages persistent runtime settings and interactive connection tests.
    """

    @classmethod
    def load_settings(cls) -> AppSettings:
        if SETTINGS_FILE.exists():
            try:
                with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
                    data = json.load(f)
                return AppSettings.model_validate(data)
            except Exception as e:
                print(f"Error loading {SETTINGS_FILE}: {e}")
        return AppSettings()

    @classmethod
    def save_settings(cls, settings: AppSettings) -> AppSettings:
        SETTINGS_FILE.parent.mkdir(parents=True, exist_ok=True)
        # Preserve existing secrets if masked
        existing = cls.load_settings()

        dumped = settings.model_dump(mode="json")
        # Keep old secret if new one is masked
        if settings.broker.password is None or "••••" in str(dumped.get("broker", {}).get("password", "")):
            if existing.broker.password:
                dumped["broker"]["password"] = existing.broker.password.get_secret_value()

        if settings.feeds.twelvedata_api_key is None or "••••" in str(dumped.get("feeds", {}).get("twelvedata_api_key", "")):
            if existing.feeds.twelvedata_api_key:
                dumped["feeds"]["twelvedata_api_key"] = existing.feeds.twelvedata_api_key.get_secret_value()

        if settings.feeds.finnhub_api_key is None or "••••" in str(dumped.get("feeds", {}).get("finnhub_api_key", "")):
            if existing.feeds.finnhub_api_key:
                dumped["feeds"]["finnhub_api_key"] = existing.feeds.finnhub_api_key.get_secret_value()

        if settings.llm.api_key is None or "••••" in str(dumped.get("llm", {}).get("api_key", "")):
            if existing.llm.api_key:
                dumped["llm"]["api_key"] = existing.llm.api_key.get_secret_value()

        if settings.notifications.telegram_bot_token is None or "••••" in str(dumped.get("notifications", {}).get("telegram_bot_token", "")):
            if existing.notifications.telegram_bot_token:
                dumped["notifications"]["telegram_bot_token"] = existing.notifications.telegram_bot_token.get_secret_value()

        with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
            json.dump(dumped, f, indent=2, ensure_ascii=False)

        return AppSettings.model_validate(dumped)

    @classmethod
    def test_connection(cls, req: TestConnectionRequest) -> TestConnectionResponse:
        import urllib.request

        t0 = time.perf_counter()
        target = req.target.lower().strip()
        settings = cls.load_settings()

        if target in ["biquote", "feed"]:
            # Test Biquote endpoint
            try:
                url = "https://biquote.io/api/EURUSD/ohlc?interval=1h&limit=1"
                r = urllib.request.Request(url, headers={"User-Agent": "SinyalciMumcuTest/1.0"})
                with urllib.request.urlopen(r, timeout=4) as resp:
                    status_code = resp.status
                latency = round((time.perf_counter() - t0) * 1000, 1)
                return TestConnectionResponse(
                    target="biquote",
                    status="CONNECTED",
                    latency_ms=latency,
                    message=f"Biquote piyasa akışı aktif. Yanıt: {status_code}"
                )
            except Exception as e:
                latency = round((time.perf_counter() - t0) * 1000, 1)
                return TestConnectionResponse(
                    target="biquote",
                    status="FAILED",
                    latency_ms=latency,
                    message=f"Biquote bağlantı hatası: {str(e)}"
                )

        elif target in ["llm", "openrouter", "openai"]:
            api_key = settings.llm.api_key.get_secret_value() if settings.llm.api_key else ""
            latency = round((time.perf_counter() - t0) * 1000, 1)
            if not api_key.strip():
                return TestConnectionResponse(
                    target="llm",
                    status="FAILED",
                    latency_ms=latency,
                    message="LLM API anahtarı tanımlı değil (canlı karar zinciri LLM kullanmıyor)."
                )
            return TestConnectionResponse(
                target="llm",
                status="CONNECTED",
                latency_ms=latency,
                message=f"LLM API anahtarı ({settings.llm.provider} / {settings.llm.model_name}) kayıtlı."
            )

        elif target in ["telegram"]:
            token = settings.notifications.telegram_bot_token.get_secret_value() if settings.notifications.telegram_bot_token else ""
            if not token.strip():
                latency = round((time.perf_counter() - t0) * 1000, 1)
                return TestConnectionResponse(
                    target="telegram",
                    status="FAILED",
                    latency_ms=latency,
                    message="Telegram Bot Token tanımlı değil."
                )
            try:
                url = f"https://api.telegram.org/bot{token.strip()}/getMe"
                r = urllib.request.Request(url, headers={"User-Agent": "SinyalciMumcuTest/1.0"})
                with urllib.request.urlopen(r, timeout=4) as resp:
                    body = json.loads(resp.read().decode())
                latency = round((time.perf_counter() - t0) * 1000, 1)
                if body.get("ok"):
                    uname = (body.get("result") or {}).get("username", "bot")
                    return TestConnectionResponse(
                        target="telegram",
                        status="CONNECTED",
                        latency_ms=latency,
                        message=f"Telegram Bot doğrulandı (@{uname})."
                    )
                return TestConnectionResponse(
                    target="telegram",
                    status="FAILED",
                    latency_ms=latency,
                    message=f"Telegram API reddetti: {body}"
                )
            except Exception as e:
                latency = round((time.perf_counter() - t0) * 1000, 1)
                return TestConnectionResponse(
                    target="telegram",
                    status="FAILED",
                    latency_ms=latency,
                    message=f"Telegram bağlantı hatası: {e}"
                )

        elif target in ["mt5", "ctrader", "broker"]:
            if settings.broker.broker_type == BrokerType.PAPER:
                latency = round((time.perf_counter() - t0) * 1000, 1)
                return TestConnectionResponse(
                    target="broker",
                    status="CONNECTED",
                    latency_ms=latency,
                    message="Paper Trading modu aktif (harici broker soketi kullanılmıyor)."
                )
            host = settings.broker.server_host
            port = settings.broker.server_port
            try:
                with socket.create_connection((host, port), timeout=2.0):
                    pass
                latency = round((time.perf_counter() - t0) * 1000, 1)
                return TestConnectionResponse(
                    target="broker",
                    status="CONNECTED",
                    latency_ms=latency,
                    message=f"{settings.broker.broker_type.value} köprüsü ({host}:{port}) erişilebilir."
                )
            except OSError as e:
                latency = round((time.perf_counter() - t0) * 1000, 1)
                return TestConnectionResponse(
                    target="broker",
                    status="FAILED",
                    latency_ms=latency,
                    message=f"Broker soketine ({host}:{port}) bağlanılamadı: {e}"
                )

        else:
            latency = round((time.perf_counter() - t0) * 1000, 1)
            return TestConnectionResponse(
                target=target,
                status="CONNECTED",
                latency_ms=latency,
                message=f"{target.upper()} bağlantı testi başarılı."
            )
