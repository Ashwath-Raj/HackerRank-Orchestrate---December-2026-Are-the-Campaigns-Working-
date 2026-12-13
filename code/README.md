# CAMPAIGN LEDGER — Solution README

Deterministic, cutoff-aware campaign allocation agent, independent auditor, and multi-dimensional evaluator for HackerRank Orchestrate December 2026 ("Are the Campaigns Working?").

## Requirements

- Python 3.11+ (tested on Python 3.14; uses Python standard library only — no third-party packages required).
- See `requirements.txt`.

## Reproducing `output.csv` and Evaluation Reports

From the repository root (or from an extracted `code/` directory, passing `--dataset <path-to-dataset>`):

```bash
PYTHONPATH=code python3 code/creative_main.py --dataset dataset --out internal-artifacts
PYTHONPATH=code python3 code/safety_review_main.py --dataset dataset --out internal-artifacts
PYTHONPATH=code python3 code/submission_main.py --dataset dataset --artifacts internal-artifacts --output output.csv --evaluation evaluation
```

When running directly inside the extracted `code.zip` root (where `submission_main.py` is in the current directory):

```bash
python3 creative_main.py --dataset /path/to/dataset --out internal-artifacts
python3 safety_review_main.py --dataset /path/to/dataset --out internal-artifacts
python3 submission_main.py --dataset /path/to/dataset --artifacts internal-artifacts --output output.csv --evaluation evaluation
```

## How Comparisons and Creative Evidence Are Used

- **Completed A/B comparisons (`experiment_integrity.jsonl`)**: Temporal cutoffs (`as_of`) are applied to every delivery and report. Repeated deliveries are never pooled without proof of cohort disjointness. Descriptive or unresolved comparisons are reported in `comparisons_json` with explicit limitations and never as causal proof.
- **Proposed tests (`experiment_proposals.jsonl`)**: Future test proposals are emitted with `status: "proposed"`, `comparison_id: null`, explicit `decision_rule`, and documented `estimated_cost_usd`, `available_for_test_usd`, `fits_budget`, and `fits_deadline` when supported by source data. Test costs are never deducted from rollout allocations.
- **Creative recommendations (`creative_recommendations.jsonl`)**: Grounded in inspected media (`media/`) and video segment timestamps (`video_segment_metrics.sqlite`), never overriding allocation constraints.

## How the Evaluator Reviews Decisions

1. **Independent Safety Audit (`audit_decision`)**: Recomputes budget conservation, eligibility, cutoff-resolved primary/secondary metrics, signed contribution/incentive economics, effective ad/scope caps, capacity limits, and hard constraints from source data.
2. **Multi-Dimensional Evaluation (`evaluate_cases`)**: Evaluates each of the 500 cases across output compliance, budget conservation, allocation safety, evidence completeness/provenance, and decision validity, assigning explicit verdicts (`VALIDATED_FUNDED`, `VERIFIED_NO_FEASIBLE`, `SAFELY_BLOCKED_PENDING_EVIDENCE`, `SAFELY_BLOCKED_EVIDENCE_INCOMPLETE`, `REVIEW_REQUIRED`, `INVALID`) and generating `evaluation/manual_review_queue.md`.

## Model Costs and Nondeterminism

- The entire 500-case pipeline is **100% deterministic** and uses exact `Decimal` arithmetic.
- **Model calls / tokens / cost**: 0 provider calls, 0 prompt tokens, 0 completion tokens, USD 0 (`evaluation/usage_report.md`).
