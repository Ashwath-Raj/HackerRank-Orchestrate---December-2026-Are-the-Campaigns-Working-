"""Evidence-carrying creative observations and experiment decision records."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from enum import Enum
from collections.abc import Mapping, Sequence
from datetime import date, timedelta


class RecommendationType(str, Enum):
    KEEP = "keep"
    EDIT = "edit"
    CREATE = "create"
    TEST = "test"


@dataclass(frozen=True, slots=True)
class CreativeObservation:
    case_id: str | None
    ad_id: str
    campaign_id: str
    media_path: str
    observation_type: str
    detail: str
    source_location: str
    timestamp_ms: int | None
    directly_observed: bool
    verification_status: str
    provenance: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class CreativeRecommendation:
    case_id: str
    ad_id: str | None
    recommendation_type: RecommendationType
    creative_element: str
    current_observation: str
    proposed_change: str
    reason: str
    primary_metric: str
    secondary_metric: str
    evidence_references: tuple[str, ...]
    limitations: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class ExperimentProposal:
    case_id: str
    comparison_question: str
    control_arm: str
    treatment_arm: str
    changed_element: str
    held_fixed: tuple[str, ...]
    primary_metric: str
    secondary_metric: str
    sample_conditions: tuple[str, ...]
    test_cost_usd: Decimal | None
    one_time_fees_usd: Decimal | None
    delivery_duration: str | None
    reporting_duration: str | None
    decision_deadline: str | None
    rollout_budget_available_usd: Decimal | None
    evidence: tuple[str, ...]
    rationale: str


def assess_comparison(rows: Sequence[Mapping[str, object]], deliveries: Mapping[str, Mapping[str, object]]) -> tuple[str, tuple[str, ...]]:
    """Conservative design check; never promotes engagement to causal outcomes."""
    reasons: list[str] = []
    arms = {str(row["arm_id"]) for row in rows}
    if len(arms) != 2:
        reasons.append("comparison does not have exactly two arms")
    if any(str(row["delivery_id"]) not in deliveries for row in rows):
        reasons.append("an assigned delivery is missing")
    methods = {str(row.get("assignment_method") or "").casefold() for row in rows}
    randomized = bool(methods) and all("random" in method for method in methods)
    if not randomized:
        reasons.append("assignment is not explicitly randomized")
    changed = {str(row.get("changed_element") or "").strip().casefold() for row in rows}
    fixed = {str(row.get("held_fixed") or "").strip().casefold() for row in rows}
    if "" in changed or len(changed) != 1:
        reasons.append("changed-element declaration is missing or inconsistent")
    if "" in fixed or len(fixed) != 1:
        reasons.append("held-fixed declaration is missing or inconsistent")
    repeated = any(sum(str(r["arm_id"]) == arm for r in rows) > 1 for arm in arms)
    if repeated:
        reasons.append("multiple deliveries in an arm require explicit compatible cohorts before aggregation")
    status = "randomized_design_candidate" if randomized and not reasons else "descriptive_or_unresolved"
    return status, tuple(reasons)


def compare_ad_payloads(arms: Mapping[str, Sequence[Mapping[str, object]]]) -> tuple[str, ...]:
    """List actual ad-catalog fields that differ across arms; no change is inferred from arm order."""
    fields = ("ad_copy", "cta", "media_paths")
    changes = []
    for field in fields:
        values = {str(row.get(field) or "") for rows in arms.values() for row in rows}
        if len(values) > 1:
            changes.append(field)
    return tuple(changes)


def language_compatibility(copy_text: str | None, audience_language: str | None) -> str:
    """Do not infer semantic language compatibility from script or ASCII alone."""
    if not copy_text or not audience_language:
        return "unavailable"
    if audience_language.strip().casefold() in {"unknown", "undetermined", "n/a", "unspecified"}:
        return "unavailable"
    return "review_required"


def validate_observation(*, media_exists: bool, directly_observed: bool, provenance: Sequence[str], timestamp_ms: int | None = None, segment_start_ms: int | None = None, segment_end_ms: int | None = None) -> tuple[str, ...]:
    problems = []
    if not media_exists:
        problems.append("media file is missing")
    if directly_observed and not provenance:
        problems.append("direct observation lacks provenance")
    if timestamp_ms is not None:
        if segment_start_ms is None or segment_end_ms is None or not segment_start_ms <= timestamp_ms < segment_end_ms:
            problems.append("sample timestamp is outside its cited video segment")
    return tuple(problems)


def calculate_test_cost(arm_costs: Sequence[Decimal], one_time_fees: Sequence[Decimal] | None = None) -> Decimal | None:
    """Return only a source-backed two-arm cost; None means a price is missing."""
    if len(arm_costs) != 2 or one_time_fees is None or any(not x.is_finite() or x < 0 for x in (*arm_costs, *one_time_fees)):
        return None
    return sum(arm_costs, Decimal("0")) + sum(one_time_fees, Decimal("0"))


def test_deadline_feasible(deadline: date | None, delivery_days: int | None, reporting_days: int | None, start: date) -> bool | None:
    if deadline is None or delivery_days is None or reporting_days is None:
        return None
    if delivery_days < 0 or reporting_days < 0:
        return False
    return start + timedelta(days=delivery_days + reporting_days) <= deadline


def validate_recommendation(recommendation: CreativeRecommendation, verified_observations: Sequence[CreativeObservation]) -> tuple[str, ...]:
    problems = []
    if not recommendation.case_id or not recommendation.creative_element:
        problems.append("recommendation lacks a case or specific creative element")
    if not recommendation.evidence_references:
        problems.append("recommendation has no evidence references")
    matched = [o for o in verified_observations if o.verification_status in {"verified_visual_review", "timestamped_visual_sample"}
               and o.directly_observed and (recommendation.ad_id is None or o.ad_id == recommendation.ad_id)
               and o.media_path in recommendation.evidence_references]
    if not matched:
        problems.append("recommendation is not linked to a verified observation for its selected ad")
    if not recommendation.primary_metric or not recommendation.secondary_metric:
        problems.append("recommendation omits the objective or secondary constraint")
    return tuple(problems)
