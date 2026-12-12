"""Constraint-aware historical candidate generation, deterministic allocation, and audit."""
from __future__ import annotations

import re
from dataclasses import dataclass, replace
from decimal import Decimal
from enum import Enum
from types import MappingProxyType
from typing import Iterable

from .contracts import AllocationRestrictions, DecisionContract, HardConstraint, RuleEvidence, SignedContribution, SourceType
from .domain import CampaignRequest, Dataset, Delivery
from .metrics import CaseAssessment, ConstraintResult, MetricResult, Readiness, ResultStatus, evaluate_case
from .temporal import EvidenceStatus, resolve_ad_limit, resolve_delivery, resolve_outcome_report, resolve_secondary_report


class CandidateStatus(str, Enum):
    VALID = "valid"
    ALLOCATION_TIME = "allocation_time_evaluation"
    PENDING_EVIDENCE = "pending_evidence"
    FAILED_CONSTRAINT = "failed_constraint"
    AMBIGUOUS_EVIDENCE = "ambiguous_evidence"
    MISSING_ECONOMICS = "insufficient_economic_data"
    NO_HISTORICAL_EVIDENCE = "no_historical_evidence"
    REJECTED = "rejected"


class AuditStatus(str, Enum):
    PASS = "pass"
    FAIL = "fail"
    AMBIGUOUS = "ambiguous"
    PENDING = "pending"
    UNAVAILABLE = "unavailable"


class DecisionStatus(str, Enum):
    ALLOCATED = "allocated"
    PARTIAL = "partial"
    BLOCKED = "blocked"
    VERIFIED_NO_FEASIBLE = "verified_no_feasible_candidate"


@dataclass(frozen=True, slots=True)
class AllocationCandidate:
    candidate_id: str
    case_id: str
    campaign_id: str
    ad_id: str
    scope_id: str
    country: str | None
    region: str | None
    audience: str | None
    platform: str | None
    channel: str | None
    eligible: bool
    historical_delivery_ids: tuple[str, ...]
    historical_spend_usd: Decimal | None
    confirmed_outcomes: int | None
    expected_outcomes_per_usd: Decimal | None
    historical_cost_per_outcome_usd: Decimal | None
    contribution_per_outcome_usd: Decimal | None
    incentive_per_outcome_usd: Decimal | None
    maximum_spend_usd: Decimal | None
    scope_maximum_spend_usd: Decimal | None
    remaining_outcome_capacity: int | None
    required_block_usd: Decimal | None
    primary_result: MetricResult | None
    secondary_result: ConstraintResult | None
    additional_constraints: tuple[ConstraintResult, ...]
    allocation_restrictions: AllocationRestrictions
    status: CandidateStatus
    rejection_reasons: tuple[str, ...]
    evidence_references: tuple[str, ...]
    cutoff: str


@dataclass(frozen=True, slots=True)
class AllocationItem:
    candidate_id: str
    case_id: str
    ad_id: str
    scope_id: str
    spend_usd: Decimal
    forecast_outcomes: Decimal
    forecast_net_value_usd: Decimal | None
    forecast_label: str


@dataclass(frozen=True, slots=True)
class AuditResult:
    status: AuditStatus
    checks: tuple[str, ...]
    violations: tuple[str, ...]
    unresolved: tuple[str, ...]
    recomputed_spend_usd: Decimal
    recomputed_unallocated_usd: Decimal
    recomputed_objective_value: Decimal | None


@dataclass(frozen=True, slots=True)
class AllocationDecision:
    case_id: str
    objective: str
    status: DecisionStatus
    requested_budget_usd: Decimal
    allocated_budget_usd: Decimal
    unallocated_budget_usd: Decimal
    items: tuple[AllocationItem, ...]
    objective_value: Decimal | None
    explanation: str
    audit: AuditResult


def _money(value: object) -> Decimal | None:
    if value is None:
        return None
    result = Decimal(str(value))
    return result if result.is_finite() else None


def _candidate_contract(contract: DecisionContract, limit) -> tuple[DecisionContract, Decimal | None, RuleEvidence | None, bool]:
    """Use a signed contribution only from the cutoff-selected ad/scope limit record."""
    if limit is None or not limit.reason:
        return contract, None, None, False
    reason = limit.reason
    pattern = r"contribution(?: is)?\s+\$\s*(-?\d+(?:\.\d{1,2})?)\s+per\s+qualifying\s+(unit|order|purchase|checkout|customer|person|household)"
    match = re.search(pattern, reason, re.I)
    if not match:
        return contract, None, None, False
    amount = Decimal(match.group(1))
    unit_text = f"qualifying {match.group(2).lower()}"
    evidence = RuleEvidence(
        f"ad_limit.{limit.limit_id}.contribution",
        f"ad_limits.sqlite#{limit.limit_id}",
        SourceType.EVIDENCE_RECORD,
        "as_of_selected",
        reason,
    )
    existing = [x for x in contract.economics.signed_contributions if x.ad_id == limit.ad_id]
    conflict = any(x.amount_per_outcome_usd != amount for x in existing)
    if not existing:
        signed = SignedContribution(limit.ad_id, amount, unit_text, evidence)
        econ = replace(contract.economics, signed_contributions=contract.economics.signed_contributions + (signed,))
        contract = replace(contract, economics=econ)
    return contract, amount, evidence, conflict


