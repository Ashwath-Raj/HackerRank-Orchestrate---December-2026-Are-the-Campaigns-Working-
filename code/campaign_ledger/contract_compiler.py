"""Deterministic compilation of requests and campaign briefs into contracts."""
from __future__ import annotations

import re
from collections import Counter
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Iterable

from .contracts import *
from .domain import CampaignBrief, CampaignRequest


def _ev(rule_id: str, ref: str, typ: SourceType, origin: str, excerpt: str,
        overrides: str | None = None, status: RuleStatus = RuleStatus.RESOLVED) -> RuleEvidence:
    return RuleEvidence(rule_id, ref, typ, origin, excerpt.strip(), overrides, status)


def _brief_line(brief: CampaignBrief, label: str) -> tuple[str, str] | None:
    m = re.search(rf"^- \*\*{re.escape(label)}\*\*:?\s*(.+)$", brief.markdown, re.M | re.I)
    return (m.group(1).strip(), f"{brief.path.as_posix()}#{label.lower().replace(' ', '_')}") if m else None


def _unit(text: str) -> CountingUnit:
    t = text.lower()
    # Exact semantic phrases before generic noun matches.
    rules = [(r"household", CountingUnit.HOUSEHOLD), (r"distinct people|per person|each person", CountingUnit.PERSON),
      (r"per qualifying company|per company", CountingUnit.COMPANY), (r"per workspace|workspace", CountingUnit.WORKSPACE),
      (r"per builder|builder", CountingUnit.BUILDER), (r"per developer|developer", CountingUnit.DEVELOPER),
      (r"cross-post", CountingUnit.CROSS_POST), (r"per line item|each line", CountingUnit.LINE),
      (r"download", CountingUnit.DOWNLOAD), (r"install", CountingUnit.INSTALL), (r"app open", CountingUnit.APP_OPEN),
      (r"test drive", CountingUnit.TEST_DRIVE), (r"attended demo|demo", CountingUnit.DEMO),
      (r"checkout", CountingUnit.CHECKOUT), (r"purchase", CountingUnit.PURCHASE), (r"order", CountingUnit.ORDER),
      (r"campaign", CountingUnit.CAMPAIGN), (r"workflow", CountingUnit.WORKFLOW), (r"project", CountingUnit.PROJECT),
      (r"estimate", CountingUnit.ESTIMATE), (r"publication|published post", CountingUnit.PUBLICATION), (r"\bpost\b", CountingUnit.POST),
      (r"claim", CountingUnit.CLAIM), (r"review", CountingUnit.REVIEW),
      (r"\bunit(?:s)?\b", CountingUnit.UNIT), (r"\brequest\b", CountingUnit.REQUEST)]
    for pattern, unit in rules:
        if re.search(pattern, t): return unit
    return CountingUnit.UNKNOWN


