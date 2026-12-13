# CAMPAIGN LEDGER — System Architecture

> **Scope**: Architecture specification for **CAMPAIGN LEDGER** (*HackerRank Orchestrate — December 2026: "Are the Campaigns Working?"*). Every claim below is grounded in the actual Python implementation under [`code/`](../code/).

---

## 1. Executive Technical Overview

**CAMPAIGN LEDGER** is a deterministic, cutoff-aware marketing budget allocation engine, independent safety auditor, and multi-dimensional evaluator with an opt-in Gemini semantic reasoning layer.

Across **500 scored campaign requests** (`dataset/marketing_requests.csv`) spanning **30 client campaigns** (`dataset/campaign_briefs/*.md`), the system decides:
- **Where to allocate remaining budget** (`allocations_json` and `unallocated_budget_usd`) across eligible `(ad_id, scope_id)` placements.
- **Which primary and secondary metrics** (`decision_metrics_json`) justify funding or blocking each decision at the request's `as_of` cutoff date.
- **What creative edits or A/B comparisons** (`creative_recommendations_json`, `comparisons_json`) are supported by inspected media, video segment engagement, and historical experiment integrity.
- **Which source records** (`evidence_refs_json`) support or were excluded from each decision.

The core architectural separation is:
- **Python = Deterministic Execution & Final Authority**: Ingestion, temporal cutoff resolution, contract compilation, `Decimal` primary/secondary metric calculation, single-placement optimization, independent safety auditing, blocker reconciliation, CSV serialization, and 5-dimension evaluation.
- **Gemini (`--enable-gemini`) = Bounded Semantic Reasoning**: Optional structured interpretation of genuinely ambiguous cases (`REVIEW_REQUIRED`), creative observations, and multi-source evidence synthesis. Gemini cannot invent financial inputs, modify spend caps, or override deterministic safety verdicts.

---

## 2. Architectural Principles

| Principle | Implementation Evidence |
|---|---|
| **Separation of Concerns** | Ingestion (`domain.py`, `ingestion.py`), temporal visibility (`temporal.py`), rule compilation (`contract_compiler.py`), metric math (`metrics.py`), candidate optimization/audit (`candidate_engine.py`), creative/AB analysis (`creative_engine.py`, `creative_recommendations.py`), AI reasoning (`gemini_client.py`, `semantic_analysis.py`), and CSV/evaluation (`submission.py`) are isolated modules. |
| **Deterministic vs Probabilistic Split** | Default execution (`code/main.py` without `--enable-gemini`) uses Python 3.11+ standard library only, `Decimal` arithmetic, and zero network calls. Opt-in Gemini runs are isolated to `semantic_main.py` and persisted separately in `semantic_proposals.jsonl`. |
| **Fail-Closed Behavior** | Missing economic inputs, pending effective spend caps, ambiguous counting units, or failed audits block allocation (`unallocated_budget_usd = budget_usd`). `safety_review_main.py` (`lines 40-53`) and `submission_main.py` (`lines 38-42`) exit non-zero if any funded decision lacks passing cutoff-resolved evidence. |
| **Evidence Provenance** | Every loaded SQLite row retains an immutable `SourceProvenance` (`domain.py:37-41`). Every emitted metric and creative recommendation contributes role-labeled, deduplicated `source_id`s to `evidence_refs_json` (`submission.py:187-237`), distinguishing `rejected:` records from supporting records. |
| **Validation-First Design** | Input CSV/SQLite integrity is checked at load time (`ingestion.py:296-355`), model outputs are validated against strict schema/evidence/forbidden-key rules (`semantic_analysis.py:114-187`), and final `output.csv` is re-parsed and validated on disk (`evaluation/main.py:31-51`). |
| **Reproducibility** | Sorted iteration keys, exact `Decimal` arithmetic, and SHA-256 SQLite caching (`gemini_client.py:180-186`) ensure byte-for-byte identical `output.csv` and `evaluation/` outputs across `PYTHONHASHSEED=1` and `PYTHONHASHSEED=77`. |
| **Financial Authority Boundary** | `validate_semantic_proposal` (`semantic_analysis.py:146-148`) recursively rejects any financial, budget, allocation, or override key (`FORBIDDEN_FINANCIAL_KEYS`) anywhere in a model response. |

---

## 3. System Context Diagram

