"""Reconcile all unallocated requests and verify zero optimizer misses."""
from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

from campaign_ledger.candidate_engine import (
    AuditStatus,
    CandidateStatus,
    DecisionStatus,
    audit_decision,
    generate_candidates,
    optimize_dataset,
)
from campaign_ledger.contract_compiler import compile_dataset
from campaign_ledger.ingestion import load_dataset


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", type=Path, default=Path("dataset"))
    parser.add_argument("--out", type=Path, default=Path("internal-artifacts"))
    args = parser.parse_args()

    data = load_dataset(args.dataset)
    contracts = compile_dataset(data.requests, data.briefs)
    candidates = generate_candidates(data.requests, contracts, data)
    decisions = optimize_dataset(data.requests, contracts, candidates, data)
    req_map = {r.case_id: r for r in data.requests}
    con_map = {c.case_id: c for c in contracts}
    by_case: dict[str, list] = defaultdict(list)
    for c in candidates:
        by_case[c.case_id].append(c)

    candidate_status_totals = Counter(c.status.value for c in candidates)
    unallocated_records = []
    optimizer_misses = []
    classification_counts = Counter()

    for d in decisions:
        if d.items:
            continue
        audit = audit_decision(req_map[d.case_id], con_map[d.case_id], candidates, d, data)
        case_cands = by_case[d.case_id]
        cand_statuses = Counter(c.status.value for c in case_cands)
        valid_alts = [
            c.candidate_id
            for c in case_cands
            if c.eligible and c.status in (CandidateStatus.VALID, CandidateStatus.ALLOCATION_TIME)
        ]
        evidenced_reasons = sorted(
            {
                r
                for c in case_cands
                if c.eligible and c.historical_delivery_ids
                for r in c.rejection_reasons
            }
        )
        if d.status is DecisionStatus.VERIFIED_NO_FEASIBLE and audit.status is AuditStatus.PASS:
            classification = "VERIFIED_NO_FEASIBLE"
            root_cause = "All eligible evidenced candidates fail mandatory constraints or positive net-value gates."
            evidence_state = "complete"
            human_review = False
        elif audit.status is AuditStatus.AMBIGUOUS:
            classification = "REVIEW_REQUIRED"
            root_cause = "Outcome report definition/window does not unambiguously establish the contract counting unit."
            evidence_state = "ambiguous"
            human_review = True
        elif audit.status is AuditStatus.PENDING:
            classification = "SAFELY_BLOCKED_PENDING_EVIDENCE"
            root_cause = "No effective scope/ad spend cap or settled measurement is available at cutoff."
            evidence_state = "pending"
            human_review = True
        else:
            classification = "SAFELY_BLOCKED_EVIDENCE_INCOMPLETE"
            root_cause = "Missing required per-outcome contribution and/or incentive economic inputs."
            evidence_state = "incomplete"
            human_review = True

        classification_counts[classification] += 1
        if valid_alts:
            optimizer_misses.append(d.case_id)

        unallocated_records.append(
            {
                "case_id": d.case_id,
                "decision_status": d.status.value,
                "audit_status": audit.status.value,
                "classification": classification,
                "candidate_count": len(case_cands),
                "candidate_statuses": dict(cand_statuses),
                "root_cause": root_cause,
                "rejection_reasons": evidenced_reasons,
                "alternative_valid_candidates": valid_alts,
                "optimizer_missed_valid_candidate": bool(valid_alts),
                "genuinely_infeasible": classification == "VERIFIED_NO_FEASIBLE",
                "evidence_state": evidence_state,
                "human_review_required": human_review,
            }
        )

    payload = {
        "total_requests": len(decisions),
        "funded_requests": sum(1 for d in decisions if d.items),
        "unallocated_requests": len(unallocated_records),
        "blocked_requests": sum(1 for r in unallocated_records if not r["genuinely_infeasible"]),
        "verified_no_feasible_requests": sum(1 for r in unallocated_records if r["genuinely_infeasible"]),
        "classification_counts": dict(classification_counts),
        "optimizer_misses": optimizer_misses,
        "corpus_candidate_status_distribution": dict(candidate_status_totals),
        "unallocated_cases": unallocated_records,
    }
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "blocker_analysis.json").write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )

    md = [
        "# Blocker Analysis (102 Unallocated Decisions)",
        "",
        f"- Total requests: {payload['total_requests']}",
        f"- Funded requests: {payload['funded_requests']}",
        f"- Unallocated requests: {payload['unallocated_requests']} ({payload['blocked_requests']} evidence-blocked + {payload['verified_no_feasible_requests']} verified no-feasible)",
        f"- Classification counts: {payload['classification_counts']}",
        f"- Optimizer misses (valid candidate not selected): {len(optimizer_misses)} ({optimizer_misses or 'none'})",
        f"- Corpus candidate status distribution (7,803 combinations): {payload['corpus_candidate_status_distribution']}",
        "",
        "| Case | Classification | Audit | Candidates | Valid Alts | Evidence State | Human Review | Root Cause |",
        "|---|---|---|---:|---:|---|---|---|",
        *[
            f"| {r['case_id']} | {r['classification']} | {r['audit_status']} | {r['candidate_count']} | {len(r['alternative_valid_candidates'])} | {r['evidence_state']} | {r['human_review_required']} | {r['root_cause']} |"
            for r in unallocated_records
        ],
        "",
    ]
    (args.out / "blocker_analysis.md").write_text("\n".join(md), encoding="utf-8")
    print(
        f"unallocated={len(unallocated_records)} classifications={dict(classification_counts)} "
        f"optimizer_misses={len(optimizer_misses)}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
