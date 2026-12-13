"""Standalone CSV contract validator and 500-case evaluation runner."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

CODE_ROOT = Path(__file__).resolve().parent.parent
if str(CODE_ROOT) not in sys.path:
    sys.path.insert(0, str(CODE_ROOT))

from campaign_ledger.candidate_engine import audit_decision, generate_candidates, optimize_dataset
from campaign_ledger.contract_compiler import compile_dataset
from campaign_ledger.ingestion import load_dataset
from campaign_ledger.submission import (
    evaluate_cases,
    parse_csv_rows,
    validate_rows,
    write_evaluation_reports,
)


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate generated output.csv and evaluate all scored requests.")
    parser.add_argument("--dataset", type=Path, default=Path("dataset"), help="dataset directory")
    parser.add_argument("--artifacts", type=Path, default=Path("internal-artifacts"), help="internal artifacts directory")
    parser.add_argument("--csv", type=Path, default=Path("output.csv"), help="generated output CSV path")
    parser.add_argument("--evaluation", type=Path, default=Path("evaluation"), help="evaluation output directory")
    args = parser.parse_args()

    try:
        parsed_rows = parse_csv_rows(args.csv)
    except ValueError as exc:
        print(f"REJECTED CSV: {exc}", file=sys.stderr)
        return 1

    data = load_dataset(args.dataset)
    contracts = compile_dataset(data.requests, data.briefs)
    candidates = generate_candidates(data.requests, contracts, data)
    decisions = optimize_dataset(data.requests, contracts, candidates, data)
    req_map = {r.case_id: r for r in data.requests}
    con_map = {c.case_id: c for c in contracts}
    fresh = {
        d.case_id: audit_decision(req_map[d.case_id], con_map[d.case_id], candidates, d, data)
        for d in decisions
    }

    errors = validate_rows(parsed_rows, data, candidates, decisions)
    if errors:
        print("REJECTED CSV validation:\n" + "\n".join(errors[:100]), file=sys.stderr)
        return 1

    case_evals, summary = evaluate_cases(parsed_rows, data, candidates, decisions, fresh)
    summary = write_evaluation_reports(args.evaluation, case_evals, summary, artifacts_dir=args.artifacts)
    if summary["verdict_counts"].get("INVALID", 0) > 0:
        print(f"REJECTED evaluation: invalid cases found: {summary['verdict_counts']}", file=sys.stderr)
        return 1

    print(
        f"evaluated={summary['total_cases']} csv={args.csv} "
        f"verdicts={summary['verdict_counts']} audits={summary['audit_status_counts']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