```mermaid
flowchart LR
    subgraph Inputs["External Inputs (Read-Only)"]
        CSV["marketing_requests.csv (500)"]
        Briefs["campaign_briefs/*.md (30)"]
        SQLite["8 SQLite DBs (read-only URI)"]
        Media["media/ (60 JPG, 28 MP4)"]
    end

    subgraph Core["CAMPAIGN LEDGER (code/main.py)"]
        Pipe["Deterministic Pipeline\n(creative -> safety -> blocker -> submission -> eval)"]
        Sem["Optional Semantic Stage\n(semantic_main.py, --enable-gemini)"]
    end

    subgraph ExternalAI["Optional External AI"]
        Gemini["Google GenAI SDK\n(GEMINI_MODEL via GEMINI_API_KEY)"]
    end

    subgraph Persistence["Local Persistence & Outputs"]
        Cache["gemini_cache.sqlite\n(SHA-256 response & token cache)"]
        Artifacts["internal-artifacts/*.jsonl, *.md, *.json"]
        OutCSV["output.csv (500 rows, 8 cols)"]
        EvalDir["evaluation/*.md, *.json, *.jsonl"]
    end

    CSV --> Pipe
    Briefs --> Pipe
    SQLite --> Pipe
    Media --> Pipe
    Pipe --> Artifacts
    Artifacts --> Sem
    Sem <--> Cache
    Sem <-->|"Opt-in (--enable-gemini)"| Gemini
    Sem -->|"semantic_proposals.jsonl\ngemini_usage.json"| Pipe
    Pipe --> OutCSV
    Pipe --> EvalDir
```

- **Read-Only Dataset**: `load_sqlite_tables` (`ingestion.py:129-145`) opens SQLite databases with `?mode=ro` URI mode; `dataset/` is never mutated.
- **Optional AI Provider**: Only invoked when `--enable-gemini` is explicitly passed to `code/main.py` or `code/semantic_main.py` is run directly.
- **Local Persistence**: Intermediate JSONL/Markdown diagnostics live in `internal-artifacts/`, while scored deliverables live in root `output.csv` and `evaluation/`.

---

## 4. High-Level Component Architecture

```mermaid
flowchart TB
    Main["code/main.py\n(Pipeline Orchestrator)"]
    CreativeMain["code/creative_main.py"]
    SafetyMain["code/safety_review_main.py"]
    BlockerMain["code/blocker_analysis_main.py"]
    SemanticMain["code/semantic_main.py\n(--enable-gemini)"]
    SubMain["code/submission_main.py"]
    EvalMain["code/evaluation/main.py"]

    subgraph Pkg["code/campaign_ledger/"]
        Domain["domain.py\n(Typed Inputs & Provenance)"]
        Ingestion["ingestion.py\n(CSV/MD/SQLite Loader)"]
        Temporal["temporal.py\n(As-Of Cutoff Resolvers)"]
        Contracts["contracts.py &\ncontract_compiler.py"]
        Metrics["metrics.py\n(Primary/Secondary Math)"]
        CandEng["candidate_engine.py\n(Optimizer & Auditor)"]
        CreatEng["creative_engine.py &\ncreative_recommendations.py"]
        GemCli["gemini_client.py\n(GenAI SDK, Cache, UsageTracker)"]
        SemAna["semantic_analysis.py\n(Task Builder & Validator)"]
        SubMod["submission.py\n(CSV Serializer, Validator, Evaluator)"]
    end

    Main --> CreativeMain & SafetyMain & BlockerMain & SemanticMain & SubMain & EvalMain
    CreativeMain --> Ingestion & CreatEng & Temporal
    SafetyMain --> Ingestion & Contracts & CandEng & Temporal
    BlockerMain --> Ingestion & Contracts & CandEng
    SemanticMain --> Ingestion & GemCli & SemAna
    SubMain --> Ingestion & Contracts & CandEng & SubMod
    EvalMain --> Ingestion & Contracts & CandEng & SubMod
    CandEng --> Contracts & Metrics & Temporal
    Metrics --> Contracts & Temporal
    Ingestion --> Domain
```