def _view_for_candidate(dataset: Dataset, scope_row, delivery, secondary_metric: str) -> Dataset:
    tables = dict(dataset.tables)
    tables["case_scopes"] = (scope_row,)
    evidence = replace(
        dataset.evidence,
        deliveries=(delivery,),
        outcome_reports=tuple(x for x in dataset.evidence.outcome_reports if x.delivery_id == delivery.delivery_id),
        secondary_reports=tuple(
            x for x in dataset.evidence.secondary_reports
            if x.delivery_id == delivery.delivery_id and x.metric == secondary_metric
        ),
        ad_limits=tuple(
            x for x in dataset.evidence.ad_limits
            if x.scope_id == delivery.scope_id and x.ad_id == delivery.ad_id
        ),
    )
    return replace(dataset, tables=MappingProxyType(tables), evidence=evidence)


def _block_quote(contract: DecisionContract, request: CampaignRequest, limit) -> Decimal | None:
    if not (contract.allocation.complete_block.value or contract.allocation.no_partial_allocation.value):
        return None
    if limit and limit.max_spend_usd is not None and limit.reason and re.search(
        r"signed indivisible booking|full \$\d+(?:\.\d{1,2})? booking|full block price", limit.reason, re.I
    ):
        return limit.max_spend_usd
    match = re.search(r"\$\s*(\d+(?:\.\d{1,2})?)\s+block\b", request.question, re.I)
    return Decimal(match.group(1)) if match else None


def _candidate_result_status(result: CaseAssessment, contract: DecisionContract, limit, request: CampaignRequest) -> tuple[CandidateStatus, tuple[str, ...]]:
    primary, secondary = result.primary, result.secondary
    if primary.readiness is Readiness.MISSING_ECONOMIC_INPUT:
        return CandidateStatus.MISSING_ECONOMICS, (primary.explanation,) + primary.missing_inputs
    if primary.status is ResultStatus.PENDING or secondary.status is ResultStatus.PENDING:
        return CandidateStatus.PENDING_EVIDENCE, (primary.explanation if primary.status is ResultStatus.PENDING else secondary.explanation,)
    if primary.status is ResultStatus.AMBIGUOUS or secondary.status is ResultStatus.AMBIGUOUS:
        return CandidateStatus.AMBIGUOUS_EVIDENCE, (primary.explanation if primary.status is ResultStatus.AMBIGUOUS else secondary.explanation,)
    if primary.status is ResultStatus.UNAVAILABLE:
        return CandidateStatus.PENDING_EVIDENCE, (primary.explanation,) + primary.missing_inputs
    if secondary.status is ResultStatus.UNAVAILABLE:
        return CandidateStatus.PENDING_EVIDENCE, (secondary.explanation,) + secondary.missing_inputs
    if secondary.status is ResultStatus.FAIL:
        return CandidateStatus.FAILED_CONSTRAINT, ("Secondary metric fails its request threshold",)
    for constraint in result.additional_constraints:
        if constraint.category in ("minimum_confirmed_outcomes", "maximum_bookings", "complete_block", "no_partial_allocation"):
            continue  # evaluated with candidate counts/plan in this stage
        if constraint.status is ResultStatus.FAIL:
            return CandidateStatus.FAILED_CONSTRAINT, (constraint.explanation,)
        if constraint.status in (ResultStatus.PENDING, ResultStatus.UNAVAILABLE, ResultStatus.AMBIGUOUS):
            return CandidateStatus.PENDING_EVIDENCE, (constraint.explanation,) + constraint.missing_inputs
    if contract.objective.value.value == "net_value" and primary.calculated_value is None:
        return CandidateStatus.MISSING_ECONOMICS, ("No complete per-ad economic calculation",)
    if (contract.allocation.complete_block.value or contract.allocation.no_partial_allocation.value) and _block_quote(contract, request, limit) is None:
        return CandidateStatus.PENDING_EVIDENCE, ("Indivisible allocation is required but its signed block price is unavailable",)
    special = (
        contract.allocation.complete_block.value
        or contract.allocation.no_partial_allocation.value
        or contract.allocation.maximum_bookings.value is not None
    )
    return CandidateStatus.ALLOCATION_TIME if special else CandidateStatus.VALID, ()


