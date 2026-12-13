# CAMPAIGN LEDGER — AI & Implementation Technical Deep Dive

> **Authority**: Exhaustive, AST-verified technical reference for [`code/`](../code/). Covers all **24 production modules**, **67 production classes/dataclasses/enums**, **122 production functions/methods**, and **11 test modules (123 unit tests)**. See [`docs/ARCHITECTURE.md`](ARCHITECTURE.md) for system-level architecture.

## Table of Contents

- [1. Complete Module Inventory](#1-complete-module-inventory)
- [2. Exhaustive Function and Method Reference](#2-exhaustive-function-and-method-reference)
- [3. Class and Data Structure Reference](#3-class-and-data-structure-reference)
- [4. Algorithm Deep Dives](#4-algorithm-deep-dives)
- [5. Gemini Integration — Full Technical Deep Dive](#5-gemini-integration--full-technical-deep-dive)
- [6. AI Versus Deterministic Authority](#6-ai-versus-deterministic-authority)
- [7. Validation and Safety Internals](#7-validation-and-safety-internals)
- [8. CLI and Execution Reference](#8-cli-and-execution-reference)
- [9. Dependency and Integration Reference](#9-dependency-and-integration-reference)
- [10. Testing and Verification Reference](#10-testing-and-verification-reference)
- [11. End-to-End Call Graph](#11-end-to-end-call-graph)
- [12. Glossary and Technical Index](#12-glossary-and-technical-index)

---

## 1. Complete Module Inventory

| Module | Lines | Purpose | Internal Imports | External/Stdlib | Related Tests |
|---|---:|---|---|---|---|
| [`code/blocker_analysis_main.py`](../code/blocker_analysis_main.py) | 148 | Reconcile all unallocated requests and verify zero optimizer misses. | campaign_ledger.candidate_engine:AuditStatus,CandidateStatus,DecisionStatus,audit_decision,generate_candidates,optimize_dataset, campaign_ledger.contract_compiler:compile_dataset, campaign_ledger.ingestion:load_dataset | __future__, argparse, json, collections, pathlib | Exercised via integration / CLI |
| [`code/campaign_ledger/__init__.py`](../code/campaign_ledger/__init__.py) | 1 | Deterministic campaign decision system. | none | none | Exercised via integration / CLI |
| [`code/campaign_ledger/candidate_engine.py`](../code/campaign_ledger/candidate_engine.py) | 721 | Constraint-aware historical candidate generation, deterministic allocation, and audit. | none | __future__, re, dataclasses, decimal, enum, types, typing, c | code/tests/test_candidate_engine.py, test_delivery_granularity.py |
| [`code/campaign_ledger/contract_compiler.py`](../code/campaign_ledger/contract_compiler.py) | 152 | Deterministic compilation of requests and campaign briefs into contracts. | none | __future__, re, collections, datetime, decimal, pathlib, typ | code/tests/test_contract_compiler.py |
| [`code/campaign_ledger/contracts.py`](../code/campaign_ledger/contracts.py) | 240 | Typed campaign decision contracts and rule provenance. | none | __future__, dataclasses, datetime, decimal, enum, typing | code/tests/test_contract_compiler.py |
| [`code/campaign_ledger/creative_engine.py`](../code/campaign_ledger/creative_engine.py) | 154 | Evidence-carrying creative observations and experiment decision records. | none | __future__, dataclasses, decimal, enum, collections.abc, dat | code/tests/test_creative_engine.py |
| [`code/campaign_ledger/creative_recommendations.py`](../code/campaign_ledger/creative_recommendations.py) | 371 | Generate conservative, source-linked creative recommendations. | none | __future__, re, dataclasses, typing, creative_engine | code/tests/test_creative_recommendations.py |
| [`code/campaign_ledger/domain.py`](../code/campaign_ledger/domain.py) | 138 | Typed input models for the campaign ledger. | none | __future__, dataclasses, datetime, decimal, pathlib, typing | code/tests/test_evidence_models.py, test_ingestion.py |
| [`code/campaign_ledger/gemini_client.py`](../code/campaign_ledger/gemini_client.py) | 302 | Modular, fail-closed Google GenAI client with caching, retries, and usage accounting. | none | __future__, hashlib, json, os, sqlite3, time, dataclasses, p | code/tests/test_gemini_integration.py |
| [`code/campaign_ledger/gemini_enrichment.py`](../code/campaign_ledger/gemini_enrichment.py) | 66 | Fail-closed optional Gemini enrichment seam; never called by compilation. | none | __future__, hashlib, json, os, sqlite3, time, urllib.error,  | code/tests/test_contract_compiler.py |
| [`code/campaign_ledger/ingestion.py`](../code/campaign_ledger/ingestion.py) | 355 | Read-only loading and integrity checks for the supplied campaign dataset. | none | __future__, csv, re, sqlite3, datetime, decimal, pathlib, ty | code/tests/test_ingestion.py |
| [`code/campaign_ledger/metrics.py`](../code/campaign_ledger/metrics.py) | 253 | Cutoff-aware primary metric and constraint evaluation; no allocation logic. | none | __future__, dataclasses, decimal, enum, typing, contracts, d | code/tests/test_metrics.py |
| [`code/campaign_ledger/semantic_analysis.py`](../code/campaign_ledger/semantic_analysis.py) | 418 | Structured Gemini semantic reasoning with strict provenance and safety validation. | none | __future__, json, uuid, dataclasses, pathlib, typing, gemini | code/tests/test_gemini_integration.py |
| [`code/campaign_ledger/submission.py`](../code/campaign_ledger/submission.py) | 938 | Exact submission CSV serialization, strict schema validation, and multi-dimensional evaluation. | none | __future__, csv, json, collections, decimal, pathlib, typing | code/tests/test_submission.py |
| [`code/campaign_ledger/temporal.py`](../code/campaign_ledger/temporal.py) | 312 | Deterministic as-of evidence visibility and version resolution. | none | __future__, dataclasses, datetime, enum, typing, domain | code/tests/test_temporal.py |
| [`code/candidate_main.py`](../code/candidate_main.py) | 177 | Generate internal readiness diagnostics and full-dataset candidate report. | campaign_ledger.candidate_engine:generate_candidates,optimize_dataset, campaign_ledger.contract_compiler:compile_dataset, campaign_ledger.contracts:jsonable, campaign_ledger.ingestion:load_dataset | __future__, argparse, json, collections, pathlib | Exercised via integration / CLI |
| [`code/contract_main.py`](../code/contract_main.py) | 28 | Compile all scored requests to internal JSONL and a coverage summary. | campaign_ledger.contract_compiler:compile_dataset, campaign_ledger.contracts:jsonable, campaign_ledger.ingestion:load_dataset | __future__, argparse, json, collections, pathlib | Exercised via integration / CLI |
| [`code/creative_main.py`](../code/creative_main.py) | 303 | Generate full-corpus creative inventory, coverage, and experiment-integrity reports. | campaign_ledger.creative_engine:assess_comparison,compare_ad_payloads,language_compatibility, campaign_ledger.ingestion:load_dataset, campaign_ledger.contract_compiler:compile_dataset, campaign_ledger.candidate_engine:generate_candidates,optimize_dataset | __future__, argparse, json, re, math, collections, datetime, | Exercised via integration / CLI |
| [`code/evaluation/main.py`](../code/evaluation/main.py) | 67 | Standalone CSV contract validator and 500-case evaluation runner. | campaign_ledger.candidate_engine:audit_decision,generate_candidates,optimize_dataset, campaign_ledger.contract_compiler:compile_dataset, campaign_ledger.ingestion:load_dataset, campaign_ledger.submission:evaluate_cases,parse_csv_rows,validate_rows,write_evaluation_reports | __future__, argparse, sys, pathlib | code/tests/test_submission.py (PipelineEntryPointTests) |
| [`code/main.py`](../code/main.py) | 91 | Unified end-to-end deterministic pipeline entry point with optional Gemini semantic reasoning. | none | __future__, argparse, os, subprocess, sys, pathlib | code/tests/test_submission.py (PipelineEntryPointTests) |
| [`code/metric_main.py`](../code/metric_main.py) | 35 | Evaluate metric readiness and constraints for all scored cases. | campaign_ledger.contract_compiler:compile_dataset, campaign_ledger.contracts:jsonable, campaign_ledger.ingestion:load_dataset, campaign_ledger.metrics:assess_dataset | __future__, argparse, json, collections, pathlib | Exercised via integration / CLI |
| [`code/safety_review_main.py`](../code/safety_review_main.py) | 254 | Re-run the 500-case allocation safety audit and write its case-level report. | campaign_ledger.candidate_engine:CandidateStatus,generate_candidates,optimize_dataset, campaign_ledger.contract_compiler:compile_dataset, campaign_ledger.ingestion:load_dataset, campaign_ledger.metrics:ResultStatus | __future__, argparse, collections, decimal, pathlib | Exercised via integration / CLI |
| [`code/semantic_main.py`](../code/semantic_main.py) | 73 | CLI runner for optional Gemini semantic reasoning stage. | campaign_ledger.gemini_client:GeminiClient,GeminiConfigurationError,resolve_gemini_config, campaign_ledger.ingestion:load_dataset, campaign_ledger.semantic_analysis:run_semantic_analysis | __future__, argparse, json, sys, pathlib | Exercised via integration / CLI |
| [`code/submission_main.py`](../code/submission_main.py) | 115 | Build, independently audit, strictly validate, and evaluate the 500-row challenge output. | campaign_ledger.candidate_engine:audit_decision,generate_candidates,optimize_dataset, campaign_ledger.contract_compiler:compile_dataset, campaign_ledger.contracts:jsonable, campaign_ledger.ingestion:load_dataset | __future__, argparse, csv, json, pathlib | Exercised via integration / CLI |

---

## 2. Exhaustive Function and Method Reference

Every production function and method across all 24 production modules is documented below with exact line ranges, signatures, parameters, return semantics, internal calls, side effects, and test coverage.

### Module `code/blocker_analysis_main.py`

#### `blocker_analysis_main.main() -> int`

- **Location:** [`code/blocker_analysis_main.py:21-144`](../code/blocker_analysis_main.py#L21-L144)
- **Purpose:** Implements `main` in `blocker_analysis_main`.
- **Parameters:** none
- **Return value:** `int`
- **Internal calls:** `ArgumentParser`, `add_argument`, `parse_args`, `load_dataset`, `compile_dataset`, `generate_candidates`, `optimize_dataset`, `defaultdict`, `Counter`, `mkdir`
- **State & side effects:** filesystem I/O
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** No dedicated unit test; exercised via pipeline/CLI

### Module `code/campaign_ledger/candidate_engine.py`

#### `campaign_ledger.candidate_engine._money(value: object) -> Decimal | None`

- **Location:** [`code/campaign_ledger/candidate_engine.py:114-118`](../code/campaign_ledger/candidate_engine.py#L114-L118)
- **Purpose:** Implements `_money` in `campaign_ledger.candidate_engine`.
- **Parameters:** `value: object`
- **Return value:** `Decimal | None`
- **Internal calls:** `Decimal`, `str`, `is_finite`
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** code/tests/test_candidate_engine.py, test_delivery_granularity.py

#### `campaign_ledger.candidate_engine._candidate_contract(contract: DecisionContract, limit) -> tuple[DecisionContract, Decimal | None, RuleEvidence | None, bool]`

- **Location:** [`code/campaign_ledger/candidate_engine.py:121-145`](../code/campaign_ledger/candidate_engine.py#L121-L145)
- **Purpose:** Use a signed contribution only from the cutoff-selected ad/scope limit record.
- **Parameters:** `contract: DecisionContract`, `limit: Any`
- **Return value:** `tuple[DecisionContract, Decimal | None, RuleEvidence | None, bool]`
- **Internal calls:** `search`, `Decimal`, `RuleEvidence`, `any`, `group`, `SignedContribution`, `replace`, `lower`
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** code/tests/test_candidate_engine.py, test_delivery_granularity.py

#### `campaign_ledger.candidate_engine._view_for_candidate(dataset: Dataset, scope_row, delivery, secondary_metric: str) -> Dataset`

- **Location:** [`code/campaign_ledger/candidate_engine.py:148-164`](../code/campaign_ledger/candidate_engine.py#L148-L164)
- **Purpose:** Implements `_view_for_candidate` in `campaign_ledger.candidate_engine`.
- **Parameters:** `dataset: Dataset`, `scope_row: Any`, `delivery: Any`, `secondary_metric: str`
- **Return value:** `Dataset`
- **Internal calls:** `dict`, `replace`, `tuple`, `MappingProxyType`
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** code/tests/test_candidate_engine.py, test_delivery_granularity.py

#### `campaign_ledger.candidate_engine._block_quote(contract: DecisionContract, request: CampaignRequest, limit) -> Decimal | None`

- **Location:** [`code/campaign_ledger/candidate_engine.py:167-175`](../code/campaign_ledger/candidate_engine.py#L167-L175)
- **Purpose:** Implements `_block_quote` in `campaign_ledger.candidate_engine`.
- **Parameters:** `contract: DecisionContract`, `request: CampaignRequest`, `limit: Any`
- **Return value:** `Decimal | None`
- **Internal calls:** `search`, `Decimal`, `group`
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** code/tests/test_candidate_engine.py, test_delivery_granularity.py

#### `campaign_ledger.candidate_engine._candidate_result_status(result: CaseAssessment, contract: DecisionContract, limit, request: CampaignRequest) -> tuple[CandidateStatus, tuple[str, ...]]`

- **Location:** [`code/campaign_ledger/candidate_engine.py:178-208`](../code/campaign_ledger/candidate_engine.py#L178-L208)
- **Purpose:** Implements `_candidate_result_status` in `campaign_ledger.candidate_engine`.
- **Parameters:** `result: CaseAssessment`, `contract: DecisionContract`, `limit: Any`, `request: CampaignRequest`
- **Return value:** `tuple[CandidateStatus, tuple[str, ...]]`
- **Internal calls:** `_block_quote`
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** code/tests/test_candidate_engine.py, test_delivery_granularity.py

#### `campaign_ledger.candidate_engine._zero_tolerance_result(request: CampaignRequest, hard_constraint: HardConstraint, delivery: Delivery, dataset: Dataset) -> ConstraintResult`

- **Location:** [`code/campaign_ledger/candidate_engine.py:211-256`](../code/campaign_ledger/candidate_engine.py#L211-L256)
- **Purpose:** Map only the explicit live-mode misroute rule to its matching report metric.
- **Parameters:** `request: CampaignRequest`, `hard_constraint: HardConstraint`, `delivery: Delivery`, `dataset: Dataset`
- **Return value:** `ConstraintResult`
- **Internal calls:** `casefold`, `resolve_secondary_report`, `tuple`, `ConstraintResult`, `isoformat`, `len`, `Decimal`
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** code/tests/test_candidate_engine.py, test_delivery_granularity.py

#### `campaign_ledger.candidate_engine.generate_candidates(requests: Iterable[CampaignRequest], contracts: Iterable[DecisionContract], dataset: Dataset) -> tuple[AllocationCandidate, ...]`

- **Location:** [`code/campaign_ledger/candidate_engine.py:259-421`](../code/campaign_ledger/candidate_engine.py#L259-L421)
- **Purpose:** Enumerate request-linked scope × ad × individual historical-delivery candidates.
- **Parameters:** `requests: Iterable[CampaignRequest]`, `contracts: Iterable[DecisionContract]`, `dataset: Dataset`
- **Return value:** `tuple[AllocationCandidate, ...]`
- **Internal calls:** `tuple`, `sorted`, `_money`, `extend`, `dict`, `str`, `int`, `resolve_delivery`, `append`, `resolve_outcome_report`
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** code/tests/test_candidate_engine.py, test_delivery_granularity.py

#### `campaign_ledger.candidate_engine._project(candidate: AllocationCandidate, spend: Decimal) -> tuple[Decimal, Decimal | None]`

- **Location:** [`code/campaign_ledger/candidate_engine.py:424-432`](../code/campaign_ledger/candidate_engine.py#L424-L432)
- **Purpose:** Implements `_project` in `campaign_ledger.candidate_engine`.
- **Parameters:** `candidate: AllocationCandidate`, `spend: Decimal`
- **Return value:** `tuple[Decimal, Decimal | None]`
- **Internal calls:** `Decimal`
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** code/tests/test_candidate_engine.py, test_delivery_granularity.py

#### `campaign_ledger.candidate_engine._objective_score(request: CampaignRequest, candidate: AllocationCandidate) -> tuple`

- **Location:** [`code/campaign_ledger/candidate_engine.py:435-444`](../code/campaign_ledger/candidate_engine.py#L435-L444)
- **Purpose:** Implements `_objective_score` in `campaign_ledger.candidate_engine`.
- **Parameters:** `request: CampaignRequest`, `candidate: AllocationCandidate`
- **Return value:** `tuple`
- **Internal calls:** `Decimal`
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** code/tests/test_candidate_engine.py, test_delivery_granularity.py

#### `campaign_ledger.candidate_engine.audit_decision(request: CampaignRequest, contract: DecisionContract, candidates: Iterable[AllocationCandidate], decision: AllocationDecision, dataset: Dataset | None = None) -> AuditResult`

- **Location:** [`code/campaign_ledger/candidate_engine.py:447-632`](../code/campaign_ledger/candidate_engine.py#L447-L632)
- **Purpose:** Implements `audit_decision` in `campaign_ledger.candidate_engine`.
- **Parameters:** `request: CampaignRequest`, `contract: DecisionContract`, `candidates: Iterable[AllocationCandidate]`, `decision: AllocationDecision`, `dataset: Dataset | None`
- **Return value:** `AuditResult`
- **Internal calls:** `sum`, `any`, `append`, `items`, `extend`, `AuditResult`, `Decimal`, `get`, `len`, `tuple`
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** code/tests/test_candidate_engine.py, test_delivery_granularity.py

#### `campaign_ledger.candidate_engine.optimize_case(request: CampaignRequest, contract: DecisionContract, candidates: Iterable[AllocationCandidate], dataset: Dataset | None = None) -> AllocationDecision`

- **Location:** [`code/campaign_ledger/candidate_engine.py:635-710`](../code/campaign_ledger/candidate_engine.py#L635-L710)
- **Purpose:** Deterministic one-placement optimizer; it will not pool unproven overlapping cohorts.
- **Parameters:** `request: CampaignRequest`, `contract: DecisionContract`, `candidates: Iterable[AllocationCandidate]`, `dataset: Dataset | None`
- **Return value:** `AllocationDecision`
- **Internal calls:** `tuple`, `AllocationItem`, `AllocationDecision`, `audit_decision`, `replace`, `min`, `_project`, `append`, `sort`, `AuditResult`
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** code/tests/test_candidate_engine.py, test_delivery_granularity.py

#### `campaign_ledger.candidate_engine.optimize_dataset(requests: Iterable[CampaignRequest], contracts: Iterable[DecisionContract], candidates: Iterable[AllocationCandidate], dataset: Dataset | None = None) -> tuple[AllocationDecision, ...]`

- **Location:** [`code/campaign_ledger/candidate_engine.py:713-721`](../code/campaign_ledger/candidate_engine.py#L713-L721)
- **Purpose:** Implements `optimize_dataset` in `campaign_ledger.candidate_engine`.
- **Parameters:** `requests: Iterable[CampaignRequest]`, `contracts: Iterable[DecisionContract]`, `candidates: Iterable[AllocationCandidate]`, `dataset: Dataset | None`
- **Return value:** `tuple[AllocationDecision, ...]`
- **Internal calls:** `tuple`, `optimize_case`
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** code/tests/test_candidate_engine.py, test_delivery_granularity.py

### Module `code/campaign_ledger/contract_compiler.py`

#### `campaign_ledger.contract_compiler._ev(rule_id: str, ref: str, typ: SourceType, origin: str, excerpt: str, overrides: str | None = None, status: RuleStatus = RuleStatus.RESOLVED) -> RuleEvidence`

- **Location:** [`code/campaign_ledger/contract_compiler.py:15-17`](../code/campaign_ledger/contract_compiler.py#L15-L17)
- **Purpose:** Implements `_ev` in `campaign_ledger.contract_compiler`.
- **Parameters:** `rule_id: str`, `ref: str`, `typ: SourceType`, `origin: str`, `excerpt: str`, `overrides: str | None`, `status: RuleStatus`
- **Return value:** `RuleEvidence`
- **Internal calls:** `RuleEvidence`, `strip`
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** code/tests/test_contract_compiler.py

#### `campaign_ledger.contract_compiler._brief_line(brief: CampaignBrief, label: str) -> tuple[str, str] | None`

- **Location:** [`code/campaign_ledger/contract_compiler.py:20-22`](../code/campaign_ledger/contract_compiler.py#L20-L22)
- **Purpose:** Implements `_brief_line` in `campaign_ledger.contract_compiler`.
- **Parameters:** `brief: CampaignBrief`, `label: str`
- **Return value:** `tuple[str, str] | None`
- **Internal calls:** `search`, `strip`, `escape`, `group`, `as_posix`, `replace`, `lower`
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** code/tests/test_contract_compiler.py

#### `campaign_ledger.contract_compiler._unit(text: str) -> CountingUnit`

- **Location:** [`code/campaign_ledger/contract_compiler.py:25-41`](../code/campaign_ledger/contract_compiler.py#L25-L41)
- **Purpose:** Implements `_unit` in `campaign_ledger.contract_compiler`.
- **Parameters:** `text: str`
- **Return value:** `CountingUnit`
- **Internal calls:** `lower`, `search`
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** code/tests/test_contract_compiler.py

#### `campaign_ledger.contract_compiler.compile_contract(req: CampaignRequest, brief: CampaignBrief) -> DecisionContract`

- **Location:** [`code/campaign_ledger/contract_compiler.py:44-143`](../code/campaign_ledger/contract_compiler.py#L44-L143)
- **Purpose:** Implements `compile_contract` in `campaign_ledger.contract_compiler`.
- **Parameters:** `req: CampaignRequest`, `brief: CampaignBrief`
- **Return value:** `DecisionContract`
- **Internal calls:** `_brief_line`, `get`, `_ev`, `_unit`, `search`, `finditer`, `CompiledField`, `flag`, `tuple`, `bool`
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** code/tests/test_contract_compiler.py

#### `campaign_ledger.contract_compiler.compile_dataset(requests: Iterable[CampaignRequest], briefs: dict[str, CampaignBrief]) -> tuple[DecisionContract, ...]`

- **Location:** [`code/campaign_ledger/contract_compiler.py:146-152`](../code/campaign_ledger/contract_compiler.py#L146-L152)
- **Purpose:** Implements `compile_dataset` in `campaign_ledger.contract_compiler`.
- **Parameters:** `requests: Iterable[CampaignRequest]`, `briefs: dict[str, CampaignBrief]`
- **Return value:** `tuple[DecisionContract, ...]`
- **Internal calls:** `tuple`, `get`, `append`, `ValueError`, `compile_contract`
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** raises `ValueError`
- **Tests:** code/tests/test_contract_compiler.py

### Module `code/campaign_ledger/contracts.py`

#### `campaign_ledger.contracts.jsonable(value: Any) -> Any`

- **Location:** [`code/campaign_ledger/contracts.py:226-240`](../code/campaign_ledger/contracts.py#L226-L240)
- **Purpose:** Convert contract values to JSON-compatible primitives without losing nulls.
- **Parameters:** `value: Any`
- **Return value:** `Any`
- **Internal calls:** `isinstance`, `hasattr`, `str`, `isoformat`, `jsonable`, `getattr`, `items`
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** code/tests/test_contract_compiler.py

### Module `code/campaign_ledger/creative_engine.py`

#### `campaign_ledger.creative_engine.assess_comparison(rows: Sequence[Mapping[str, object]], deliveries: Mapping[str, Mapping[str, object]]) -> tuple[str, tuple[str, ...]]`

- **Location:** [`code/campaign_ledger/creative_engine.py:69-91`](../code/campaign_ledger/creative_engine.py#L69-L91)
- **Purpose:** Conservative design check; never promotes engagement to causal outcomes.
- **Parameters:** `rows: Sequence[Mapping[str, object]]`, `deliveries: Mapping[str, Mapping[str, object]]`
- **Return value:** `tuple[str, tuple[str, ...]]`
- **Internal calls:** `any`, `str`, `len`, `append`, `casefold`, `bool`, `all`, `tuple`, `strip`, `sum`
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** code/tests/test_creative_engine.py

#### `campaign_ledger.creative_engine.compare_ad_payloads(arms: Mapping[str, Sequence[Mapping[str, object]]]) -> tuple[str, ...]`

- **Location:** [`code/campaign_ledger/creative_engine.py:94-102`](../code/campaign_ledger/creative_engine.py#L94-L102)
- **Purpose:** List actual ad-catalog fields that differ across arms; no change is inferred from arm order.
- **Parameters:** `arms: Mapping[str, Sequence[Mapping[str, object]]]`
- **Return value:** `tuple[str, ...]`
- **Internal calls:** `tuple`, `str`, `len`, `append`, `values`, `get`
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** code/tests/test_creative_engine.py

#### `campaign_ledger.creative_engine.language_compatibility(copy_text: str | None, audience_language: str | None) -> str`

- **Location:** [`code/campaign_ledger/creative_engine.py:105-111`](../code/campaign_ledger/creative_engine.py#L105-L111)
- **Purpose:** Do not infer semantic language compatibility from script or ASCII alone.
- **Parameters:** `copy_text: str | None`, `audience_language: str | None`
- **Return value:** `str`
- **Internal calls:** `casefold`, `strip`
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** code/tests/test_creative_engine.py

#### `campaign_ledger.creative_engine.validate_observation(*, media_exists: bool, directly_observed: bool, provenance: Sequence[str], timestamp_ms: int | None = None, segment_start_ms: int | None = None, segment_end_ms: int | None = None) -> tuple[str, ...]`

- **Location:** [`code/campaign_ledger/creative_engine.py:114-123`](../code/campaign_ledger/creative_engine.py#L114-L123)
- **Purpose:** Implements `validate_observation` in `campaign_ledger.creative_engine`.
- **Parameters:** `media_exists: bool`, `directly_observed: bool`, `provenance: Sequence[str]`, `timestamp_ms: int | None`, `segment_start_ms: int | None`, `segment_end_ms: int | None`
- **Return value:** `tuple[str, ...]`
- **Internal calls:** `tuple`, `append`
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** code/tests/test_creative_engine.py

#### `campaign_ledger.creative_engine.calculate_test_cost(arm_costs: Sequence[Decimal], one_time_fees: Sequence[Decimal] | None = None) -> Decimal | None`

- **Location:** [`code/campaign_ledger/creative_engine.py:126-130`](../code/campaign_ledger/creative_engine.py#L126-L130)
- **Purpose:** Return only a source-backed two-arm cost; None means a price is missing.
- **Parameters:** `arm_costs: Sequence[Decimal]`, `one_time_fees: Sequence[Decimal] | None`
- **Return value:** `Decimal | None`
- **Internal calls:** `any`, `sum`, `len`, `Decimal`, `is_finite`
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** code/tests/test_creative_engine.py

#### `campaign_ledger.creative_engine.test_deadline_feasible(deadline: date | None, delivery_days: int | None, reporting_days: int | None, start: date) -> bool | None`

- **Location:** [`code/campaign_ledger/creative_engine.py:133-138`](../code/campaign_ledger/creative_engine.py#L133-L138)
- **Purpose:** Implements `test_deadline_feasible` in `campaign_ledger.creative_engine`.
- **Parameters:** `deadline: date | None`, `delivery_days: int | None`, `reporting_days: int | None`, `start: date`
- **Return value:** `bool | None`
- **Internal calls:** `timedelta`
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** code/tests/test_creative_engine.py

#### `campaign_ledger.creative_engine.validate_recommendation(recommendation: CreativeRecommendation, verified_observations: Sequence[CreativeObservation]) -> tuple[str, ...]`

- **Location:** [`code/campaign_ledger/creative_engine.py:141-154`](../code/campaign_ledger/creative_engine.py#L141-L154)
- **Purpose:** Implements `validate_recommendation` in `campaign_ledger.creative_engine`.
- **Parameters:** `recommendation: CreativeRecommendation`, `verified_observations: Sequence[CreativeObservation]`
- **Return value:** `tuple[str, ...]`
- **Internal calls:** `tuple`, `append`
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** code/tests/test_creative_engine.py

### Module `code/campaign_ledger/creative_recommendations.py`

#### `campaign_ledger.creative_recommendations._normal(value: object) -> str`

- **Location:** [`code/campaign_ledger/creative_recommendations.py:26-27`](../code/campaign_ledger/creative_recommendations.py#L26-L27)
- **Purpose:** Implements `_normal` in `campaign_ledger.creative_recommendations`.
- **Parameters:** `value: object`
- **Return value:** `str`
- **Internal calls:** `strip`, `sub`, `casefold`, `str`
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** code/tests/test_creative_recommendations.py

#### `campaign_ledger.creative_recommendations.extract_creative_change(question: str) -> str | None`

- **Location:** [`code/campaign_ledger/creative_recommendations.py:30-123`](../code/campaign_ledger/creative_recommendations.py#L30-L123)
- **Purpose:** Extract an explicit creative treatment; reject administrative fragments.
- **Parameters:** `question: str`
- **Return value:** `str | None`
- **Internal calls:** `str`, `search`, `sub`, `rstrip`, `groups`, `strip`, `group`, `casefold`
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** code/tests/test_creative_recommendations.py

#### `campaign_ledger.creative_recommendations.extract_experiment_change(question: str, legacy_change: str | None) -> str | None`

- **Location:** [`code/campaign_ledger/creative_recommendations.py:126-142`](../code/campaign_ledger/creative_recommendations.py#L126-L142)
- **Purpose:** Recover explicit experiment variables without promoting them to creative claims.
- **Parameters:** `question: str`, `legacy_change: str | None`
- **Return value:** `str | None`
- **Internal calls:** `extract_creative_change`, `sub`, `strip`, `search`, `casefold`, `str`
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** code/tests/test_creative_recommendations.py

#### `campaign_ledger.creative_recommendations._peer_brand(question: str) -> str | None`

- **Location:** [`code/campaign_ledger/creative_recommendations.py:145-155`](../code/campaign_ledger/creative_recommendations.py#L145-L155)
- **Purpose:** Extract only the named peer before the explicit engagement-target clause.
- **Parameters:** `question: str`
- **Return value:** `str | None`
- **Internal calls:** `search`, `strip`, `sub`, `group`
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** code/tests/test_creative_recommendations.py

#### `campaign_ledger.creative_recommendations._peer_folder_matches(folder: str, brand: str) -> bool`

- **Location:** [`code/campaign_ledger/creative_recommendations.py:158-166`](../code/campaign_ledger/creative_recommendations.py#L158-L166)
- **Purpose:** Implements `_peer_folder_matches` in `campaign_ledger.creative_recommendations`.
- **Parameters:** `folder: str`, `brand: str`
- **Return value:** `bool`
- **Internal calls:** `_normal`, `split`, `replace`, `pop`, `bool`, `join`
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** code/tests/test_creative_recommendations.py

#### `campaign_ledger.creative_recommendations._specific(observation: Mapping[str, object]) -> bool`

- **Location:** [`code/campaign_ledger/creative_recommendations.py:169-177`](../code/campaign_ledger/creative_recommendations.py#L169-L177)
- **Purpose:** Implements `_specific` in `campaign_ledger.creative_recommendations`.
- **Parameters:** `observation: Mapping[str, object]`
- **Return value:** `bool`
- **Internal calls:** `casefold`, `bool`, `strip`, `get`, `any`, `str`
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** code/tests/test_creative_recommendations.py

#### `campaign_ledger.creative_recommendations._asset_observation(request: object, ads: Mapping[str, Mapping[str, object]], observations: Sequence[Mapping[str, object]], *, preferred_ad_id: str | None = None, preferred_campaign_id: str | None = None, question: str = '') -> Mapping[str, object] | None`

- **Location:** [`code/campaign_ledger/creative_recommendations.py:180-208`](../code/campaign_ledger/creative_recommendations.py#L180-L208)
- **Purpose:** Implements `_asset_observation` in `campaign_ledger.creative_recommendations`.
- **Parameters:** `request: object`, `ads: Mapping[str, Mapping[str, object]]`, `observations: Sequence[Mapping[str, object]]`, `preferred_ad_id: str | None`, `preferred_campaign_id: str | None`, `question: str`
- **Return value:** `Mapping[str, object] | None`
- **Internal calls:** `casefold`, `any`, `max`, `get`, `endswith`, `_specific`, `str`, `int`, `len`, `getattr`
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** code/tests/test_creative_recommendations.py

#### `campaign_ledger.creative_recommendations._make(*, case_id: str, ad_id: str | None, kind: RecommendationType, element: str, observation: Mapping[str, object], proposed: str, reason: str, primary: str, secondary: str, limitations: Sequence[str] = ()) -> CreativeRecommendation`

- **Location:** [`code/campaign_ledger/creative_recommendations.py:211-234`](../code/campaign_ledger/creative_recommendations.py#L211-L234)
- **Purpose:** Implements `_make` in `campaign_ledger.creative_recommendations`.
- **Parameters:** `case_id: str`, `ad_id: str | None`, `kind: RecommendationType`, `element: str`, `observation: Mapping[str, object]`, `proposed: str`, `reason: str`, `primary: str`, `secondary: str`, `limitations: Sequence[str]`
- **Return value:** `CreativeRecommendation`
- **Internal calls:** `extend`, `str`, `get`, `CreativeRecommendation`, `tuple`, `fromkeys`
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** code/tests/test_creative_recommendations.py

#### `campaign_ledger.creative_recommendations.build_creative_recommendations(requests: Sequence[object], briefs: Mapping[str, object], ads: Mapping[str, Mapping[str, object]], observations: Sequence[Mapping[str, object]], experiments: Sequence[Mapping[str, object]]) -> list[dict[str, object]]`

- **Location:** [`code/campaign_ledger/creative_recommendations.py:237-371`](../code/campaign_ledger/creative_recommendations.py#L237-L371)
- **Purpose:** Return validated TEST/KEEP recommendations; suppress vague test fragments.
- **Parameters:** `requests: Sequence[object]`, `briefs: Mapping[str, object]`, `ads: Mapping[str, Mapping[str, object]]`, `observations: Sequence[Mapping[str, object]]`, `experiments: Sequence[Mapping[str, object]]`
- **Return value:** `list[dict[str, object]]`
- **Internal calls:** `values`, `list`, `str`, `append`, `get`, `_peer_brand`, `search`, `setdefault`, `getattr`, `extract_creative_change`
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** code/tests/test_creative_recommendations.py

### Module `code/campaign_ledger/gemini_client.py`

#### `campaign_ledger.gemini_client._read_dotenv_fallback(dotenv_path: Path = Path('.env')) -> dict[str, str]`

- **Location:** [`code/campaign_ledger/gemini_client.py:38-52`](../code/campaign_ledger/gemini_client.py#L38-L52)
- **Purpose:** Read key=value pairs from .env without mutating os.environ or logging values.
- **Parameters:** `dotenv_path: Path`
- **Return value:** `dict[str, str]`
- **Internal calls:** `Path`, `splitlines`, `is_file`, `strip`, `split`, `read_text`, `startswith`
- **State & side effects:** filesystem I/O
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** code/tests/test_gemini_integration.py

#### `campaign_ledger.gemini_client.resolve_gemini_config(dotenv_path: Path | None = None) -> tuple[str, str]`

- **Location:** [`code/campaign_ledger/gemini_client.py:55-67`](../code/campaign_ledger/gemini_client.py#L55-L67)
- **Purpose:** Resolve (api_key, model) from environment or optional .env without exposing secrets.
- **Parameters:** `dotenv_path: Path | None`
- **Return value:** `tuple[str, str]`
- **Internal calls:** `strip`, `_read_dotenv_fallback`, `GeminiConfigurationError`, `getenv`, `get`
- **State & side effects:** environment read
- **Failure behavior:** raises `GeminiConfigurationError`
- **Tests:** code/tests/test_gemini_integration.py

#### `campaign_ledger.gemini_client.UsageTracker.record_tokens(self, inp: int | None, out: int | None, thoughts: int | None, tot: int | None) -> None`

- **Location:** [`code/campaign_ledger/gemini_client.py:91-107`](../code/campaign_ledger/gemini_client.py#L91-L107)
- **Purpose:** Implements `UsageTracker.record_tokens` in `campaign_ledger.gemini_client`.
- **Parameters:** `self: Any`, `inp: int | None`, `out: int | None`, `thoughts: int | None`, `tot: int | None`
- **Return value:** `None`
- **Internal calls:** none
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** code/tests/test_gemini_integration.py

#### `campaign_ledger.gemini_client.UsageTracker.to_dict(self) -> dict[str, Any]`

- **Location:** [`code/campaign_ledger/gemini_client.py:109-127`](../code/campaign_ledger/gemini_client.py#L109-L127)
- **Purpose:** Implements `UsageTracker.to_dict` in `campaign_ledger.gemini_client`.
- **Parameters:** `self: Any`
- **Return value:** `dict[str, Any]`
- **Internal calls:** `round`, `list`
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** code/tests/test_gemini_integration.py

#### `campaign_ledger.gemini_client.GeminiClient.__init__(self, *, api_key: str, model: str, cache_path: Path, timeout_seconds: float = 30.0, max_retries: int = 2, sdk_client: Any = None) -> None`

- **Location:** [`code/campaign_ledger/gemini_client.py:144-163`](../code/campaign_ledger/gemini_client.py#L144-L163)
- **Purpose:** Implements `GeminiClient.__init__` in `campaign_ledger.gemini_client`.
- **Parameters:** `self: Any`, `api_key: str`, `model: str`, `cache_path: Path`, `timeout_seconds: float`, `max_retries: int`, `sdk_client: Any`
- **Return value:** `None`
- **Internal calls:** `GeminiConfigurationError`
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** raises `GeminiConfigurationError`
- **Tests:** code/tests/test_gemini_integration.py

#### `campaign_ledger.gemini_client.GeminiClient._get_sdk_client(self) -> Any`

- **Location:** [`code/campaign_ledger/gemini_client.py:165-176`](../code/campaign_ledger/gemini_client.py#L165-L176)
- **Purpose:** Implements `GeminiClient._get_sdk_client` in `campaign_ledger.gemini_client`.
- **Parameters:** `self: Any`
- **Return value:** `Any`
- **Internal calls:** `Client`, `GeminiConfigurationError`, `int`
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** raises `GeminiConfigurationError`
- **Tests:** code/tests/test_gemini_integration.py

#### `campaign_ledger.gemini_client.GeminiClient._cache_key(model: str, prompt_version: str, prompt_text: str, schema: dict[str, Any] | None) -> str`

- **Location:** [`code/campaign_ledger/gemini_client.py:179-185`](../code/campaign_ledger/gemini_client.py#L179-L185)
- **Purpose:** Implements `GeminiClient._cache_key` in `campaign_ledger.gemini_client`.
- **Parameters:** `model: str`, `prompt_version: str`, `prompt_text: str`, `schema: dict[str, Any] | None`
- **Return value:** `str`
- **Internal calls:** `dumps`, `hexdigest`, `sha256`, `encode`
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** code/tests/test_gemini_integration.py

#### `campaign_ledger.gemini_client.GeminiClient._init_cache(self, conn: sqlite3.Connection) -> None`

- **Location:** [`code/campaign_ledger/gemini_client.py:187-194`](../code/campaign_ledger/gemini_client.py#L187-L194)
- **Purpose:** Implements `GeminiClient._init_cache` in `campaign_ledger.gemini_client`.
- **Parameters:** `self: Any`, `conn: sqlite3.Connection`
- **Return value:** `None`
- **Internal calls:** `execute`, `fetchall`
- **State & side effects:** SQLite DB
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** code/tests/test_gemini_integration.py

#### `campaign_ledger.gemini_client.GeminiClient.generate_json(self, *, prompt: str, prompt_version: str, response_schema: dict[str, Any] | None = None, tracker: UsageTracker | None = None, use_cache: bool = True) -> GeminiCallResult`

- **Location:** [`code/campaign_ledger/gemini_client.py:196-302`](../code/campaign_ledger/gemini_client.py#L196-L302)
- **Purpose:** Implements `GeminiClient.generate_json` in `campaign_ledger.gemini_client`.
- **Parameters:** `self: Any`, `prompt: str`, `prompt_version: str`, `response_schema: dict[str, Any] | None`, `tracker: UsageTracker | None`, `use_cache: bool`
- **Return value:** `GeminiCallResult`
- **Internal calls:** `_cache_key`, `mkdir`, `connect`, `_init_cache`, `_get_sdk_client`, `monotonic`, `range`, `GeminiError`, `close`, `fetchone`
- **State & side effects:** SQLite DB, external/subprocess call, filesystem I/O
- **Failure behavior:** raises `GeminiError`, raises `GeminiResponseError`, raises `GeminiAuthError`, raises `GeminiRateLimitError`, raises `GeminiTimeoutError`
- **Tests:** code/tests/test_gemini_integration.py

### Module `code/campaign_ledger/gemini_enrichment.py`

#### `campaign_ledger.gemini_enrichment.validate_response(raw: str, allowed: set[str], source_text: str) -> dict[str, Any]`

- **Location:** [`code/campaign_ledger/gemini_enrichment.py:14-22`](../code/campaign_ledger/gemini_enrichment.py#L14-L22)
- **Purpose:** Implements `validate_response` in `campaign_ledger.gemini_enrichment`.
- **Parameters:** `raw: str`, `allowed: set[str]`, `source_text: str`
- **Return value:** `dict[str, Any]`
- **Internal calls:** `loads`, `InvalidEnrichment`, `isinstance`, `set`
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** raises `InvalidEnrichment`
- **Tests:** code/tests/test_contract_compiler.py

#### `campaign_ledger.gemini_enrichment.GeminiEnricher.__init__(self, cache: Path, daily_budget: int | None = None)`

- **Location:** [`code/campaign_ledger/gemini_enrichment.py:25-27`](../code/campaign_ledger/gemini_enrichment.py#L25-L27)
- **Purpose:** Implements `GeminiEnricher.__init__` in `campaign_ledger.gemini_enrichment`.
- **Parameters:** `self: Any`, `cache: Path`, `daily_budget: int | None`
- **Return value:** `inferred / None`
- **Internal calls:** `int`, `ValueError`, `getenv`
- **State & side effects:** environment read
- **Failure behavior:** raises `ValueError`
- **Tests:** code/tests/test_contract_compiler.py

#### `campaign_ledger.gemini_enrichment.GeminiEnricher.enrich(self, prompt: str, unresolved_fields: set[str], source_text: str) -> dict[str, Any]`

- **Location:** [`code/campaign_ledger/gemini_enrichment.py:28-66`](../code/campaign_ledger/gemini_enrichment.py#L28-L66)
- **Purpose:** Implements `GeminiEnricher.enrich` in `campaign_ledger.gemini_enrichment`.
- **Parameters:** `self: Any`, `prompt: str`, `unresolved_fields: set[str]`, `source_text: str`
- **Return value:** `dict[str, Any]`
- **Internal calls:** `hexdigest`, `mkdir`, `connect`, `execute`, `fetchone`, `strftime`, `Request`, `range`, `commit`, `close`
- **State & side effects:** SQLite DB, environment read, external/subprocess call, filesystem I/O
- **Failure behavior:** raises `EnrichmentDisabled`
- **Tests:** code/tests/test_contract_compiler.py

### Module `code/campaign_ledger/ingestion.py`

#### `campaign_ledger.ingestion._decimal(value: str, field: str, case_id: str, *, optional: bool = False) -> Decimal | None`

- **Location:** [`code/campaign_ledger/ingestion.py:51-62`](../code/campaign_ledger/ingestion.py#L51-L62)
- **Purpose:** Implements `_decimal` in `campaign_ledger.ingestion`.
- **Parameters:** `value: str`, `field: str`, `case_id: str`, `optional: bool`
- **Return value:** `Decimal | None`
- **Internal calls:** `Decimal`, `is_finite`, `DatasetError`
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** raises `DatasetError`
- **Tests:** code/tests/test_ingestion.py

#### `campaign_ledger.ingestion._date(value: str, field: str, case_id: str, *, optional: bool = False) -> date | None`

- **Location:** [`code/campaign_ledger/ingestion.py:65-74`](../code/campaign_ledger/ingestion.py#L65-L74)
- **Purpose:** Implements `_date` in `campaign_ledger.ingestion`.
- **Parameters:** `value: str`, `field: str`, `case_id: str`, `optional: bool`
- **Return value:** `date | None`
- **Internal calls:** `fromisoformat`, `isoformat`, `DatasetError`
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** raises `DatasetError`
- **Tests:** code/tests/test_ingestion.py

#### `campaign_ledger.ingestion.load_requests(path: Path) -> tuple[CampaignRequest, ...]`

- **Location:** [`code/campaign_ledger/ingestion.py:77-111`](../code/campaign_ledger/ingestion.py#L77-L111)
- **Purpose:** Implements `load_requests` in `campaign_ledger.ingestion`.
- **Parameters:** `path: Path`
- **Return value:** `tuple[CampaignRequest, ...]`
- **Internal calls:** `tuple`, `open`, `DictReader`, `set`, `enumerate`, `DatasetError`, `strip`, `add`, `any`, `append`
- **State & side effects:** filesystem I/O
- **Failure behavior:** raises `DatasetError`
- **Tests:** code/tests/test_ingestion.py

#### `campaign_ledger.ingestion.load_briefs(directory: Path) -> Mapping[str, CampaignBrief]`

- **Location:** [`code/campaign_ledger/ingestion.py:114-126`](../code/campaign_ledger/ingestion.py#L114-L126)
- **Purpose:** Implements `load_briefs` in `campaign_ledger.ingestion`.
- **Parameters:** `directory: Path`
- **Return value:** `Mapping[str, CampaignBrief]`
- **Internal calls:** `compile`, `sorted`, `MappingProxyType`, `glob`, `read_text`, `findall`, `CampaignBrief`, `len`, `DatasetError`
- **State & side effects:** filesystem I/O
- **Failure behavior:** raises `DatasetError`
- **Tests:** code/tests/test_ingestion.py

#### `campaign_ledger.ingestion.load_sqlite_tables(dataset_dir: Path) -> Mapping[str, tuple[Mapping[str, object], ...]]`

- **Location:** [`code/campaign_ledger/ingestion.py:129-145`](../code/campaign_ledger/ingestion.py#L129-L145)
- **Purpose:** Implements `load_sqlite_tables` in `campaign_ledger.ingestion`.
- **Parameters:** `dataset_dir: Path`
- **Return value:** `Mapping[str, tuple[Mapping[str, object], ...]]`
- **Internal calls:** `items`, `MappingProxyType`, `connect`, `is_file`, `DatasetError`, `fetchall`, `tuple`, `close`, `resolve`, `execute`
- **State & side effects:** SQLite DB
- **Failure behavior:** raises `DatasetError`
- **Tests:** code/tests/test_ingestion.py

#### `campaign_ledger.ingestion._source(table: str, row: Mapping[str, object]) -> SourceProvenance`

- **Location:** [`code/campaign_ledger/ingestion.py:148-165`](../code/campaign_ledger/ingestion.py#L148-L165)
- **Purpose:** Implements `_source` in `campaign_ledger.ingestion`.
- **Parameters:** `table: str`, `row: Mapping[str, object]`
- **Return value:** `SourceProvenance`
- **Internal calls:** `str`, `SourceProvenance`, `MappingProxyType`, `dict`
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** code/tests/test_ingestion.py

#### `campaign_ledger.ingestion._field_date(row: Mapping[str, object], field: str, table: str, *, optional: bool = False) -> date | None`

- **Location:** [`code/campaign_ledger/ingestion.py:168-174`](../code/campaign_ledger/ingestion.py#L168-L174)
- **Purpose:** Implements `_field_date` in `campaign_ledger.ingestion`.
- **Parameters:** `row: Mapping[str, object]`, `field: str`, `table: str`, `optional: bool`
- **Return value:** `date | None`
- **Internal calls:** `_date`, `isinstance`, `DatasetError`, `_source`
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** raises `DatasetError`
- **Tests:** code/tests/test_ingestion.py

#### `campaign_ledger.ingestion._field_int(row: Mapping[str, object], field: str, table: str, *, optional: bool = True) -> int | None`

- **Location:** [`code/campaign_ledger/ingestion.py:177-191`](../code/campaign_ledger/ingestion.py#L177-L191)
- **Purpose:** Implements `_field_int` in `campaign_ledger.ingestion`.
- **Parameters:** `row: Mapping[str, object]`, `field: str`, `table: str`, `optional: bool`
- **Return value:** `int | None`
- **Internal calls:** `isinstance`, `DatasetError`, `int`, `str`, `strip`
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** raises `DatasetError`
- **Tests:** code/tests/test_ingestion.py

#### `campaign_ledger.ingestion._field_money(row: Mapping[str, object], field: str, table: str, *, optional: bool = True) -> Decimal | None`

- **Location:** [`code/campaign_ledger/ingestion.py:194-204`](../code/campaign_ledger/ingestion.py#L194-L204)
- **Purpose:** Implements `_field_money` in `campaign_ledger.ingestion`.
- **Parameters:** `row: Mapping[str, object]`, `field: str`, `table: str`, `optional: bool`
- **Return value:** `Decimal | None`
- **Internal calls:** `Decimal`, `DatasetError`, `str`, `is_finite`
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** raises `DatasetError`
- **Tests:** code/tests/test_ingestion.py

#### `campaign_ledger.ingestion.load_evidence_models(tables: Mapping[str, tuple[Mapping[str, object], ...]]) -> EvidenceCatalog`

- **Location:** [`code/campaign_ledger/ingestion.py:207-275`](../code/campaign_ledger/ingestion.py#L207-L275)
- **Purpose:** Normalize database rows into typed evidence while retaining immutable source rows.
- **Parameters:** `tables: Mapping[str, tuple[Mapping[str, object], ...]]`
- **Return value:** `EvidenceCatalog`
- **Internal calls:** `tuple`, `EvidenceCatalog`, `_unique_ids`, `len`, `DatasetError`, `Delivery`, `OutcomeReport`, `SecondaryReport`, `AdLimit`, `ABTest`
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** raises `DatasetError`
- **Tests:** code/tests/test_ingestion.py

#### `campaign_ledger.ingestion._unique_ids(rows: Iterable[Mapping[str, object]], key: str, table: str) -> set[str]`

- **Location:** [`code/campaign_ledger/ingestion.py:278-282`](../code/campaign_ledger/ingestion.py#L278-L282)
- **Purpose:** Implements `_unique_ids` in `campaign_ledger.ingestion`.
- **Parameters:** `rows: Iterable[Mapping[str, object]]`, `key: str`, `table: str`
- **Return value:** `set[str]`
- **Internal calls:** `set`, `str`, `len`, `DatasetError`
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** raises `DatasetError`
- **Tests:** code/tests/test_ingestion.py

#### `campaign_ledger.ingestion.validate_relationships(dataset: Dataset) -> None`

- **Location:** [`code/campaign_ledger/ingestion.py:285-326`](../code/campaign_ledger/ingestion.py#L285-L326)
- **Purpose:** Implements `validate_relationships` in `campaign_ledger.ingestion`.
- **Parameters:** `dataset: Dataset`
- **Return value:** `None`
- **Internal calls:** `set`, `_unique_ids`, `items`, `DatasetError`
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** raises `DatasetError`
- **Tests:** code/tests/test_ingestion.py

#### `campaign_ledger.ingestion.validate_media_references(dataset: Dataset, dataset_dir: Path) -> None`

- **Location:** [`code/campaign_ledger/ingestion.py:329-342`](../code/campaign_ledger/ingestion.py#L329-L342)
- **Purpose:** Implements `validate_media_references` in `campaign_ledger.ingestion`.
- **Parameters:** `dataset: Dataset`, `dataset_dir: Path`
- **Return value:** `None`
- **Internal calls:** `resolve`, `splitlines`, `Path`, `strip`, `str`, `is_absolute`, `DatasetError`, `is_file`, `is_relative_to`
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** raises `DatasetError`
- **Tests:** code/tests/test_ingestion.py

#### `campaign_ledger.ingestion.load_dataset(dataset_dir: Path) -> Dataset`

- **Location:** [`code/campaign_ledger/ingestion.py:345-355`](../code/campaign_ledger/ingestion.py#L345-L355)
- **Purpose:** Implements `load_dataset` in `campaign_ledger.ingestion`.
- **Parameters:** `dataset_dir: Path`
- **Return value:** `Dataset`
- **Internal calls:** `resolve`, `load_requests`, `load_briefs`, `load_sqlite_tables`, `load_evidence_models`, `Dataset`, `validate_relationships`, `validate_media_references`
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** code/tests/test_ingestion.py

### Module `code/campaign_ledger/metrics.py`

#### `campaign_ledger.metrics._scope_rows(dataset: Dataset, case_id: str)`

- **Location:** [`code/campaign_ledger/metrics.py:75-76`](../code/campaign_ledger/metrics.py#L75-L76)
- **Purpose:** Implements `_scope_rows` in `campaign_ledger.metrics`.
- **Parameters:** `dataset: Dataset`, `case_id: str`
- **Return value:** `inferred / None`
- **Internal calls:** none
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** code/tests/test_metrics.py

#### `campaign_ledger.metrics.calculate_net_value(*, signed_contribution_total: Decimal, media_spend: Decimal, incentive_amount: Decimal, qualifying_outcomes: int, incentive_basis: str) -> Decimal`

- **Location:** [`code/campaign_ledger/metrics.py:79-87`](../code/campaign_ledger/metrics.py#L79-L87)
- **Purpose:** Calculate net value only for the supported explicit per-outcome or fixed incentive basis.
- **Parameters:** `signed_contribution_total: Decimal`, `media_spend: Decimal`, `incentive_amount: Decimal`, `qualifying_outcomes: int`, `incentive_basis: str`
- **Return value:** `Decimal`
- **Internal calls:** `Decimal`, `ValueError`
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** raises `ValueError`
- **Tests:** code/tests/test_metrics.py

#### `campaign_ledger.metrics._evaluate_primary(request: CampaignRequest, contract: DecisionContract, dataset: Dataset) -> MetricResult`

- **Location:** [`code/campaign_ledger/metrics.py:90-193`](../code/campaign_ledger/metrics.py#L90-L193)
- **Purpose:** Implements `_evaluate_primary` in `campaign_ledger.metrics`.
- **Parameters:** `request: CampaignRequest`, `contract: DecisionContract`, `dataset: Dataset`
- **Return value:** `MetricResult`
- **Internal calls:** `_scope_rows`, `extend`, `sum`, `any`, `MetricResult`, `str`, `resolve_delivery`, `bool`, `Decimal`, `resolve_outcome_report`
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** code/tests/test_metrics.py

#### `campaign_ledger.metrics.evaluate_secondary(request: CampaignRequest, dataset: Dataset) -> ConstraintResult`

- **Location:** [`code/campaign_ledger/metrics.py:196-221`](../code/campaign_ledger/metrics.py#L196-L221)
- **Purpose:** Implements `evaluate_secondary` in `campaign_ledger.metrics`.
- **Parameters:** `request: CampaignRequest`, `dataset: Dataset`
- **Return value:** `ConstraintResult`
- **Internal calls:** `_scope_rows`, `ConstraintResult`, `str`, `resolve_secondary_report`, `extend`, `Decimal`, `tuple`, `isoformat`, `len`, `int`
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** code/tests/test_metrics.py

#### `campaign_ledger.metrics.evaluate_case(request: CampaignRequest, contract: DecisionContract, dataset: Dataset) -> CaseAssessment`

- **Location:** [`code/campaign_ledger/metrics.py:224-248`](../code/campaign_ledger/metrics.py#L224-L248)
- **Purpose:** Implements `evaluate_case` in `campaign_ledger.metrics`.
- **Parameters:** `request: CampaignRequest`, `contract: DecisionContract`, `dataset: Dataset`
- **Return value:** `CaseAssessment`
- **Internal calls:** `_evaluate_primary`, `evaluate_secondary`, `enumerate`, `CaseAssessment`, `append`, `tuple`, `Decimal`, `str`, `ConstraintResult`, `isoformat`
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** code/tests/test_metrics.py

#### `campaign_ledger.metrics.assess_dataset(requests: Iterable[CampaignRequest], contracts: Iterable[DecisionContract], dataset: Dataset) -> tuple[CaseAssessment, ...]`

- **Location:** [`code/campaign_ledger/metrics.py:251-253`](../code/campaign_ledger/metrics.py#L251-L253)
- **Purpose:** Implements `assess_dataset` in `campaign_ledger.metrics`.
- **Parameters:** `requests: Iterable[CampaignRequest]`, `contracts: Iterable[DecisionContract]`, `dataset: Dataset`
- **Return value:** `tuple[CaseAssessment, ...]`
- **Internal calls:** `tuple`, `evaluate_case`
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** code/tests/test_metrics.py

### Module `code/campaign_ledger/semantic_analysis.py`

#### `campaign_ledger.semantic_analysis._has_forbidden_keys(obj: Any) -> str | None`

- **Location:** [`code/campaign_ledger/semantic_analysis.py:102-115`](../code/campaign_ledger/semantic_analysis.py#L102-L115)
- **Purpose:** Implements `_has_forbidden_keys` in `campaign_ledger.semantic_analysis`.
- **Parameters:** `obj: Any`
- **Return value:** `str | None`
- **Internal calls:** `isinstance`, `items`, `_has_forbidden_keys`, `lower`, `str`
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** code/tests/test_gemini_integration.py

#### `campaign_ledger.semantic_analysis.validate_semantic_proposal(raw_text: str, *, expected_case_id: str, expected_category: str, allowed_evidence_ids: set[str], model_id: str, execution_id: str, cached: bool) -> SemanticProposal`

- **Location:** [`code/campaign_ledger/semantic_analysis.py:118-199`](../code/campaign_ledger/semantic_analysis.py#L118-L199)
- **Purpose:** Validate structured Gemini JSON against schema, allowed evidence IDs, and safety boundaries.
- **Parameters:** `raw_text: str`, `expected_case_id: str`, `expected_category: str`, `allowed_evidence_ids: set[str]`, `model_id: str`, `execution_id: str`, `cached: bool`
- **Return value:** `SemanticProposal`
- **Internal calls:** `_has_forbidden_keys`, `SemanticProposal`, `loads`, `isinstance`, `SemanticValidationError`, `set`, `keys`, `strip`, `append`, `tuple`
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** raises `SemanticValidationError`
- **Tests:** code/tests/test_gemini_integration.py

#### `campaign_ledger.semantic_analysis._jsonl(path: Path) -> list[dict[str, Any]]`

- **Location:** [`code/campaign_ledger/semantic_analysis.py:202-205`](../code/campaign_ledger/semantic_analysis.py#L202-L205)
- **Purpose:** Implements `_jsonl` in `campaign_ledger.semantic_analysis`.
- **Parameters:** `path: Path`
- **Return value:** `list[dict[str, Any]]`
- **Internal calls:** `exists`, `loads`, `splitlines`, `strip`, `read_text`
- **State & side effects:** filesystem I/O
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** code/tests/test_gemini_integration.py

#### `campaign_ledger.semantic_analysis.build_semantic_tasks(data: Any, artifacts_dir: Path, *, max_cases: int | None = None) -> list[dict[str, Any]]`

- **Location:** [`code/campaign_ledger/semantic_analysis.py:208-352`](../code/campaign_ledger/semantic_analysis.py#L208-L352)
- **Purpose:** Select high-value, non-sensitive semantic tasks from already-extracted artifacts.
- **Parameters:** `data: Any`, `artifacts_dir: Path`, `max_cases: int | None`
- **Return value:** `list[dict[str, Any]]`
- **Internal calls:** `_jsonl`, `set`, `exists`, `sorted`, `get`, `str`, `loads`, `items`, `append`, `add`
- **State & side effects:** filesystem I/O
- **Failure behavior:** raises `ValueError`
- **Tests:** code/tests/test_gemini_integration.py

#### `campaign_ledger.semantic_analysis.run_semantic_analysis(*, data: Any, artifacts_dir: Path, client: GeminiClient, max_cases: int | None = None, use_cache: bool = True) -> tuple[list[SemanticProposal], list[dict[str, Any]], UsageTracker]`

- **Location:** [`code/campaign_ledger/semantic_analysis.py:355-418`](../code/campaign_ledger/semantic_analysis.py#L355-L418)
- **Purpose:** Execute bounded Gemini semantic reasoning and validate every response.
- **Parameters:** `data: Any`, `artifacts_dir: Path`, `client: GeminiClient`, `max_cases: int | None`, `use_cache: bool`
- **Return value:** `tuple[list[SemanticProposal], list[dict[str, Any]], UsageTracker]`
- **Internal calls:** `UsageTracker`, `build_semantic_tasks`, `set`, `len`, `generate_json`, `add`, `validate_semantic_proposal`, `append`, `dumps`, `uuid4`
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** code/tests/test_gemini_integration.py

#### `campaign_ledger.semantic_analysis.SemanticProposal.to_dict(self) -> dict[str, Any]`

- **Location:** [`code/campaign_ledger/semantic_analysis.py:87-99`](../code/campaign_ledger/semantic_analysis.py#L87-L99)
- **Purpose:** Implements `SemanticProposal.to_dict` in `campaign_ledger.semantic_analysis`.
- **Parameters:** `self: Any`
- **Return value:** `dict[str, Any]`
- **Internal calls:** `list`
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** code/tests/test_gemini_integration.py

### Module `code/campaign_ledger/submission.py`

#### `campaign_ledger.submission._num(v: Any) -> int | float | None`

- **Location:** [`code/campaign_ledger/submission.py:31-36`](../code/campaign_ledger/submission.py#L31-L36)
- **Purpose:** Implements `_num` in `campaign_ledger.submission`.
- **Parameters:** `v: Any`
- **Return value:** `int | float | None`
- **Internal calls:** `isinstance`, `int`, `float`, `to_integral_value`
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** code/tests/test_submission.py

#### `campaign_ledger.submission._dump(v: Any) -> str`

- **Location:** [`code/campaign_ledger/submission.py:39-40`](../code/campaign_ledger/submission.py#L39-L40)
- **Purpose:** Implements `_dump` in `campaign_ledger.submission`.
- **Parameters:** `v: Any`
- **Return value:** `str`
- **Internal calls:** `dumps`, `jsonable`
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** code/tests/test_submission.py

#### `campaign_ledger.submission._status(x: Any) -> str`

- **Location:** [`code/campaign_ledger/submission.py:43-53`](../code/campaign_ledger/submission.py#L43-L53)
- **Purpose:** Map internal ResultStatus to challenge output status without hiding failures or ambiguity.
- **Parameters:** `x: Any`
- **Return value:** `str`
- **Internal calls:** `getattr`, `get`
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** code/tests/test_submission.py

#### `campaign_ledger.submission._primary_value(x: Any) -> int | float | None`

- **Location:** [`code/campaign_ledger/submission.py:56-61`](../code/campaign_ledger/submission.py#L56-L61)
- **Purpose:** Return only the actual calculated primary metric value; never substitute raw numerator.
- **Parameters:** `x: Any`
- **Return value:** `int | float | None`
- **Internal calls:** `getattr`, `_num`
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** code/tests/test_submission.py

#### `campaign_ledger.submission._primary_unit(x: Any) -> str | None`

- **Location:** [`code/campaign_ledger/submission.py:64-67`](../code/campaign_ledger/submission.py#L64-L67)
- **Purpose:** Implements `_primary_unit` in `campaign_ledger.submission`.
- **Parameters:** `x: Any`
- **Return value:** `str | None`
- **Internal calls:** `getattr`
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** code/tests/test_submission.py

#### `campaign_ledger.submission._secondary_value(x: Any) -> int | float | None`

- **Location:** [`code/campaign_ledger/submission.py:70-79`](../code/campaign_ledger/submission.py#L70-L79)
- **Purpose:** Convert internal fractional secondary rate to percentage scale for output serialization.
- **Parameters:** `x: Any`
- **Return value:** `int | float | None`
- **Internal calls:** `getattr`, `_num`, `isinstance`, `Decimal`, `str`
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** code/tests/test_submission.py

#### `campaign_ledger.submission._meets_limit(x: Any) -> bool | None`

- **Location:** [`code/campaign_ledger/submission.py:82-88`](../code/campaign_ledger/submission.py#L82-L88)
- **Purpose:** Implements `_meets_limit` in `campaign_ledger.submission`.
- **Parameters:** `x: Any`
- **Return value:** `bool | None`
- **Internal calls:** `getattr`
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** code/tests/test_submission.py

#### `campaign_ledger.submission._metric(candidate: Any, request: Any) -> dict[str, Any]`

- **Location:** [`code/campaign_ledger/submission.py:91-111`](../code/campaign_ledger/submission.py#L91-L111)
- **Purpose:** Implements `_metric` in `campaign_ledger.submission`.
- **Parameters:** `candidate: Any`, `request: Any`
- **Return value:** `dict[str, Any]`
- **Internal calls:** `_primary_value`, `_primary_unit`, `_status`, `_secondary_value`, `_num`, `_meets_limit`, `getattr`
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** code/tests/test_submission.py

#### `campaign_ledger.submission._jsonl(path: Path) -> list[dict[str, Any]]`

- **Location:** [`code/campaign_ledger/submission.py:114-125`](../code/campaign_ledger/submission.py#L114-L125)
- **Purpose:** Implements `_jsonl` in `campaign_ledger.submission`.
- **Parameters:** `path: Path`
- **Return value:** `list[dict[str, Any]]`
- **Internal calls:** `exists`, `open`, `enumerate`, `strip`, `loads`, `append`, `isinstance`, `ValueError`
- **State & side effects:** filesystem I/O
- **Failure behavior:** raises `ValueError`
- **Tests:** code/tests/test_submission.py

#### `campaign_ledger.submission._by_case(rows: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]`

- **Location:** [`code/campaign_ledger/submission.py:128-133`](../code/campaign_ledger/submission.py#L128-L133)
- **Purpose:** Implements `_by_case` in `campaign_ledger.submission`.
- **Parameters:** `rows: list[dict[str, Any]]`
- **Return value:** `dict[str, list[dict[str, Any]]]`
- **Internal calls:** `get`, `append`, `setdefault`, `str`
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** code/tests/test_submission.py

#### `campaign_ledger.submission._creative(x: dict[str, Any]) -> dict[str, Any]`

- **Location:** [`code/campaign_ledger/submission.py:136-145`](../code/campaign_ledger/submission.py#L136-L145)
- **Purpose:** Implements `_creative` in `campaign_ledger.submission`.
- **Parameters:** `x: dict[str, Any]`
- **Return value:** `dict[str, Any]`
- **Internal calls:** `get`
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** code/tests/test_submission.py

#### `campaign_ledger.submission._comparison_from_proposal(x: dict[str, Any]) -> dict[str, Any] | None`

- **Location:** [`code/campaign_ledger/submission.py:148-172`](../code/campaign_ledger/submission.py#L148-L172)
- **Purpose:** Implements `_comparison_from_proposal` in `campaign_ledger.submission`.
- **Parameters:** `x: dict[str, Any]`
- **Return value:** `dict[str, Any] | None`
- **Internal calls:** `get`, `_num`, `bool`, `str`, `Decimal`
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** code/tests/test_submission.py

#### `campaign_ledger.submission._comparison_from_integrity(ei: dict[str, Any], case_res: dict[str, Any]) -> dict[str, Any] | None`

- **Location:** [`code/campaign_ledger/submission.py:175-207`](../code/campaign_ledger/submission.py#L175-L207)
- **Purpose:** Implements `_comparison_from_integrity` in `campaign_ledger.submission`.
- **Parameters:** `ei: dict[str, Any]`, `case_res: dict[str, Any]`
- **Return value:** `dict[str, Any] | None`
- **Internal calls:** `get`, `str`, `append`, `join`, `isinstance`
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** code/tests/test_submission.py

#### `campaign_ledger.submission._collect_evidence_refs(emitted_candidates: list[Any], creative_rows: list[dict[str, Any]], *, is_funded: bool) -> list[dict[str, str]]`

- **Location:** [`code/campaign_ledger/submission.py:210-259`](../code/campaign_ledger/submission.py#L210-L259)
- **Purpose:** Collect deduplicated, role-aware evidence references for all emitted metrics and creatives.
- **Parameters:** `emitted_candidates: list[Any]`, `creative_rows: list[dict[str, Any]]`, `is_funded: bool`
- **Return value:** `list[dict[str, str]]`
- **Internal calls:** `sorted`, `str`, `setdefault`, `getattr`, `join`, `startswith`, `append`, `_add`, `get`, `_status`
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** code/tests/test_submission.py

#### `campaign_ledger.submission.build_rows(data: Any, candidates: Any, decisions: Any, artifacts_dir: Path) -> list[dict[str, Any]]`

- **Location:** [`code/campaign_ledger/submission.py:262-347`](../code/campaign_ledger/submission.py#L262-L347)
- **Purpose:** Implements `build_rows` in `campaign_ledger.submission`.
- **Parameters:** `data: Any`, `candidates: Any`, `decisions: Any`, `artifacts_dir: Path`
- **Return value:** `list[dict[str, Any]]`
- **Internal calls:** `_by_case`, `_jsonl`, `ValueError`, `str`, `get`, `_collect_evidence_refs`, `append`, `len`, `set`, `sorted`
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** raises `ValueError`
- **Tests:** code/tests/test_submission.py

#### `campaign_ledger.submission._expected_candidate_refs(candidate: Any) -> set[str]`

- **Location:** [`code/campaign_ledger/submission.py:350-357`](../code/campaign_ledger/submission.py#L350-L357)
- **Purpose:** Implements `_expected_candidate_refs` in `campaign_ledger.submission`.
- **Parameters:** `candidate: Any`
- **Return value:** `set[str]`
- **Internal calls:** `set`, `getattr`, `update`, `str`
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** code/tests/test_submission.py

#### `campaign_ledger.submission.validate_rows(rows: list[dict[str, Any]], data: Any, candidates: Any, decisions: Any) -> list[str]`

- **Location:** [`code/campaign_ledger/submission.py:360-525`](../code/campaign_ledger/submission.py#L360-L525)
- **Purpose:** Strictly validate serialized rows against dataset/output_json.md and decision invariants.
- **Parameters:** `rows: list[dict[str, Any]]`, `data: Any`, `candidates: Any`, `decisions: Any`
- **Return value:** `list[str]`
- **Internal calls:** `values`, `append`, `len`, `set`, `get`, `Decimal`, `isinstance`, `add`, `setdefault`, `strip`
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** code/tests/test_submission.py

#### `campaign_ledger.submission.parse_csv_rows(csv_path: Path) -> list[dict[str, Any]]`

- **Location:** [`code/campaign_ledger/submission.py:528-557`](../code/campaign_ledger/submission.py#L528-L557)
- **Purpose:** Parse an existing output.csv into typed row dicts; raises ValueError on format/header errors.
- **Parameters:** `csv_path: Path`
- **Return value:** `list[dict[str, Any]]`
- **Internal calls:** `read_bytes`, `decode`, `exists`, `ValueError`, `open`, `DictReader`, `enumerate`, `tuple`, `dict`, `append`
- **State & side effects:** filesystem I/O
- **Failure behavior:** raises `ValueError`
- **Tests:** code/tests/test_submission.py

#### `campaign_ledger.submission.validate_csv_file(csv_path: Path, data: Any, candidates: Any, decisions: Any) -> list[str]`

- **Location:** [`code/campaign_ledger/submission.py:560-566`](../code/campaign_ledger/submission.py#L560-L566)
- **Purpose:** Validate the serialized CSV file on disk (encoding, header, row count, JSON parsing, and schema).
- **Parameters:** `csv_path: Path`, `data: Any`, `candidates: Any`, `decisions: Any`
- **Return value:** `list[str]`
- **Internal calls:** `validate_rows`, `parse_csv_rows`, `str`
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** code/tests/test_submission.py

#### `campaign_ledger.submission._load_usage_payload(artifacts_dir: Path | None, total_cases: int) -> dict[str, Any]`

- **Location:** [`code/campaign_ledger/submission.py:569-594`](../code/campaign_ledger/submission.py#L569-L594)
- **Purpose:** Load actual Gemini usage accounting if present; otherwise report deterministic zero-call baseline.
- **Parameters:** `artifacts_dir: Path | None`, `total_cases: int`
- **Return value:** `dict[str, Any]`
- **Internal calls:** `is_file`, `loads`, `setdefault`, `read_text`
- **State & side effects:** filesystem I/O
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** code/tests/test_submission.py

#### `campaign_ledger.submission.write_evaluation_reports(evaluation_dir: Path, case_evals: list[dict[str, Any]], summary: dict[str, Any], *, artifacts_dir: Path | None = None) -> dict[str, Any]`

- **Location:** [`code/campaign_ledger/submission.py:597-718`](../code/campaign_ledger/submission.py#L597-L718)
- **Purpose:** Write machine-readable and human-readable evaluation and usage reports.
- **Parameters:** `evaluation_dir: Path`, `case_evals: list[dict[str, Any]]`, `summary: dict[str, Any]`, `artifacts_dir: Path | None`
- **Return value:** `dict[str, Any]`
- **Internal calls:** `dict`, `pop`, `mkdir`, `write_text`, `_load_usage_payload`, `open`, `join`, `append`, `write`, `dumps`
- **State & side effects:** filesystem I/O
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** code/tests/test_submission.py

#### `campaign_ledger.submission.write_output_csv(rows: list[dict[str, Any]], path: Path) -> None`

- **Location:** [`code/campaign_ledger/submission.py:721-731`](../code/campaign_ledger/submission.py#L721-L731)
- **Purpose:** Write rows to UTF-8 LF-delimited CSV with compact JSON columns.
- **Parameters:** `rows: list[dict[str, Any]]`, `path: Path`
- **Return value:** `None`
- **Internal calls:** `mkdir`, `open`, `DictWriter`, `writeheader`, `dict`, `writerow`, `_dump`
- **State & side effects:** filesystem I/O
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** code/tests/test_submission.py

#### `campaign_ledger.submission.evaluate_cases(rows: list[dict[str, Any]], data: Any, candidates: Any, decisions: Any, fresh_audits: dict[str, Any]) -> tuple[list[dict[str, Any]], dict[str, Any]]`

- **Location:** [`code/campaign_ledger/submission.py:734-938`](../code/campaign_ledger/submission.py#L734-L938)
- **Purpose:** Compute independent per-case evaluation dimensions and explicit substantive verdicts.
- **Parameters:** `rows: list[dict[str, Any]]`, `data: Any`, `candidates: Any`, `decisions: Any`, `fresh_audits: dict[str, Any]`
- **Return value:** `tuple[list[dict[str, Any]], dict[str, Any]]`
- **Internal calls:** `Counter`, `append`, `get`, `sum`, `Decimal`, `sorted`, `len`, `dict`, `str`, `most_common`
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** code/tests/test_submission.py

### Module `code/campaign_ledger/temporal.py`

#### `campaign_ledger.temporal._unavailable(cutoff: date, rejected: list[RejectedEvidence] | None = None) -> EvidenceResolution`

- **Location:** [`code/campaign_ledger/temporal.py:50-51`](../code/campaign_ledger/temporal.py#L50-L51)
- **Purpose:** Implements `_unavailable` in `campaign_ledger.temporal`.
- **Parameters:** `cutoff: date`, `rejected: list[RejectedEvidence] | None`
- **Return value:** `EvidenceResolution`
- **Internal calls:** `EvidenceResolution`, `tuple`
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** code/tests/test_temporal.py

#### `campaign_ledger.temporal.resolve_delivery(records: Iterable[Delivery], delivery_id: str, cutoff: date) -> EvidenceResolution[Delivery]`

- **Location:** [`code/campaign_ledger/temporal.py:54-63`](../code/campaign_ledger/temporal.py#L54-L63)
- **Purpose:** Implements `resolve_delivery` in `campaign_ledger.temporal`.
- **Parameters:** `records: Iterable[Delivery]`, `delivery_id: str`, `cutoff: date`
- **Return value:** `EvidenceResolution[Delivery]`
- **Internal calls:** `sort`, `EvidenceResolution`, `RejectedEvidence`, `_unavailable`, `tuple`
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** code/tests/test_temporal.py

#### `campaign_ledger.temporal._definition(report: OutcomeReport) -> str`

- **Location:** [`code/campaign_ledger/temporal.py:66-67`](../code/campaign_ledger/temporal.py#L66-L67)
- **Purpose:** Implements `_definition` in `campaign_ledger.temporal`.
- **Parameters:** `report: OutcomeReport`
- **Return value:** `str`
- **Internal calls:** `casefold`
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** code/tests/test_temporal.py

#### `campaign_ledger.temporal._is_operational(report: OutcomeReport) -> bool`

- **Location:** [`code/campaign_ledger/temporal.py:70-77`](../code/campaign_ledger/temporal.py#L70-L77)
- **Purpose:** Implements `_is_operational` in `campaign_ledger.temporal`.
- **Parameters:** `report: OutcomeReport`
- **Return value:** `bool`
- **Internal calls:** `_definition`, `startswith`
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** code/tests/test_temporal.py

#### `campaign_ledger.temporal._is_pending_outcome(report: OutcomeReport, cutoff: date) -> bool`

- **Location:** [`code/campaign_ledger/temporal.py:80-89`](../code/campaign_ledger/temporal.py#L80-L89)
- **Purpose:** Implements `_is_pending_outcome` in `campaign_ledger.temporal`.
- **Parameters:** `report: OutcomeReport`, `cutoff: date`
- **Return value:** `bool`
- **Internal calls:** `_definition`, `any`
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** code/tests/test_temporal.py

#### `campaign_ledger.temporal._outcome_rank(report: OutcomeReport) -> int`

- **Location:** [`code/campaign_ledger/temporal.py:92-104`](../code/campaign_ledger/temporal.py#L92-L104)
- **Purpose:** Implements `_outcome_rank` in `campaign_ledger.temporal`.
- **Parameters:** `report: OutcomeReport`
- **Return value:** `int`
- **Internal calls:** `_definition`, `any`
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** code/tests/test_temporal.py

#### `campaign_ledger.temporal.resolve_outcome_report(records: Iterable[OutcomeReport], delivery_id: str, event: str, cutoff: date) -> EvidenceResolution[OutcomeReport]`

- **Location:** [`code/campaign_ledger/temporal.py:107-189`](../code/campaign_ledger/temporal.py#L107-L189)
- **Purpose:** Resolve a qualifying outcome using publication, authority, and replacement evidence.
- **Parameters:** `records: Iterable[OutcomeReport]`, `delivery_id: str`, `event: str`, `cutoff: date`
- **Return value:** `EvidenceResolution[OutcomeReport]`
- **Internal calls:** `set`, `max`, `sort`, `EvidenceResolution`, `_unavailable`, `len`, `append`, `tuple`, `_is_operational`, `_is_pending_outcome`
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** code/tests/test_temporal.py

#### `campaign_ledger.temporal._secondary_is_measured(report: SecondaryReport, cutoff: date) -> bool`

- **Location:** [`code/campaign_ledger/temporal.py:192-198`](../code/campaign_ledger/temporal.py#L192-L198)
- **Purpose:** Implements `_secondary_is_measured` in `campaign_ledger.temporal`.
- **Parameters:** `report: SecondaryReport`, `cutoff: date`
- **Return value:** `bool`
- **Internal calls:** none
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** code/tests/test_temporal.py

#### `campaign_ledger.temporal._secondary_is_pending(report: SecondaryReport, cutoff: date) -> bool`

- **Location:** [`code/campaign_ledger/temporal.py:201-205`](../code/campaign_ledger/temporal.py#L201-L205)
- **Purpose:** Implements `_secondary_is_pending` in `campaign_ledger.temporal`.
- **Parameters:** `report: SecondaryReport`, `cutoff: date`
- **Return value:** `bool`
- **Internal calls:** none
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** code/tests/test_temporal.py

#### `campaign_ledger.temporal.resolve_secondary_report(records: Iterable[SecondaryReport], delivery_id: str, metric: str, cutoff: date) -> EvidenceResolution[SecondaryReport]`

- **Location:** [`code/campaign_ledger/temporal.py:208-254`](../code/campaign_ledger/temporal.py#L208-L254)
- **Purpose:** Prefer the newest valid settled measurement; pending null updates do not erase it.
- **Parameters:** `records: Iterable[SecondaryReport]`, `delivery_id: str`, `metric: str`, `cutoff: date`
- **Return value:** `EvidenceResolution[SecondaryReport]`
- **Internal calls:** `sort`, `EvidenceResolution`, `_unavailable`, `max`, `min`, `tuple`, `append`, `_secondary_is_measured`, `len`, `_secondary_is_pending`
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** code/tests/test_temporal.py

#### `campaign_ledger.temporal.resolve_ad_limit(records: Iterable[AdLimit], scope_id: str, ad_id: str, cutoff: date, effective_by: date | None = None) -> EvidenceResolution[AdLimit]`

- **Location:** [`code/campaign_ledger/temporal.py:257-288`](../code/campaign_ledger/temporal.py#L257-L288)
- **Purpose:** Select only reported capacity effective by the allocation date.
- **Parameters:** `records: Iterable[AdLimit]`, `scope_id: str`, `ad_id: str`, `cutoff: date`, `effective_by: date | None`
- **Return value:** `EvidenceResolution[AdLimit]`
- **Internal calls:** `max`, `min`, `EvidenceResolution`, `_unavailable`, `len`, `tuple`, `append`, `RejectedEvidence`, `sorted`
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** code/tests/test_temporal.py

#### `campaign_ledger.temporal.resolve_ab_tests(records: Iterable[ABTest], comparison_id: str, cutoff: date) -> EvidenceResolution[ABTest]`

- **Location:** [`code/campaign_ledger/temporal.py:291-300`](../code/campaign_ledger/temporal.py#L291-L300)
- **Purpose:** Implements `resolve_ab_tests` in `campaign_ledger.temporal`.
- **Parameters:** `records: Iterable[ABTest]`, `comparison_id: str`, `cutoff: date`
- **Return value:** `EvidenceResolution[ABTest]`
- **Internal calls:** `sort`, `EvidenceResolution`, `RejectedEvidence`, `_unavailable`, `tuple`
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** code/tests/test_temporal.py

#### `campaign_ledger.temporal.resolve_video_segment_metrics(records: Iterable[VideoSegmentMetric], delivery_id: str, cutoff: date) -> EvidenceResolution[VideoSegmentMetric]`

- **Location:** [`code/campaign_ledger/temporal.py:303-312`](../code/campaign_ledger/temporal.py#L303-L312)
- **Purpose:** Implements `resolve_video_segment_metrics` in `campaign_ledger.temporal`.
- **Parameters:** `records: Iterable[VideoSegmentMetric]`, `delivery_id: str`, `cutoff: date`
- **Return value:** `EvidenceResolution[VideoSegmentMetric]`
- **Internal calls:** `sort`, `EvidenceResolution`, `RejectedEvidence`, `_unavailable`, `tuple`
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** code/tests/test_temporal.py

#### `campaign_ledger.temporal.EvidenceResolution.source_ids(self) -> tuple[str, ...]`

- **Location:** [`code/campaign_ledger/temporal.py:40-43`](../code/campaign_ledger/temporal.py#L40-L43)
- **Purpose:** Implements `EvidenceResolution.source_ids` in `campaign_ledger.temporal`.
- **Parameters:** `self: Any`
- **Return value:** `tuple[str, ...]`
- **Internal calls:** `tuple`
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** code/tests/test_temporal.py

#### `campaign_ledger.temporal.EvidenceResolution.candidate_source_ids(self) -> tuple[str, ...]`

- **Location:** [`code/campaign_ledger/temporal.py:46-47`](../code/campaign_ledger/temporal.py#L46-L47)
- **Purpose:** Implements `EvidenceResolution.candidate_source_ids` in `campaign_ledger.temporal`.
- **Parameters:** `self: Any`
- **Return value:** `tuple[str, ...]`
- **Internal calls:** `tuple`
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** code/tests/test_temporal.py

### Module `code/candidate_main.py`

#### `candidate_main.main() -> int`

- **Location:** [`code/candidate_main.py:16-173`](../code/candidate_main.py#L16-L173)
- **Purpose:** Implements `main` in `candidate_main`.
- **Parameters:** none
- **Return value:** `int`
- **Internal calls:** `ArgumentParser`, `add_argument`, `parse_args`, `load_dataset`, `compile_dataset`, `assess_dataset`, `generate_candidates`, `optimize_dataset`, `mkdir`, `defaultdict`
- **State & side effects:** filesystem I/O
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** No dedicated unit test; exercised via pipeline/CLI

### Module `code/contract_main.py`

#### `contract_main.main() -> int`

- **Location:** [`code/contract_main.py:10-27`](../code/contract_main.py#L10-L27)
- **Purpose:** Implements `main` in `contract_main`.
- **Parameters:** none
- **Return value:** `int`
- **Internal calls:** `ArgumentParser`, `add_argument`, `parse_args`, `load_dataset`, `compile_dataset`, `mkdir`, `Counter`, `sum`, `write_text`, `print`
- **State & side effects:** filesystem I/O
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** No dedicated unit test; exercised via pipeline/CLI

### Module `code/creative_main.py`

#### `creative_main.jpeg_dimensions(path: Path) -> tuple[int, int] | None`

- **Location:** [`code/creative_main.py:17-39`](../code/creative_main.py#L17-L39)
- **Purpose:** Read JPEG SOF dimensions without loading image pixels or adding a dependency.
- **Parameters:** `path: Path`
- **Return value:** `tuple[int, int] | None`
- **Internal calls:** `open`, `read`, `from_bytes`, `len`
- **State & side effects:** filesystem I/O
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** No dedicated unit test; exercised via pipeline/CLI

#### `creative_main.main()`

- **Location:** [`code/creative_main.py:83-302`](../code/creative_main.py#L83-L302)
- **Purpose:** Implements `main` in `creative_main`.
- **Parameters:** none
- **Return value:** `inferred / None`
- **Internal calls:** `ArgumentParser`, `add_argument`, `parse_args`, `load_dataset`, `mkdir`, `defaultdict`, `exists`, `resolve`, `sorted`, `compile_dataset`
- **State & side effects:** filesystem I/O
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** No dedicated unit test; exercised via pipeline/CLI

### Module `code/evaluation/main.py`

#### `evaluation.main.main() -> int`

- **Location:** [`code/evaluation/main.py:23-63`](../code/evaluation/main.py#L23-L63)
- **Purpose:** Implements `main` in `evaluation.main`.
- **Parameters:** none
- **Return value:** `int`
- **Internal calls:** `ArgumentParser`, `add_argument`, `parse_args`, `load_dataset`, `compile_dataset`, `generate_candidates`, `optimize_dataset`, `validate_rows`, `evaluate_cases`, `write_evaluation_reports`
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** code/tests/test_submission.py (PipelineEntryPointTests)

### Module `code/main.py`

#### `main._run_stage(script: Path, args: list[str], env: dict[str, str]) -> int`

- **Location:** [`code/main.py:11-13`](../code/main.py#L11-L13)
- **Purpose:** Implements `_run_stage` in `main`.
- **Parameters:** `script: Path`, `args: list[str]`, `env: dict[str, str]`
- **Return value:** `int`
- **Internal calls:** `run`, `str`
- **State & side effects:** external/subprocess call
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** code/tests/test_submission.py (PipelineEntryPointTests)

#### `main.main() -> int`

- **Location:** [`code/main.py:16-87`](../code/main.py#L16-L87)
- **Purpose:** Implements `main` in `main`.
- **Parameters:** none
- **Return value:** `int`
- **Internal calls:** `ArgumentParser`, `add_argument`, `parse_args`, `dict`, `get`, `extend`, `resolve`, `str`, `append`, `_run_stage`
- **State & side effects:** none (pure/in-memory)
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** code/tests/test_submission.py (PipelineEntryPointTests)

### Module `code/metric_main.py`

#### `metric_main.main() -> int`

- **Location:** [`code/metric_main.py:11-34`](../code/metric_main.py#L11-L34)
- **Purpose:** Implements `main` in `metric_main`.
- **Parameters:** none
- **Return value:** `int`
- **Internal calls:** `ArgumentParser`, `add_argument`, `parse_args`, `load_dataset`, `compile_dataset`, `assess_dataset`, `mkdir`, `sum`, `len`, `sorted`
- **State & side effects:** filesystem I/O
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** No dedicated unit test; exercised via pipeline/CLI

### Module `code/safety_review_main.py`

#### `safety_review_main.main() -> int`

- **Location:** [`code/safety_review_main.py:22-250`](../code/safety_review_main.py#L22-L250)
- **Purpose:** Implements `main` in `safety_review_main`.
- **Parameters:** none
- **Return value:** `int`
- **Internal calls:** `ArgumentParser`, `add_argument`, `parse_args`, `load_dataset`, `compile_dataset`, `generate_candidates`, `optimize_dataset`, `defaultdict`, `Counter`, `sorted`
- **State & side effects:** filesystem I/O
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** No dedicated unit test; exercised via pipeline/CLI

### Module `code/semantic_main.py`

#### `semantic_main.main() -> int`

- **Location:** [`code/semantic_main.py:22-69`](../code/semantic_main.py#L22-L69)
- **Purpose:** Implements `main` in `semantic_main`.
- **Parameters:** none
- **Return value:** `int`
- **Internal calls:** `ArgumentParser`, `add_argument`, `parse_args`, `load_dataset`, `GeminiClient`, `run_semantic_analysis`, `mkdir`, `write_text`, `print`, `resolve_gemini_config`
- **State & side effects:** filesystem I/O
- **Failure behavior:** deterministic return / propagates caller errors
- **Tests:** No dedicated unit test; exercised via pipeline/CLI

### Module `code/submission_main.py`

#### `submission_main.main() -> int`

- **Location:** [`code/submission_main.py:24-111`](../code/submission_main.py#L24-L111)
- **Purpose:** Implements `main` in `submission_main`.
- **Parameters:** none
- **Return value:** `int`
- **Internal calls:** `ArgumentParser`, `add_argument`, `parse_args`, `load_dataset`, `compile_dataset`, `generate_candidates`, `optimize_dataset`, `mkdir`, `build_rows`, `validate_rows`
- **State & side effects:** filesystem I/O
- **Failure behavior:** raises `SystemExit`
- **Tests:** No dedicated unit test; exercised via pipeline/CLI

---

## 3. Class and Data Structure Reference

```mermaid
classDiagram
    class Dataset {
        +tuple~CampaignRequest~ requests
        +tuple~CampaignRequest~ sample_requests
        +Mapping~str, CampaignBrief~ briefs
        +EvidenceCatalog evidence
    }
    class DecisionContract {
        +str case_id
        +CompiledField objective
        +CompiledField counting_unit
        +EconomicInputs economics
        +AllocationRestrictions allocation
        +ContractStatus status
    }
    class AllocationCandidate {
        +str candidate_id
        +str ad_id
        +str scope_id
        +MetricResult primary_result
        +ConstraintResult secondary_result
        +CandidateStatus status
    }
    class AllocationDecision {
        +str case_id
        +DecisionStatus status
        +Decimal allocated_budget_usd
        +Decimal unallocated_budget_usd
        +tuple~AllocationItem~ items
        +AuditResult audit
    }
    class SemanticProposal {
        +str case_id
        +str analysis_category
        +dict structured_conclusion
        +tuple~str~ evidence_ids
        +float confidence
    }
    Dataset --> DecisionContract : compiled into
    DecisionContract --> AllocationCandidate : constrains
    AllocationCandidate --> AllocationDecision : selected by optimizer
    SemanticProposal ..> AllocationDecision : advisory only (no override)
```

| Class / Enum / Dataclass | Module | Lines | Bases | Purpose |
|---|---|---|---|---|
| `CandidateStatus` | [`code/campaign_ledger/candidate_engine.py`](../code/campaign_ledger/candidate_engine.py#L17-L25) | 17-25 | `str, Enum` | Typed model / enumeration / exception |
| `AuditStatus` | [`code/campaign_ledger/candidate_engine.py`](../code/campaign_ledger/candidate_engine.py#L28-L33) | 28-33 | `str, Enum` | Typed model / enumeration / exception |
| `DecisionStatus` | [`code/campaign_ledger/candidate_engine.py`](../code/campaign_ledger/candidate_engine.py#L36-L40) | 36-40 | `str, Enum` | Typed model / enumeration / exception |
| `AllocationCandidate` | [`code/campaign_ledger/candidate_engine.py`](../code/campaign_ledger/candidate_engine.py#L44-L74) | 44-74 | `object` | Typed model / enumeration / exception |
| `AllocationItem` | [`code/campaign_ledger/candidate_engine.py`](../code/campaign_ledger/candidate_engine.py#L78-L86) | 78-86 | `object` | Typed model / enumeration / exception |
| `AuditResult` | [`code/campaign_ledger/candidate_engine.py`](../code/campaign_ledger/candidate_engine.py#L90-L97) | 90-97 | `object` | Typed model / enumeration / exception |
| `AllocationDecision` | [`code/campaign_ledger/candidate_engine.py`](../code/campaign_ledger/candidate_engine.py#L101-L111) | 101-111 | `object` | Typed model / enumeration / exception |
| `PrimaryObjective` | [`code/campaign_ledger/contracts.py`](../code/campaign_ledger/contracts.py#L12-L16) | 12-16 | `str, Enum` | Typed model / enumeration / exception |
| `ComparisonOperator` | [`code/campaign_ledger/contracts.py`](../code/campaign_ledger/contracts.py#L19-L22) | 19-22 | `str, Enum` | Typed model / enumeration / exception |
| `RuleStatus` | [`code/campaign_ledger/contracts.py`](../code/campaign_ledger/contracts.py#L25-L29) | 25-29 | `str, Enum` | Typed model / enumeration / exception |
| `ContractStatus` | [`code/campaign_ledger/contracts.py`](../code/campaign_ledger/contracts.py#L32-L36) | 32-36 | `str, Enum` | Typed model / enumeration / exception |
| `CountingUnit` | [`code/campaign_ledger/contracts.py`](../code/campaign_ledger/contracts.py#L39-L68) | 39-68 | `str, Enum` | Typed model / enumeration / exception |
| `WindowUnit` | [`code/campaign_ledger/contracts.py`](../code/campaign_ledger/contracts.py#L71-L75) | 71-75 | `str, Enum` | Typed model / enumeration / exception |
| `WindowPurpose` | [`code/campaign_ledger/contracts.py`](../code/campaign_ledger/contracts.py#L78-L83) | 78-83 | `str, Enum` | Typed model / enumeration / exception |
| `SourceType` | [`code/campaign_ledger/contracts.py`](../code/campaign_ledger/contracts.py#L86-L90) | 86-90 | `str, Enum` | Typed model / enumeration / exception |
| `RuleEvidence` | [`code/campaign_ledger/contracts.py`](../code/campaign_ledger/contracts.py#L94-L101) | 94-101 | `object` | Typed model / enumeration / exception |
| `CompiledField` | [`code/campaign_ledger/contracts.py`](../code/campaign_ledger/contracts.py#L105-L109) | 105-109 | `object` | Typed model / enumeration / exception |
| `CountingUnitSpec` | [`code/campaign_ledger/contracts.py`](../code/campaign_ledger/contracts.py#L113-L115) | 113-115 | `object` | Typed model / enumeration / exception |
| `TimeWindow` | [`code/campaign_ledger/contracts.py`](../code/campaign_ledger/contracts.py#L119-L123) | 119-123 | `object` | Typed model / enumeration / exception |
| `HardConstraint` | [`code/campaign_ledger/contracts.py`](../code/campaign_ledger/contracts.py#L127-L132) | 127-132 | `object` | Typed model / enumeration / exception |
| `MoneyMention` | [`code/campaign_ledger/contracts.py`](../code/campaign_ledger/contracts.py#L136-L140) | 136-140 | `object` | Typed model / enumeration / exception |
| `SignedContribution` | [`code/campaign_ledger/contracts.py`](../code/campaign_ledger/contracts.py#L144-L148) | 144-148 | `object` | Typed model / enumeration / exception |
| `EconomicInputs` | [`code/campaign_ledger/contracts.py`](../code/campaign_ledger/contracts.py#L152-L156) | 152-156 | `object` | Typed model / enumeration / exception |
| `AllocationRestrictions` | [`code/campaign_ledger/contracts.py`](../code/campaign_ledger/contracts.py#L160-L166) | 160-166 | `object` | Typed model / enumeration / exception |
| `TestRequirements` | [`code/campaign_ledger/contracts.py`](../code/campaign_ledger/contracts.py#L170-L175) | 170-175 | `object` | Typed model / enumeration / exception |
| `CreativeRequirements` | [`code/campaign_ledger/contracts.py`](../code/campaign_ledger/contracts.py#L179-L182) | 179-182 | `object` | Typed model / enumeration / exception |
| `ComparisonRequirements` | [`code/campaign_ledger/contracts.py`](../code/campaign_ledger/contracts.py#L186-L190) | 186-190 | `object` | Typed model / enumeration / exception |
| `ForecastAssumptions` | [`code/campaign_ledger/contracts.py`](../code/campaign_ledger/contracts.py#L194-L197) | 194-197 | `object` | Typed model / enumeration / exception |
| `DecisionContract` | [`code/campaign_ledger/contracts.py`](../code/campaign_ledger/contracts.py#L201-L223) | 201-223 | `object` | Typed model / enumeration / exception |
| `RecommendationType` | [`code/campaign_ledger/creative_engine.py`](../code/campaign_ledger/creative_engine.py#L11-L15) | 11-15 | `str, Enum` | Typed model / enumeration / exception |
| `CreativeObservation` | [`code/campaign_ledger/creative_engine.py`](../code/campaign_ledger/creative_engine.py#L19-L30) | 19-30 | `object` | Typed model / enumeration / exception |
| `CreativeRecommendation` | [`code/campaign_ledger/creative_engine.py`](../code/campaign_ledger/creative_engine.py#L34-L45) | 34-45 | `object` | Typed model / enumeration / exception |
| `ExperimentProposal` | [`code/campaign_ledger/creative_engine.py`](../code/campaign_ledger/creative_engine.py#L49-L66) | 49-66 | `object` | Typed model / enumeration / exception |
| `CampaignRequest` | [`code/campaign_ledger/domain.py`](../code/campaign_ledger/domain.py#L13-L26) | 13-26 | `object` | Typed model / enumeration / exception |
| `CampaignBrief` | [`code/campaign_ledger/domain.py`](../code/campaign_ledger/domain.py#L30-L33) | 30-33 | `object` | Typed model / enumeration / exception |
| `SourceProvenance` | [`code/campaign_ledger/domain.py`](../code/campaign_ledger/domain.py#L37-L41) | 37-41 | `object` | Typed model / enumeration / exception |
| `Delivery` | [`code/campaign_ledger/domain.py`](../code/campaign_ledger/domain.py#L45-L55) | 45-55 | `object` | Typed model / enumeration / exception |
| `OutcomeReport` | [`code/campaign_ledger/domain.py`](../code/campaign_ledger/domain.py#L59-L68) | 59-68 | `object` | Typed model / enumeration / exception |
| `SecondaryReport` | [`code/campaign_ledger/domain.py`](../code/campaign_ledger/domain.py#L72-L81) | 72-81 | `object` | Typed model / enumeration / exception |
| `AdLimit` | [`code/campaign_ledger/domain.py`](../code/campaign_ledger/domain.py#L85-L94) | 85-94 | `object` | Typed model / enumeration / exception |
| `ABTest` | [`code/campaign_ledger/domain.py`](../code/campaign_ledger/domain.py#L98-L106) | 98-106 | `object` | Typed model / enumeration / exception |
| `VideoSegmentMetric` | [`code/campaign_ledger/domain.py`](../code/campaign_ledger/domain.py#L110-L119) | 110-119 | `object` | Typed model / enumeration / exception |
| `EvidenceCatalog` | [`code/campaign_ledger/domain.py`](../code/campaign_ledger/domain.py#L123-L129) | 123-129 | `object` | Typed model / enumeration / exception |
| `Dataset` | [`code/campaign_ledger/domain.py`](../code/campaign_ledger/domain.py#L133-L138) | 133-138 | `object` | Typed model / enumeration / exception |
| `GeminiError` | [`code/campaign_ledger/gemini_client.py`](../code/campaign_ledger/gemini_client.py#L14-L15) | 14-15 | `RuntimeError` | Base error for Gemini client failures. |
| `GeminiConfigurationError` | [`code/campaign_ledger/gemini_client.py`](../code/campaign_ledger/gemini_client.py#L18-L19) | 18-19 | `GeminiError` | Raised when API key, model, or SDK configuration is missing or invalid. |
| `GeminiAuthError` | [`code/campaign_ledger/gemini_client.py`](../code/campaign_ledger/gemini_client.py#L22-L23) | 22-23 | `GeminiError` | Raised on authentication/authorization failures. |
| `GeminiRateLimitError` | [`code/campaign_ledger/gemini_client.py`](../code/campaign_ledger/gemini_client.py#L26-L27) | 26-27 | `GeminiError` | Raised when rate limits or quota are exhausted after bounded retries. |
| `GeminiTimeoutError` | [`code/campaign_ledger/gemini_client.py`](../code/campaign_ledger/gemini_client.py#L30-L31) | 30-31 | `GeminiError` | Raised when a request times out after bounded retries. |
| `GeminiResponseError` | [`code/campaign_ledger/gemini_client.py`](../code/campaign_ledger/gemini_client.py#L34-L35) | 34-35 | `GeminiError` | Raised when the SDK returns an empty or malformed response. |
| `UsageTracker` | [`code/campaign_ledger/gemini_client.py`](../code/campaign_ledger/gemini_client.py#L71-L127) | 71-127 | `object` | Accurate accounting for Gemini API calls, cache hits, tokens, and deterministic ops. |
| `GeminiCallResult` | [`code/campaign_ledger/gemini_client.py`](../code/campaign_ledger/gemini_client.py#L131-L138) | 131-138 | `object` | Typed model / enumeration / exception |
| `GeminiClient` | [`code/campaign_ledger/gemini_client.py`](../code/campaign_ledger/gemini_client.py#L141-L302) | 141-302 | `object` | Bounded, cached Google GenAI client using google-genai SDK. |
| `EnrichmentDisabled` | [`code/campaign_ledger/gemini_enrichment.py`](../code/campaign_ledger/gemini_enrichment.py#L11-L11) | 11-11 | `RuntimeError` | Typed model / enumeration / exception |
| `InvalidEnrichment` | [`code/campaign_ledger/gemini_enrichment.py`](../code/campaign_ledger/gemini_enrichment.py#L12-L12) | 12-12 | `ValueError` | Typed model / enumeration / exception |
| `GeminiEnricher` | [`code/campaign_ledger/gemini_enrichment.py`](../code/campaign_ledger/gemini_enrichment.py#L24-L66) | 24-66 | `object` | Typed model / enumeration / exception |
| `DatasetError` | [`code/campaign_ledger/ingestion.py`](../code/campaign_ledger/ingestion.py#L47-L48) | 47-48 | `ValueError` | Raised when an input file violates the dataset contract. |
| `ResultStatus` | [`code/campaign_ledger/metrics.py`](../code/campaign_ledger/metrics.py#L15-L17) | 15-17 | `str, Enum` | Typed model / enumeration / exception |
| `Readiness` | [`code/campaign_ledger/metrics.py`](../code/campaign_ledger/metrics.py#L19-L22) | 19-22 | `str, Enum` | Typed model / enumeration / exception |
| `MetricResult` | [`code/campaign_ledger/metrics.py`](../code/campaign_ledger/metrics.py#L26-L44) | 26-44 | `object` | Typed model / enumeration / exception |
| `ConstraintResult` | [`code/campaign_ledger/metrics.py`](../code/campaign_ledger/metrics.py#L48-L62) | 48-62 | `object` | Typed model / enumeration / exception |
| `CaseAssessment` | [`code/campaign_ledger/metrics.py`](../code/campaign_ledger/metrics.py#L66-L72) | 66-72 | `object` | Typed model / enumeration / exception |
| `SemanticValidationError` | [`code/campaign_ledger/semantic_analysis.py`](../code/campaign_ledger/semantic_analysis.py#L70-L71) | 70-71 | `ValueError` | Raised when a model proposal violates schema, provenance, or safety rules. |
| `SemanticProposal` | [`code/campaign_ledger/semantic_analysis.py`](../code/campaign_ledger/semantic_analysis.py#L75-L99) | 75-99 | `object` | Typed model / enumeration / exception |
| `EvidenceStatus` | [`code/campaign_ledger/temporal.py`](../code/campaign_ledger/temporal.py#L16-L21) | 16-21 | `str, Enum` | Typed model / enumeration / exception |
| `RejectedEvidence` | [`code/campaign_ledger/temporal.py`](../code/campaign_ledger/temporal.py#L25-L27) | 25-27 | `object` | Typed model / enumeration / exception |
| `EvidenceResolution` | [`code/campaign_ledger/temporal.py`](../code/campaign_ledger/temporal.py#L31-L47) | 31-47 | `Generic[T]` | Typed model / enumeration / exception |

---

## 4. Algorithm Deep Dives

### 4.1 Temporal Evidence Resolution (`temporal.py`)
- **Problem**: Select the authoritative, cutoff-visible (`<= as_of`) record for deliveries, outcome reports, secondary metrics, and ad limits without leaking post-cutoff data or pooling incompatible reports.
- **Outcome Ranking (`_outcome_rank`, `temporal.py:92-104`)**:
  - Rank 5: explicit replacement (`replacing` / `supersedes` / `replaces`) — invalidates earlier reports in the same `(delivery_id, event)` series (`lines 127-136`).
  - Rank 4: `final`.
  - Rank 3: `signed` + `reconcil` or `controls the decision`.
  - Rank 2: ordinary report.
  - Rank 1: `snapshot` / `provisional` / `preliminary`.
  - Rejected unconditionally: `reported_on > cutoff` or operational/rolling dashboards (`_is_operational`, `lines 70-77`).
  - Conflict rule (`lines 145-151`): Multiple confirmed reports at `best_rank` with distinct `(count, event, stage)` return `EvidenceStatus.AMBIGUOUS`.
- **Secondary Metric Resolution (`resolve_secondary_report`, `temporal.py:208-254`)**:
  - Prefers latest `reported_on` among settled measurements (`numerator is not None`, `denominator > 0`, `settles_on is None or <= cutoff`). Newer pending/null rows cannot erase an older valid measurement. `numerator == 0` with `denominator > 0` yields `EvidenceStatus.MEASURED_ZERO`.
- **Complexity**: $O(R)$ per `(delivery_id, event/metric)` lookup where $R$ is matching report count.

### 4.2 Primary & Secondary Metric Calculation (`metrics.py`)
- **Primary (`_evaluate_primary`, `metrics.py:90-193`)**:
  - Uses exact `Decimal` arithmetic (`spend / Decimal(counts)` for `cost_per_outcome`, `Decimal(counts)` for `max_confirmed_outcomes`, `calculate_net_value` for `net_value`).
  - Blocks multi-delivery aggregation (`len(visible) > 1`) as `ResultStatus.AMBIGUOUS` when cohort disjointness is unproven (`lines 143-144`).
  - Never substitutes `0` for zero outcomes in `cost_per_outcome` (`status=UNAVAILABLE`, `lines 171-172`) or for missing economic inputs (`MISSING_ECONOMIC_INPUT`, `lines 109-116`).
- **Secondary (`evaluate_secondary`, `metrics.py:196-221`)**:
  - Computes exact fraction `actual = Decimal(r.numerator) / Decimal(r.denominator)` and compares unrounded against `Decimal(secondary_limit_pct) / Decimal(100)`.
  - Serializer (`submission.py:72-80, 96-104`) multiplies `actual_value * Decimal(100)` with `"unit": "percent"` and maps `PASS` -> `confirmed`/`meets_limit=True`, `FAIL` -> `confirmed`/`meets_limit=False` (never mapping measured failure to `unavailable`).

### 4.3 Candidate Generation, Optimization & Independent Audit (`candidate_engine.py`)
- **Candidate Generation (`generate_candidates`, `lines 259-424`)**: Enumerates `(scope, ad)` pairs, requires `eligible == 1`, resolves single-delivery evidence at `as_of`, checks `resolve_ad_limit` effective by allocation date, and evaluates `additional_constraints` (including explicit `zero_tolerance` `live_mode_misrouting_rate` gates).
- **Optimization (`optimize_case`, `lines 635-710`)**:
  - Selects at most **one** placement per request (`one candidate is used because cross-candidate cohort disjointness is unproven`).
  - Enforces `min(budget_usd, maximum_spend_usd, remaining_outcome_capacity / expected_outcomes_per_usd)`, indivisible `required_block_usd` rules, and positive margin for `net_value`.
  - Deterministic sort keys: `(historical_cost_per_outcome_usd, -forecast_outcomes, candidate_id)` for CPO; `(-forecast_outcomes, candidate_id)` for max outcomes; `(-forecast_net_value, candidate_id)` for net value.
- **Independent Audit (`audit_decision`, `lines 447-632`)**: Recomputes spend sum, unallocated budget, eligibility, objective, cutoff-resolved primary/secondary metrics, caps, and hard gates directly from `Dataset`. Returns `AuditStatus.PASS` for verified no-feasible sets only when `evaluated` is non-empty and every candidate has `CandidateStatus.FAILED_CONSTRAINT`.

---

## 5. Gemini Integration — Full Technical Deep Dive

1. **Opt-In & Config (`gemini_client.py:55-68`)**: `resolve_gemini_config(Path(".env"))` checks `os.getenv("GEMINI_API_KEY")` and `os.getenv("GEMINI_MODEL")` first, falling back to `.env` only when unset in `os.environ`. Raises `GeminiConfigurationError` if either is missing. When `--enable-gemini` is omitted, `gemini_client` is never imported or instantiated.
2. **SDK & Caching (`GeminiClient.generate_json`, `gemini_client.py:196-302`)**:
   - Computes SHA-256 over canonical JSON `{"model", "version", "prompt", "schema"}`.
   - Checks SQLite `<artifacts>/gemini_cache.sqlite` table `gemini_cache` (auto-migrated via `PRAGMA table_info` for `thoughts_tokens`). Cache hits return `GeminiCallResult(cached=True)` and increment `UsageTracker.cache_hits` without incrementing `successful_requests` or adding new tokens.
   - Cache misses lazy-import `google.genai.Client(api_key=..., http_options={"timeout": ...})` and call `models.generate_content` with `response_mime_type="application/json"`, `temperature=0.0`, and `SEMANTIC_RESPONSE_SCHEMA`.
   - Extracts `prompt_token_count`, `candidates_token_count`, `thoughts_token_count`, and `total_token_count` from `resp.usage_metadata` (preserving `None` if unavailable; never inventing costs).
   - Bounded retries (`max_retries=2`, exponential backoff `0.25 * 2**attempt`) for transient 429/timeout/server errors; 401/403 raise `GeminiAuthError` immediately without retry.
3. **Unique-Case Task Selection (`build_semantic_tasks`, `semantic_analysis.py:204-351`)**:
   - Builds deterministic tasks across 3 categories: `ambiguous_campaign_interpretation` (44 `REVIEW_REQUIRED` cases), `creative_semantic_analysis` (59 creative cases), and `evidence_synthesis` (38 multi-source cases) — **141 tasks across 97 unique cases**.
   - `--gemini-max-cases` (`max_cases`) limits **unique `case_id`s** while retaining **all eligible categories** for each selected case (`max_cases=0` returns `[]`; `max_cases < 0` raises `ValueError`).
4. **Strict Validation (`validate_semantic_proposal`, `semantic_analysis.py:114-187`)**:
   - Rejects malformed JSON, missing required fields, unexpected top-level keys, `case_id` or `analysis_category` mismatch, empty or unknown `evidence_ids` (must be in `allowed_evidence_ids`), non-numeric/boolean/`[0,1]`-out-of-bounds `confidence`, and any `FORBIDDEN_FINANCIAL_KEYS` found recursively anywhere in the payload (top-level, `structured_conclusion`, nested dicts, and dicts inside arrays).

---

## 6. AI Versus Deterministic Authority

| Responsibility | AI Role (`semantic_analysis.py`) | Deterministic Role (Python) | Final Authority |
|---|---|---|---|
| Financial & `Decimal` math | None (forbidden keys rejected) | `metrics.py`, `candidate_engine.py` | **Python** |
| Budget & spend caps | None | `temporal.py:resolve_ad_limit`, `candidate_engine.py` | **Python** |
| Candidate eligibility & feasibility | None | `candidate_engine.py` | **Python** |
| Allocation & optimization | None | `candidate_engine.py:optimize_case` | **Python** |
| Evidence cutoff & provenance | Summarizes supplied `evidence_ids` only | `temporal.py`, `submission.py` | **Python** |
| Safety & audit verdicts | Suggests manual-review rationale | `audit_decision`, `evaluate_cases` | **Python** |
| Ambiguity & creative insights | Produces `SemanticProposal` JSON | Validates schema/provenance/safety | **Python (gatekeeper)** |
| Final `output.csv` serialization | None | `submission.py:build_rows`, `validate_csv_file` | **Python** |

---

## 7. Validation and Safety Internals

1. **Input Layer (`ingestion.py:77-355`)**: Validates exact `REQUEST_COLUMNS`, unique non-empty `case_id`, ISO dates, non-negative finite `Decimal`s, read-only SQLite tables, unique IDs across all 6 evidence models, referential integrity, and media file existence.
2. **Temporal Layer (`temporal.py`)**: Enforces `reported_on <= as_of`, `delivery_date <= as_of`, `effective_on <= allocation_date`, and rejects rolling/placeholder dashboards.
3. **Audit Layer (`candidate_engine.py:447-632`, `safety_review_main.py:40-53`)**: Independently recomputes every funded item from source `Dataset` and fails closed on any mismatch.
4. **AI Output Layer (`semantic_analysis.py:114-187`)**: Enforces exact top-level keys, recursive forbidden-key rejection, `allowed_evidence_ids` membership, and `[0.0, 1.0]` non-boolean confidence.
5. **CSV & Evaluation Layer (`submission.py:331-777`)**: Enforces UTF-8/LF, 500 unique `case_id`s, JSON array types, `percent` secondary units, `calculated_value`-only primary metrics, deduplicated `evidence_refs_json`, and exact budget conservation.

---

## 8. CLI and Execution Reference

| Entry Point | Purpose | Key Flags & Defaults | Exit Behavior |
|---|---|---|---|
| `code/main.py` | Full 5/6-stage orchestrator | `--dataset dataset`, `--artifacts internal-artifacts`, `--output output.csv`, `--evaluation evaluation`, `--enable-gemini`, `--gemini-max-cases`, `--gemini-cache` | Propagates first nonzero stage exit code |
| `code/creative_main.py` | Media, AB integrity, creative recs, test proposals | `--dataset dataset`, `--out internal-artifacts` | Exit `0` on success |
| `code/safety_review_main.py` | Independent 500-case audit & report | `--dataset dataset`, `--out internal-artifacts` | AssertionError / nonzero on any invalid funded item |
| `code/blocker_analysis_main.py` | 102 unallocated reconciliation | `--dataset dataset`, `--out internal-artifacts` | Exit `0` on success |
| `code/semantic_main.py` | Opt-in Gemini semantic stage | `--dataset dataset`, `--artifacts internal-artifacts`, `--cache`, `--max-cases`, `--no-cache` | Exit `2` on `GeminiConfigurationError` |
| `code/submission_main.py` | CSV serialization & evaluation | `--dataset dataset`, `--artifacts internal-artifacts`, `--output output.csv`, `--evaluation evaluation` | `SystemExit` on audit/schema rejection |
| `code/evaluation/main.py` | Standalone CSV validator & evaluator | `--dataset dataset`, `--artifacts internal-artifacts`, `--csv output.csv`, `--evaluation evaluation` | Exit `1` on malformed CSV, validation error, or `INVALID > 0` |
| `code/contract_main.py` | Diagnostic contract compiler | `--dataset dataset`, `--out internal-artifacts` | Exit `0` |
| `code/metric_main.py` | Diagnostic request-level metric readiness | `--dataset dataset`, `--out internal-artifacts` | Exit `0` |
| `code/candidate_main.py` | Diagnostic candidate coverage & blockers | `--dataset dataset`, `--out internal-artifacts` | Exit `0` |

---

## 9. Dependency and Integration Reference

| Dependency | Constraint (`code/requirements.txt`) | Purpose | Required / Optional | Offline Impact |
|---|---|---|---|---|
| **Python Standard Library** | Python 3.11+ (tested 3.14) | `csv`, `json`, `sqlite3`, `decimal`, `datetime`, `pathlib`, `re`, `hashlib`, `subprocess`, `unittest` | **Required** | Powers 100% of offline deterministic pipeline |
| **`google-genai`** | `>=1.0.0` | `google.genai.Client` for Gemini API calls | **Optional** (`--enable-gemini` only) | Not imported or needed in offline mode |

---

## 10. Testing and Verification Reference

All **123 unit tests** across **11 test files** (`code/tests/*.py`) run offline with mocked Gemini SDK responses (`_FakeSDKClient`) and pass (`PYTHONPATH=code python3 -m unittest discover -s code/tests -q` → exit `0`):

| Test File | Test Class(es) | Scope |
|---|---|---|
| `test_ingestion.py` | `DatasetIngestionTests` | CSV/MD/SQLite loading, duplicate/blank/negative rejections, media checks |
| `test_evidence_models.py` | `EvidenceDomainModelTests` | Immutable `SourceProvenance` and 6 typed evidence models |
| `test_temporal.py` | `TemporalEvidenceTests` | Cutoff boundaries, replacement authority, pending vs `MEASURED_ZERO`, ad limits |
| `test_contract_compiler.py` | `ContractCompilerTests` | Rule extraction, unit deduplication, signed contributions, legacy `GeminiEnricher` |
| `test_metrics.py` | `MetricEngineTests` | `Decimal` CPO/net-value/max-outcomes, secondary operators, no-pooling guard |
| `test_candidate_engine.py` | `CandidateEngineTests` | Determinism, budget conservation, independent audit, `VERIFIED_NO_FEASIBLE` |
| `test_delivery_granularity.py` | `DeliveryGranularityTests` | Delivery-level candidate isolation |
| `test_creative_engine.py` | `CreativeEngineTests` | AB design checks, JPEG dimensions, language check, test cost/deadline |
| `test_creative_recommendations.py` | `CreativeRecommendationTests` | Media-grounded recommendations, peer cues, video timestamps |
| `test_submission.py` | `SubmissionTests`, `PipelineEntryPointTests` | Provenance, `%` units, `confirmed` failures, 5-dim verdicts, `code/main.py` & `evaluation/main.py` |
| `test_gemini_integration.py` | `GeminiClientTests`, `SemanticSafetyBoundaryTests` | Auth/429/timeout/empty errors, `thoughts_tokens`, cache hits, `AUDIT-01`/`02`/`03` |

---

## 11. End-to-End Call Graph

```mermaid
flowchart LR
    Main["main.py:main"] --> CM["creative_main.py:main"]
    Main --> SR["safety_review_main.py:main"]
    Main --> BA["blocker_analysis_main.py:main"]
    Main --> SM["semantic_main.py:main"]
    Main --> SUB["submission_main.py:main"]
    Main --> EV["evaluation/main.py:main"]

    SR & BA & SUB & EV --> Load["ingestion.py:load_dataset"]
    SR & BA & SUB & EV --> Comp["contract_compiler.py:compile_dataset"]
    SR & BA & SUB & EV --> Gen["candidate_engine.py:generate_candidates"]
    SR & BA & SUB & EV --> Opt["candidate_engine.py:optimize_dataset"]
    SUB & EV --> Aud["candidate_engine.py:audit_decision"]
    SUB --> Build["submission.py:build_rows"]
    SUB & EV --> Val["submission.py:validate_rows"]
    SUB & EV --> Eval["submission.py:evaluate_cases"]
    SM --> SemRun["semantic_analysis.py:run_semantic_analysis"]
    SemRun --> GemGen["gemini_client.py:GeminiClient.generate_json"]
    SemRun --> SemVal["semantic_analysis.py:validate_semantic_proposal"]
```

---

## 12. Glossary and Technical Index

- **`as_of`**: Request cutoff date; no delivery, report, or ad limit published after `as_of` is visible.
- **`MEASURED_ZERO`**: Settled secondary metric with `numerator == 0` and `denominator > 0` (distinct from `PENDING` or `UNAVAILABLE`).
- **`VERIFIED_NO_FEASIBLE`**: Complete evidenced candidate set where all eligible candidates failed mandatory constraints (`audit=pass`).
- **`REVIEW_REQUIRED`**: Ambiguous case (`audit=ambiguous`) requiring human semantic confirmation (44 cases).
- **`FORBIDDEN_FINANCIAL_KEYS`**: Keys (`allocation_usd`, `spend_cap_usd`, `net_value_usd`, `override_verdict`, etc.) rejected recursively anywhere in Gemini responses.

### Alphabetical Function & Method Index

| Function / Method | Location |
|---|---|

| [`blocker_analysis_main.main`](../code/blocker_analysis_main.py#L21-L144) | `code/blocker_analysis_main.py:21-144` |
| [`campaign_ledger.candidate_engine._block_quote`](../code/campaign_ledger/candidate_engine.py#L167-L175) | `code/campaign_ledger/candidate_engine.py:167-175` |
| [`campaign_ledger.candidate_engine._candidate_contract`](../code/campaign_ledger/candidate_engine.py#L121-L145) | `code/campaign_ledger/candidate_engine.py:121-145` |
| [`campaign_ledger.candidate_engine._candidate_result_status`](../code/campaign_ledger/candidate_engine.py#L178-L208) | `code/campaign_ledger/candidate_engine.py:178-208` |
| [`campaign_ledger.candidate_engine._money`](../code/campaign_ledger/candidate_engine.py#L114-L118) | `code/campaign_ledger/candidate_engine.py:114-118` |
| [`campaign_ledger.candidate_engine._objective_score`](../code/campaign_ledger/candidate_engine.py#L435-L444) | `code/campaign_ledger/candidate_engine.py:435-444` |
| [`campaign_ledger.candidate_engine._project`](../code/campaign_ledger/candidate_engine.py#L424-L432) | `code/campaign_ledger/candidate_engine.py:424-432` |
| [`campaign_ledger.candidate_engine._view_for_candidate`](../code/campaign_ledger/candidate_engine.py#L148-L164) | `code/campaign_ledger/candidate_engine.py:148-164` |
| [`campaign_ledger.candidate_engine._zero_tolerance_result`](../code/campaign_ledger/candidate_engine.py#L211-L256) | `code/campaign_ledger/candidate_engine.py:211-256` |
| [`campaign_ledger.candidate_engine.audit_decision`](../code/campaign_ledger/candidate_engine.py#L447-L632) | `code/campaign_ledger/candidate_engine.py:447-632` |
| [`campaign_ledger.candidate_engine.generate_candidates`](../code/campaign_ledger/candidate_engine.py#L259-L421) | `code/campaign_ledger/candidate_engine.py:259-421` |
| [`campaign_ledger.candidate_engine.optimize_case`](../code/campaign_ledger/candidate_engine.py#L635-L710) | `code/campaign_ledger/candidate_engine.py:635-710` |
| [`campaign_ledger.candidate_engine.optimize_dataset`](../code/campaign_ledger/candidate_engine.py#L713-L721) | `code/campaign_ledger/candidate_engine.py:713-721` |
| [`campaign_ledger.contract_compiler._brief_line`](../code/campaign_ledger/contract_compiler.py#L20-L22) | `code/campaign_ledger/contract_compiler.py:20-22` |
| [`campaign_ledger.contract_compiler._ev`](../code/campaign_ledger/contract_compiler.py#L15-L17) | `code/campaign_ledger/contract_compiler.py:15-17` |
| [`campaign_ledger.contract_compiler._unit`](../code/campaign_ledger/contract_compiler.py#L25-L41) | `code/campaign_ledger/contract_compiler.py:25-41` |
| [`campaign_ledger.contract_compiler.compile_contract`](../code/campaign_ledger/contract_compiler.py#L44-L143) | `code/campaign_ledger/contract_compiler.py:44-143` |
| [`campaign_ledger.contract_compiler.compile_dataset`](../code/campaign_ledger/contract_compiler.py#L146-L152) | `code/campaign_ledger/contract_compiler.py:146-152` |
| [`campaign_ledger.contracts.jsonable`](../code/campaign_ledger/contracts.py#L226-L240) | `code/campaign_ledger/contracts.py:226-240` |
| [`campaign_ledger.creative_engine.assess_comparison`](../code/campaign_ledger/creative_engine.py#L69-L91) | `code/campaign_ledger/creative_engine.py:69-91` |
| [`campaign_ledger.creative_engine.calculate_test_cost`](../code/campaign_ledger/creative_engine.py#L126-L130) | `code/campaign_ledger/creative_engine.py:126-130` |
| [`campaign_ledger.creative_engine.compare_ad_payloads`](../code/campaign_ledger/creative_engine.py#L94-L102) | `code/campaign_ledger/creative_engine.py:94-102` |
| [`campaign_ledger.creative_engine.language_compatibility`](../code/campaign_ledger/creative_engine.py#L105-L111) | `code/campaign_ledger/creative_engine.py:105-111` |
| [`campaign_ledger.creative_engine.test_deadline_feasible`](../code/campaign_ledger/creative_engine.py#L133-L138) | `code/campaign_ledger/creative_engine.py:133-138` |
| [`campaign_ledger.creative_engine.validate_observation`](../code/campaign_ledger/creative_engine.py#L114-L123) | `code/campaign_ledger/creative_engine.py:114-123` |
| [`campaign_ledger.creative_engine.validate_recommendation`](../code/campaign_ledger/creative_engine.py#L141-L154) | `code/campaign_ledger/creative_engine.py:141-154` |
| [`campaign_ledger.creative_recommendations._asset_observation`](../code/campaign_ledger/creative_recommendations.py#L180-L208) | `code/campaign_ledger/creative_recommendations.py:180-208` |
| [`campaign_ledger.creative_recommendations._make`](../code/campaign_ledger/creative_recommendations.py#L211-L234) | `code/campaign_ledger/creative_recommendations.py:211-234` |
| [`campaign_ledger.creative_recommendations._normal`](../code/campaign_ledger/creative_recommendations.py#L26-L27) | `code/campaign_ledger/creative_recommendations.py:26-27` |
| [`campaign_ledger.creative_recommendations._peer_brand`](../code/campaign_ledger/creative_recommendations.py#L145-L155) | `code/campaign_ledger/creative_recommendations.py:145-155` |
| [`campaign_ledger.creative_recommendations._peer_folder_matches`](../code/campaign_ledger/creative_recommendations.py#L158-L166) | `code/campaign_ledger/creative_recommendations.py:158-166` |
| [`campaign_ledger.creative_recommendations._specific`](../code/campaign_ledger/creative_recommendations.py#L169-L177) | `code/campaign_ledger/creative_recommendations.py:169-177` |
| [`campaign_ledger.creative_recommendations.build_creative_recommendations`](../code/campaign_ledger/creative_recommendations.py#L237-L371) | `code/campaign_ledger/creative_recommendations.py:237-371` |
| [`campaign_ledger.creative_recommendations.extract_creative_change`](../code/campaign_ledger/creative_recommendations.py#L30-L123) | `code/campaign_ledger/creative_recommendations.py:30-123` |
| [`campaign_ledger.creative_recommendations.extract_experiment_change`](../code/campaign_ledger/creative_recommendations.py#L126-L142) | `code/campaign_ledger/creative_recommendations.py:126-142` |
| [`campaign_ledger.gemini_client._read_dotenv_fallback`](../code/campaign_ledger/gemini_client.py#L38-L52) | `code/campaign_ledger/gemini_client.py:38-52` |
| [`campaign_ledger.gemini_client.GeminiClient.__init__`](../code/campaign_ledger/gemini_client.py#L144-L163) | `code/campaign_ledger/gemini_client.py:144-163` |
| [`campaign_ledger.gemini_client.GeminiClient._cache_key`](../code/campaign_ledger/gemini_client.py#L179-L185) | `code/campaign_ledger/gemini_client.py:179-185` |
| [`campaign_ledger.gemini_client.GeminiClient._get_sdk_client`](../code/campaign_ledger/gemini_client.py#L165-L176) | `code/campaign_ledger/gemini_client.py:165-176` |
| [`campaign_ledger.gemini_client.GeminiClient._init_cache`](../code/campaign_ledger/gemini_client.py#L187-L194) | `code/campaign_ledger/gemini_client.py:187-194` |
| [`campaign_ledger.gemini_client.GeminiClient.generate_json`](../code/campaign_ledger/gemini_client.py#L196-L302) | `code/campaign_ledger/gemini_client.py:196-302` |
| [`campaign_ledger.gemini_client.resolve_gemini_config`](../code/campaign_ledger/gemini_client.py#L55-L67) | `code/campaign_ledger/gemini_client.py:55-67` |
| [`campaign_ledger.gemini_client.UsageTracker.record_tokens`](../code/campaign_ledger/gemini_client.py#L91-L107) | `code/campaign_ledger/gemini_client.py:91-107` |
| [`campaign_ledger.gemini_client.UsageTracker.to_dict`](../code/campaign_ledger/gemini_client.py#L109-L127) | `code/campaign_ledger/gemini_client.py:109-127` |
| [`campaign_ledger.gemini_enrichment.GeminiEnricher.__init__`](../code/campaign_ledger/gemini_enrichment.py#L25-L27) | `code/campaign_ledger/gemini_enrichment.py:25-27` |
| [`campaign_ledger.gemini_enrichment.GeminiEnricher.enrich`](../code/campaign_ledger/gemini_enrichment.py#L28-L66) | `code/campaign_ledger/gemini_enrichment.py:28-66` |
| [`campaign_ledger.gemini_enrichment.validate_response`](../code/campaign_ledger/gemini_enrichment.py#L14-L22) | `code/campaign_ledger/gemini_enrichment.py:14-22` |
| [`campaign_ledger.ingestion._date`](../code/campaign_ledger/ingestion.py#L65-L74) | `code/campaign_ledger/ingestion.py:65-74` |
| [`campaign_ledger.ingestion._decimal`](../code/campaign_ledger/ingestion.py#L51-L62) | `code/campaign_ledger/ingestion.py:51-62` |
| [`campaign_ledger.ingestion._field_date`](../code/campaign_ledger/ingestion.py#L168-L174) | `code/campaign_ledger/ingestion.py:168-174` |
| [`campaign_ledger.ingestion._field_int`](../code/campaign_ledger/ingestion.py#L177-L191) | `code/campaign_ledger/ingestion.py:177-191` |
| [`campaign_ledger.ingestion._field_money`](../code/campaign_ledger/ingestion.py#L194-L204) | `code/campaign_ledger/ingestion.py:194-204` |
| [`campaign_ledger.ingestion._source`](../code/campaign_ledger/ingestion.py#L148-L165) | `code/campaign_ledger/ingestion.py:148-165` |
| [`campaign_ledger.ingestion._unique_ids`](../code/campaign_ledger/ingestion.py#L278-L282) | `code/campaign_ledger/ingestion.py:278-282` |
| [`campaign_ledger.ingestion.load_briefs`](../code/campaign_ledger/ingestion.py#L114-L126) | `code/campaign_ledger/ingestion.py:114-126` |
| [`campaign_ledger.ingestion.load_dataset`](../code/campaign_ledger/ingestion.py#L345-L355) | `code/campaign_ledger/ingestion.py:345-355` |
| [`campaign_ledger.ingestion.load_evidence_models`](../code/campaign_ledger/ingestion.py#L207-L275) | `code/campaign_ledger/ingestion.py:207-275` |
| [`campaign_ledger.ingestion.load_requests`](../code/campaign_ledger/ingestion.py#L77-L111) | `code/campaign_ledger/ingestion.py:77-111` |
| [`campaign_ledger.ingestion.load_sqlite_tables`](../code/campaign_ledger/ingestion.py#L129-L145) | `code/campaign_ledger/ingestion.py:129-145` |
| [`campaign_ledger.ingestion.validate_media_references`](../code/campaign_ledger/ingestion.py#L329-L342) | `code/campaign_ledger/ingestion.py:329-342` |
| [`campaign_ledger.ingestion.validate_relationships`](../code/campaign_ledger/ingestion.py#L285-L326) | `code/campaign_ledger/ingestion.py:285-326` |
| [`campaign_ledger.metrics._evaluate_primary`](../code/campaign_ledger/metrics.py#L90-L193) | `code/campaign_ledger/metrics.py:90-193` |
| [`campaign_ledger.metrics._scope_rows`](../code/campaign_ledger/metrics.py#L75-L76) | `code/campaign_ledger/metrics.py:75-76` |
| [`campaign_ledger.metrics.assess_dataset`](../code/campaign_ledger/metrics.py#L251-L253) | `code/campaign_ledger/metrics.py:251-253` |
| [`campaign_ledger.metrics.calculate_net_value`](../code/campaign_ledger/metrics.py#L79-L87) | `code/campaign_ledger/metrics.py:79-87` |
| [`campaign_ledger.metrics.evaluate_case`](../code/campaign_ledger/metrics.py#L224-L248) | `code/campaign_ledger/metrics.py:224-248` |
| [`campaign_ledger.metrics.evaluate_secondary`](../code/campaign_ledger/metrics.py#L196-L221) | `code/campaign_ledger/metrics.py:196-221` |
| [`campaign_ledger.semantic_analysis._has_forbidden_keys`](../code/campaign_ledger/semantic_analysis.py#L102-L115) | `code/campaign_ledger/semantic_analysis.py:102-115` |
| [`campaign_ledger.semantic_analysis._jsonl`](../code/campaign_ledger/semantic_analysis.py#L202-L205) | `code/campaign_ledger/semantic_analysis.py:202-205` |
| [`campaign_ledger.semantic_analysis.build_semantic_tasks`](../code/campaign_ledger/semantic_analysis.py#L208-L352) | `code/campaign_ledger/semantic_analysis.py:208-352` |
| [`campaign_ledger.semantic_analysis.run_semantic_analysis`](../code/campaign_ledger/semantic_analysis.py#L355-L418) | `code/campaign_ledger/semantic_analysis.py:355-418` |
| [`campaign_ledger.semantic_analysis.SemanticProposal.to_dict`](../code/campaign_ledger/semantic_analysis.py#L87-L99) | `code/campaign_ledger/semantic_analysis.py:87-99` |
| [`campaign_ledger.semantic_analysis.validate_semantic_proposal`](../code/campaign_ledger/semantic_analysis.py#L118-L199) | `code/campaign_ledger/semantic_analysis.py:118-199` |
| [`campaign_ledger.submission._by_case`](../code/campaign_ledger/submission.py#L128-L133) | `code/campaign_ledger/submission.py:128-133` |
| [`campaign_ledger.submission._collect_evidence_refs`](../code/campaign_ledger/submission.py#L210-L259) | `code/campaign_ledger/submission.py:210-259` |
| [`campaign_ledger.submission._comparison_from_integrity`](../code/campaign_ledger/submission.py#L175-L207) | `code/campaign_ledger/submission.py:175-207` |
| [`campaign_ledger.submission._comparison_from_proposal`](../code/campaign_ledger/submission.py#L148-L172) | `code/campaign_ledger/submission.py:148-172` |
| [`campaign_ledger.submission._creative`](../code/campaign_ledger/submission.py#L136-L145) | `code/campaign_ledger/submission.py:136-145` |
| [`campaign_ledger.submission._dump`](../code/campaign_ledger/submission.py#L39-L40) | `code/campaign_ledger/submission.py:39-40` |
| [`campaign_ledger.submission._expected_candidate_refs`](../code/campaign_ledger/submission.py#L350-L357) | `code/campaign_ledger/submission.py:350-357` |
| [`campaign_ledger.submission._jsonl`](../code/campaign_ledger/submission.py#L114-L125) | `code/campaign_ledger/submission.py:114-125` |
| [`campaign_ledger.submission._load_usage_payload`](../code/campaign_ledger/submission.py#L569-L594) | `code/campaign_ledger/submission.py:569-594` |
| [`campaign_ledger.submission._meets_limit`](../code/campaign_ledger/submission.py#L82-L88) | `code/campaign_ledger/submission.py:82-88` |
| [`campaign_ledger.submission._metric`](../code/campaign_ledger/submission.py#L91-L111) | `code/campaign_ledger/submission.py:91-111` |
| [`campaign_ledger.submission._num`](../code/campaign_ledger/submission.py#L31-L36) | `code/campaign_ledger/submission.py:31-36` |
| [`campaign_ledger.submission._primary_unit`](../code/campaign_ledger/submission.py#L64-L67) | `code/campaign_ledger/submission.py:64-67` |
| [`campaign_ledger.submission._primary_value`](../code/campaign_ledger/submission.py#L56-L61) | `code/campaign_ledger/submission.py:56-61` |
| [`campaign_ledger.submission._secondary_value`](../code/campaign_ledger/submission.py#L70-L79) | `code/campaign_ledger/submission.py:70-79` |
| [`campaign_ledger.submission._status`](../code/campaign_ledger/submission.py#L43-L53) | `code/campaign_ledger/submission.py:43-53` |
| [`campaign_ledger.submission.build_rows`](../code/campaign_ledger/submission.py#L262-L347) | `code/campaign_ledger/submission.py:262-347` |
| [`campaign_ledger.submission.evaluate_cases`](../code/campaign_ledger/submission.py#L734-L938) | `code/campaign_ledger/submission.py:734-938` |
| [`campaign_ledger.submission.parse_csv_rows`](../code/campaign_ledger/submission.py#L528-L557) | `code/campaign_ledger/submission.py:528-557` |
| [`campaign_ledger.submission.validate_csv_file`](../code/campaign_ledger/submission.py#L560-L566) | `code/campaign_ledger/submission.py:560-566` |
| [`campaign_ledger.submission.validate_rows`](../code/campaign_ledger/submission.py#L360-L525) | `code/campaign_ledger/submission.py:360-525` |
| [`campaign_ledger.submission.write_evaluation_reports`](../code/campaign_ledger/submission.py#L597-L718) | `code/campaign_ledger/submission.py:597-718` |
| [`campaign_ledger.submission.write_output_csv`](../code/campaign_ledger/submission.py#L721-L731) | `code/campaign_ledger/submission.py:721-731` |
| [`campaign_ledger.temporal._definition`](../code/campaign_ledger/temporal.py#L66-L67) | `code/campaign_ledger/temporal.py:66-67` |
| [`campaign_ledger.temporal._is_operational`](../code/campaign_ledger/temporal.py#L70-L77) | `code/campaign_ledger/temporal.py:70-77` |
| [`campaign_ledger.temporal._is_pending_outcome`](../code/campaign_ledger/temporal.py#L80-L89) | `code/campaign_ledger/temporal.py:80-89` |
| [`campaign_ledger.temporal._outcome_rank`](../code/campaign_ledger/temporal.py#L92-L104) | `code/campaign_ledger/temporal.py:92-104` |
| [`campaign_ledger.temporal._secondary_is_measured`](../code/campaign_ledger/temporal.py#L192-L198) | `code/campaign_ledger/temporal.py:192-198` |
| [`campaign_ledger.temporal._secondary_is_pending`](../code/campaign_ledger/temporal.py#L201-L205) | `code/campaign_ledger/temporal.py:201-205` |
| [`campaign_ledger.temporal._unavailable`](../code/campaign_ledger/temporal.py#L50-L51) | `code/campaign_ledger/temporal.py:50-51` |
| [`campaign_ledger.temporal.EvidenceResolution.candidate_source_ids`](../code/campaign_ledger/temporal.py#L46-L47) | `code/campaign_ledger/temporal.py:46-47` |
| [`campaign_ledger.temporal.EvidenceResolution.source_ids`](../code/campaign_ledger/temporal.py#L40-L43) | `code/campaign_ledger/temporal.py:40-43` |
| [`campaign_ledger.temporal.resolve_ab_tests`](../code/campaign_ledger/temporal.py#L291-L300) | `code/campaign_ledger/temporal.py:291-300` |
| [`campaign_ledger.temporal.resolve_ad_limit`](../code/campaign_ledger/temporal.py#L257-L288) | `code/campaign_ledger/temporal.py:257-288` |
| [`campaign_ledger.temporal.resolve_delivery`](../code/campaign_ledger/temporal.py#L54-L63) | `code/campaign_ledger/temporal.py:54-63` |
| [`campaign_ledger.temporal.resolve_outcome_report`](../code/campaign_ledger/temporal.py#L107-L189) | `code/campaign_ledger/temporal.py:107-189` |
| [`campaign_ledger.temporal.resolve_secondary_report`](../code/campaign_ledger/temporal.py#L208-L254) | `code/campaign_ledger/temporal.py:208-254` |
| [`campaign_ledger.temporal.resolve_video_segment_metrics`](../code/campaign_ledger/temporal.py#L303-L312) | `code/campaign_ledger/temporal.py:303-312` |
| [`candidate_main.main`](../code/candidate_main.py#L16-L173) | `code/candidate_main.py:16-173` |
| [`contract_main.main`](../code/contract_main.py#L10-L27) | `code/contract_main.py:10-27` |
| [`creative_main.jpeg_dimensions`](../code/creative_main.py#L17-L39) | `code/creative_main.py:17-39` |
| [`creative_main.main`](../code/creative_main.py#L83-L302) | `code/creative_main.py:83-302` |
| [`evaluation.main.main`](../code/evaluation/main.py#L23-L63) | `code/evaluation/main.py:23-63` |
| [`main._run_stage`](../code/main.py#L11-L13) | `code/main.py:11-13` |
| [`main.main`](../code/main.py#L16-L87) | `code/main.py:16-87` |
| [`metric_main.main`](../code/metric_main.py#L11-L34) | `code/metric_main.py:11-34` |
| [`safety_review_main.main`](../code/safety_review_main.py#L22-L250) | `code/safety_review_main.py:22-250` |
| [`semantic_main.main`](../code/semantic_main.py#L22-L69) | `code/semantic_main.py:22-69` |
| [`submission_main.main`](../code/submission_main.py#L24-L111) | `code/submission_main.py:24-111` |
