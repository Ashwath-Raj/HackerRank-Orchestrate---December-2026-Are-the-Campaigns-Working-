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
    write_evaluation_reports,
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
    summary = write_evaluation_reports(a.evaluation, case_evals, summary, artifacts_dir=a.artifacts)
    verdicts = summary["verdict_counts"]

    print(
        f"output={a.output} rows={len(written)} columns={len(COLUMNS)} "
        f"verdicts={verdicts} audits={summary['audit_status_counts']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