def _zero_tolerance_result(
    request: CampaignRequest,
    hard_constraint: HardConstraint,
    delivery: Delivery,
    dataset: Dataset,
) -> ConstraintResult:
    """Map only the explicit live-mode misroute rule to its matching report metric."""
    excerpt = hard_constraint.evidence.excerpt.casefold()
    if hard_constraint.kind != "zero_tolerance" or "live-mode misroutes" not in excerpt:
        return ConstraintResult(
            hard_constraint.evidence.rule_id, hard_constraint.kind, hard_constraint.kind,
            "==", 0, None, ResultStatus.UNAVAILABLE, (hard_constraint.evidence.source_ref,),
            ("typed evidence metric mapping",),
            "No evidence metric mapping is supported for this zero-tolerance rule",
            request.as_of.isoformat(),
        )
    metric = "live_mode_misrouting_rate"
    resolution = resolve_secondary_report(dataset.evidence.secondary_reports, delivery.delivery_id, metric, request.as_of)
    refs = tuple(f"secondary:{x}" for x in (resolution.source_ids or resolution.candidate_source_ids)) + (hard_constraint.evidence.source_ref,)
    refs += tuple(f"rejected:{x.source_id}:{x.reason}" for x in resolution.rejected)
    if resolution.status is EvidenceStatus.AMBIGUOUS:
        status, actual, missing = ResultStatus.AMBIGUOUS, None, ()
        explanation = resolution.ambiguity or "Conflicting live-mode misroute reports"
    elif resolution.status is EvidenceStatus.PENDING:
        status, actual, missing = ResultStatus.PENDING, None, ()
        explanation = "Live-mode misroute measurement is pending at the request cutoff"
    elif resolution.status is EvidenceStatus.UNAVAILABLE:
        status, actual, missing = ResultStatus.UNAVAILABLE, None, ("cutoff-valid live_mode_misrouting_rate",)
        explanation = "No cutoff-valid live-mode misroute measurement is available"
    else:
        report = resolution.records[0]
        if report.numerator is None or report.denominator is None or report.denominator <= 0:
            status, actual, missing = ResultStatus.UNAVAILABLE, None, ("positive-denominator misroute count",)
            explanation = "Live-mode misroute count has no valid denominator"
        else:
            actual = Decimal(report.numerator)
            status = ResultStatus.PASS if report.numerator == 0 else ResultStatus.FAIL
            missing = ()
            explanation = "Applied the explicit zero live-mode misroutes gate to the cutoff-selected live_mode_misrouting_rate report"
    record = resolution.records[0] if len(resolution.records) == 1 else None
    return ConstraintResult(
        hard_constraint.evidence.rule_id, hard_constraint.kind, metric, "==", 0, actual,
        status, refs, missing, explanation, request.as_of.isoformat(),
        record.numerator if record else None, record.denominator if record else None,
        record.window_days if record else None,
    )


