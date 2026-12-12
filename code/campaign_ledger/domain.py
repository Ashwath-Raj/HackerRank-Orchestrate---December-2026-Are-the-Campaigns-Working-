"""Typed input models for the campaign ledger."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Mapping


@dataclass(frozen=True, slots=True)
class CampaignRequest:
    case_id: str
    campaign_id: str
    question: str
    as_of: date
    decision_deadline: date | None
    budget_usd: Decimal
    objective: str
    success_event: str
    outcome_value_usd: Decimal | None
    incentive_cost_usd: Decimal | None
    secondary_metric: str
    secondary_operator: str
    secondary_limit_pct: Decimal


@dataclass(frozen=True, slots=True)
class CampaignBrief:
    campaign_id: str
    path: Path
    markdown: str


@dataclass(frozen=True, slots=True)
class SourceProvenance:
    database: str
    table: str
    source_id: str
    original_row: Mapping[str, object]


@dataclass(frozen=True, slots=True)
class Delivery:
    delivery_id: str
    scope_id: str
    delivery_date: date
    impressions: int | None
    clicks: int | None
    interactions: int | None
    video_starts: int | None
    spend_usd: Decimal | None
    ad_id: str
    provenance: SourceProvenance


@dataclass(frozen=True, slots=True)
class OutcomeReport:
    report_id: str
    delivery_id: str
    event: str
    stage: str
    count: int | None
    reported_on: date
    settles_on: date | None
    measurement_definition: str | None
    provenance: SourceProvenance


@dataclass(frozen=True, slots=True)
class SecondaryReport:
    report_id: str
    delivery_id: str
    metric: str
    numerator: int | None
    denominator: int | None
    window_days: int | None
    reported_on: date
    settles_on: date | None
    provenance: SourceProvenance


@dataclass(frozen=True, slots=True)
class AdLimit:
    limit_id: str
    scope_id: str
    ad_id: str
    max_spend_usd: Decimal | None
    remaining_capacity: int | None
    effective_on: date
    reported_on: date
    reason: str | None
    provenance: SourceProvenance


@dataclass(frozen=True, slots=True)
class ABTest:
    comparison_id: str
    arm_id: str
    delivery_id: str
    assignment_method: str | None
    changed_element: str | None
    held_fixed: str | None
    reported_on: date
    provenance: SourceProvenance


@dataclass(frozen=True, slots=True)
class VideoSegmentMetric:
    segment_report_id: str
    delivery_id: str
    segment_start_ms: int
    segment_end_ms: int
    playbacks_at_start: int | None
    playbacks_at_end: int | None
    cta_clicks: int | None
    reported_on: date
    provenance: SourceProvenance


@dataclass(frozen=True, slots=True)
class EvidenceCatalog:
    deliveries: tuple[Delivery, ...]
    outcome_reports: tuple[OutcomeReport, ...]
    secondary_reports: tuple[SecondaryReport, ...]
    ad_limits: tuple[AdLimit, ...]
    ab_tests: tuple[ABTest, ...]
    video_segment_metrics: tuple[VideoSegmentMetric, ...]


@dataclass(frozen=True, slots=True)
class Dataset:
    requests: tuple[CampaignRequest, ...]
    sample_requests: tuple[CampaignRequest, ...]
    briefs: Mapping[str, CampaignBrief]
    tables: Mapping[str, tuple[Mapping[str, object], ...]]
    evidence: EvidenceCatalog | None = None
