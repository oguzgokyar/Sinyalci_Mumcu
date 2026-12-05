"""Ücretsiz TradingView ekonomik takvim sağlayıcısı ve normalizasyon sözleşmesi."""
from __future__ import annotations

import hashlib
import json
import re
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple

from src.backtest.event_context.models import (
    CoverageChunk,
    NormalizedEvent,
    ProviderFetchResult,
)

TV_EVENTS_URL = "https://economic-calendar.tradingview.com/events"
TV_COUNTRIES_DEFAULT: Tuple[str, ...] = ("US", "EU", "DE", "FR", "IT", "ES", "GB", "JP")
TV_HARD_LIMIT = 2000
TV_SPLIT_THRESHOLD = 1800

EUR_MEMBER_COUNTRIES = frozenset({
    "EU", "EA", "EMU", "DE", "FR", "IT", "ES", "NL", "BE", "AT", "FI", "IE", "PT", "GR",
    "LU", "SK", "SI", "EE", "LV", "LT", "CY", "MT", "HR",
})
COUNTRY_TO_CURRENCY: Dict[str, str] = {
    "US": "USD",
    "GB": "GBP",
    "UK": "GBP",
    "JP": "JPY",
    **{c: "EUR" for c in EUR_MEMBER_COUNTRIES},
}
VALID_ISO_CURRENCIES = frozenset({"USD", "EUR", "GBP", "JPY", "CHF", "CAD", "AUD", "NZD", "CNY"})

_TENTATIVE_RE = re.compile(r"\b(tentative|tbd|all\s*day)\b", re.IGNORECASE)


class ProviderFetchError(RuntimeError):
    """Dış takvim kaynağı isteği başarısız olduğunda fırlatılır."""


def _resolve_currency(raw_currency: Any, country: Any) -> str:
    ccy = str(raw_currency or "").strip().upper()
    if ccy in VALID_ISO_CURRENCIES:
        return ccy
    ctry = str(country or "").strip().upper()
    if ctry in COUNTRY_TO_CURRENCY:
        return COUNTRY_TO_CURRENCY[ctry]
    return "UNKNOWN"


def _normalize_impact(raw_imp: Any) -> Tuple[str, str]:
    if raw_imp is None or raw_imp == "":
        return "", "UNKNOWN"
    raw_str = str(raw_imp).strip()
    upper = raw_str.upper()
    if upper in ("1", "HIGH"):
        return raw_str, "HIGH"
    if upper in ("0", "MEDIUM", "MED"):
        return raw_str, "MEDIUM"
    if upper in ("-1", "LOW"):
        return raw_str, "LOW"
    if upper == "HOLIDAY":
        return raw_str, "HOLIDAY"
    return raw_str, "UNKNOWN"


def _parse_event_time(
    raw: Dict[str, Any],
    *,
    impact_normalized: str,
    assume_utc_if_naive: bool = False,
) -> Tuple[Optional[str], Optional[int], str, str, str]:
    raw_date = str(raw.get("date") or "").strip()
    title = str(raw.get("title") or "").strip()
    explicit_prec = str(raw.get("time_precision") or "").strip().upper()

    if impact_normalized == "HOLIDAY" or explicit_prec == "DATE_ONLY":
        return None, None, "DATE_ONLY", "DATE_ONLY", raw_date

    if bool(raw.get("is_tentative")) or bool(raw.get("tentative")) or bool(raw.get("all_day")):
        return None, None, "UNKNOWN", "TENTATIVE_OR_ALL_DAY", raw_date

    if _TENTATIVE_RE.search(raw_date) or _TENTATIVE_RE.search(title):
        return None, None, "UNKNOWN", "TENTATIVE_OR_ALL_DAY", raw_date

    if not raw_date:
        return None, None, "UNKNOWN", "MISSING_DATE", raw_date

    # Yalnız tarih (YYYY-MM-DD) varsa sahte 00:00 üretme
    if len(raw_date) <= 10 and "T" not in raw_date and " " not in raw_date:
        return None, None, "DATE_ONLY", "DATE_ONLY", raw_date

    iso_text = raw_date[:-1] + "+00:00" if raw_date.endswith("Z") else raw_date
    try:
        dt = datetime.fromisoformat(iso_text)
    except ValueError:
        return None, None, "UNKNOWN", "UNPARSEABLE_DATE", raw_date

    if dt.tzinfo is None:
        if not assume_utc_if_naive:
            return None, None, "UNKNOWN", "NO_TZ_CONTRACT", raw_date
        dt = dt.replace(tzinfo=timezone.utc)
        basis = "PROVIDER_UTC_CONTRACT"
    else:
        dt = dt.astimezone(timezone.utc)
        basis = "PROVIDER_OFFSET"

    dt = dt.replace(microsecond=0)
    if explicit_prec == "ESTIMATED" or raw.get("date_span"):
        precision = "ESTIMATED"
    else:
        precision = "EXACT"

    return dt.strftime("%Y-%m-%dT%H:%M:%SZ"), int(dt.timestamp()), precision, basis, raw_date