def generate_candidates(
    requests: Iterable[CampaignRequest],
    contracts: Iterable[DecisionContract],
    dataset: Dataset,
) -> tuple[AllocationCandidate, ...]:
    """Enumerate request-linked scope × ad × individual historical-delivery candidates."""
    contract_map = {c.case_id: c for c in contracts}
    candidates: list[AllocationCandidate] = []
    for request in requests:
        contract = contract_map[request.case_id]
        linked_scopes = sorted(
            (r for r in dataset.tables["case_scopes"] if r["case_id"] == request.case_id),
            key=lambda r: str(r["scope_id"]),
        )
        campaign_ads = sorted(
            (r for r in dataset.tables["ads"] if r["campaign_id"] == request.campaign_id),
            key=lambda r: str(r["ad_id"]),
        )
        for scope in linked_scopes:
            for ad in campaign_ads:
                ad_id, scope_id = str(ad["ad_id"]), str(scope["scope_id"])
                candidate_id = f"{request.case_id}:{ad_id}:{scope_id}"
                refs = [f"request:{request.case_id}", f"contract:{request.case_id}", f"scope:{scope_id}", f"ad:{ad_id}"]
                scope_cap = _money(scope["max_spend_usd"])
                eligible = int(scope["eligible"] or 0) == 1
                visible = []
                excluded = []
                for delivery in dataset.evidence.deliveries:
                    if delivery.scope_id != scope_id or delivery.ad_id != ad_id:
                        continue
                    resolution = resolve_delivery((delivery,), delivery.delivery_id, request.as_of)
                    excluded.extend(f"{x.source_id}: {x.reason}" for x in resolution.rejected)
                    visible.extend(resolution.records)
                refs.extend(f"delivery:{d.delivery_id}" for d in visible)
                base = dict(
                    candidate_id=candidate_id,
                    case_id=request.case_id,
                    campaign_id=request.campaign_id,
                    ad_id=ad_id,
                    scope_id=scope_id,
                    country=str(scope["country"] or "") or None,
                    region=str(scope["region"] or "") or None,
                    audience=str(scope["audience"] or "") or None,
                    platform=str(scope["platform"] or "") or None,
                    channel=str(scope["channel"] or "") or None,
                    eligible=eligible,
                    historical_delivery_ids=tuple(d.delivery_id for d in visible),
                    historical_spend_usd=None,
                    confirmed_outcomes=None,
                    expected_outcomes_per_usd=None,
                    historical_cost_per_outcome_usd=None,
                    contribution_per_outcome_usd=None,
                    incentive_per_outcome_usd=request.incentive_cost_usd,
                    maximum_spend_usd=scope_cap,
                    scope_maximum_spend_usd=scope_cap,
                    remaining_outcome_capacity=None,
                    required_block_usd=None,
                    primary_result=None,
                    secondary_result=None,
                    additional_constraints=(),
                    allocation_restrictions=contract.allocation,
                    status=CandidateStatus.REJECTED,
                    rejection_reasons=(),
                    evidence_references=tuple(refs),
                    cutoff=request.as_of.isoformat(),
                )
                if not eligible:
                    candidates.append(AllocationCandidate(**{**base, "rejection_reasons": ("Request-linked scope is marked ineligible",)}))
                    continue
                if not visible:
                    candidates.append(AllocationCandidate(**{**base, "status": CandidateStatus.NO_HISTORICAL_EVIDENCE, "rejection_reasons": ("No cutoff-visible historical delivery for this ad/scope",)}))
                    continue
                # Assess each historical delivery independently. Repeated deliveries
                # are alternatives, not an aggregate: without cohort-disjointness proof
                # they must never be summed into one historical rate.
                for delivery in visible:
                    candidate_id = f"{request.case_id}:{ad_id}:{scope_id}:{delivery.delivery_id}"
                    base["candidate_id"] = candidate_id
                    base["historical_delivery_ids"] = (delivery.delivery_id,)
                    refs = [
                        f"request:{request.case_id}",
                        f"contract:{request.case_id}",
                        f"scope:{scope_id}",
                        f"ad:{ad_id}",
                        f"delivery:{delivery.delivery_id}",
                    ]
                    base["evidence_references"] = tuple(refs)
                    out = resolve_outcome_report(dataset.evidence.outcome_reports, delivery.delivery_id, request.success_event, request.as_of)
                    secondary = resolve_secondary_report(dataset.evidence.secondary_reports, delivery.delivery_id, request.secondary_metric, request.as_of)
                    limit_resolution = resolve_ad_limit(dataset.evidence.ad_limits, scope_id, ad_id, request.as_of)
                    limit = limit_resolution.records[0] if limit_resolution.status is EvidenceStatus.CONFIRMED and len(limit_resolution.records) == 1 else None
                    refs.extend(f"outcome:{x}" for x in out.source_ids or out.candidate_source_ids)
                    refs.extend(f"secondary:{x}" for x in secondary.source_ids or secondary.candidate_source_ids)
                    refs.extend(f"ad_limit:{x}" for x in limit_resolution.source_ids or limit_resolution.candidate_source_ids)
                    refs.extend(f"rejected:{x}" for x in excluded)
                    refs.extend(f"rejected:{x.source_id}:{x.reason}" for x in out.rejected + secondary.rejected + limit_resolution.rejected)

                    candidate_contract, contribution, contribution_evidence, conflict = _candidate_contract(contract, limit)
                    if contribution_evidence:
                        refs.append(contribution_evidence.source_ref)
                    if conflict:
                        candidates.append(AllocationCandidate(**{**base, "historical_spend_usd": delivery.spend_usd, "status": CandidateStatus.AMBIGUOUS_EVIDENCE, "rejection_reasons": ("Request and current signed ad-limit contributions conflict",), "evidence_references": tuple(refs)}))
                        continue

                    view = _view_for_candidate(dataset, scope, delivery, request.secondary_metric)
                    assessment = evaluate_case(request, candidate_contract, view)
                    additions = list(assessment.additional_constraints)
                    for index, gate in enumerate(candidate_contract.hard_constraints):
                        if gate.kind == "zero_tolerance":
                            additions[index] = _zero_tolerance_result(request, gate, delivery, dataset)
                    assessment = replace(assessment, additional_constraints=tuple(additions))
                    status, reasons = _candidate_result_status(assessment, candidate_contract, limit, request)
                    outcome_report = out.records[0] if len(out.records) == 1 and out.status in (EvidenceStatus.CONFIRMED, EvidenceStatus.MEASURED_ZERO) else None
                    outcomes = outcome_report.count if outcome_report else None
                    spend = delivery.spend_usd
                    if spend is None or spend <= 0:
                        status, reasons = CandidateStatus.REJECTED, reasons + ("Historical delivery spend is missing or zero",)
                    rate = Decimal(outcomes) / spend if outcomes is not None and outcomes > 0 and spend is not None and spend > 0 else None
                    if outcomes == 0 and status in (CandidateStatus.VALID, CandidateStatus.ALLOCATION_TIME):
                        status, reasons = CandidateStatus.FAILED_CONSTRAINT, reasons + ("Confirmed outcomes are zero; forecast rate is undefined",)

                    ad_cap = limit.max_spend_usd if limit else None
                    caps = [x for x in (scope_cap, ad_cap) if x is not None]
                    maximum = min(caps) if caps else None
                    if limit_resolution.status is EvidenceStatus.AMBIGUOUS:
                        status, reasons = CandidateStatus.AMBIGUOUS_EVIDENCE, reasons + (limit_resolution.ambiguity or "Conflicting effective spend limits",)
                    if maximum is None and status in (CandidateStatus.VALID, CandidateStatus.ALLOCATION_TIME):
                        status, reasons = CandidateStatus.PENDING_EVIDENCE, reasons + ("No effective scope/ad spend limit is established",)
                    elif maximum is not None and maximum <= 0:
                        status, reasons = CandidateStatus.FAILED_CONSTRAINT, reasons + ("Effective candidate spend limit is zero",)

                    block = _block_quote(candidate_contract, request, limit)
                    if (candidate_contract.allocation.complete_block.value or candidate_contract.allocation.no_partial_allocation.value) and block is None:
                        status, reasons = CandidateStatus.PENDING_EVIDENCE, reasons + ("No signed complete-block quote is available",)

                    if outcomes is not None:
                        for gate in candidate_contract.hard_constraints:
                            if gate.kind == "minimum_confirmed_outcomes" and outcomes < int(gate.value):
                                status, reasons = CandidateStatus.FAILED_CONSTRAINT, reasons + (f"{outcomes} confirmed outcomes are below minimum {gate.value}",)
                    if candidate_contract.objective.value.value == "net_value":
                        explicit_incentive_unit = bool(re.search(r"per[- ](?:order|unit|outcome|qualifying) incentive", request.question, re.I))
                        if contribution is None or request.incentive_cost_usd is None or not explicit_incentive_unit:
                            status, reasons = CandidateStatus.MISSING_ECONOMICS, reasons + ("Per-ad contribution and per-outcome incentive basis must both be explicit",)
                    if candidate_contract.allocation.positive_net_value_only.value and contribution is not None and request.incentive_cost_usd is not None and rate:
                        if (contribution - request.incentive_cost_usd) * rate - Decimal(1) <= 0:
                            status, reasons = CandidateStatus.FAILED_CONSTRAINT, reasons + ("Projected net value per dollar is not positive",)

                    if status is CandidateStatus.VALID and (
                        candidate_contract.allocation.complete_block.value
                        or candidate_contract.allocation.no_partial_allocation.value
                        or candidate_contract.allocation.maximum_bookings.value is not None
                    ):
                        status = CandidateStatus.ALLOCATION_TIME
                    cost = Decimal(spend) / Decimal(outcomes) if spend is not None and spend > 0 and outcomes is not None and outcomes > 0 else None
                    candidates.append(AllocationCandidate(
                        candidate_id, request.case_id, request.campaign_id, ad_id, scope_id,
                        base["country"], base["region"], base["audience"], base["platform"], base["channel"], True,
                        (delivery.delivery_id,), spend, outcomes, rate, cost, contribution, request.incentive_cost_usd,
                        maximum, scope_cap, limit.remaining_capacity if limit else None, block,
                        assessment.primary, assessment.secondary, assessment.additional_constraints, candidate_contract.allocation, status,
                        tuple(dict.fromkeys(reasons)), tuple(dict.fromkeys(refs)), request.as_of.isoformat(),
                    ))
    return tuple(candidates)


