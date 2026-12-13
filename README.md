# CAMPAIGN LEDGER
### Are the Campaigns Working?

A deterministic, cutoff-aware marketing budget allocation engine, independent safety auditor, and multi-dimensional evaluator with an opt-in Gemini semantic reasoning layer for the **HackerRank Orchestrate — December 2026** challenge.

**Core Design Principle:** **Python** holds exclusive authority over financial calculations, `as_of` cutoff resolution, spend caps, optimization, safety audits, and CSV serialization; **Gemini** (`--enable-gemini`) provides bounded, schema-validated semantic reasoning over ambiguous and creative evidence without ever authorizing spend or overriding deterministic verdicts.

[Architecture](docs/ARCHITECTURE.md) · [AI & Implementation Deep Dive](docs/AI_TECHNICAL.md) · [Quick Start](#8-installation-and-quick-start) · [Output Artifacts](#9-output-artifacts) · [Testing](#10-testing-and-reproducibility)

---

## 2. Project Overview

Marketing agencies must allocate remaining campaign budgets across **500 scored requests** (`dataset/marketing_requests.csv`) and **30 client campaigns** (`dataset/campaign_briefs/*.md`) under strict `as_of` evidence cutoffs, secondary metric limits, ad/scope spend caps, and incomplete/conflicting reporting.

CAMPAIGN LEDGER solves this by:
- Enforcing `as_of` publication, settlement, and effective-date boundaries across 8 read-only SQLite databases.
- Blocking unsafe cohort pooling when delivery disjointness is unproven.
- Separating verified infeasibility (`VERIFIED_NO_FEASIBLE`) from pending caps (`SAFELY_BLOCKED_PENDING_EVIDENCE`), missing economics (`SAFELY_BLOCKED_EVIDENCE_INCOMPLETE`), and semantic ambiguity (`REVIEW_REQUIRED`).
- Conserving every request budget (`allocated + unallocated == requested_budget`) and validating every serialized row against [`dataset/output_json.md`](dataset/output_json.md).

---

## 3. Core Engineering Capabilities

| Capability | Implementation | Reference |
|---|---|---|
| **Cutoff-Aware Temporal Resolution** | Publication/settlement/effective-date ranking, supersession, `MEASURED_ZERO` vs `PENDING` | [`docs/AI_TECHNICAL.md#41-temporal-evidence-resolution-temporalpy`](docs/AI_TECHNICAL.md#41-temporal-evidence-resolution-temporalpy) |
| **Exact `Decimal` Metric Engine** | Cost-per-outcome, net value, confirmed outcomes, unrounded `%` secondary checks | [`docs/AI_TECHNICAL.md#42-primary--secondary-metric-calculation-metricspy`](docs/AI_TECHNICAL.md#42-primary--secondary-metric-calculation-metricspy) |
| **Single-Placement Optimizer & Independent Audit** | Recomputes eligibility, caps, hard gates, and budgets independently | [`docs/AI_TECHNICAL.md#43-candidate-generation-optimization--independent-audit-candidate_enginepy`](docs/AI_TECHNICAL.md#43-candidate-generation-optimization--independent-audit-candidate_enginepy) |
| **Creative & A/B Integrity** | 88 media assets, 127 reconstructed video segments, 98 A/B checks, 54 test proposals | [`docs/ARCHITECTURE.md#6-end-to-end-execution-lifecycle`](docs/ARCHITECTURE.md#6-end-to-end-execution-lifecycle) |
| **Opt-In Gemini Semantic Layer** | `google-genai` SDK, SHA-256 SQLite cache, `thoughts_tokens` tracking, recursive forbidden-key rejection | [`docs/AI_TECHNICAL.md#5-gemini-integration--full-technical-deep-dive`](docs/AI_TECHNICAL.md#5-gemini-integration--full-technical-deep-dive) |
| **5-Dimension Evaluation & Strict CSV Validator** | Output compliance, budget conservation, safety, provenance, and decision validity | [`docs/ARCHITECTURE.md#11-evaluation-architecture`](docs/ARCHITECTURE.md#11-evaluation-architecture) |

---

## 4. Architecture at a Glance

```mermaid
flowchart LR
    Inputs["dataset/\n(CSV, MD, 8 SQLite DBs, media/)"] --> Core["code/main.py\n(Deterministic Pipeline)"]
    Core --> Artifacts["internal-artifacts/\n(Creative, Safety, Blocker JSONL/MD)"]
    Artifacts --> OptAI["code/semantic_main.py\n(--enable-gemini, cached)"]
    OptAI <-->|"google-genai SDK"| Gemini["Gemini API"]
    OptAI --> Core
    Core --> Outputs["output.csv (500 rows)\nevaluation/* (5-dim reports)"]
```

See [`docs/ARCHITECTURE.md#4-high-level-component-architecture`](docs/ARCHITECTURE.md#4-high-level-component-architecture) for the full component specification.

---

## 5. Processing Pipeline

`code/main.py` executes stages in strict dependency order and propagates any nonzero exit code:

1. `creative_main.py` → Media inventory, 127 video-segment observations, 98 A/B integrity checks, 59 creative recommendations, 54 future test proposals.
2. `safety_review_main.py` → Independent 500-case audit (`assert`s every funded item passes primary, secondary, and audit checks).
3. `blocker_analysis_main.py` → Reconciles all 102 unallocated decisions and verifies `optimizer_misses == 0`.
4. `semantic_main.py` *(only when `--enable-gemini` is passed)* → Bounded, SHA-256-cached Gemini semantic analysis (`--gemini-max-cases` limits unique `case_id`s).
5. `submission_main.py` → Serializes and validates `output.csv` (500 rows, 8 columns).
6. `evaluation/main.py` → Re-parses `output.csv` from disk and writes 5-dimension evaluation and usage reports.

See [`docs/ARCHITECTURE.md#6-end-to-end-execution-lifecycle`](docs/ARCHITECTURE.md#6-end-to-end-execution-lifecycle) and [`docs/ARCHITECTURE.md#7-data-architecture-and-data-lineage`](docs/ARCHITECTURE.md#7-data-architecture-and-data-lineage).

---

## 6. AI Engineering

- **Authority Split**: Gemini performs semantic reasoning over ambiguous `REVIEW_REQUIRED` cases, creative observations, and multi-source synthesis; Python retains exclusive financial, allocation, and audit authority ([`docs/AI_TECHNICAL.md#6-ai-versus-deterministic-authority`](docs/AI_TECHNICAL.md#6-ai-versus-deterministic-authority)).
- **Strict Validation**: `validate_semantic_proposal` rejects unexpected top-level keys, unknown `evidence_ids`, invalid `confidence`, and `FORBIDDEN_FINANCIAL_KEYS` anywhere in the JSON payload.
- **Token & Cost Accounting**: `UsageTracker` records `input_tokens`, `output_tokens`, `thoughts_tokens`, `total_tokens`, `cache_hits`, `retries`, and `deterministic_operations` in `evaluation/usage_report.json` and `evaluation/usage_report.md`.

---

## 7. Repository Structure

```text
hackerrank-orchestrate-december26/
├── code/
│   ├── main.py                     # Unified pipeline orchestrator
│   ├── creative_main.py            # Media, AB integrity, creative recs, test proposals
│   ├── safety_review_main.py       # Independent 500-case safety audit
│   ├── blocker_analysis_main.py    # 102 unallocated decision reconciliation
│   ├── semantic_main.py            # Opt-in Gemini semantic stage
│   ├── submission_main.py          # CSV serializer & validator
│   ├── evaluation/main.py          # Standalone CSV validator & evaluator
│   ├── campaign_ledger/            # 14 core modules (domain, temporal, metrics, engine, AI, submission)
│   └── tests/                      # 11 test modules (123 unit tests)
├── docs/
│   ├── ARCHITECTURE.md             # System architecture specification
│   └── AI_TECHNICAL.md             # Exhaustive function/class/algorithm reference
├── dataset/                        # Read-only challenge inputs (CSV, MD, 8 SQLite DBs, media/)
├── evaluation/                     # Generated 5-dimension evaluation, review queue & usage reports
└── internal-artifacts/             # Generated intermediate JSONL/MD/JSON & Gemini SQLite cache
```

---

## 8. Installation and Quick Start

**Requirements**: Python 3.11+ (tested on Python 3.14). Offline mode uses Python standard library only; `--enable-gemini` requires `google-genai>=1.0.0` (`code/requirements.txt`).

```bash
# Optional: create virtual environment and install Gemini SDK for --enable-gemini
python3 -m venv .venv
.venv/bin/pip install -r code/requirements.txt

# 1. Offline deterministic run (default, 0 API calls)
python3 code/main.py --dataset dataset --artifacts internal-artifacts --output output.csv --evaluation evaluation

# 2. Gemini-assisted run (requires GEMINI_API_KEY and GEMINI_MODEL in environment or .env)
.venv/bin/python code/main.py --dataset dataset --artifacts internal-artifacts --output output.csv --evaluation evaluation --enable-gemini --gemini-max-cases 5

# 3. Standalone CSV evaluation against an existing output.csv
python3 code/evaluation/main.py --dataset dataset --artifacts internal-artifacts --csv output.csv --evaluation evaluation
```

---

## 9. Output Artifacts

| Artifact | Description |
|---|---|
| `output.csv` | 500 scored campaign plans (8 columns, UTF-8, LF, compact JSON arrays) |
| `evaluation/evaluation.md` & `evaluation.jsonl` | 5-dimension per-case evaluation (`VALIDATED_FUNDED`: 398, `VERIFIED_NO_FEASIBLE`: 2, `SAFELY_BLOCKED_PENDING_EVIDENCE`: 14, `REVIEW_REQUIRED`: 44, `SAFELY_BLOCKED_EVIDENCE_INCOMPLETE`: 42, `INVALID`: 0) |
| `evaluation/manual_review_queue.md` & `.json` | 100 unallocated blocked cases with exact `blocker_category` and unresolved questions |
| `evaluation/usage_report.md` & `.json` | Actual Gemini SDK calls, `input_tokens`, `output_tokens`, `thoughts_tokens`, `total_tokens`, `cache_hits`, and deterministic ops |
| `evaluation/ai_vs_deterministic.md` | Comparison between no-Gemini baseline and Gemini-assisted mode |

---

## 10. Testing and Reproducibility

```bash
python3 -m compileall -q code
PYTHONPATH=code python3 -m unittest discover -s code/tests -q
git diff --check
```

Verified test suite result: **123/123 unit tests passed** (exit `0`). Offline `output.csv` is byte-for-byte identical across `PYTHONHASHSEED=1` and `PYTHONHASHSEED=77` and from fresh `code.zip` extraction.

---

## 11. Technical Documentation

| Document | Purpose |
|---|---|
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | System architecture, components, execution lifecycle, data lineage, persistence, trust boundaries, and deployment |
| [`docs/AI_TECHNICAL.md`](docs/AI_TECHNICAL.md) | Exhaustive module/class/function reference (122 functions/methods), algorithms, Gemini internals, validation, and call graphs |

---

## 12. Engineering Decisions and Limitations

- **Single-placement optimization**: Cross-candidate cohort disjointness is unproven in the dataset, so at most one placement is funded per case (`docs/ARCHITECTURE.md#15-design-decisions-and-trade-offs`).
- **Conservative holds**: 100 blocked cases remain unallocated pending counting-unit confirmation (`44`), effective spend caps (`14`), or explicit net-value economics (`42`).
- **Cost estimation**: `estimated_cost_usd` is reported as `unavailable` (`null`) because no provider pricing schedule is configured.

---

## 13. Contributing / Development

- Stay on `main`; follow [`AGENTS.md`](AGENTS.md) for testing, `log.txt` append-only journaling, and keeping `.env`, credentials, `output.csv`, and generated archives out of version control.

---

## 14. License and Attribution

- **License**: No `LICENSE` file is present in this repository (`Not implemented`).
- **Attribution**: Built for the **HackerRank Orchestrate — December 2026** (*"Are the Campaigns Working?"*) challenge; dataset and problem specification in [`problem_statement.md`](problem_statement.md).