| Component | Responsibility | Inputs | Outputs | Dependencies | State | Failure Modes | Source |
|---|---|---|---|---|---|---|---|
| **Domain & Ingestion** | Typed immutable inputs, read-only SQLite loading, referential/media checks | `dataset/` CSV, MD, 8 SQLite DBs, `media/` | `Dataset`, `EvidenceCatalog` | `csv`, `sqlite3`, `decimal`, `datetime` | Stateless | `DatasetError` on bad schema, negative money, duplicate IDs, missing media | [`domain.py`](../code/campaign_ledger/domain.py), [`ingestion.py`](../code/campaign_ledger/ingestion.py) |
| **Temporal Resolvers** | Cutoff visibility, replacement/authority ranking, pending vs measured zero | `EvidenceCatalog` records, `as_of` date | `EvidenceResolution[T]` | `domain.py` | Stateless | `AMBIGUOUS` on equal-authority conflict; `UNAVAILABLE` on zero denominator/missing data | [`temporal.py`](../code/campaign_ledger/temporal.py) |
| **Contract Compiler** | Extracts objective, counting unit, economics, hard constraints, test rules | `CampaignRequest`, `CampaignBrief` | `DecisionContract` | `contracts.py`, `re` | Stateless | `ContractStatus.CONFLICTED` / `UNRESOLVED` on contradictory or missing rules | [`contracts.py`](../code/campaign_ledger/contracts.py), [`contract_compiler.py`](../code/campaign_ledger/contract_compiler.py) |
| **Metric Engine** | Exact `Decimal` primary/secondary & hard-constraint evaluation | `CampaignRequest`, `DecisionContract`, `Dataset` | `CaseAssessment`, `MetricResult`, `ConstraintResult` | `contracts.py`, `temporal.py` | Stateless | Blocks cohort pooling (`AMBIGUOUS`) and missing economic inputs (`MISSING_ECONOMIC_INPUT`) | [`metrics.py`](../code/campaign_ledger/metrics.py) |
| **Candidate Engine & Auditor** | Delivery-level candidate generation, single-placement optimization, independent audit | `requests`, `contracts`, `Dataset` | `AllocationCandidate`, `AllocationDecision`, `AuditResult` | `contracts.py`, `metrics.py`, `temporal.py` | Stateless | `AuditStatus.FAIL` on cap/budget/eligibility mismatch; `VERIFIED_NO_FEASIBLE` when all fail | [`candidate_engine.py`](../code/campaign_ledger/candidate_engine.py) |
| **Creative & AB Engine** | Media inspection, video-segment sampling, AB integrity, future test proposals | `Dataset`, `media/`, `creative_media_review` | `creative_*.jsonl`, `experiment_*.jsonl` | `creative_engine.py`, `temporal.py` | Stateless | Marks multi-delivery/unrandomized AB tests `descriptive_or_unresolved` | [`creative_engine.py`](../code/campaign_ledger/creative_engine.py), [`creative_recommendations.py`](../code/campaign_ledger/creative_recommendations.py) |
| **Gemini Client & Semantic Layer** | Opt-in GenAI SDK calls, SHA-256 SQLite cache, strict proposal validation, token tracking | `Dataset`, `internal-artifacts/`, env/config | `semantic_proposals.jsonl`, `semantic_rejections.jsonl`, `gemini_usage.json` | `google-genai` (optional), `sqlite3` | SQLite cache (`gemini_cache.sqlite`) | `GeminiConfigurationError`, `GeminiAuthError`, `GeminiRateLimitError`, `GeminiTimeoutError`, `SemanticValidationError` | [`gemini_client.py`](../code/campaign_ledger/gemini_client.py), [`semantic_analysis.py`](../code/campaign_ledger/semantic_analysis.py) |
| **Submission & Evaluator** | 8-column CSV serialization, strict schema/budget validation, 5-dimension evaluation | `Dataset`, candidates, decisions, JSONL artifacts | `output.csv`, `evaluation/*` | `candidate_engine.py`, `metrics.py` | Stateless | `SystemExit` / exit `1` on schema, JSON, budget, or audit violation | [`submission.py`](../code/campaign_ledger/submission.py) |

---

## 5. Repository Structure