def _project(candidate: AllocationCandidate, spend: Decimal) -> tuple[Decimal, Decimal | None]:
    rate = candidate.expected_outcomes_per_usd
    if rate is None:
        return Decimal(0), None
    outcomes = rate * spend
    net = None
    if candidate.contribution_per_outcome_usd is not None and candidate.incentive_per_outcome_usd is not None:
        net = (candidate.contribution_per_outcome_usd - candidate.incentive_per_outcome_usd) * outcomes - spend
    return outcomes, net


def _objective_score(request: CampaignRequest, candidate: AllocationCandidate) -> tuple:
    rate = candidate.expected_outcomes_per_usd or Decimal(0)
    if request.objective == "cost_per_outcome":
        return (candidate.historical_cost_per_outcome_usd or Decimal("Infinity"), -rate, candidate.candidate_id)
    if request.objective == "max_confirmed_outcomes":
        return (-rate, candidate.candidate_id)
    if candidate.contribution_per_outcome_usd is None or candidate.incentive_per_outcome_usd is None:
        return (Decimal("Infinity"), candidate.candidate_id)
    net_per_dollar = (candidate.contribution_per_outcome_usd - candidate.incentive_per_outcome_usd) * rate - Decimal(1)
    return (-net_per_dollar, candidate.candidate_id)


