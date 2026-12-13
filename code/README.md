# CAMPAIGN LEDGER — Solution README

Deterministic, cutoff-aware campaign allocation agent, optional Gemini semantic reviewer, independent auditor, and multi-dimensional evaluator for HackerRank Orchestrate December 2026 ("Are the Campaigns Working?").

## Architecture

**Gemini = semantic reasoning**; **Python = deterministic execution, validation, financial calculations, and final authority**.

1. `creative_main.py`: Deterministic media, video-segment, and A/B comparison extraction.
2. `safety_review_main.py`: Independent cutoff-aware safety audit across all 500 cases.
3. `blocker_analysis_main.py`: Reconciles all 102 unallocated cases and verifies zero optimizer misses.
4. `semantic_main.py` *(optional, `--enable-gemini`)*: Runs bounded, SHA-256-cached Gemini semantic analysis (`google-genai` SDK) over ambiguous (`REVIEW_REQUIRED`), creative, and multi-source synthesis tasks (`--gemini-max-cases` limits unique case IDs while retaining all eligible categories per selected case), validating every JSON response against strict schema, allowed `evidence_ids`, and forbidden financial/override rules.
5. `submission_main.py`: Serializes and validates `output.csv` against `dataset/output_json.md`.
6. `evaluation/main.py`: Independently validates `output.csv` and writes 5-dimension evaluation and API usage reports (`evaluation.md`, `usage_report.md`, `usage_report.json`).

## Requirements

- **Offline / deterministic mode**: Python 3.11+ standard library only.
- **Gemini-enabled mode (`--enable-gemini`)**: `google-genai>=1.0.0` (see `requirements.txt`), plus environment variables `GEMINI_API_KEY` and `GEMINI_MODEL`. Never commit or print `.env`.

## Reproducing `output.csv` and Evaluation Reports

**Deterministic offline mode (default, 0 API calls):**

```bash
python3 code/main.py --dataset dataset --artifacts internal-artifacts --output output.csv --evaluation evaluation
```

**Gemini-assisted mode (bounded, cached):**

```bash
.venv/bin/python code/main.py --dataset dataset --artifacts internal-artifacts --output output.csv --evaluation evaluation --enable-gemini --gemini-max-cases 5
```

**Standalone CSV evaluator:**

```bash
python3 code/evaluation/main.py --dataset dataset --artifacts internal-artifacts --csv output.csv --evaluation evaluation
```

## Decision Classifications & Safety Boundaries

- `VALIDATED_FUNDED` (398): Funded allocation passing all constraints and independent audit.
- `VERIFIED_NO_FEASIBLE` (2): All eligible evidenced candidates evaluated and failed mandatory constraints/economics (`audit=pass`).
- `SAFELY_BLOCKED_PENDING_EVIDENCE` (14): Withheld pending effective scope/ad spend cap at cutoff (`audit=pending`).
- `REVIEW_REQUIRED` (44): Counting-unit or report-definition ambiguity requiring human semantic review (`audit=ambiguous`).
- `SAFELY_BLOCKED_EVIDENCE_INCOMPLETE` (42): Missing explicit per-outcome contribution/incentive economics (`audit=unavailable`).
- Gemini **never** invents spend caps/economics, converts missing/ambiguous evidence into verified evidence, or overrides deterministic verdicts/allocations.

## Cost-Control & Usage Accounting

- Responses are cached in SQLite (`<artifacts>/gemini_cache.sqlite`) by SHA-256 of `(model, prompt_version, prompt, schema)` so repeated runs hit cache with 0 extra API calls.
- Actual SDK token usage, cache hits, retries, and deterministic Python operations are recorded in `evaluation/usage_report.md` and `evaluation/usage_report.json`.
