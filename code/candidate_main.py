"""Generate internal readiness diagnostics and full-dataset candidate report."""
from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

from campaign_ledger.candidate_engine import generate_candidates, optimize_dataset
from campaign_ledger.contract_compiler import compile_dataset
from campaign_ledger.contracts import jsonable
from campaign_ledger.ingestion import load_dataset
from campaign_ledger.metrics import assess_dataset


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", type=Path, default=Path("dataset"))
    parser.add_argument("--out", type=Path, default=Path("internal-artifacts"))
    args = parser.parse_args()
    data = load_dataset(args.dataset)
    contracts = compile_dataset(data.requests, data.briefs)
    assessments = assess_dataset(data.requests, contracts, data)
    candidates = generate_candidates(data.requests, contracts, data)
    decisions = optimize_dataset(data.requests, contracts, candidates, data)
    args.out.mkdir(parents=True, exist_ok=True)
    # Persist candidate-level assessments without pooling historical deliveries.
    with (args.out / "candidate_metrics.jsonl").open("w", encoding="utf-8") as f:
        for candidate in candidates:
            f.write(json.dumps(jsonable(candidate), sort_keys=True) + "\n")
    # Persist decisions and blocked-case evidence for Day 2 diagnosis.
    candidates_by_case: dict[str, list] = defaultdict(list)
    for candidate in candidates:
        candidates_by_case[candidate.case_id].append(candidate)

    with (args.out / "allocation_decisions.jsonl").open("w", encoding="utf-8") as f:
        for decision in decisions:
            f.write(json.dumps(jsonable(decision), sort_keys=True) + "\n")

    with (args.out / "blocked_case_diagnostics.jsonl").open("w", encoding="utf-8") as f:
        for decision in decisions:
            if decision.items:
                continue
            record = {
                "decision": jsonable(decision),
                "candidates": [
                    jsonable(candidate)
                    for candidate in candidates_by_case[decision.case_id]
                ],
            }
            f.write(json.dumps(record, sort_keys=True) + "\n")

    # Explain every blocked case using the candidate engine's actual fields.
    blocked_decisions = [d for d in decisions if not d.items]
    status_counts = Counter()
    reason_counts = Counter()
    report = [
        "# Blocked Allocation Analysis",
        "",
        f"- Blocked cases: {len(blocked_decisions)}",
        "- Method: candidate-level evidence and constraint reasons; no inferred eligibility.",
        "",
        "## Candidate status distribution",
        "",
    ]

    for decision in blocked_decisions:
        case_candidates = candidates_by_case[decision.case_id]
        for candidate in case_candidates:
            status_counts[candidate.status.value] += 1
            for reason in candidate.rejection_reasons:
                reason_counts[reason] += 1

    report.extend(
        f"- {status}: {count}"
        for status, count in status_counts.most_common()
    )
    report += ["", "## Rejection reasons", ""]
    report.extend(
        f"- {reason}: {count}"
        for reason, count in reason_counts.most_common()
    )

    report += ["", "## Case-by-case diagnosis", ""]
    for decision in blocked_decisions:
        case_candidates = candidates_by_case[decision.case_id]
        statuses = Counter(c.status.value for c in case_candidates)
        reasons = Counter(
            reason
            for c in case_candidates
            for reason in c.rejection_reasons
        )
        report += [
            f"### {decision.case_id}",
            "",
            f"- Objective: {decision.objective}",
            f"- Requested budget: ${decision.requested_budget_usd}",
            f"- Unallocated budget: ${decision.unallocated_budget_usd}",
            f"- Decision explanation: {decision.explanation}",
            f"- Candidate count: {len(case_candidates)}",
            f"- Candidate statuses: {dict(statuses)}",
        ]
        if reasons:
            report.append("- Reasons:")
            report.extend(f"  - {reason}: {count}" for reason, count in reasons.most_common())
        else:
            report.append("- Reasons: none recorded")
        report.append("")

    (args.out / "blocked_case_analysis.md").write_text(
        "\\n".join(report) + "\\n", encoding="utf-8"
    )

    contract_by_case = {c.case_id: c for c in contracts}
    request_by_case = {r.case_id: r for r in data.requests}

    ambiguous = [a for a in assessments if a.readiness.value == "ambiguous_definition"]
    by_reason: dict[str, list] = defaultdict(list)
    for assessment in ambiguous:
        by_reason[assessment.primary.explanation].append(assessment)
    lines = ["# Readiness diagnostic", "", f"Cases assessed: {len(assessments)}", "", "## Ambiguous cases"]
    for reason, group in sorted(by_reason.items(), key=lambda x: -len(x[1])):
        obj = Counter(x.primary.objective for x in group)
        ids = ", ".join(x.case_id for x in group)
        lines += ["", f"### {reason}: {len(group)}", f"- Objectives: {dict(sorted(obj.items()))}", f"- Cases: {ids}"]
        if "Multiple delivery cohorts" in reason:
            lines += [
                "- Diagnosis: selected per-delivery reports exist, but request-level pooling has no source evidence proving disjoint cohorts or a compatible deduplication rule.",
                "- Required evidence: cohort overlap/deduplication proof and compatible measurement windows.",
                "- Deterministic resolution: yes, at a single delivery/ad/scope candidate; no, for a pooled request-level result absent new evidence.",
                "- Gemini: not required; this is a missing evidence relationship, not a semantic interpretation question.",
                "- Allocation dependency: candidate selection can avoid pooling; a decision choosing multiple candidates would require disjoint-cohort proof.",
                "- Source rule: use the request's qualifying outcome and secondary metric definitions; only cutoff-valid selected reports may support them.",
            ]
        else:
            lines.append("- Further source inspection is required; this category is preserved as unresolved rather than relabelled ready.")

    net_requests = [r for r in data.requests if r.objective == "net_value"]
    structured_only = [r for r in net_requests if r.outcome_value_usd is not None and r.incentive_cost_usd is None]
    incentive_only = [r for r in net_requests if r.outcome_value_usd is None and r.incentive_cost_usd is not None]
    signed_only = [r for r in net_requests if contract_by_case[r.case_id].economics.signed_contributions and r.outcome_value_usd is None and r.incentive_cost_usd is None]
    ad_limit_econ_cases = sorted({c.case_id for c in candidates if c.contribution_per_outcome_usd is not None and c.incentive_per_outcome_usd is not None})
    lines += ["", "## Missing-economic cases", "", f"- Total: {len(net_requests)} net-value requests.", f"- Structured outcome value present but incentive missing: {len(structured_only)}; cases: {', '.join(r.case_id for r in structured_only)}.", "  - The structured value has no trustworthy per-outcome unit and cannot replace signed contribution economics; missing incentive is not zero.", f"- Incentive present but structured outcome value absent: {len(incentive_only)}; cases: {', '.join(r.case_id for r in incentive_only)}.", f"  - Ten cases have explicit per-ad contribution terms in cutoff-selected ad-limit records and explicit per-outcome incentive wording: {', '.join(ad_limit_econ_cases)}. Terms are resolved per candidate, subject to delivery and secondary checks.", f"- Explicit signed per-ad contribution in request text but neither structured value nor incentive: {len(signed_only)}; cases: {', '.join(r.case_id for r in signed_only)}.", "  - Signed contributions are preserved, but incentive treatment is absent; do not assume zero.", "- Campaign briefs provide no numeric contribution/incentive schedules that close these gaps.", "- Gemini: not needed for numeric arithmetic; unresolved gaps are missing source economics.", "- The six signed request-level cases remain blocked pending incentive basis. The 36 structured-value cases remain blocked pending a declared unit and incentive treatment."]

    status_counts = Counter(c.status.value for c in candidates)
    obj_candidate = defaultdict(Counter)
    for c in candidates:
        obj_candidate[request_by_case[c.case_id].objective][c.status.value] += 1
    decision_status = Counter(d.status.value for d in decisions)
    audit_status = Counter(d.audit.status.value for d in decisions)
    funded_audit_status = Counter(d.audit.status.value for d in decisions if d.items)
    blocked_audit_status = Counter(d.audit.status.value for d in decisions if not d.items)
    usable_by_case = defaultdict(list)
    semantic_cases = set()
    for c in candidates:
        if c.status.value in ("valid", "allocation_time_evaluation"):
            usable_by_case[c.case_id].append(c)
        if c.status.value == "ambiguous_evidence":
            semantic_cases.add(c.case_id)
    blocked = [d.case_id for d in decisions if not d.items]
    partial = [d for d in decisions if d.status.value == "partial"]
    lines += ["", "## Candidate and decision coverage", "", f"- Candidate combinations retained: {len(candidates)}", f"- Candidate statuses: {dict(sorted(status_counts.items()))}", f"- Candidate statuses by objective: { {k: dict(sorted(v.items())) for k, v in sorted(obj_candidate.items())} }", f"- Cases with at least one candidate available for optimization: {len(usable_by_case)}", f"- Cases with no viable candidate: {len(blocked)}; IDs: {', '.join(blocked)}", f"- Cases with a viable plan limited below request budget by cap, capacity, or block terms: {len(partial)}", f"- Cases with candidate evidence needing further resolution: {len(semantic_cases)}; IDs: {', '.join(sorted(semantic_cases))}", f"- Decisions: {len(decisions)}; statuses: {dict(sorted(decision_status.items()))}", f"- Independent audit states (all cases): {dict(sorted(audit_status.items()))}", f"- Audit states for funded plans: {dict(sorted(funded_audit_status.items()))}", f"- Audit states for blocked plans: {dict(sorted(blocked_audit_status.items()))}", "- Constraint-specific rejections:"]
    rejection_counts = Counter(reason for c in candidates for reason in c.rejection_reasons)
    lines += [f"  - {reason}: {count}" for reason, count in rejection_counts.most_common()]
    pending = [d for d in decisions if d.audit.status.value == "pending"]
    pending_reasons = Counter(reason.split(": ", 1)[-1] for d in pending for reason in d.audit.unresolved)
    lines += ["", "### Pending audit explanations", ""]
    lines += [f"- {reason}: {count}" for reason, count in pending_reasons.most_common()]
    lines += ["", "## Objective formulations and limits", "", "- Cost per outcome: choose the feasible single candidate with the lowest confirmed historical spend/outcome, breaking ties by forecast volume then candidate ID; allocation forecasts scale the selected delivery's observed rate linearly up to budget, cap, and capacity. This is an explicit forecast assumption, not a marginal guarantee.", "- Maximum confirmed outcomes: choose the feasible single candidate with the highest projected count from its confirmed historical rate, capped by budget and capacity. Output labels these as forecasts; no future outcome is described as confirmed.", "- Net value: choose the feasible candidate with the highest positive net value per dollar, using signed per-ad contribution less explicit per-outcome incentive and media spend. Missing economics and non-positive candidates are blocked.", "- A single placement is selected because this dataset does not prove delivery cohort disjointness. Complete blocks are all-or-none, no-partial rules require a supported block amount, booking caps limit placements, and no artificial spend granularity is introduced.", "- Experiment costs are not charged to rollout allocation; experimentation is outside this task's allocation model.", "- No Gemini calls were made. No final output.csv was generated."]
    (args.out / "readiness_diagnostic.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (args.out / "candidate_coverage.md").write_text("\n".join(lines[lines.index("## Candidate and decision coverage")-1:]) + "\n", encoding="utf-8")
    print(f"candidates={len(candidates)} cases={len(data.requests)} decisions={len(decisions)} blocked={len(blocked)} audits={dict(audit_status)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