def audit_decision(
    request: CampaignRequest,
    contract: DecisionContract,
    candidates: Iterable[AllocationCandidate],
    decision: AllocationDecision,
    dataset: Dataset | None = None,
) -> AuditResult:
    by_id = {c.candidate_id: c for c in candidates if c.case_id == request.case_id}
    checks, violations, unresolved = [], [], []
    spend = sum((x.spend_usd for x in decision.items), Decimal(0))
    unallocated = request.budget_usd - spend
    objective_value = None
    if decision.case_id != request.case_id:
        violations.append("decision case ID does not match request")
    if any(x.spend_usd < 0 for x in decision.items):
        violations.append("negative allocation")
    if spend > request.budget_usd:
        violations.append("allocation exceeds request budget")
    if spend + unallocated != request.budget_usd:
        violations.append("budget conservation failed")
    checks.append("request budget conservation")

    scope_totals: dict[str, Decimal] = {}
    used_candidates = []
    for item in decision.items:
        candidate = by_id.get(item.candidate_id)
        if candidate is None:
            violations.append(f"{item.candidate_id}: candidate not present in audited set")
            continue
        used_candidates.append(candidate)
        if (item.case_id, item.ad_id, item.scope_id) != (request.case_id, candidate.ad_id, candidate.scope_id):
            violations.append(f"{item.candidate_id}: case/ad/scope mismatch")
        if not candidate.eligible:
            violations.append(f"{item.candidate_id}: ineligible scope")
        if candidate.status not in (CandidateStatus.VALID, CandidateStatus.ALLOCATION_TIME):
            violations.append(f"{item.candidate_id}: candidate status {candidate.status.value} is not allocatable")
        if candidate.maximum_spend_usd is None:
            unresolved.append(f"{item.candidate_id}: no effective spending cap")
        elif item.spend_usd > candidate.maximum_spend_usd:
            violations.append(f"{item.candidate_id}: ad/scope spend cap exceeded")
        scope_totals[item.scope_id] = scope_totals.get(item.scope_id, Decimal(0)) + item.spend_usd
        if candidate.secondary_result is None or candidate.secondary_result.status is not ResultStatus.PASS:
            unresolved.append(f"{item.candidate_id}: secondary constraint is not passing")
        if dataset is not None:
            # Independently resolve the selected delivery and recompute both metrics.
            # Candidate-stored metric values are never the auditor's evidence source.
            scope = next((r for r in dataset.tables["case_scopes"] if str(r["scope_id"]) == candidate.scope_id and r["case_id"] == request.case_id), None)
            ad_row = next((r for r in dataset.tables["ads"] if str(r["ad_id"]) == candidate.ad_id), None)
            deliveries = [d for d in dataset.evidence.deliveries if d.delivery_id in candidate.historical_delivery_ids]
            if scope is None or len(deliveries) != 1:
                unresolved.append(f"{item.candidate_id}: selected scope/delivery cannot be independently resolved")
            else:
                if ad_row is None or str(ad_row["campaign_id"]) != request.campaign_id:
                    violations.append(f"{item.candidate_id}: ad does not belong to the requested campaign")
                if int(scope["eligible"] or 0) != 1:
                    violations.append(f"{item.candidate_id}: source scope is ineligible")
                if candidate.scope_maximum_spend_usd != _money(scope["max_spend_usd"]):
                    violations.append(f"{item.candidate_id}: scope spending cap differs from source scope")
                delivery = deliveries[0]
                dres = resolve_delivery((delivery,), delivery.delivery_id, request.as_of)
                ores = resolve_outcome_report(dataset.evidence.outcome_reports, delivery.delivery_id, request.success_event, request.as_of)
                sres = resolve_secondary_report(dataset.evidence.secondary_reports, delivery.delivery_id, request.secondary_metric, request.as_of)
                limit_res = resolve_ad_limit(dataset.evidence.ad_limits, candidate.scope_id, candidate.ad_id, request.as_of)
                limit = limit_res.records[0] if limit_res.status is EvidenceStatus.CONFIRMED and len(limit_res.records) == 1 else None
                audit_contract, _, _, conflict = _candidate_contract(contract, limit)
                for gate_index, gate in enumerate(audit_contract.hard_constraints):
                    if gate.kind != "zero_tolerance":
                        continue
                    fresh_gate = _zero_tolerance_result(request, gate, delivery, dataset)
                    stored_gate = candidate.additional_constraints[gate_index] if gate_index < len(candidate.additional_constraints) else None
                    if stored_gate is None or (stored_gate.status, stored_gate.actual_value, stored_gate.evidence_references) != (fresh_gate.status, fresh_gate.actual_value, fresh_gate.evidence_references):
                        violations.append(f"{item.candidate_id}: zero-tolerance result differs from independent evidence resolution")
                    if fresh_gate.status is ResultStatus.FAIL:
                        violations.append(f"{item.candidate_id}: zero-tolerance hard gate failed")
                    elif fresh_gate.status is not ResultStatus.PASS:
                        unresolved.append(f"{item.candidate_id}: zero-tolerance evidence is {fresh_gate.status.value}")
                if not dres.records or ores.status not in (EvidenceStatus.CONFIRMED, EvidenceStatus.MEASURED_ZERO):
                    unresolved.append(f"{item.candidate_id}: cutoff-valid delivery/outcome evidence is unavailable")
                # A zero numerator with a positive denominator is an authoritative
                # measured zero, not missing evidence. It still must pass the request's
                # operator/threshold when reevaluated below.
                if sres.status not in (EvidenceStatus.CONFIRMED, EvidenceStatus.MEASURED_ZERO):
                    unresolved.append(f"{item.candidate_id}: cutoff-valid secondary evidence is unavailable")
                # The request-linked scope cap is independently validated at candidate
                # creation. An ad-specific limit is an additional cap when present;
                # absence does not erase a confirmed scope cap.
                if limit_res.status is EvidenceStatus.AMBIGUOUS:
                    unresolved.append(f"{item.candidate_id}: ad-specific spending limit is ambiguous")
                if conflict:
                    violations.append(f"{item.candidate_id}: conflicting signed economic evidence")
                if dres.records and ores.status in (EvidenceStatus.CONFIRMED, EvidenceStatus.MEASURED_ZERO) and sres.status in (EvidenceStatus.CONFIRMED, EvidenceStatus.MEASURED_ZERO):
                    view = _view_for_candidate(dataset, scope, delivery, request.secondary_metric)
                    recomputed = evaluate_case(request, audit_contract, view)
                    if candidate.primary_result is None or recomputed.primary.status != candidate.primary_result.status:
                        violations.append(f"{item.candidate_id}: primary evidence status differs from independent recomputation")
                    if candidate.primary_result and (recomputed.primary.calculated_value != candidate.primary_result.calculated_value or recomputed.primary.denominator != candidate.primary_result.denominator):
                        violations.append(f"{item.candidate_id}: primary metric differs from independent recomputation")
                    if candidate.secondary_result and (recomputed.secondary.status != candidate.secondary_result.status or recomputed.secondary.actual_value != candidate.secondary_result.actual_value):
                        violations.append(f"{item.candidate_id}: secondary constraint differs from independent recomputation")
                    outcome_count = sum((r.count or 0) for r in ores.records)
                    if delivery.spend_usd is None or delivery.spend_usd <= 0:
                        unresolved.append(f"{item.candidate_id}: historical delivery spend is unavailable")
                    else:
                        source_rate = Decimal(outcome_count) / delivery.spend_usd if outcome_count > 0 else None
                        if candidate.historical_spend_usd != delivery.spend_usd or candidate.confirmed_outcomes != outcome_count:
                            violations.append(f"{item.candidate_id}: historical spend/outcome count differs from source evidence")
                        if candidate.expected_outcomes_per_usd != source_rate:
                            violations.append(f"{item.candidate_id}: forecast rate differs from independently recomputed historical rate")
                        if source_rate is not None and item.forecast_outcomes != source_rate * item.spend_usd:
                            violations.append(f"{item.candidate_id}: forecast does not apply the declared linear-rate assumption")
                    if candidate.contribution_per_outcome_usd != _candidate_contract(contract, limit)[1]:
                        violations.append(f"{item.candidate_id}: per-ad contribution differs from cutoff-selected signed evidence")
                    if candidate.incentive_per_outcome_usd != request.incentive_cost_usd:
                        violations.append(f"{item.candidate_id}: incentive differs from the structured request value")
                if limit and item.spend_usd > limit.max_spend_usd:
                    violations.append(f"{item.candidate_id}: allocation exceeds independently resolved ad cap")
        if candidate.expected_outcomes_per_usd is None:
            unresolved.append(f"{item.candidate_id}: no forecast rate")
        else:
            expected = item.spend_usd * candidate.expected_outcomes_per_usd
            if item.forecast_outcomes != expected:
                violations.append(f"{item.candidate_id}: forecast outcome arithmetic mismatch")
        if candidate.required_block_usd is not None and item.spend_usd != candidate.required_block_usd:
            violations.append(f"{item.candidate_id}: indivisible block amount mismatch")
        if contract.allocation.complete_block.value and candidate.required_block_usd is None:
            unresolved.append(f"{item.candidate_id}: required complete-block quote missing")
        if contract.allocation.no_partial_allocation.value and candidate.required_block_usd is None:
            unresolved.append(f"{item.candidate_id}: no-partial rule lacks a block amount")
        if candidate.remaining_outcome_capacity is not None and item.forecast_outcomes > Decimal(candidate.remaining_outcome_capacity):
            violations.append(f"{item.candidate_id}: projected outcomes exceed remaining capacity")
        if candidate.confirmed_outcomes is not None:
            for gate in contract.hard_constraints:
                if gate.kind == "minimum_confirmed_outcomes" and candidate.confirmed_outcomes < int(gate.value):
                    violations.append(f"{item.candidate_id}: confirmed outcomes below minimum {gate.value}")
        if item.forecast_net_value_usd is not None and item.forecast_net_value_usd <= 0 and contract.allocation.positive_net_value_only.value:
            violations.append(f"{item.candidate_id}: positive net-value gate failed")
        if request.objective == "net_value":
            if candidate.contribution_per_outcome_usd is None or candidate.incentive_per_outcome_usd is None:
                unresolved.append(f"{item.candidate_id}: net-value economics are incomplete")
            elif candidate.expected_outcomes_per_usd is not None:
                expected_net = (candidate.contribution_per_outcome_usd - candidate.incentive_per_outcome_usd) * item.forecast_outcomes - item.spend_usd
                if item.forecast_net_value_usd != expected_net:
                    violations.append(f"{item.candidate_id}: net-value forecast arithmetic mismatch")
    if len(decision.items) > 1:
        # Pooling is unsupported unless separate, demonstrably disjoint scopes are documented.
        unresolved.append("multiple candidate allocations require disjoint cohort proof")
    if contract.allocation.maximum_bookings.value is not None and len(decision.items) > int(contract.allocation.maximum_bookings.value):
        violations.append("maximum booking count exceeded")
    for scope_id, amount in scope_totals.items():
        candidates_for_scope = [c for c in used_candidates if c.scope_id == scope_id]
        caps = [c.scope_maximum_spend_usd for c in candidates_for_scope if c.scope_maximum_spend_usd is not None]
        if caps and amount > min(caps):
            violations.append(f"{scope_id}: shared scope cap exceeded")
    if dataset is None and any(h.kind == "zero_tolerance" for h in contract.hard_constraints) and decision.items:
        unresolved.append("zero-tolerance evidence cannot be independently re-resolved without the dataset")

    checks.extend(("candidate eligibility and compatibility", "effective ad/scope limits", "secondary constraints", "allocation restrictions", "as-of evidence cutoffs"))
    if request.objective == "cost_per_outcome" and decision.items:
        total_outcomes = sum((x.forecast_outcomes for x in decision.items), Decimal(0))
        objective_value = spend / total_outcomes if total_outcomes else None
    elif request.objective == "max_confirmed_outcomes" and decision.items:
        objective_value = sum((x.forecast_outcomes for x in decision.items), Decimal(0))
    elif request.objective == "net_value" and decision.items:
        objective_value = sum((x.forecast_net_value_usd or Decimal(0) for x in decision.items), Decimal(0))
    if decision.objective_value != objective_value:
        violations.append("primary objective value does not match independent recomputation")
    if violations:
        status = AuditStatus.FAIL
    elif unresolved:
        status = AuditStatus.PENDING
    elif not decision.items:
        candidate_states = {c.status for c in by_id.values()}
        evaluated = [c for c in by_id.values() if c.eligible and c.historical_delivery_ids]
        verified_no_feasible = bool(evaluated) and all(c.status is CandidateStatus.FAILED_CONSTRAINT for c in evaluated)
        if verified_no_feasible:
            checks.append("complete evidenced candidate set fails applicable feasibility gates")
            status = AuditStatus.PASS
        elif CandidateStatus.AMBIGUOUS_EVIDENCE in candidate_states:
            status = AuditStatus.AMBIGUOUS
        elif CandidateStatus.PENDING_EVIDENCE in candidate_states:
            status = AuditStatus.PENDING
        else:
            status = AuditStatus.UNAVAILABLE
    else:
        status = AuditStatus.PASS
    return AuditResult(status, tuple(checks), tuple(dict.fromkeys(violations)), tuple(dict.fromkeys(unresolved)), spend, unallocated, objective_value)