def compile_contract(req: CampaignRequest, brief: CampaignBrief) -> DecisionContract:
    q = req.question
    qr = f"dataset/marketing_requests.csv#{req.case_id}.question"
    fr = f"dataset/marketing_requests.csv#{req.case_id}"
    p = _brief_line(brief, "Qualifying outcome")
    pmetric = _brief_line(brief, "Primary metric")
    objective_map = {"cost_per_outcome": PrimaryObjective.COST_PER_OUTCOME, "net_value": PrimaryObjective.NET_VALUE,
                     "max_confirmed_outcomes": PrimaryObjective.MAX_CONFIRMED_OUTCOMES}
    obj = objective_map.get(req.objective, PrimaryObjective.UNKNOWN)
    obj_ev = _ev("request.objective", fr+".objective", SourceType.REQUEST_FIELD, "case_specific", req.objective)
    if obj is PrimaryObjective.UNKNOWN:
        obj_field = CompiledField(obj, RuleStatus.UNRESOLVED, (obj_ev,), "Unsupported objective enum")
    else: obj_field = CompiledField(obj, RuleStatus.RESOLVED, (obj_ev,))
    event_ev = _ev("request.success_event", fr+".success_event", SourceType.REQUEST_FIELD, "case_specific", req.success_event)
    unit_source = q
    unit_evidence = _ev("question.counting_unit", qr, SourceType.REQUEST_QUESTION, "case_specific", q)
    u = _unit(q)
    if u is CountingUnit.UNKNOWN and p:
        u = _unit(p[0]); unit_source = p[0]
        unit_evidence = _ev("brief.counting_unit", p[1], SourceType.CAMPAIGN_BRIEF, "campaign_default", p[0])
    dedupe = None
    dm = re.search(r"(?:once per|per) (customer|person|household|company|builder|developer|workspace|campaign|code)", (q+" "+(p[0] if p else "")).lower())
    if dm: dedupe = dm.group(1)
    if u is CountingUnit.UNKNOWN:
        count_field = CompiledField(CountingUnit.UNKNOWN, RuleStatus.UNRESOLVED, (unit_evidence,), "No explicit counting unit in request or qualifying-outcome brief")
    else: count_field = CompiledField(CountingUnitSpec(u, dedupe), RuleStatus.RESOLVED, (unit_evidence,))
    # Request structures are case-specific; retain the brief definition alongside for precedence/audit.
    success_evidence = [event_ev]
    if p: success_evidence.append(_ev("brief.qualifying_outcome", p[1], SourceType.CAMPAIGN_BRIEF, "campaign_default", p[0]))
    windows: list[TimeWindow] = []
    for m in re.finditer(r"\b(\d+)\s*(hours?|days?|weeks?)\b", q, re.I):
        unit = WindowUnit.HOURS if m.group(2).lower().startswith("hour") else WindowUnit.DAYS if m.group(2).lower().startswith("day") else WindowUnit.WEEKS
        pre = q[max(0,m.start()-45):m.start()].lower()
        purpose = WindowPurpose.ATTRIBUTION if any(x in pre for x in ("attribut", "click", "install")) else WindowPurpose.TEST_DELIVERY if any(x in pre for x in ("test", "readout", "report")) else WindowPurpose.MEASUREMENT
        windows.append(TimeWindow(int(m.group(1)), unit, purpose, _ev("question.time_window", qr, SourceType.REQUEST_QUESTION, "case_specific", m.group(0))))
    # Include only explicit question windows; brief windows remain attributable provenance.
    metric = CompiledField(req.secondary_metric, RuleStatus.RESOLVED, (_ev("request.secondary_metric",fr+".secondary_metric",SourceType.REQUEST_FIELD,"case_specific",req.secondary_metric),))
    op = ComparisonOperator.LE if req.secondary_operator == "<=" else ComparisonOperator.GE
    operator_field = CompiledField(op, RuleStatus.RESOLVED, (_ev("request.secondary_operator",fr+".secondary_operator",SourceType.REQUEST_FIELD,"case_specific",req.secondary_operator),))
    threshold = CompiledField(req.secondary_limit_pct, RuleStatus.RESOLVED, (_ev("request.secondary_limit_pct",fr+".secondary_limit_pct",SourceType.REQUEST_FIELD,"case_specific",str(req.secondary_limit_pct)),))
    # Explicit natural-language minimum thresholds and exact zero gates.
    constraints: list[HardConstraint] = []
    for m in re.finditer(r"require at least (\d+) confirmed outcomes", q, re.I):
        e=_ev("question.minimum_confirmed",qr,SourceType.REQUEST_QUESTION,"case_specific",m.group(0)); constraints.append(HardConstraint("minimum_confirmed_outcomes",ComparisonOperator.GE,int(m.group(1)),"outcomes",e))
    for pat, kind, value in [(r"require zero [\w -]*(?:misroutes?|failures?|errors?)", "zero_tolerance", 0),
      (r"no partial(?: allocation| booking)?|all-or-nothing|full-budget alternatives?", "no_partial_allocation", True),(r"complete blocks?|full-budget alternatives?", "complete_block", True)]:
        for m in re.finditer(pat,q,re.I):
            e=_ev("question."+kind,qr,SourceType.REQUEST_QUESTION,"case_specific",m.group(0)); constraints.append(HardConstraint(kind,None,value,None,e))
    def flag(pattern: str) -> CompiledField:
        m=re.search(pattern,q,re.I)
        return CompiledField(bool(m),RuleStatus.RESOLVED,((_ev("question.rule",qr,SourceType.REQUEST_QUESTION,"case_specific",m.group(0)),) if m else ()))
    complete=flag(r"complete blocks?|all-or-nothing|full-budget alternatives?")
    no_partial=flag(r"no partial(?: allocation| booking)?|all-or-nothing|full-budget alternatives?")
    max_match=re.search(r"(?:use|book) at most one(?: complete block)?",q,re.I)
    max_book=CompiledField(1,RuleStatus.RESOLVED,(_ev("question.maximum_bookings",qr,SourceType.REQUEST_QUESTION,"case_specific",max_match.group(0)),)) if max_match else CompiledField(None,RuleStatus.NOT_STATED)
    if max_match: constraints.append(HardConstraint("maximum_bookings",ComparisonOperator.LE,1,"bookings",_ev("question.maximum_bookings",qr,SourceType.REQUEST_QUESTION,"case_specific",max_match.group(0))))
    min_out=CompiledField(None,RuleStatus.NOT_STATED)
    positive=flag(r"positive net value(?: only)?")
    if positive.value: constraints.append(HardConstraint("positive_net_value_only",None,True,None,positive.evidence[0]))
    if req.outcome_value_usd is None: ov=CompiledField(None,RuleStatus.NOT_STATED)
    else: ov=CompiledField(req.outcome_value_usd,RuleStatus.RESOLVED,(_ev("request.outcome_value",fr+".outcome_value_usd",SourceType.REQUEST_FIELD,"case_specific",str(req.outcome_value_usd)),))
    if req.incentive_cost_usd is None: ic=CompiledField(None,RuleStatus.NOT_STATED)
    else: ic=CompiledField(req.incentive_cost_usd,RuleStatus.RESOLVED,(_ev("request.incentive_cost",fr+".incentive_cost_usd",SourceType.REQUEST_FIELD,"case_specific",str(req.incentive_cost_usd)),))
    signed=[]
    for m in re.finditer(r"\$\s*(-?\d+(?:\.\d{1,2})?)",q):
        around=q[m.end():m.end()+35]
        ad_match=re.search(r"\bfor\s+(ad_\w+)",around,re.I)
        if ad_match and re.search(r"signed contribution|contribution terms",q[max(0,m.start()-160):m.start()],re.I):
            e=_ev("question.signed_contribution",qr,SourceType.REQUEST_QUESTION,"case_specific",q[max(0,m.start()-15):m.end()+ad_match.end()].strip())
            signed.append(SignedContribution(ad_match.group(1),Decimal(m.group(1)),"qualifying unit",e))
    money = tuple(MoneyMention(Decimal(x.replace("$","")),"question_money",None,_ev("question.money",qr,SourceType.REQUEST_QUESTION,"case_specific",x)) for x in re.findall(r"\$\s*-?\d+(?:\.\d{1,2})?",q))
    # Costs are categorized only when the nearby text expressly labels them as a test fee/cost.
    test_costs=tuple(MoneyMention(Decimal(x.replace("$","")),"test_cost",None,_ev("question.test_cost",qr,SourceType.REQUEST_QUESTION,"case_specific",x)) for x in re.findall(r"\$\s*\d+(?:\.\d{1,2})?\s*(?:test fee|test cost)",q,re.I))
    test_m= re.search(r"\b(test|experiment|ab test|A/B test)\b",q,re.I)
    creative=tuple(dict.fromkeys(re.findall(r"\b(?:video|image|copy|creative|headline|CTA|script|thumbnail)\b",q,re.I)))
    comp_ids=tuple(dict.fromkeys(re.findall(r"\b(?:delivery|ab-test|comparison)_\w+",q,re.I)))
    comp_done=bool(re.search(r"completed? (?:comparison|test)|compare (?:the )?(?:completed|existing)",q,re.I))
    forecast=bool(re.search(r"project(?:ed|ion)|forecast|extrapolat|round .* down",q,re.I))
    # A question's explicit opposite operator for the structured secondary metric is a surfaced conflict.
    qop=None
    if re.search(r"\b(?:cap|at or below|no more than|maximum)\b",q,re.I): qop=ComparisonOperator.LE
    elif re.search(r"\b(?:at least|minimum|no less than)\b",q,re.I): qop=ComparisonOperator.GE
    conflict=qop is not None and qop is not op and req.secondary_metric.lower() in q.lower()
    if conflict:
        operator_field=CompiledField(op,RuleStatus.CONTRADICTORY,operator_field.evidence+(_ev("question.secondary_operator_conflict",qr,SourceType.REQUEST_QUESTION,"case_specific",q,status=RuleStatus.CONTRADICTORY),),"Question operator conflicts with structured secondary_operator")
    deadline = CompiledField(req.decision_deadline, RuleStatus.RESOLVED if req.decision_deadline else RuleStatus.NOT_STATED,
      (_ev("request.decision_deadline",fr+".decision_deadline",SourceType.REQUEST_FIELD,"case_specific",str(req.decision_deadline)),) if req.decision_deadline else ())
    unresolved=[]
    if count_field.status is RuleStatus.UNRESOLVED: unresolved.append("counting_unit")
    if obj is PrimaryObjective.UNKNOWN: unresolved.append("objective")
    if conflict: unresolved.append("secondary_operator")
    ambiguous=tuple([count_field.ambiguity] if count_field.ambiguity else (["Question-level constraint may need semantic review"] if re.search(r"\bmust|required|only\b",q,re.I) and constraints else []))
    status=ContractStatus.CONFLICTED if conflict else ContractStatus.UNRESOLVED if len(unresolved)>=2 else ContractStatus.PARTIALLY_RESOLVED if unresolved else ContractStatus.FULLY_RESOLVED
    return DecisionContract(req.case_id,req.campaign_id,obj_field,CompiledField(req.success_event,RuleStatus.RESOLVED,(tuple(success_evidence))),count_field,
      CompiledField(None,RuleStatus.NOT_STATED),CompiledField(tuple(windows),RuleStatus.RESOLVED if windows else RuleStatus.NOT_STATED),metric,operator_field,threshold,tuple(constraints),
      EconomicInputs(ov,ic,tuple(signed),money),AllocationRestrictions(complete,no_partial,max_book,min_out,positive,()),
      TestRequirements(bool(test_m),bool(re.search(r"\b(run|conduct|launch|perform)\b.{0,35}\b(test|experiment)\b",q,re.I)),test_costs,tuple(w for w in windows if w.purpose is WindowPurpose.TEST_DELIVERY),(_ev("question.test",qr,SourceType.REQUEST_QUESTION,"case_specific",test_m.group(0)),) if test_m else ()),
      CreativeRequirements(bool(creative),creative,(_ev("question.creative",qr,SourceType.REQUEST_QUESTION,"case_specific",", ".join(creative)),) if creative else ()),
      ComparisonRequirements(comp_done,bool(test_m and not comp_done),comp_ids,(_ev("question.comparison",qr,SourceType.REQUEST_QUESTION,"case_specific",q),) if comp_done or comp_ids else ()),
      deadline,ForecastAssumptions(forecast,("round_down" if re.search(r"round .* down",q,re.I) else "",) if forecast else (),()),status,tuple(unresolved),ambiguous,False)


def compile_dataset(requests: Iterable[CampaignRequest], briefs: dict[str, CampaignBrief]) -> tuple[DecisionContract, ...]:
    result=[]
    for req in requests:
        brief=briefs.get(req.campaign_id)
        if brief is None: raise ValueError(f"No campaign brief for {req.case_id}/{req.campaign_id}")
        result.append(compile_contract(req,brief))
    return tuple(result)
