"""Tarihsel ekonomik takvim, kapsam ve seans bağlamı veri modelleri."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional


@dataclass(frozen=True)
class NormalizedEvent:
    event_id: str
    provider_event_id: str
    dataset_version: str
    provider: str
    source_url: str
    event_name: str
    currency: str
    country: str
    impact_raw: str
    impact_normalized: str  # HIGH | MEDIUM | LOW | HOLIDAY | UNKNOWN
    scheduled_at_utc: Optional[str]
    scheduled_ts: Optional[int]
    released_at_utc: Optional[str]
    time_precision: str  # EXACT | ESTIMATED | DATE_ONLY | UNKNOWN
    timing_basis: str
    raw_date_text: str
    retrieved_at_utc: str
    reference_period: str = ""
    source_name: str = ""
    category: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class CoverageChunk:
    chunk_id: str
    currency_scope: str
    start_utc: str
    end_utc: str
    status: str  # COMPLETE | PARTIAL | UNKNOWN | FAILED
    event_count: int
    page_requests: int
    truncation_suspected: bool = False
    time_precision_summary: Dict[str, int] = field(default_factory=dict)
    error_detail: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class ProviderFetchResult:
    events: List[NormalizedEvent]
    raw_pages: List[Dict[str, Any]]
    coverage: CoverageChunk