def optimize_case(
    request: CampaignRequest,
    contract: DecisionContract,
    candidates: Iterable[AllocationCandidate],
    dataset: Dataset | None = None,
) -> AllocationDecision:
    """Deterministic one-placement optimizer; it will not pool unproven overlapping cohorts."""
    case_candidates = tuple(c for c in candidates if c.case_id == request.case_id)
    usable = [c for c in case_candidates if c.status in (CandidateStatus.VALID, CandidateStatus.ALLOCATION_TIME)]
    viable = []
    for candidate in usable:
        if candidate.maximum_spend_usd is None or candidate.expected_outcomes_per_usd is None:
            continue
        spend_cap = min(request.budget_usd, candidate.maximum_spend_usd)
        if candidate.remaining_outcome_capacity is not None:
            spend_cap = min(spend_cap, Decimal(candidate.remaining_outcome_capacity) / candidate.expected_outcomes_per_usd)
        block = candidate.required_block_usd
        if block is not None:
            if block > request.budget_usd or block > candidate.maximum_spend_usd:
                continue
            if candidate.remaining_outcome_capacity is not None and candidate.expected_outcomes_per_usd * block > Decimal(candidate.remaining_outcome_capacity):
                continue
            spend_cap = block
        elif contract.allocation.complete_block.value or contract.allocation.no_partial_allocation.value:
            continue
        if spend_cap <= 0:
            continue
        if request.objective == "net_value":
            if candidate.contribution_per_outcome_usd is None or candidate.incentive_per_outcome_usd is None:
                continue
            # The unspent option has value zero; do not select a negative-margin candidate.
            if (candidate.contribution_per_outcome_usd - candidate.incentive_per_outcome_usd) * candidate.expected_outcomes_per_usd <= Decimal(1):
                continue
        outcomes, net = _project(candidate, spend_cap)
        if contract.allocation.positive_net_value_only.value and (net is None or net <= 0):
            continue
        viable.append((candidate, spend_cap, outcomes, net))

    if not viable:
        evaluated = [c for c in case_candidates if c.eligible and c.historical_delivery_ids]
        no_feasible = bool(evaluated) and all(c.status is CandidateStatus.FAILED_CONSTRAINT for c in evaluated)
        decision = AllocationDecision(
            request.case_id, request.objective, DecisionStatus.VERIFIED_NO_FEASIBLE if no_feasible else DecisionStatus.BLOCKED, request.budget_usd,
            Decimal(0), request.budget_usd, (), None,
            "No candidate has complete evidence, passing constraints, and supported economics/capacity.",
            AuditResult(AuditStatus.UNAVAILABLE, (), (), ("no safe candidate",), Decimal(0), request.budget_usd, None),
        )
        audit = audit_decision(request, contract, case_candidates, decision, dataset)
        return replace(decision, audit=audit)

    if request.objective == "cost_per_outcome":
        viable.sort(key=lambda x: (x[0].historical_cost_per_outcome_usd or Decimal("Infinity"), -x[2], x[0].candidate_id))
    elif request.objective == "max_confirmed_outcomes":
        viable.sort(key=lambda x: (-x[2], x[0].candidate_id))
    else:
        viable.sort(key=lambda x: (-(x[3] or Decimal(0)), x[0].candidate_id))
    candidate, spend, outcomes, net = viable[0]
    forecast_text = "Forecast: linear scaling of this cutoff-valid historical delivery rate; outcomes are not confirmed."
    item = AllocationItem(candidate.candidate_id, request.case_id, candidate.ad_id, candidate.scope_id, spend, outcomes, net, forecast_text)
    if request.objective == "cost_per_outcome":
        value = spend / outcomes if outcomes else None
    elif request.objective == "max_confirmed_outcomes":
        value = outcomes
    else:
        value = net
    status = DecisionStatus.ALLOCATED if spend == request.budget_usd else DecisionStatus.PARTIAL
    reason = (
        "Selected the deterministic best feasible single candidate by "
        + ("historical cost/outcome (then forecast volume)" if request.objective == "cost_per_outcome"
           else "forecast outcomes per dollar" if request.objective == "max_confirmed_outcomes"
           else "forecast net value per dollar")
        + "; one candidate is used because cross-candidate cohort disjointness is unproven."
    )
    decision = AllocationDecision(request.case_id, request.objective, status, request.budget_usd, spend, request.budget_usd-spend, (item,), value, reason, AuditResult(AuditStatus.PENDING, (), (), (), spend, request.budget_usd-spend, value))
    audit = audit_decision(request, contract, case_candidates, decision, dataset)
    return replace(decision, audit=audit)


def optimize_dataset(
    requests: Iterable[CampaignRequest],
    contracts: Iterable[DecisionContract],
    candidates: Iterable[AllocationCandidate],
    dataset: Dataset | None = None,
) -> tuple[AllocationDecision, ...]:
    contract_map = {c.case_id: c for c in contracts}
    candidates = tuple(candidates)
    return tuple(optimize_case(r, contract_map[r.case_id], candidates, dataset) for r in requests)
