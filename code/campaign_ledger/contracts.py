"""Typed campaign decision contracts and rule provenance."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from enum import Enum
from typing import Any


class PrimaryObjective(str, Enum):
    COST_PER_OUTCOME = "cost_per_outcome"
    NET_VALUE = "net_value"
    MAX_CONFIRMED_OUTCOMES = "max_confirmed_outcomes"
    UNKNOWN = "unknown"


class ComparisonOperator(str, Enum):
    LE = "<="
    GE = ">="
    UNKNOWN = "unknown"


class RuleStatus(str, Enum):
    RESOLVED = "resolved"
    NOT_STATED = "not_stated"
    UNRESOLVED = "unresolved"
    CONTRADICTORY = "contradictory"


class ContractStatus(str, Enum):
    FULLY_RESOLVED = "fully_resolved"
    PARTIALLY_RESOLVED = "partially_resolved"
    CONFLICTED = "conflicted"
    UNRESOLVED = "unresolved"


class CountingUnit(str, Enum):
    ORDER = "order"
    UNIT = "unit"
    CUSTOMER = "customer"
    PERSON = "person"
    HOUSEHOLD = "household"
    COMPANY = "company"
    BUSINESS = "business"
    WORKSPACE = "workspace"
    BUILDER = "builder"
    DEVELOPER = "developer"
    LINE = "line"
    PURCHASE = "purchase"
    REQUEST = "request"
    CLAIM = "claim"
    DOWNLOAD = "download"
    INSTALL = "install"
    APP_OPEN = "app_open"
    DEMO = "demo"
    TEST_DRIVE = "test_drive"
    REVIEW = "review"
    CHECKOUT = "checkout"
    CAMPAIGN = "campaign"
    CROSS_POST = "cross_post"
    WORKFLOW = "workflow"
    PROJECT = "project"
    ESTIMATE = "estimate"
    PUBLICATION = "publication"
    POST = "post"
    UNKNOWN = "unknown"


class WindowUnit(str, Enum):
    HOURS = "hours"
    DAYS = "days"
    WEEKS = "weeks"
    UNKNOWN = "unknown"


class WindowPurpose(str, Enum):
    ATTRIBUTION = "attribution"
    MEASUREMENT = "measurement"
    TEST_DELIVERY = "test_delivery_or_readout"
    DECISION = "decision_deadline"
    OTHER = "other"


class SourceType(str, Enum):
    REQUEST_FIELD = "request_field"
    REQUEST_QUESTION = "request_question"
    CAMPAIGN_BRIEF = "campaign_brief"
    EVIDENCE_RECORD = "evidence_record"


@dataclass(frozen=True, slots=True)
class RuleEvidence:
    rule_id: str
    source_ref: str
    source_type: SourceType
    source_origin: str
    excerpt: str
    overrides_rule_id: str | None = None
    resolution_status: RuleStatus = RuleStatus.RESOLVED


@dataclass(frozen=True, slots=True)
class CompiledField:
    value: Any
    status: RuleStatus
    evidence: tuple[RuleEvidence, ...] = ()
    ambiguity: str | None = None


@dataclass(frozen=True, slots=True)
class CountingUnitSpec:
    outcome_unit: CountingUnit
    deduplicate_by: str | None


@dataclass(frozen=True, slots=True)
class TimeWindow:
    amount: int
    unit: WindowUnit
    purpose: WindowPurpose
    evidence: RuleEvidence


@dataclass(frozen=True, slots=True)
class HardConstraint:
    kind: str
    operator: ComparisonOperator | None
    value: Decimal | int | str | bool | None
    unit: str | None
    evidence: RuleEvidence


@dataclass(frozen=True, slots=True)
class MoneyMention:
    amount_usd: Decimal
    category: str
    ad_id: str | None
    evidence: RuleEvidence


@dataclass(frozen=True, slots=True)
class SignedContribution:
    ad_id: str
    amount_per_outcome_usd: Decimal
    unit_text: str
    evidence: RuleEvidence


@dataclass(frozen=True, slots=True)
class EconomicInputs:
    outcome_value_usd: CompiledField
    incentive_cost_usd: CompiledField
    signed_contributions: tuple[SignedContribution, ...]
    other_money_mentions: tuple[MoneyMention, ...]


@dataclass(frozen=True, slots=True)
class AllocationRestrictions:
    complete_block: CompiledField
    no_partial_allocation: CompiledField
    maximum_bookings: CompiledField
    minimum_confirmed_outcomes: CompiledField
    positive_net_value_only: CompiledField
    reservation_quotes_usd: tuple[MoneyMention, ...]


@dataclass(frozen=True, slots=True)
class TestRequirements:
    mentioned: bool
    explicit_request: bool
    test_costs: tuple[MoneyMention, ...]
    timing_windows: tuple[TimeWindow, ...]
    source_rules: tuple[RuleEvidence, ...]


@dataclass(frozen=True, slots=True)
class CreativeRequirements:
    requested: bool
    referenced_elements: tuple[str, ...]
    source_rules: tuple[RuleEvidence, ...]


@dataclass(frozen=True, slots=True)
class ComparisonRequirements:
    asks_for_completed_comparison: bool
    proposes_future_comparison: bool
    cited_ids: tuple[str, ...]
    source_rules: tuple[RuleEvidence, ...]


@dataclass(frozen=True, slots=True)
class ForecastAssumptions:
    required: bool
    projection_methods: tuple[str, ...]
    assumptions: tuple[RuleEvidence, ...]


@dataclass(frozen=True, slots=True)
class DecisionContract:
    case_id: str
    campaign_id: str
    objective: CompiledField
    success_event: CompiledField
    counting_unit: CompiledField
    attribution_requirements: CompiledField
    measurement_windows: CompiledField
    secondary_metric: CompiledField
    secondary_operator: CompiledField
    secondary_threshold_pct: CompiledField
    hard_constraints: tuple[HardConstraint, ...]
    economics: EconomicInputs
    allocation: AllocationRestrictions
    tests: TestRequirements
    creative: CreativeRequirements
    comparisons: ComparisonRequirements
    decision_deadline: CompiledField
    forecast: ForecastAssumptions
    status: ContractStatus
    unresolved_fields: tuple[str, ...]
    ambiguities: tuple[str, ...]
    needs_gemini_enrichment: bool


def jsonable(value: Any) -> Any:
    """Convert contract values to JSON-compatible primitives without losing nulls."""
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, date):
        return value.isoformat()
    if hasattr(value, "__dataclass_fields__"):
        return {name: jsonable(getattr(value, name)) for name in value.__dataclass_fields__}
    if isinstance(value, (tuple, list)):
        return [jsonable(item) for item in value]
    if isinstance(value, dict):
        return {str(key): jsonable(item) for key, item in value.items()}
    return value