```text
hackerrank-orchestrate-december26/
├── AGENTS.md                       # Repository rules, logging format, competition checklist
├── PROJECT_PLAN.md                 # Canonical stage roadmap and technical decisions
├── PROJECT_STATE.md                # Current checkpoint and verified run totals
├── SUBMISSION.md                   # Packaging specification (code.zip, output.csv, chat_transcript.zip)
├── README.md                       # Project landing page
├── problem_statement.md            # Official challenge specification
├── dataset/                        # [Read-only inputs] 500 scored requests, 37 samples, 30 briefs, 8 SQLite DBs, media/
├── code/                           # [Source-controlled implementation]
│   ├── main.py                     # Unified end-to-end pipeline orchestrator
│   ├── creative_main.py            # Stage 1: Media inventory, AB integrity, creative recs, test proposals
│   ├── safety_review_main.py       # Stage 2: Independent 500-case safety audit & report
│   ├── blocker_analysis_main.py    # Stage 3: 102 unallocated decision reconciliation
│   ├── semantic_main.py            # Stage 4 (optional): Bounded Gemini semantic analysis
│   ├── submission_main.py          # Stage 5: CSV serialization, validation & evaluation
│   ├── contract_main.py            # Diagnostic CLI: Contract compilation coverage
│   ├── metric_main.py              # Diagnostic CLI: Request-level metric readiness
│   ├── candidate_main.py           # Diagnostic CLI: Candidate metrics & blocked diagnostics
│   ├── requirements.txt            # Offline stdlib-only note + optional google-genai>=1.0.0
│   ├── README.md                   # Solution reproduction & architecture summary
│   ├── evaluation/
│   │   └── main.py                 # Stage 6: Standalone CSV validator & evaluation runner
│   ├── campaign_ledger/            # Core Python package (14 modules)
│   └── tests/                      # Unit & regression suite (11 test files, 123 tests)
├── docs/                           # Architecture & deep technical documentation
│   ├── ARCHITECTURE.md
│   └── AI_TECHNICAL.md
├── internal-artifacts/             # [Generated, gitignored] Intermediate JSONL/MD/JSON & Gemini cache
├── evaluation/                     # [Generated] evaluation.md, evaluation.jsonl, evaluation_summary.json, manual_review_queue.*, usage_report.*, ai_vs_deterministic.md
└── output.csv                      # [Generated, gitignored] Final 500-row challenge submission CSV
```

---

## 6. End-to-End Execution Lifecycle

`code/main.py` (`main.py:21-90`) orchestrates stages sequentially via `subprocess.run` and immediately propagates any nonzero exit code:

```mermaid
flowchart TD
    Start(["python3 code/main.py"]) --> S1["1. creative_main.py\nMedia, AB integrity, Creative recs, Test proposals"]
    S1 --> S2["2. safety_review_main.py\nIndependent 500-case audit & fail-closed assertions"]
    S2 --> S3["3. blocker_analysis_main.py\nReconcile 102 unallocated cases & check 0 optimizer misses"]
    S3 --> Opt{"--enable-gemini?"}
    Opt -- Yes --> S4["4. semantic_main.py\nBounded cached Gemini calls + strict validation"]
    Opt -- No --> S5
    S4 --> S5["5. submission_main.py\nBuild & validate output.csv + evaluation reports"]
    S5 --> S6["6. evaluation/main.py\nRe-parse output.csv & verify 5-dimension evaluation"]
    S6 --> End(["Exit 0: output.csv + evaluation/* ready"])
```

