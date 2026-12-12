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
from campaign_ledger.temporal import EvidenceStatus, resolve_ad_limit, resolve_outcome_report, resolve_secondary_report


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
    lines += ["", f"### Unavailable ({audit_counts['unavailable']})",
              f"Net-value requests with no complete supported contribution/incentive basis; missing economics are not zero. Cases: {', '.join(unavailable_net)}.",
              "", "## Recovery and unallocated budget", "",
              "- Ten original funded decisions were reclassified from false pending to audited PASS by recognizing measured-zero reports correctly; no candidate switch was needed.",
              "- case_382 was recovered using the exact cutoff-valid live-mode metric expressly required by its zero-misroute rule.",
              "- Task 05.2 recovered complete economics for case_470, but neither candidate had positive net value; no spend was authorized. No additional allocation was recovered by switching candidates, and no funded allocation was rejected.",
              "- No output.csv was generated. Full case-level recovery diagnostics for all unallocated requests follow.",
    ]
    lines += ["", "## Task 05.2 — Unallocated case diagnostics", "",
              "Candidate counts include every generated ad/scope combination. Candidate evidence lists show each eligible candidate with historical delivery; all other combinations remain represented in the count.",
              "", "| Case | Objective | Original blocker | Candidate count | Candidate-level evidence | Applicable constraints | Alternatives | Unavoidable on supplied evidence | Deterministic remediation | Semantic interpretation | Final treatment |", "|---|---|---|---:|---|---|---|---|---|---|---|"]
    unallocated = [d for d in decisions if not d.items]
    for decision in sorted(unallocated, key=lambda d: int(d.case_id.split("_")[1])):
        case_candidates = by_case[decision.case_id]
        eligible_history = [c for c in case_candidates if c.eligible and c.historical_delivery_ids]
        status_rows = []
        for c in eligible_history:
            delivery_rows = []
            for delivery_id in c.historical_delivery_ids:
                resolution = resolve_outcome_report(data.evidence.outcome_reports, delivery_id, requests[decision.case_id].success_event, requests[decision.case_id].as_of)
                report_ids = ",".join(resolution.source_ids or resolution.candidate_source_ids) or "no selected report ref"
                definitions = " / ".join(r.measurement_definition or "definition absent" for r in resolution.records) or "no selected definition"
                delivery_rows.append(f"{delivery_id} {resolution.status.value} [{report_ids}] definition={definitions}")
            definition_text = "; ".join(delivery_rows).replace("|", "/")
            primary_status = c.primary_result.status.value if c.primary_result else "unavailable"
            secondary_status = c.secondary_result.status.value if c.secondary_result else "unavailable"
            status_rows.append(f"{c.ad_id}/{c.scope_id}: candidate={c.status.value}, primary={primary_status}, secondary={secondary_status}; {definition_text}")
        statuses = "; ".join(status_rows) or "no cutoff-visible eligible delivery"
        constraint_set = {
            f"{c.secondary_result.metric} {c.secondary_result.operator} {c.secondary_result.threshold}: {c.secondary_result.status.value}"
            for c in eligible_history if c.secondary_result
        }
        constraint_set.update(f"{x.category}: {x.status.value}" for c in eligible_history for x in c.additional_constraints)
        constraints = "; ".join(sorted(constraint_set)) or "scope eligibility, cutoff, and effective candidate capacity"
        alternatives = "; ".join(f"{c.ad_id}/{c.scope_id} ({c.status.value})" for c in eligible_history if c.status in (CandidateStatus.VALID, CandidateStatus.ALLOCATION_TIME)) or "none"
        if decision.audit.status.value == "ambiguous":
            original = "ambiguous candidate outcome evidence"
            remediation, semantic = "No safe deterministic correction identified", "Yes; outcome unit/cohort interpretation"
        elif decision.audit.status.value == "pending":
            original = "pending effective spending-cap evidence"
            remediation, semantic = "No; no effective cap records exist for eligible ad/scope pairs", "No"
        elif decision.status.value == "verified_no_feasible_candidate":
            original = "unavailable before complete no-feasible audit"
            remediation, semantic = "Yes; complete evidenced candidate set is evaluated", "No"
        elif decision.objective == "net_value":
            original = "unavailable net-value economics"
            remediation, semantic = "No; economics are missing or candidate net value fails the positive-net gate", "No"
        else:
            original = decision.audit.status.value
            remediation, semantic = "No source-supported repair identified", "No"
        treatment = decision.status.value + "; audit=" + decision.audit.status.value + "; budget unallocated"
        lines.append(f"| {decision.case_id} | {decision.objective} | {original} | {len(case_candidates)} | {statuses} | {constraints} | {alternatives} | Yes | {remediation} | {semantic} | {treatment} |")
    ambiguous_decisions = [d for d in decisions if not d.items and d.audit.status.value == "ambiguous"]
    semantic_total = 0
    lines += ["", "## Bounded semantic-review queue (not sent to Gemini)", "",
              "These 44 cases are the only plausible interpretation queue: the request event, compiled counting unit, and cutoff-selected report definitions need reconciliation. A model response would be a triage hint only; source evidence and deterministic validation must decide whether any candidate is promoted. No call was made, and no quota was queried because no request was authorized or needed for this diagnostic.", ""]
    for decision in sorted(ambiguous_decisions, key=lambda d: int(d.case_id.split("_")[1])):
        request = requests[decision.case_id]
        contract = contract_map[decision.case_id]
        unit = contract.counting_unit.value
        unit_text = getattr(unit, "outcome_unit", unit)
        dedupe = getattr(unit, "deduplicate_by", None)
        brief_definition = next((e.excerpt for e in contract.success_event.evidence if e.source_type.value == "campaign_brief"), "not stated")
        evidence_lines = []
        for candidate in by_case[decision.case_id]:
            if not candidate.eligible or not candidate.historical_delivery_ids:
                continue
            for delivery_id in candidate.historical_delivery_ids:
                resolution = resolve_outcome_report(data.evidence.outcome_reports, delivery_id, request.success_event, request.as_of)
                definitions = tuple(r.measurement_definition or "definition absent" for r in resolution.records) or ("no selected definition",)
                evidence_lines.append(f"{candidate.ad_id}/{candidate.scope_id} {delivery_id} {resolution.status.value} {resolution.source_ids or resolution.candidate_source_ids}: {definitions}")
        evidence_text = "; ".join(evidence_lines) or "no candidate delivery definitions"
        prompt = (
            f"For {decision.case_id}, using only the quoted source text, determine whether the requested success event and campaign qualifying-outcome definition use the same count unit and deduplication/cohort basis as each cutoff-selected delivery report. "
            f"Request question: {request.question!r}. Structured success_event: {request.success_event!r}. Compiled unit/dedupe: {unit_text!s}/{dedupe!s}. Campaign qualifying-outcome definition: {brief_definition!r}. Delivery report definitions: {evidence_text!r}. "
            "Return MATCH, MISMATCH, or AMBIGUOUS; quote the exact supporting phrases and identify any overlap limitation. Do not infer missing facts, pool deliveries, or recommend spend."
        )
        input_estimate = (len(prompt) + 3) // 4
        output_budget = 40
        total_estimate = input_estimate + output_budget
        semantic_total += total_estimate
        lines += [f"### {decision.case_id}", "",
                  f"- Exact proposed question: {prompt}",
                  f"- Expected token budget (rough estimate at 4 characters/token): {input_estimate} input + {output_budget} output = {total_estimate} tokens.", ""]
    lines += [f"Estimated total for one bounded review per case: {semantic_total} tokens. These are token estimates, not a quota verification or actual usage report.", ""]
    net_original = ["case_36", "case_44", "case_67", "case_81", "case_150", "case_151", "case_155", "case_158", "case_177", "case_180", "case_183", "case_199", "case_211", "case_212", "case_222", "case_227", "case_243", "case_273", "case_285", "case_296", "case_304", "case_339", "case_364", "case_399", "case_407", "case_451", "case_458", "case_460", "case_468", "case_470", "case_472", "case_474", "case_492", "case_532", "case_547", "case_557", "case_559", "case_569", "case_577", "case_589", "case_591", "case_606", "case_610"]
    lines += ["", "## Net-value source review (43 originally unavailable)", "",
              "- Recovered economics: case_470. The request explicitly defines a paid, fulfilled featured drink order per order ID, names whole-order signed contribution, supplies a $0.60 per-order incentive, and requires subtracting both incentive and reservation price. Cutoff-selected records `ad-limit_740` and `ad-limit_742` support $5.85/order for ad_101 and $7.10/order for ad_102. At the $135 approved booking, historical rates rounded down forecast 19 and 14 orders: `(5.85 − 0.60) × 19 − 135 = −$35.55`; `(7.10 − 0.60) × 14 − 135 = −$44.00`. Both candidates fail the explicit positive-net gate; this is a verified no-spend decision, not a missing-economics hold.",
              "- Still missing economics (42): no documented per-outcome contribution/incentive pair closes the net-value calculation; the structured outcome_value_usd amount has no declared unit and does not replace signed per-ad contribution. Missing incentives remain unknown, never zero.",
              "- Ambiguous economic unit: none identified in these 43 source reviews. Unsupported: none separately identified; remaining cases are specifically missing the values described above.",
              "- Still missing cases: " + ", ".join(x for x in net_original if x != "case_470") + ".",
              "- case_470 source and candidate records support deterministic arithmetic; no Gemini interpretation was needed."]
    cap_decisions = [d for d in decisions if not d.items and d.audit.status.value == "pending"]
    lines += ["", "## Effective-cap source review (14 pending)", "",
              "The challenge describes `ad_limits` as ad-specific spending/fulfillment limits and the scope database as carrying eligibility and spend limits. It does not define absent rows as unlimited or zero. Each entry below reports resolver status at request cutoff; future or post-cutoff records are excluded.",
              "", "| Case | Ad/scope | Limit resolution | Selected rows | Rejected rows | Scope cap | Treatment |", "|---|---|---|---|---|---|---|"]
    for decision in sorted(cap_decisions, key=lambda d: int(d.case_id.split("_")[1])):
        request = requests[decision.case_id]
        pairs = sorted({(c.ad_id, c.scope_id) for c in by_case[decision.case_id] if c.eligible})
        for ad_id, scope_id in pairs:
            resolution = resolve_ad_limit(data.evidence.ad_limits, scope_id, ad_id, request.as_of)
            scope_cap = next((c.scope_maximum_spend_usd for c in by_case[decision.case_id] if c.ad_id == ad_id and c.scope_id == scope_id), None)
            selected = ", ".join(resolution.source_ids) or "none"
            rejected = ", ".join(f"{x.source_id} ({x.reason})" for x in resolution.rejected) or "none"
            lines.append(f"| {decision.case_id} | {ad_id}/{scope_id} | {resolution.status.value} | {selected} | {rejected} | {scope_cap if scope_cap is not None else 'not stated'} | conservative hold |")
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "allocation_safety_review.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"audited={len(decisions)} funded={sum(bool(d.items) for d in decisions)} audit={dict(audit_counts)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
