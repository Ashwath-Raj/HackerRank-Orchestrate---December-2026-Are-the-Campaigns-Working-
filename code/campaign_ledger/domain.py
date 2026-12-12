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
class Dataset:
    requests: tuple[CampaignRequest, ...]
    sample_requests: tuple[CampaignRequest, ...]
    briefs: Mapping[str, CampaignBrief]
    tables: Mapping[str, tuple[Mapping[str, object], ...]]