| Stage | Entry Function | Key Inputs | Processing & Validation | Outputs | Consumer |
|---|---|---|---|---|---|
| **1. Creative & AB** | `creative_main.py:main` | `--dataset`, `--out` | Inspects 88 media assets, reconstructs 127 video segments from `video_segment_metrics.sqlite` if cache absent (`creative_main.py:92-104`), checks 98 AB comparisons, builds 59 creative recs & 54 test proposals | `creative_*.jsonl`, `experiment_*.jsonl`, `creative_*.md` | `submission_main.py`, `semantic_main.py` |
| **2. Safety Review** | `safety_review_main.py:main` | `--dataset`, `--out` | Compiles contracts, generates candidates, optimizes, asserts every funded item has `PASS` primary/secondary/audit and `CONFIRMED`/`MEASURED_ZERO` secondary evidence (`lines 40-53`) | `allocation_safety_review.md` | Human reviewers |
| **3. Blocker Analysis** | `blocker_analysis_main.py:main` | `--dataset`, `--out` | Audits all 102 unallocated cases, classifies into 4 categories, checks `optimizer_misses == 0` | `blocker_analysis.json`, `blocker_analysis.md` | `semantic_main.py` |
| **4. Gemini Semantic** *(opt-in)* | `semantic_main.py:main` | `--dataset`, `--artifacts`, `--max-cases`, `--cache` | Selects eligible tasks (`build_semantic_tasks`), calls `GeminiClient.generate_json`, validates via `validate_semantic_proposal` | `semantic_proposals.jsonl`, `semantic_rejections.jsonl`, `gemini_usage.json` | `submission_main.py`, `evaluation/main.py` |
| **5. Submission** | `submission_main.py:main` | `--dataset`, `--artifacts`, `--output`, `--evaluation` | Fails closed on `audit.status == 'fail'` or funded non-`pass` (`lines 38-42`); builds 500 rows (`build_rows`), validates (`validate_rows`, `validate_csv_file`), writes `output.csv` and `evaluation/*` | `allocation_decisions.jsonl`, `output.csv`, `evaluation/*` | `evaluation/main.py` |
| **6. Standalone Eval** | `evaluation/main.py:main` | `--dataset`, `--artifacts`, `--csv`, `--evaluation` | Re-parses `output.csv` from disk (`parse_csv_rows`), validates against source data (`validate_rows`), evaluates 5 dimensions (`evaluate_cases`), fails on `INVALID > 0` | `evaluation.md`, `evaluation.jsonl`, `evaluation_summary.json`, `manual_review_queue.*`, `usage_report.*` | Final verification |

---

## 7. Data Architecture and Data Lineage

```mermaid
flowchart LR
    Req["marketing_requests.csv\n(case_id, campaign_id, as_of, budget_usd, objective, secondary_*)"]
    Brief["campaign_briefs/*.md\n(default success event, rules)"]
    Scopes["case_scopes.sqlite\n(case_id, scope_id, eligible, max_spend_usd)"]
    Ads["ads.sqlite\n(ad_id, campaign_id, media_path, copy, cta)"]
    Deliv["delivery_report.sqlite\n(delivery_id, ad_id, scope_id, delivery_date, spend_usd)"]
    Out["outcome_reports.sqlite\n(report_id, delivery_id, event, count, reported_on, settles_on)"]
    Sec["secondary_reports.sqlite\n(report_id, delivery_id, metric, numerator, denominator, reported_on, settles_on)"]
    Lim["ad_limits.sqlite\n(limit_id, ad_id, scope_id, max_spend_usd, remaining_capacity, effective_on, reported_on)"]

    Req & Brief --> Contract["DecisionContract"]
    Scopes & Ads & Deliv & Out & Sec & Lim --> Cand["AllocationCandidate\n(case_id:ad_id:scope_id)"]
    Contract --> Cand
    Cand --> Dec["AllocationDecision\n(items, unallocated_budget_usd, AuditResult)"]
    Dec --> Row["output.csv row\n(allocations_json, decision_metrics_json, evidence_refs_json, rationale)"]
```

- **Representative Record Trace (`case_37`)**:
  1. `marketing_requests.csv` defines `case_37` (`budget_usd=130`, `objective=cost_per_outcome`, `secondary_metric=seven_day_uninstall_rate <= 10%`).
  2. `generate_candidates` (`candidate_engine.py:259-424`) pairs eligible `scope_655` with `ad_98`, resolves `delivery_1314` (`<= as_of`), `outcome-report_2768`, `secondary-report_1383`, and `ad-limit_131` (which caps spend at `$65`).
  3. `optimize_case` (`candidate_engine.py:635-710`) funds `$65` (`DecisionStatus.PARTIAL`, `unallocated_budget_usd=65`), and `audit_decision` (`candidate_engine.py:447-632`) independently recomputes and returns `AuditStatus.PASS`.
  4. `build_rows` (`submission.py:240-314`) serializes `allocations_json`, `decision_metrics_json` (secondary converted to `percent`: `7.913669...%`, `limit: 10`, `meets_limit: true`), and `evidence_refs_json` (9 role-labeled `source_id`s).

---

## 8. Decision and Allocation Architecture

### Authority & Status Taxonomy

1. **Candidate Generation (`candidate_engine.py:259-424`)**: Enumerates `(scope_id, ad_id)` pairs per case. Each candidate receives a `CandidateStatus`:
   - `valid`, `allocation_time_evaluation` (allocatable)
   - `failed_constraint`, `pending_evidence`, `ambiguous_evidence`, `insufficient_economic_data`, `no_historical_evidence`, `rejected` (non-allocatable)