def normalize_tradingview_event(
    raw: Dict[str, Any],
    *,
    dataset_version: str,
    retrieved_at_utc: str,
    provider: str = "tradingview",
    assume_utc_if_naive: bool = False,
) -> NormalizedEvent:
    """TradingView olay sözlüğünü kanonik zaman-güvenli şemaya çevirir."""
    country = str(raw.get("country") or "").strip().upper()
    currency = _resolve_currency(raw.get("currency"), country)
    impact_raw, impact_norm = _normalize_impact(raw.get("importance"))
    sched_iso, sched_ts, prec, basis, raw_date = _parse_event_time(
        raw,
        impact_normalized=impact_norm,
        assume_utc_if_naive=assume_utc_if_naive,
    )
    provider_event_id = str(raw.get("id") or "").strip()
    title = str(raw.get("title") or "").strip()
    if not provider_event_id:
        digest = hashlib.sha256(
            f"{provider}|{currency}|{country}|{title}|{raw_date}".encode("utf-8")
        ).hexdigest()[:16]
        provider_event_id = f"synth-{digest}"

    event_id = f"{provider}:{provider_event_id}"
    return NormalizedEvent(
        event_id=event_id,
        provider_event_id=provider_event_id,
        dataset_version=dataset_version,
        provider=provider,
        source_url=str(raw.get("source_url") or ""),
        event_name=title or str(raw.get("indicator") or "Economic Event"),
        currency=currency,
        country=country,
        impact_raw=impact_raw,
        impact_normalized=impact_norm,
        scheduled_at_utc=sched_iso,
        scheduled_ts=sched_ts,
        released_at_utc=None,
        time_precision=prec,
        timing_basis=basis,
        raw_date_text=raw_date,
        retrieved_at_utc=retrieved_at_utc,
        reference_period=str(raw.get("referencePeriod") or raw.get("period") or ""),
        source_name=str(raw.get("source") or ""),
        category=str(raw.get("category") or ""),
    )


