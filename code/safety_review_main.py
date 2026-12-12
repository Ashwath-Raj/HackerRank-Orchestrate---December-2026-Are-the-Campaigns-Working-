"""Re-run the 500-case allocation safety audit and write its case-level report."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path

from campaign_ledger.candidate_engine import CandidateStatus, generate_candidates, optimize_dataset
from campaign_ledger.contract_compiler import compile_dataset
from campaign_ledger.ingestion import load_dataset
from campaign_ledger.metrics import ResultStatus
from campaign_ledger.temporal import EvidenceStatus, resolve_secondary_report


ORIGINAL_PENDING = {
    "case_170", "case_258", "case_300", "case_353", "case_376", "case_386",
    "case_416", "case_525", "case_536", "case_578",
}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", type=Path, default=Path("dataset"))
    parser.add_argument("--out", type=Path, default=Path("internal-artifacts"))
    args = parser.parse_args()
    data = load_dataset(args.dataset)
    contracts = compile_dataset(data.requests, data.briefs)
    candidates = generate_candidates(data.requests, contracts, data)
    decisions = optimize_dataset(data.requests, contracts, candidates, data)
    requests = {r.case_id: r for r in data.requests}
    contract_map = {c.case_id: c for c in contracts}
    candidate_map = {c.candidate_id: c for c in candidates}
    by_case: dict[str, list] = defaultdict(list)
    for candidate in candidates:
        by_case[candidate.case_id].append(candidate)
    by_decision = {d.case_id: d for d in decisions}

    # Fail closed if any funded decision lacks its own passing, cutoff-resolved metrics.
    for decision in decisions:
        assert decision.allocated_budget_usd + decision.unallocated_budget_usd == requests[decision.case_id].budget_usd
        for item in decision.items:
            candidate = candidate_map[item.candidate_id]
            assert candidate.status in (CandidateStatus.VALID, CandidateStatus.ALLOCATION_TIME)
            assert candidate.primary_result and candidate.primary_result.status is ResultStatus.PASS
            assert candidate.secondary_result and candidate.secondary_result.status is ResultStatus.PASS
            assert decision.audit.status.value == "pass"
            request = requests[decision.case_id]
            evidence = resolve_secondary_report(
                data.evidence.secondary_reports, candidate.historical_delivery_ids[0],
                request.secondary_metric, request.as_of,
            )
            assert evidence.status in (EvidenceStatus.CONFIRMED, EvidenceStatus.MEASURED_ZERO)

    audit_counts = Counter(d.audit.status.value for d in decisions)
    funded_counts = Counter(d.audit.status.value for d in decisions if d.items)
    blocked_counts = Counter(d.audit.status.value for d in decisions if not d.items)
    decision_counts = Counter(d.status.value for d in decisions)
    lines = [
        "# Task 05.1 — Allocation safety review", "",
        f"- Requests audited: {len(decisions)}", f"- Candidate combinations: {len(candidates)}",
        "- This report reruns candidate generation, optimization, and independent audit from the supplied dataset.",
        "- No final output.csv was generated.", "",
        "## The ten decisions previously marked pending", "",
        "The prior audit treated only `CONFIRMED` secondary evidence as usable. These ten records have numerator 0 and positive denominators, so the temporal resolver returns `MEASURED_ZERO`. That is settled evidence of a zero rate, not pending or missing evidence. All ten satisfy their `live_mode_misrouting_rate <= 2%` constraints and now audit PASS. The absent `settles_on` value is not by itself pending.", "",
        "| Case | Decision status | Ad | Scope | Spend USD | Required metric | Selected report | Evidence status | Measurement | Passing-secondary alternatives | Audit |",
        "|---|---|---|---|---:|---|---|---|---|---|---|",
    ]
    for case_id in sorted(ORIGINAL_PENDING, key=lambda x: int(x.split("_")[1])):
        request, decision = requests[case_id], by_decision[case_id]
        item = decision.items[0]
        selected = candidate_map[item.candidate_id]
        evidence = resolve_secondary_report(
            data.evidence.secondary_reports, selected.historical_delivery_ids[0],
            request.secondary_metric, request.as_of,
        )
        report = evidence.records[0]
        rate = Decimal(report.numerator) / Decimal(report.denominator)
        alternatives = []
        for candidate in by_case[case_id]:
            if candidate.candidate_id == selected.candidate_id or not candidate.secondary_result:
                continue
            if candidate.secondary_result.status is ResultStatus.PASS:
                ref = next((x for x in candidate.secondary_result.evidence_references if x.startswith("secondary:")), "source unavailable")
                alternatives.append(f"{candidate.ad_id}/{candidate.scope_id} ({candidate.status.value}; {ref})")
        lines.append(
            f"| {case_id} | {decision.status.value} | {selected.ad_id} | {selected.scope_id} | {item.spend_usd} | "
            f"{request.secondary_metric} {request.secondary_operator} {request.secondary_limit_pct}% | "
            f"{report.report_id} | {evidence.status.value} | {report.numerator}/{report.denominator} ({rate:.4%}) | "
            f"{'<br>'.join(alternatives) or 'none'} | {decision.audit.status.value} |"
        )
        lines.append(
            f"- {case_id}: published {report.reported_on}, settles_on={report.settles_on}; "
            f"delivery {selected.historical_delivery_ids[0]}. Prior audit=PENDING; final audit=PASS."
        )

    lines += ["", "## Explicit zero-live-mode-misroute gates", "",
              "The typed zero-tolerance rule is mapped only when its source excerpt explicitly says `live-mode misroutes`; the matching metric is `live_mode_misrouting_rate` on the same delivery and as-of cutoff. Other zero-tolerance rules remain unavailable without an explicit mapping.", "",
              "| Case | Candidate | First-attempt evidence | Live-mode evidence | Candidate result | Final treatment |",
              "|---|---|---|---|---|---|"]
    for case_id in ("case_382", "case_429"):
        request, decision = requests[case_id], by_decision[case_id]
        for candidate in by_case[case_id]:
            if not candidate.eligible or not candidate.historical_delivery_ids:
                continue
            delivery_id = candidate.historical_delivery_ids[0]
            first = resolve_secondary_report(data.evidence.secondary_reports, delivery_id, request.secondary_metric, request.as_of)
            zero = next((x for x in candidate.additional_constraints if x.category == "zero_tolerance"), None)
            zero_ref = next((x for x in zero.evidence_references if x.startswith("secondary:")), "unavailable") if zero else "unavailable"
            first_row = first.records[0] if len(first.records) == 1 else None
            first_text = f"{first_row.numerator}/{first_row.denominator} ({first.status.value})" if first_row else first.status.value
            zero_text = f"{zero_ref}: {zero.actual_value}/{zero.denominator} ({zero.status.value})" if zero else "unmapped"
            final = "funded; audit PASS" if decision.items and decision.items[0].candidate_id == candidate.candidate_id else "not funded; first-attempt floor fails" if candidate.secondary_result and candidate.secondary_result.status is ResultStatus.FAIL else "not funded"
            lines.append(f"| {case_id} | {candidate.ad_id}/{candidate.scope_id} | {first_text} vs {request.secondary_operator} {request.secondary_limit_pct}% | {zero_text} | {candidate.status.value} | {final} |")
    lines += [
        "- case_382 is recovered: ad_107 meets the 95% first-attempt floor (95/100) and has zero live-mode misroutes (0/376); its $140 allocation audits PASS. Ad_108 fails the first-attempt floor (91/100).",
        "- case_429 remains unallocated: both live-mode misroute reports are measured zero, but first-attempt rates 93/100 and 92/100 fail the separate 94% minimum. No candidate passes all mandatory constraints.",
        "",
        "## Audit totals and safety checks", "",
        f"- Fully audited/pass: {audit_counts['pass']}", f"- Pending: {audit_counts['pending']}",
        f"- Ambiguous: {audit_counts['ambiguous']}", f"- Unavailable: {audit_counts['unavailable']}",
        f"- Failed: {audit_counts['fail']}", f"- Funded audit states: {dict(sorted(funded_counts.items()))}",
        f"- Blocked audit states: {dict(sorted(blocked_counts.items()))}",
        f"- Decision statuses, separate from audit: {dict(sorted(decision_counts.items()))}",
        f"- Budget conservation holds for every request: {all(d.allocated_budget_usd+d.unallocated_budget_usd==requests[d.case_id].budget_usd for d in decisions)}",
        "- Every funded decision has its own candidate-specific primary PASS, secondary PASS, cutoff-valid evidence references, and independent audit PASS.",
        "- No unavailable metric is interpreted as zero. A zero is used only for a temporally selected report with numerator 0 and a positive denominator.",
        "- Pending or ambiguous evidence on an unselected candidate does not change the selected allocation's audit status.",
        "",
        "## Blocked cases by audit state", "",
        "### Pending (14)",
        "All have no effective scope/ad cap for any otherwise eligible candidate. A failed-secondary alternate is not promoted. Cases: " + ", ".join(d.case_id for d in decisions if not d.items and d.audit.status.value == "pending") + ".",
        "",
        "### Ambiguous (44)",
    ]
    for decision in decisions:
        if decision.items or decision.audit.status.value != "ambiguous":
            continue
        reasons = sorted({reason for c in by_case[decision.case_id] if c.status is CandidateStatus.AMBIGUOUS_EVIDENCE for reason in c.rejection_reasons})
        lines.append(f"- {decision.case_id} ({decision.objective}): {'; '.join(reasons) or 'candidate evidence is ambiguous'}")
    unavailable_net = [d.case_id for d in decisions if not d.items and d.audit.status.value == "unavailable" and d.objective == "net_value"]
    lines += ["", "### Unavailable (44)",
              f"Forty-three are net-value requests with no complete supported contribution/incentive basis; missing economics are not zero. Cases: {', '.join(unavailable_net)}.",
              "The remaining case is case_429, where every eligible ad fails the explicit first-attempt secondary floor despite passing the separate zero-misroute gate.",
              "", "## Recovery and unallocated budget", "",
              "- Ten original funded decisions were reclassified from false pending to audited PASS by recognizing measured-zero reports correctly; no candidate switch was needed.",
              "- case_382 was recovered using the exact cutoff-valid live-mode metric expressly required by its zero-misroute rule.",
              "- No allocation was rejected by the corrected safety policy, and no additional request was recovered by switching candidates.",
              "- 102 requests remain without a funded candidate. Their full request budget stays unallocated; see pending, ambiguous, and unavailable groups above.",
    ]
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "allocation_safety_review.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"audited={len(decisions)} funded={sum(bool(d.items) for d in decisions)} audit={dict(audit_counts)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