2. **Single-Placement Optimizer (`optimize_case`, `candidate_engine.py:635-710`)**: Selects at most **one** placement per request because cross-candidate cohort disjointness is unproven in the dataset (`candidate_engine.py:706`). Produces `DecisionStatus`:
   - `allocated` (full budget spent), `partial` (spend < `budget_usd`), `verified_no_feasible_candidate` (all evidenced eligible candidates failed feasibility), `blocked` (evidence/economics/cap incomplete).
3. **Independent Auditor (`audit_decision`, `candidate_engine.py:447-632`)**: Recomputes budget sum, eligibility, objective, cutoff-resolved primary/secondary metrics, caps, and hard gates from `Dataset`, assigning `AuditStatus`: `pass`, `pending`, `ambiguous`, `unavailable`, or `fail`.
4. **Multi-Dimensional Evaluator (`evaluate_cases`, `submission.py:625-777`)**: Assigns one of 6 explicit verdicts:
   - `VALIDATED_FUNDED` (**398**): Funded (`audit=pass`), schema/budget/provenance valid.
   - `VERIFIED_NO_FEASIBLE` (**2**: `case_429`, `case_470`): Unallocated (`audit=pass`), all evidenced eligible candidates failed constraints/positive-margin gates.
   - `SAFELY_BLOCKED_PENDING_EVIDENCE` (**14**): Unallocated (`audit=pending`), missing effective scope/ad spend cap at cutoff.
   - `REVIEW_REQUIRED` (**44**): Unallocated (`audit=ambiguous`), counting-unit or report-definition ambiguity requiring human semantic review.
   - `SAFELY_BLOCKED_EVIDENCE_INCOMPLETE` (**42**): Unallocated (`audit=unavailable`), missing explicit per-outcome contribution/incentive economics.
   - `INVALID` (**0**): Any schema, budget, provenance, or audit failure.

---

## 9. AI Architecture

```mermaid
sequenceDiagram
    participant CLI as semantic_main.py
    participant Builder as semantic_analysis.py
    participant Client as gemini_client.py
    participant Cache as gemini_cache.sqlite
    participant SDK as google.genai.Client
    participant Val as validate_semantic_proposal

    CLI->>Builder: run_semantic_analysis(data, artifacts_dir, client, max_cases)
    Builder->>Builder: build_semantic_tasks() -> unique case_ids (up to max_cases)
    loop For each semantic task
        Builder->>Client: generate_json(prompt, prompt_version, SEMANTIC_RESPONSE_SCHEMA, tracker)
        Client->>Cache: SELECT by SHA-256(model, version, prompt, schema)
        alt Cache Hit
            Cache-->>Client: cached response + historical tokens
            Client-->>Builder: GeminiCallResult(cached=True)
        else Cache Miss
            Client->>SDK: models.generate_content(model, contents, config)
            SDK-->>Client: JSON text + usage_metadata (prompt, candidates, thoughts, total)
            Client->>Cache: INSERT OR REPLACE
            Client-->>Builder: GeminiCallResult(cached=False)
        end
        Builder->>Val: validate_semantic_proposal(raw_text, expected_case_id, allowed_evidence_ids)
        alt Valid
            Val-->>Builder: SemanticProposal -> semantic_proposals.jsonl
        else Invalid / Error
            Val-->>Builder: SemanticValidationError -> semantic_rejections.jsonl
        end
    end
```

- **Strict Authority Boundary**: Gemini proposals are stored in `internal-artifacts/semantic_proposals.jsonl` and **never** alter `allocations_json`, `unallocated_budget_usd`, `decision_metrics_json`, `audit_status`, or `verdict`.
- **Recursive Forbidden-Key Rejection**: `validate_semantic_proposal` (`semantic_analysis.py:146-152`) checks `FORBIDDEN_FINANCIAL_KEYS` recursively across the entire JSON payload (top-level, `structured_conclusion`, nested dicts, and dicts inside lists) and rejects any unexpected top-level keys.

---

## 10. Persistence and Cache Architecture