def _default_tv_fetch(
    start_dt: datetime,
    end_dt: datetime,
    countries: Sequence[str],
    *,
    timeout: float = 20.0,
) -> List[Dict[str, Any]]:
    s_utc = start_dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    e_utc = end_dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    params: Dict[str, str] = {"from": s_utc, "to": e_utc}
    if countries:
        params["countries"] = ",".join(countries)
    qs = urllib.parse.urlencode(params)
    url = f"{TV_EVENTS_URL}?{qs}"
    req = urllib.request.Request(
        url,
        headers={
            "Origin": "https://www.tradingview.com",
            "Referer": "https://www.tradingview.com/",
            "User-Agent": "SinyalciMumcu/1.0 (+calendar-audit)",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            status_code = getattr(resp, "status", 200)
            if status_code >= 400:
                raise ProviderFetchError(f"HTTP {status_code}")
            payload = json.loads(resp.read().decode("utf-8"))
    except ProviderFetchError:
        raise
    except Exception as exc:
        raise ProviderFetchError(f"TradingView HTTP error: {exc}") from exc

    if not isinstance(payload, dict) or payload.get("status") not in (None, "ok"):
        raise ProviderFetchError(f"Unexpected TradingView payload status: {payload!r}")
    rows = payload.get("result")
    if not isinstance(rows, list):
        raise ProviderFetchError("TradingView response missing 'result' list")
    return rows


class TradingViewCalendarProvider:
    """TradingView /events ucunu haftalık/bölünmüş aralıklarla okuyan sağlayıcı."""

    provider_name = "tradingview"

    def __init__(
        self,
        *,
        fetch_fn: Optional[Callable[[datetime, datetime, Sequence[str]], List[Dict[str, Any]]]] = None,
        max_retries: int = 3,
        retry_backoff_sec: float = 1.0,
        rate_limit_pause_sec: float = 0.0,
        timeout: float = 20.0,
    ) -> None:
        self._fetch_fn = fetch_fn or (lambda s, e, c: _default_tv_fetch(s, e, c, timeout=timeout))
        self.max_retries = max(1, int(max_retries))
        self.retry_backoff_sec = max(0.0, float(retry_backoff_sec))
        self.rate_limit_pause_sec = max(0.0, float(rate_limit_pause_sec))

    def fetch_page(
        self,
        start_dt: datetime,
        end_dt: datetime,
        countries: Sequence[str] = TV_COUNTRIES_DEFAULT,
    ) -> List[Dict[str, Any]]:
        last_err: Optional[Exception] = None
        for attempt in range(self.max_retries):
            try:
                if attempt > 0 and self.retry_backoff_sec > 0:
                    time.sleep(self.retry_backoff_sec * (2 ** (attempt - 1)))
                rows = self._fetch_fn(start_dt, end_dt, countries)
                if self.rate_limit_pause_sec > 0:
                    time.sleep(self.rate_limit_pause_sec)
                return rows
            except ProviderFetchError as exc:
                last_err = exc
            except Exception as exc:
                last_err = ProviderFetchError(str(exc))
        raise ProviderFetchError(str(last_err or "Unknown fetch error"))

    def fetch_range(
        self,
        start_dt: datetime,
        end_dt: datetime,
        *,
        countries: Sequence[str] = TV_COUNTRIES_DEFAULT,
        split_threshold: int = TV_SPLIT_THRESHOLD,
        max_depth: int = 8,
        min_span_hours: float = 1.0,
        dataset_version: str = "v1",
        retrieved_at_utc: Optional[str] = None,
        chunk_id: Optional[str] = None,
        currency_scope: str = "USD,EUR,GBP,JPY",
    ) -> ProviderFetchResult:
        s_utc = start_dt.astimezone(timezone.utc)
        e_utc = end_dt.astimezone(timezone.utc)
        ret_utc = retrieved_at_utc or datetime.now(timezone.utc).replace(microsecond=0).strftime("%Y-%m-%dT%H:%M:%SZ")
        cid = chunk_id or f"{s_utc.strftime('%Y%m%d')}_{e_utc.strftime('%Y%m%d')}"

        raw_pages: List[Dict[str, Any]] = []
        raw_items_by_id: Dict[str, Dict[str, Any]] = {}
        page_requests = 0
        truncation_suspected = False
        errors: List[str] = []

        def _walk(a: datetime, b: datetime, depth: int) -> None:
            nonlocal page_requests, truncation_suspected
            page_requests += 1
            try:
                rows = self.fetch_page(a, b, countries)
            except ProviderFetchError as exc:
                errors.append(str(exc))
                return

            span_h = (b - a).total_seconds() / 3600.0
            if len(rows) >= split_threshold and depth < max_depth and span_h > min_span_hours:
                mid = a + (b - a) / 2
                _walk(a, mid, depth + 1)
                _walk(mid, b, depth + 1)
                return

            if len(rows) >= split_threshold:
                truncation_suspected = True

            raw_pages.append({
                "from_utc": a.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "to_utc": b.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "countries": list(countries),
                "count": len(rows),
                "items": rows,
            })
            for item in rows:
                ev = normalize_tradingview_event(
                    item,
                    dataset_version=dataset_version,
                    retrieved_at_utc=ret_utc,
                    provider=self.provider_name,
                )
                raw_items_by_id[ev.event_id] = ev.to_dict()

        _walk(s_utc, e_utc, 0)

        events: List[NormalizedEvent] = [
            NormalizedEvent(**d) for d in raw_items_by_id.values()
        ]
        events.sort(key=lambda ev: ev.scheduled_ts if ev.scheduled_ts is not None else -1)

        prec_counts: Dict[str, int] = {}
        for ev in events:
            prec_counts[ev.time_precision] = prec_counts.get(ev.time_precision, 0) + 1

        if errors and not raw_pages:
            status = "FAILED"
        elif errors or truncation_suspected:
            status = "PARTIAL"
        else:
            status = "COMPLETE"

        cov = CoverageChunk(
            chunk_id=cid,
            currency_scope=currency_scope,
            start_utc=s_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
            end_utc=e_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
            status=status,
            event_count=len(events),
            page_requests=page_requests,
            truncation_suspected=truncation_suspected,
            time_precision_summary=prec_counts,
            error_detail="; ".join(errors) if errors else None,
        )
        return ProviderFetchResult(events=events, raw_pages=raw_pages, coverage=cov)
