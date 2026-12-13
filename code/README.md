# CAMPAIGN LEDGER — Solution README

Deterministic, cutoff-aware campaign allocation agent, independent auditor, and multi-dimensional evaluator for HackerRank Orchestrate December 2026 ("Are the Campaigns Working?").

## Requirements

- Python 3.11+ (tested on Python 3.14; uses Python standard library only — no third-party packages required).
- See `requirements.txt`.

## Reproducing `output.csv` and Evaluation Reports

From the repository root, run one canonical command:

```bash
python3 code/main.py --dataset dataset --artifacts internal-artifacts --output output.csv --evaluation evaluation
```

When running directly inside the extracted `code.zip` root (where `main.py` is in the current directory):

```bash
python3 main.py --dataset /path/to/dataset --artifacts internal-artifacts --output output.csv --evaluation evaluation
```

### Pipeline Execution Order

1. `creative_main.py`: Builds creative inventory, observations, coverage, recommendations, A/B integrity, and future test proposals into `--artifacts`.
2. `safety_review_main.py`: Re-runs independent safety audit across all 500 cases and fails closed if any funded decision lacks passing cutoff-resolved evidence.
3. `blocker_analysis_main.py`: Reconciles all 102 unallocated decisions and verifies zero optimizer misses.
4. `submission_main.py`: Generates and validates the 500-row `output.csv` against `dataset/output_json.md`.
5. `evaluation/main.py`: Independently parses and validates the written `output.csv` and writes all evaluation and usage reports.

You can also run the standalone CSV evaluator against an existing CSV:

```bash
python3 code/evaluation/main.py --dataset dataset --artifacts internal-artifacts --csv output.csv --evaluation evaluation
```

## Decision Classifications

- `VALIDATED_FUNDED` (398): Funded allocation passing all constraints and independent audit.
- `VERIFIED_NO_FEASIBLE` (2): All eligible evidenced candidates evaluated and failed mandatory constraints/economics (`audit=pass`).
- `SAFELY_BLOCKED_PENDING_EVIDENCE` (14): Withheld pending effective scope/ad spend cap at cutoff (`audit=pending`).
- `REVIEW_REQUIRED` (44): Counting-unit or report-definition ambiguity requiring human semantic review (`audit=ambiguous`).
- `SAFELY_BLOCKED_EVIDENCE_INCOMPLETE` (42): Missing explicit per-outcome contribution/incentive economics (`audit=unavailable`).

## Model Costs and Nondeterminism

- The entire 500-case pipeline is **100% deterministic** (verified byte-for-byte identical across `PYTHONHASHSEED=1` and `PYTHONHASHSEED=77`) and uses exact `Decimal` arithmetic.
- **Model calls / tokens / cost**: 0 provider calls, 0 prompt tokens, 0 completion tokens, USD 0 (`evaluation/usage_report.md`).