- **SQLite Cache (`<artifacts>/gemini_cache.sqlite`)**:
  - Table `gemini_cache`: `(hash TEXT PRIMARY KEY, model TEXT, response TEXT, input_tokens INTEGER, output_tokens INTEGER, thoughts_tokens INTEGER, total_tokens INTEGER)`.
  - Schema migration: `_init_cache` (`gemini_client.py:188-194`) inspects `PRAGMA table_info(gemini_cache)` and adds `thoughts_tokens INTEGER` if missing.
  - Cache key: SHA-256 of canonical JSON `{"model", "version", "prompt", "schema"}`. Cache hits increment `UsageTracker.cache_hits` without incrementing `successful_requests` or adding new token consumption.
- **File Artifacts**:
  - `internal-artifacts/*.jsonl`, `*.md`, `*.json`: Intermediate diagnostics and semantic outputs.
  - `output.csv`: UTF-8, LF line endings, compact single-line JSON (`separators=(",", ":")`, `sort_keys=True`).
  - `evaluation/*`: `evaluation.md`, `evaluation.jsonl`, `evaluation_summary.json`, `manual_review_queue.md`, `manual_review_queue.json`, `usage_report.md`, `usage_report.json`, `ai_vs_deterministic.md`.

---

## 11. Evaluation Architecture

`evaluate_cases` (`submission.py:625-777`) evaluates all 500 cases across 5 independent dimensions:
1. **Output Compliance**: 5 JSON array columns, `secondary.unit == "percent"`, valid status/null semantics.
2. **Budget Conservation**: `allocated + unallocated == requested_budget`, non-negative amounts, cap compliance.
3. **Allocation Safety**: Preserves `AuditStatus` (`pass`/`pending`/`ambiguous`/`unavailable`/`fail`).
4. **Evidence Completeness**: Verifies every emitted candidate's `evidence_references` appear in `evidence_refs_json`.
5. **Decision Validity**: Separates `VALIDATED_FUNDED`, `VERIFIED_NO_FEASIBLE`, `SAFELY_BLOCKED_PENDING_EVIDENCE`, `REVIEW_REQUIRED`, `SAFELY_BLOCKED_EVIDENCE_INCOMPLETE`, and `INVALID`.

- **What it proves**: Schema/JSON compliance, exact budget conservation, cutoff-aware constraint enforcement, and complete provenance for all emitted metrics.
- **What it does not prove**: That `SAFELY_BLOCKED_*` or `REVIEW_REQUIRED` cases lack a viable campaign—only that current cutoff-valid evidence is missing, pending, or ambiguous.

---

## 12. Error Handling and Failure Semantics

| Failure Condition | Detection Point | Handling Mechanism | Resulting State | Continues? | Fails Closed? |
|---|---|---|---|---|---|
| Malformed CSV / SQLite / bad date or decimal | `ingestion.py` | Raises `DatasetError` | Aborts stage | No | Yes |
| Missing/expired evidence or zero denominator | `temporal.py` | Returns `UNAVAILABLE` / `PENDING` | Blocks candidate | Yes (other cases) | Yes |
| Equal-authority report conflict or cohort pooling | `temporal.py` / `metrics.py` | Returns `AMBIGUOUS` | `REVIEW_REQUIRED` | Yes | Yes |
| Funded decision fails independent audit | `safety_review_main.py`, `submission_main.py` | `assert` / `SystemExit` | Pipeline aborts | No | Yes |
| Missing `GEMINI_API_KEY` or `GEMINI_MODEL` | `gemini_client.py:resolve_gemini_config` | Raises `GeminiConfigurationError` | `semantic_main.py` exits `2` | No | Yes |
| Gemini 401/403 auth error | `gemini_client.py:276-281` | Raises `GeminiAuthError` (no retry) | Recorded in `semantic_rejections.jsonl` | Yes (next task) | Yes |
| Gemini 429 / Timeout / ServerError | `gemini_client.py:287-300` | Exponential backoff (`max_retries=2`), then raises | Recorded in `semantic_rejections.jsonl` | Yes (next task) | Yes |
| Invalid Gemini JSON / unknown ID / forbidden key | `semantic_analysis.py:114-187` | Raises `SemanticValidationError` | Recorded in `semantic_rejections.jsonl` | Yes (next task) | Yes |
| Invalid `output.csv` schema or `INVALID > 0` | `evaluation/main.py:47-56` | Prints error to stderr, exits `1` | Fails evaluation gate | No | Yes |

