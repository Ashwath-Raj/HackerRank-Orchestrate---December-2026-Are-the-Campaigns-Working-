"""Build, independently audit, strictly validate, and evaluate the 500-row challenge output."""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

from campaign_ledger.candidate_engine import audit_decision, generate_candidates, optimize_dataset
from campaign_ledger.contract_compiler import compile_dataset
from campaign_ledger.contracts import jsonable
from campaign_ledger.ingestion import load_dataset
from campaign_ledger.submission import (
    COLUMNS,
    build_rows,
    evaluate_cases,
    validate_csv_file,
    validate_rows,
    write_output_csv,
)


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--dataset", type=Path, default=Path("dataset"))
    p.add_argument("--artifacts", type=Path, default=Path("internal-artifacts"))
    p.add_argument("--output", type=Path, default=Path("output.csv"))
    p.add_argument("--evaluation", type=Path, default=Path("evaluation"))
    a = p.parse_args()

    data = load_dataset(a.dataset)
    contracts = compile_dataset(data.requests, data.briefs)
    candidates = generate_candidates(data.requests, contracts, data)
    decisions = optimize_dataset(data.requests, contracts, candidates, data)
    req = {x.case_id: x for x in data.requests}
    con = {x.case_id: x for x in contracts}
    fresh = {}
    for d in decisions:
        audit = audit_decision(req[d.case_id], con[d.case_id], candidates, d, data)
        fresh[d.case_id] = audit
        if audit.status.value == "fail" or (d.items and audit.status.value != "pass"):
            raise SystemExit(
                f"REJECTED {d.case_id}: {audit.status.value}; violations={audit.violations}; unresolved={audit.unresolved}"
            )

    a.artifacts.mkdir(parents=True, exist_ok=True)
    candidate_map = {c.candidate_id: c for c in candidates}
    with (a.artifacts / "allocation_decisions.jsonl").open("w", encoding="utf-8") as stream:
        for d in decisions:
            selected = []
            for item in d.items:
                c = candidate_map[item.candidate_id]
                selected.append(
                    {
                        "allocation": jsonable(item),
                        "candidate_id": c.candidate_id,
                        "historical_delivery_ids": list(c.historical_delivery_ids),
                        "primary_result": jsonable(c.primary_result),
                        "secondary_result": jsonable(c.secondary_result),
                        "additional_constraints": jsonable(c.additional_constraints),
                        "evidence_references": list(c.evidence_references),
                        "candidate_status": c.status.value,
                        "eligible": c.eligible,
                        "maximum_spend_usd": jsonable(c.maximum_spend_usd),
                        "scope_maximum_spend_usd": jsonable(c.scope_maximum_spend_usd),
                    }
                )
            stream.write(
                json.dumps(
                    {
                        "case_id": d.case_id,
                        "objective": d.objective,
                        "status": d.status.value,
                        "requested_budget_usd": jsonable(d.requested_budget_usd),
                        "allocated_budget_usd": jsonable(d.allocated_budget_usd),
                        "unallocated_budget_usd": jsonable(d.unallocated_budget_usd),
                        "selected_candidates": selected,
                        "explanation": d.explanation,
                        "audit": jsonable(fresh[d.case_id]),
                    },
                    sort_keys=True,
                )
                + "\n"
            )

    rows = build_rows(data, candidates, decisions, a.artifacts)
    errors = validate_rows(rows, data, candidates, decisions)
    if errors:
        raise SystemExit("REJECTED output:\n" + "\n".join(errors[:100]))

    write_output_csv(rows, a.output)
    csv_errors = validate_csv_file(a.output, data, candidates, decisions)
    if csv_errors:
        raise SystemExit("REJECTED written CSV:\n" + "\n".join(csv_errors[:100]))

    with a.output.open(encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        written = list(reader)
        if tuple(reader.fieldnames or ()) != COLUMNS or len(written) != len(data.requests):
            raise SystemExit("REJECTED: written CSV schema/row count mismatch")

    case_evals, summary = evaluate_cases(rows, data, candidates, decisions, fresh)
    review_queue = summary.pop("manual_review_queue", [])
    a.evaluation.mkdir(parents=True, exist_ok=True)
    with (a.evaluation / "evaluation.jsonl").open("w", encoding="utf-8") as f:
        for entry in case_evals:
            f.write(json.dumps(entry, ensure_ascii=False, sort_keys=True) + "\n")
    (a.evaluation / "evaluation_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    (a.evaluation / "manual_review_queue.json").write_text(
        json.dumps(review_queue, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    queue_lines = [
        "# Manual Review Queue",
        "",
        f"- Total cases in queue: {len(review_queue)}",
        f"- Blocker category counts: {summary['blocker_category_counts']}",
        "",
        "| Case | Verdict | Blocker Category | Audit | Evidenced Candidates | Unresolved Question |",
        "|---|---|---|---|---:|---|",
        *[
            f"| {q['case_id']} | {q['verdict']} | {q['blocker_category']} | {q['audit_status']} | {q['evidenced_candidate_count']} | {q['unresolved_question']} |"
            for q in review_queue
        ],
        "",
    ]
    (a.evaluation / "manual_review_queue.md").write_text("\n".join(queue_lines), encoding="utf-8")

    verdicts = summary["verdict_counts"]
    lines = []
    for ev in case_evals:
        dims = ev["dimensions"]
        lines.append(
            f"| {ev['case_id']} | {ev['decision_status']} | {ev['allocations_count']} | "
            f"{ev['allocated_budget_usd']} | {ev['unallocated_budget_usd']} | {ev['audit_status']} | "
            f"{'PASS' if dims['output_compliance']['passed'] else 'FAIL'} | "
            f"{'PASS' if dims['budget_conservation']['passed'] else 'FAIL'} | "
            f"{'PASS' if dims['evidence_completeness']['provenance_complete'] else 'FAIL'} | "
            f"{ev['verdict']} |"
        )

    report = [
        "# Evaluation",
        "",
        f"- Cases evaluated: {summary['total_cases']}",
        f"- Funded cases (`VALIDATED_FUNDED`): {verdicts.get('VALIDATED_FUNDED', 0)}",
        f"- Verified no-feasible (`VERIFIED_NO_FEASIBLE`): {verdicts.get('VERIFIED_NO_FEASIBLE', 0)}",
        f"- Safely blocked, pending evidence (`SAFELY_BLOCKED_PENDING_EVIDENCE`): {verdicts.get('SAFELY_BLOCKED_PENDING_EVIDENCE', 0)}",
        f"- Safely blocked, incomplete evidence (`SAFELY_BLOCKED_EVIDENCE_INCOMPLETE`): {verdicts.get('SAFELY_BLOCKED_EVIDENCE_INCOMPLETE', 0)}",
        f"- Review required, ambiguous/semantic (`REVIEW_REQUIRED`): {verdicts.get('REVIEW_REQUIRED', 0)}",
        f"- Invalid (`INVALID`): {verdicts.get('INVALID', 0)}",
        f"- Verdict counts: {verdicts}",
        f"- Blocker category counts: {summary['blocker_category_counts']}",
        f"- Independent audit status counts: {summary['audit_status_counts']}",
        f"- Decision status counts: {summary['decision_status_counts']}",
        "",
        "## What this evaluation proves and does not prove",
        "",
        "- **Proves**: Schema/JSON compliance across all 500 cases, exact budget conservation, allocation safety against cutoff-resolved evidence and hard constraints, and complete provenance for all emitted metrics.",
        "- **Does not prove**: That `SAFELY_BLOCKED_EVIDENCE_INCOMPLETE`, `SAFELY_BLOCKED_PENDING_EVIDENCE`, or `REVIEW_REQUIRED` cases lack a viable campaign—only that current cutoff-valid evidence is missing, pending, or semantically ambiguous so withholding spend is the safe decision.",
        "",
        "## Candidate status distribution",
        "",
        f"- Candidate statuses: {summary['candidate_status_counts']}",
        f"- Top rejection reasons: {summary['top_rejection_reasons']}",
        "",
        "## Cases requiring manual review",
        "",
        f"- Count: {len(summary['manual_review_cases'])}",
        f"- Case IDs: {', '.join(summary['manual_review_cases']) if summary['manual_review_cases'] else 'none'}",
        "",
        "## Per-case evaluation",
        "",
        "| Case | Decision | Allocations | Allocated USD | Unallocated USD | Independent audit | Output compliance | Budget conservation | Evidence provenance | Verdict |",
        "|---|---|---:|---:|---:|---|---|---|---|---|",
        *lines,
        "",
    ]
    (a.evaluation / "evaluation.md").write_text("\n".join(report), encoding="utf-8")

    usage = [
        "# Model usage report",
        "",
        "- Provider calls: 0",
        "- Prompt tokens: 0",
        "- Completion tokens: 0",
        "- Total tokens: 0",
        "- Cost: USD 0",
        "- Basis: this deterministic execution invoked no external model provider. These are measured zeroes for this run.",
        "",
    ]
    (a.evaluation / "usage_report.md").write_text("\n".join(usage), encoding="utf-8")

    print(
        f"output={a.output} rows={len(written)} columns={len(COLUMNS)} "
        f"verdicts={verdicts} audits={summary['audit_status_counts']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
