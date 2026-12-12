"""Cutoff-aware primary metric and constraint evaluation; no allocation logic."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from enum import Enum
from typing import Iterable

from .contracts import ComparisonOperator, DecisionContract, PrimaryObjective
from .domain import CampaignRequest, Dataset
from .temporal import (EvidenceStatus, resolve_delivery, resolve_outcome_report,
                       resolve_secondary_report)


class ResultStatus(str, Enum):
    PASS = "pass"; FAIL = "fail"; PENDING = "pending"; UNAVAILABLE = "unavailable"
    AMBIGUOUS = "ambiguous"; NOT_APPLICABLE = "not_applicable"

class Readiness(str, Enum):
    READY = "ready"; PARTIALLY_READY = "partially_ready"; PENDING_EVIDENCE = "pending_evidence"
    MISSING_ECONOMIC_INPUT = "missing_economic_input"; AMBIGUOUS_DEFINITION = "ambiguous_definition"
    UNSUPPORTED_CALCULATION = "unsupported_calculation"


@dataclass(frozen=True, slots=True)
class MetricResult:
    case_id: str
    objective: str
    metric_name: str
    numerator: Decimal | int | None
    denominator: Decimal | int | None
    unit: str | None
    calculated_value: Decimal | None
    currency: str | None
    status: ResultStatus
    readiness: Readiness
    evidence_references: tuple[str, ...]
    explanation: str
    missing_inputs: tuple[str, ...] = ()
    ambiguity_reasons: tuple[str, ...] = ()
    cutoff: str = ""
    formula: str = ""
    excluded_records: tuple[str, ...] = ()
    measurement_definitions: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class ConstraintResult:
    constraint_id: str
    category: str
    metric: str
    operator: str | None
    threshold: Decimal | int | str | None
    actual_value: Decimal | None
    status: ResultStatus
    evidence_references: tuple[str, ...]
    missing_inputs: tuple[str, ...]
    explanation: str
    cutoff: str
    numerator: int | None = None
    denominator: int | None = None
    window_days: int | None = None


@dataclass(frozen=True, slots=True)
class CaseAssessment:
    case_id: str
    primary: MetricResult
    secondary: ConstraintResult
    additional_constraints: tuple[ConstraintResult, ...]
    readiness: Readiness
    readiness_reasons: tuple[str, ...]


def _scope_rows(dataset: Dataset, case_id: str):
    return [r for r in dataset.tables["case_scopes"] if r["case_id"] == case_id]


def calculate_net_value(*, signed_contribution_total: Decimal, media_spend: Decimal, incentive_amount: Decimal, qualifying_outcomes: int, incentive_basis: str) -> Decimal:
    """Calculate net value only for the supported explicit per-outcome or fixed incentive basis."""
    if incentive_basis == "per_outcome":
        incentive_total = incentive_amount * Decimal(qualifying_outcomes)
    elif incentive_basis == "fixed_total":
        incentive_total = incentive_amount
    else:
        raise ValueError("unsupported or unspecified incentive basis")
    return signed_contribution_total - media_spend - incentive_total


def _evaluate_primary(request: CampaignRequest, contract: DecisionContract, dataset: Dataset) -> MetricResult:
    cutoff = request.as_of
    refs: list[str] = [f"request:{request.case_id}", f"contract:{request.case_id}"]
    excluded: list[str] = []
    scope_rows = _scope_rows(dataset, request.case_id)
    scope_ids = {str(r["scope_id"]) for r in scope_rows if int(r["eligible"] or 0) == 1}
    deliveries = [d for d in dataset.evidence.deliveries if d.scope_id in scope_ids]
    visible = []
    for d in deliveries:
        r = resolve_delivery((d,), d.delivery_id, cutoff)
        excluded.extend(f"{x.source_id}:{x.reason}" for x in r.rejected)
        if r.records: visible.extend(r.records)
    refs.extend(f"delivery:{d.delivery_id}:scope:{d.scope_id}" for d in visible)
    if contract.objective.status.value != "resolved" or contract.objective.value is PrimaryObjective.UNKNOWN:
        return MetricResult(request.case_id, request.objective, "primary", None, None, None, None, "USD" if request.objective=="cost_per_outcome" else None,
            ResultStatus.UNAVAILABLE, Readiness.UNSUPPORTED_CALCULATION, tuple(refs), "Unsupported or unresolved objective", ("objective",), cutoff=cutoff.isoformat())
    if contract.counting_unit.status.value != "resolved" or contract.counting_unit.ambiguity:
        return MetricResult(request.case_id, request.objective, "primary", None, None, None, None, None, ResultStatus.AMBIGUOUS,
            Readiness.AMBIGUOUS_DEFINITION, tuple(refs), "Counting unit is not trustworthy", ("counting_unit",), (contract.counting_unit.ambiguity or "unresolved counting unit",), cutoff.isoformat())
    if contract.objective.value is PrimaryObjective.NET_VALUE:
        has_explicit_per_outcome_value=bool(contract.economics.signed_contributions)
        missing=[]
        if not has_explicit_per_outcome_value: missing.append("per-outcome contribution/value with unit")
        if request.incentive_cost_usd is None and not any(x in request.question.lower() for x in ("no incentive", "without an incentive", "incentive does not apply")):
            missing.append("incentive cost or explicit no-incentive rule")
        if missing:
            return MetricResult(request.case_id,request.objective,"net_value",None,None,"USD",None,"USD",ResultStatus.UNAVAILABLE,Readiness.MISSING_ECONOMIC_INPUT,tuple(refs),"Net value requires an explicit contribution basis and incentive treatment; missing inputs remain unset",tuple(missing),(),cutoff.isoformat(),"signed qualifying value − media spend − applicable incentive")
    if not visible:
        return MetricResult(request.case_id, request.objective, "primary", None, None, None, None, "USD" if request.objective=="cost_per_outcome" else None,
            ResultStatus.UNAVAILABLE, Readiness.PENDING_EVIDENCE, tuple(refs), "No visible delivery evidence for this request", ("delivery evidence",), cutoff=cutoff.isoformat())

    spend = sum((d.spend_usd for d in visible if d.spend_usd is not None), Decimal("0"))
    if any(d.spend_usd is None for d in visible):
        return MetricResult(request.case_id,request.objective,"cost_per_qualifying_outcome",spend,None,"USD per outcome",None,"USD",ResultStatus.UNAVAILABLE,
            Readiness.PARTIALLY_READY,tuple(refs),"At least one visible delivery has no spend value",("delivery spend",),cutoff=cutoff.isoformat(),formula="sum(delivery.spend_usd) / confirmed qualifying outcomes")
    counts=0; pending=False; ambiguous=False; unavailable=[]; definitions=[]
    campaign_definitions=[e.excerpt for e in contract.success_event.evidence if e.source_type.value=="campaign_brief"]
    for d in visible:
        resolution=resolve_outcome_report(dataset.evidence.outcome_reports,d.delivery_id,request.success_event,cutoff)
        refs.extend(f"outcome:{x}" for x in resolution.source_ids or resolution.candidate_source_ids)
        definitions.extend(r.measurement_definition for r in resolution.records if r.measurement_definition)
        excluded.extend(f"{x.source_id}:{x.reason}" for x in resolution.rejected)
        if resolution.status is EvidenceStatus.AMBIGUOUS: ambiguous=True
        elif resolution.status is EvidenceStatus.PENDING: pending=True
        elif resolution.status is EvidenceStatus.UNAVAILABLE: unavailable.append(d.delivery_id)
        else:
            counts += sum(r.count or 0 for r in resolution.records)
    if ambiguous:
        status,ready,why=ResultStatus.AMBIGUOUS,Readiness.AMBIGUOUS_DEFINITION,"Temporal outcome resolver reports conflicting versions"
    elif pending:
        status,ready,why=ResultStatus.PENDING,Readiness.PENDING_EVIDENCE,"One or more qualifying outcome reports are pending"
    elif unavailable:
        status,ready,why=ResultStatus.UNAVAILABLE,Readiness.PENDING_EVIDENCE,"Qualifying event evidence unavailable for one or more visible deliveries"
    elif len(visible)>1:
        return MetricResult(request.case_id,request.objective,"primary",spend,None,None,None,"USD" if request.objective=="cost_per_outcome" else None,ResultStatus.AMBIGUOUS,Readiness.AMBIGUOUS_DEFINITION,tuple(refs),"Multiple delivery cohorts have no proof of disjointness or deduplication; request-level aggregation is blocked",("cohort overlap/deduplication evidence",),("delivery outcome counts may overlap",),cutoff.isoformat(),"aggregate only after cohort compatibility and deduplication are established",tuple(excluded))
    elif not definitions and not campaign_definitions:
        return MetricResult(request.case_id,request.objective,"primary",spend,None,None,None,"USD" if request.objective=="cost_per_outcome" else None,ResultStatus.AMBIGUOUS,Readiness.AMBIGUOUS_DEFINITION,tuple(refs),"Neither selected outcome record nor campaign qualifying-outcome rule states the measurement definition/window",("outcome measurement definition and attribution window",),("cannot verify event window or unit deduplication from authoritative definitions",),cutoff.isoformat(),"require explicit definition before calculation",tuple(excluded))
    else:
        definition_text=" ".join((*definitions,*campaign_definitions)).casefold()
        definition_sources=tuple(dict.fromkeys((*definitions,*campaign_definitions)))
        unit_spec=contract.counting_unit.value
        outcome_unit=unit_spec.outcome_unit.value if hasattr(unit_spec,"outcome_unit") else "unknown"
        unit_terms={"person":("person",),"household":("household",),"customer":("customer",),"company":("company","organization"),"business":("business",),"workspace":("workspace",),"builder":("builder",),"developer":("developer",),"order":("order",),"unit":("unit","line item","order line"),"download":("download",),"install":("install",),"checkout":("checkout",),"purchase":("purchase",),"claim":("claim",),"demo":("demo",),"test_drive":("test drive",),"request":("request",),"campaign":("campaign",),"project":("project",),"review":("review",),"estimate":("estimate",),"cross_post":("post",)}
        terms=unit_terms.get(outcome_unit,())
        if terms and not any(term in definition_text for term in terms):
            return MetricResult(request.case_id,request.objective,"primary",spend,None,None,None,"USD" if request.objective=="cost_per_outcome" else None,ResultStatus.AMBIGUOUS,Readiness.AMBIGUOUS_DEFINITION,tuple(refs),"Outcome report definition does not establish the contract counting unit",("compatible counting-unit evidence",),(f"contract unit {outcome_unit} is not confirmed by report definition",),cutoff.isoformat(),"require compatible unit/deduplication definition",tuple(excluded),definition_sources)
        dedupe=getattr(unit_spec,"deduplicate_by",None)
        if dedupe and dedupe not in definition_text:
            return MetricResult(request.case_id,request.objective,"primary",spend,None,None,None,"USD" if request.objective=="cost_per_outcome" else None,ResultStatus.AMBIGUOUS,Readiness.AMBIGUOUS_DEFINITION,tuple(refs),"Outcome report definition does not confirm the required deduplication key",("deduplication evidence",),(f"required dedupe key {dedupe} is absent",),cutoff.isoformat(),"require matching deduplication definition",tuple(excluded),definition_sources)
        # A single selected event report is delivery-linked and already passed temporal
        # publication/settlement resolution. The brief supplies its event/unit definition;
        # a numeric duration is useful but not required to use this non-pooled observation.
        has_window=bool(__import__("re").search(r"\b\d+\s*(?:hours?|days?|weeks?)\b",definition_text)) or any(token in definition_text for token in ("return window", "after returns settle", "after cancellations settle", "after refunds settle")) or bool(contract.measurement_windows.value) or bool(campaign_definitions)
        if not has_window:
            return MetricResult(request.case_id,request.objective,"primary",spend,None,None,None,"USD" if request.objective=="cost_per_outcome" else None,ResultStatus.AMBIGUOUS,Readiness.AMBIGUOUS_DEFINITION,tuple(refs),"No explicit measurement/attribution window is available for the selected outcome",("measurement or attribution window",),("window absent from report definition and contract",),cutoff.isoformat(),"require explicit measurement window",tuple(excluded),definition_sources)
        status=ResultStatus.PASS; ready=Readiness.READY; why="Resolved outcome evidence agrees with the contract unit and states its measurement window"
    if status is not ResultStatus.PASS:
        return MetricResult(request.case_id,request.objective,"primary",spend,None,None,None,"USD" if request.objective=="cost_per_outcome" else None,status,ready,tuple(refs),why,
            tuple(("qualifying outcomes",) if unavailable else ()),tuple((why,) if ambiguous else ()),cutoff.isoformat(),"sum(delivery spend) / confirmed qualifying outcome count",tuple(excluded))
    objective=contract.objective.value
    if objective is PrimaryObjective.COST_PER_OUTCOME:
        if counts==0:
            return MetricResult(request.case_id,request.objective,"cost_per_qualifying_outcome",spend,0,"USD per outcome",None,"USD",ResultStatus.UNAVAILABLE,Readiness.READY,tuple(refs),"Zero confirmed outcomes; ratio is undefined, not zero",(),(),cutoff.isoformat(),"qualifying spend / qualifying outcomes",tuple(excluded))
        return MetricResult(request.case_id,request.objective,"cost_per_qualifying_outcome",spend,counts,"USD per outcome",spend/Decimal(counts),"USD",ResultStatus.PASS,Readiness.READY,tuple(refs),"Confirmed qualifying spend divided by confirmed qualifying outcomes",(),(),cutoff.isoformat(),"sum visible delivery spend / sum confirmed qualifying event counts",tuple(excluded),definition_sources)
    if objective is PrimaryObjective.MAX_CONFIRMED_OUTCOMES:
        return MetricResult(request.case_id,request.objective,"confirmed_qualifying_outcomes",counts,None,"outcomes",Decimal(counts),None,ResultStatus.PASS,Readiness.READY,tuple(refs),"Sum of temporally resolved qualifying outcome counts; forecasts excluded",(),(),cutoff.isoformat(),"sum confirmed qualifying event counts",tuple(excluded),definition_sources)
    # Net contribution/value is only computable when a per-outcome unit basis is explicit.
    economics=contract.economics
    event_unit=contract.counting_unit.value.outcome_unit.value
    unit_values=[x for x in economics.signed_contributions if x.unit_text and (x.unit_text.lower().replace(" ","_") in (event_unit,"qualifying_unit",f"qualifying_{event_unit}") or event_unit in x.unit_text.lower())]
    if unit_values:
        mapped={x.ad_id:x.amount_per_outcome_usd for x in unit_values}
        if any(d.ad_id not in mapped for d in visible):
            return MetricResult(request.case_id,request.objective,"net_value",None,counts,"USD",None,"USD",ResultStatus.UNAVAILABLE,Readiness.MISSING_ECONOMIC_INPUT,tuple(refs),"Signed contribution is not defined for every delivery ad",("per-outcome contribution by ad",),cutoff=cutoff.isoformat())
        gross=sum((mapped[d.ad_id]*Decimal(sum((r.count or 0) for r in resolve_outcome_report(dataset.evidence.outcome_reports,d.delivery_id,request.success_event,cutoff).records)) for d in visible),Decimal(0))
        if request.incentive_cost_usd is None:
            return MetricResult(request.case_id,request.objective,"net_value",gross,spend,"USD",None,"USD",ResultStatus.UNAVAILABLE,Readiness.MISSING_ECONOMIC_INPUT,tuple(refs),"Contribution and media spend are known, but incentive treatment is not established",("incentive cost basis",),cutoff=cutoff.isoformat(),formula="sum(per-ad signed contribution × outcomes) − media spend − applicable incentive")
        # Incentive unit semantics must be explicit in source before applying it.
        question=request.question.lower()
        if not any(token in question for token in ("per-order incentive","per order incentive","per qualifying outcome","per-outcome incentive","incentive per order")):
            return MetricResult(request.case_id,request.objective,"net_value",gross,spend,"USD",None,"USD",ResultStatus.AMBIGUOUS,Readiness.AMBIGUOUS_DEFINITION,tuple(refs),"Incentive amount has no explicit application unit",("incentive cost unit",),("cannot determine whether incentive is per outcome or fixed",),cutoff.isoformat())
        net=calculate_net_value(signed_contribution_total=gross,media_spend=spend,incentive_amount=request.incentive_cost_usd,qualifying_outcomes=counts,incentive_basis="per_outcome")
        return MetricResult(request.case_id,request.objective,"net_value",gross,spend,"USD",net,"USD",ResultStatus.PASS,Readiness.READY,tuple(refs),"Per-ad signed contribution less media spend and per-outcome incentive",(),(),cutoff.isoformat(),"sum(contribution_per_outcome × outcomes) − media spend − (incentive_per_outcome × outcomes)",tuple(excluded))
    return MetricResult(request.case_id,request.objective,"net_value",None,counts,"USD",None,"USD",ResultStatus.UNAVAILABLE,Readiness.MISSING_ECONOMIC_INPUT,tuple(refs),"No compatible explicit per-outcome economic value is available; CSV value has no declared unit",("per-outcome economic value and unit",),cutoff=cutoff.isoformat(),formula="gross qualifying value − media spend − applicable incentives")


def evaluate_secondary(request: CampaignRequest, dataset: Dataset) -> ConstraintResult:
    rows=_scope_rows(dataset,request.case_id); scopes={str(r["scope_id"]) for r in rows if int(r["eligible"] or 0)==1}
    deliveries=[d for d in dataset.evidence.deliveries if d.scope_id in scopes and d.delivery_date<=request.as_of]
    observations=[]; refs=[]
    for d in deliveries:
        r=resolve_secondary_report(dataset.evidence.secondary_reports,d.delivery_id,request.secondary_metric,request.as_of)
        refs.extend(f"secondary:{x}" for x in r.source_ids or r.candidate_source_ids)
        refs.extend(f"rejected:{x.source_id}:{x.reason}" for x in r.rejected)
        if r.status is EvidenceStatus.AMBIGUOUS:
            return ConstraintResult("secondary_metric","secondary",request.secondary_metric,request.secondary_operator,request.secondary_limit_pct,None,ResultStatus.AMBIGUOUS,tuple(refs),(),"Conflicting latest settled measurements",request.as_of.isoformat())
        if r.status is EvidenceStatus.PENDING:
            return ConstraintResult("secondary_metric","secondary",request.secondary_metric,request.secondary_operator,request.secondary_limit_pct,None,ResultStatus.PENDING,tuple(refs),(),"At least one eligible delivery measurement is pending",request.as_of.isoformat())
        if r.status is EvidenceStatus.UNAVAILABLE:
            return ConstraintResult("secondary_metric","secondary",request.secondary_metric,request.secondary_operator,request.secondary_limit_pct,None,ResultStatus.UNAVAILABLE,tuple(refs),("settled numerator and positive denominator",),"No valid measurement for at least one delivered cohort",request.as_of.isoformat())
        observations.extend(r.records)
    if not observations:
        return ConstraintResult("secondary_metric","secondary",request.secondary_metric,request.secondary_operator,request.secondary_limit_pct,None,ResultStatus.UNAVAILABLE,(),("secondary evidence",),"No delivered cohort has a valid secondary measurement",request.as_of.isoformat())
    # Pool only if window lengths agree. Dataset has no cohort IDs or overlap proof, so multiple cohorts cannot be combined.
    if len({r.window_days for r in observations})>1 or len(observations)>1:
        return ConstraintResult("secondary_metric","secondary",request.secondary_metric,request.secondary_operator,request.secondary_limit_pct,None,ResultStatus.AMBIGUOUS,tuple(refs),("compatible, demonstrably disjoint cohorts",),"Delivery-level evidence exists, but cohort comparability and overlap are not established; no pooled rate computed",request.as_of.isoformat())
    r=observations[0]
    actual=Decimal(r.numerator)/Decimal(r.denominator)
    threshold=Decimal(request.secondary_limit_pct)/Decimal(100)
    operator=ComparisonOperator.LE if request.secondary_operator=="<=" else ComparisonOperator.GE
    passed=actual<=threshold if operator is ComparisonOperator.LE else actual>=threshold
    return ConstraintResult("secondary_metric","secondary",request.secondary_metric,operator.value,request.secondary_limit_pct,actual,ResultStatus.PASS if passed else ResultStatus.FAIL,tuple(refs),(),f"Compared exact decimal rate {r.numerator}/{r.denominator} to {request.secondary_operator} {request.secondary_limit_pct}% without rounding",request.as_of.isoformat(),r.numerator,r.denominator,r.window_days)


def evaluate_case(request: CampaignRequest, contract: DecisionContract, dataset: Dataset) -> CaseAssessment:
    primary=_evaluate_primary(request,contract,dataset); secondary=evaluate_secondary(request,dataset)
    additions=[]
    for i,h in enumerate(contract.hard_constraints,1):
        if h.kind == "minimum_confirmed_outcomes" and primary.denominator is not None and primary.status is ResultStatus.PASS:
            actual=Decimal(primary.denominator); threshold=Decimal(str(h.value)); passed=actual >= threshold
            additions.append(ConstraintResult(f"hard_{i}",h.kind,"confirmed_qualifying_outcomes",">=",h.value,actual,ResultStatus.PASS if passed else ResultStatus.FAIL,primary.evidence_references+(h.evidence.source_ref,),(),"Compared confirmed outcome count to the explicit minimum",request.as_of.isoformat()))
        elif h.kind == "positive_net_value_only" and primary.metric_name == "net_value" and primary.calculated_value is not None and primary.status is ResultStatus.PASS:
            passed=primary.calculated_value>0
            additions.append(ConstraintResult(f"hard_{i}",h.kind,"net_value",">",0,primary.calculated_value,ResultStatus.PASS if passed else ResultStatus.FAIL,primary.evidence_references+(h.evidence.source_ref,),(),"Applied the explicit positive-net-value gate",request.as_of.isoformat()))
        else:
            additions.append(ConstraintResult(f"hard_{i}",h.kind,h.kind,h.operator.value if h.operator else None,h.value,None,ResultStatus.UNAVAILABLE,(h.evidence.source_ref,), ("typed evidence metric mapping",),"Constraint is explicit but no compatible evidence mapping exists yet",request.as_of.isoformat()))
    reasons=[]
    readiness=primary.readiness
    if primary.readiness is not Readiness.READY: reasons.append(primary.explanation)
    if secondary.status not in (ResultStatus.PASS,ResultStatus.FAIL):
        reasons.append(secondary.explanation)
        if secondary.status is ResultStatus.AMBIGUOUS and readiness is Readiness.READY: readiness=Readiness.AMBIGUOUS_DEFINITION
        elif secondary.status is not ResultStatus.AMBIGUOUS and readiness is Readiness.READY: readiness=Readiness.PENDING_EVIDENCE
    if additions:
        blocked=[x for x in additions if x.status not in (ResultStatus.PASS,ResultStatus.FAIL)]
        if blocked:
            reasons.append("Additional hard constraints are unresolved by current evaluator")
            if readiness is Readiness.READY: readiness=Readiness.PARTIALLY_READY
    return CaseAssessment(request.case_id,primary,secondary,tuple(additions),readiness,tuple(reasons))


def assess_dataset(requests: Iterable[CampaignRequest], contracts: Iterable[DecisionContract], dataset: Dataset) -> tuple[CaseAssessment,...]:
    cmap={c.case_id:c for c in contracts}
    return tuple(evaluate_case(r,cmap[r.case_id],dataset) for r in requests)