---

## 13. Security and Trust Boundaries

- **Credential Isolation**: `.env` is gitignored (`.gitignore:1-3`) and excluded from `code.zip`. `resolve_gemini_config` (`gemini_client.py:55-68`) reads `os.environ` first and `.env` only as fallback without logging or printing keys.
- **Data Minimization**: `build_semantic_tasks` (`semantic_analysis.py:204-351`) sends only sanitized case context (`case_id`, `objective`, `success_event`, `question`, rejection reasons, creative observations) and `allowed_evidence_ids`—never `.env` or raw SQLite dumps.
- **Untrusted Model Output**: Treated as untrusted JSON until validated by `validate_semantic_proposal`; never merged into financial calculations or `output.csv` allocations.

---

## 14. Deployment and Runtime Architecture

- **Python Version**: Python 3.11+ (verified on Python 3.14).
- **Dependencies**: Offline deterministic mode requires Python standard library only. Optional Gemini mode requires `google-genai>=1.0.0` (`code/requirements.txt`).
- **Docker / Containerization**: `Not implemented` (no `Dockerfile` or `docker-compose.yml` in repository).
- **Verified Invocations**:
  - **Offline deterministic**: `python3 code/main.py --dataset dataset --artifacts internal-artifacts --output output.csv --evaluation evaluation`
  - **Gemini-enabled**: `.venv/bin/python code/main.py --dataset dataset --artifacts internal-artifacts --output output.csv --evaluation evaluation --enable-gemini --gemini-max-cases 5`
  - **Standalone evaluator**: `python3 code/evaluation/main.py --dataset dataset --artifacts internal-artifacts --csv output.csv --evaluation evaluation`

---

## 15. Design Decisions and Trade-offs

| Decision | Reasoning | Trade-off |
|---|---|---|
| **Single-placement optimization** (`candidate_engine.py:706`) | Dataset lacks cohort-disjointness proof across deliveries; pooling risks double-counting outcomes. | Leaves remaining budget unallocated (`145` `partial` cases) rather than risking over-attribution. |
| **Opt-in Gemini via `--enable-gemini`** (`code/main.py:24`) | Guarantees deterministic offline execution without API keys, network, or quota. | Semantic insights are only generated when `--enable-gemini` is explicitly requested. |
| **SQLite SHA-256 response cache** (`gemini_client.py:180-194`) | Eliminates redundant API calls and ensures deterministic replay for identical inputs. | Cache does not auto-expire by TTL; `--no-cache` or deleting the DB forces fresh calls. |
| **6 explicit evaluation verdicts** (`submission.py:691-737`) | Distinguishes `VERIFIED_NO_FEASIBLE` (2) from `REVIEW_REQUIRED` (44), `PENDING` (14), and `INCOMPLETE` (42). | Surfaces 100 unallocated cases transparently instead of reporting a misleading 500/500 PASS. |

---

## 16. Limitations and Future Architecture

- **Current Implementation Limitations**:
  - 44 `REVIEW_REQUIRED` cases remain blocked on counting-unit / report-definition alignment.
  - 14 `SAFELY_BLOCKED_PENDING_EVIDENCE` cases lack effective scope/ad spend caps at cutoff.
  - 42 `SAFELY_BLOCKED_EVIDENCE_INCOMPLETE` cases lack explicit per-outcome contribution/incentive economics.
  - `gemini_client.py` leaves `estimated_cost_usd` as `None` (`unavailable`) because no provider pricing table is configured.
  - Legacy `code/campaign_ledger/gemini_enrichment.py` remains unused by `code/main.py` (tested in `test_contract_compiler.py`).
- **Proposed Future Improvements** *(Not implemented)*:
  - Configurable provider pricing table for `estimated_cost_usd`.
  - Automated cohort-disjointness verification if upstream delivery logs add cohort IDs.

---

## 17. Architecture Reference Index

- **Implementation-level reference**: [`docs/AI_TECHNICAL.md`](AI_TECHNICAL.md)
- **Project landing page**: [`README.md`](../README.md)
- **Authoritative schemas & rules**: [`dataset/output_json.md`](../dataset/output_json.md), [`SUBMISSION.md`](../SUBMISSION.md), [`AGENTS.md`](../AGENTS.md)
