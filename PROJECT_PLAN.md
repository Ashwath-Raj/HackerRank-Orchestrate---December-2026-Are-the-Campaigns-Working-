# CAMPAIGN LEDGER — Project Plan

## Goal

Build a reproducible campaign allocation agent and evaluator for the official December 2026 Orchestrate dataset. Every funded decision must be supported by cutoff-valid evidence and independently checked before serialization.

## Validated repository baseline

- Canonical checkout: this repository, on `main`; latest official `upstream/main` is `44cc3a7` (`chore: update dataset`). The official live `main` was fetched and matches this commit.
- Reference-only Checkout B has the same 131-file dataset inventory and SHA-256 hashes as the canonical checkout. It remains untouched.
- At bootstrap, `code/main.py` and evaluator files were empty. `code/main.py` now loads and validates inputs; decision generation and the evaluator remain unimplemented.
- Python 3 is available. No dependency manifest or tests are supplied in `code/` at bootstrap.
- Inputs: 500 scored rows (`case_id` unique), 37 sample requests and worked output rows, 30 campaign briefs, 88 media files, and the blank dataset output template.
- SQLite tables: `case_scopes` 1,239; `ad_limits` 792; `ads` 221; `delivery_report` 2,155; `outcome_reports` 4,571; `secondary_reports` 2,193; `ab_tests` 210; `video_segment_metrics` 594.
- Objective counts in scored requests: cost per outcome 418; net value 52; maximum confirmed outcomes 30.
- Official output has exactly these fields: `case_id,allocations_json,unallocated_budget_usd,decision_metrics_json,creative_recommendations_json,comparisons_json,evidence_refs_json,rationale`.

## Requirement-to-implementation matrix

| Competition requirement | Planned implementation | Validation evidence |
| --- | --- | --- |
| Preserve organizer data and follow current requirements | Root instructions, `dataset/` inputs, official-source review | Clean diff against organizer inputs; recheck live instructions before packaging |
| One deterministic plan per scored request | `code/main.py` orchestration and output serializer | 500 rows; exact `case_id` coverage; repeatable run comparison |
| Read request and campaign contract | `code/campaign_ledger/domain.py` typed request/brief/dataset models; `ingestion.py` request and brief readers | `code/tests/test_ingestion.py`; duplicate/header/date/numeric and campaign-reference checks |
| Load and validate evidence without mutation | `code/campaign_ledger/domain.py` typed records for delivery, outcome, secondary, ad limit, A/B, and video metrics; immutable `SourceProvenance` retains each original row | `code/tests/test_evidence_models.py`; strict numeric/date validation, duplicate identifiers, null preservation, source row checks |
| Resolve evidence as of request cutoff | `code/campaign_ledger/temporal.py` filters publication/delivery dates and returns status, cutoff, selected/rejected sources, effective date, or ambiguity | `code/tests/test_temporal.py`; boundary, pending/zero, conflict, and future-capacity regressions |
| Enforce eligibility, budgets, limits, and allocation rules | Constraint engine and allocation optimizer | Auditor recomputation; regression tests for operators, capacities, deadlines, and indivisible blocks |
| Ground comparisons and creative advice | Comparison analysis and creative evidence modules | Verify arm/delivery joins, held-fixed/varied fields, media references, and exact timestamps/copy details |
| Independently verify decisions | `code/auditor.py` (planned) | Reject invalid scope/ad, over-budget, unsupported, stale, or limit-violating allocations |
| Exact CSV/JSON contract | Output serializer | Parse CSV/JSON; exact header; arrays of objects; null/zero distinction; LF and UTF-8 |
| Evaluate all scored cases | `code/evaluation/main.py` and `evaluation.md` | One evidence/reasoning/decision verdict per case with relevant steps |
| Report actual API use/cost | Usage ledger and `evaluation/usage_report.md` | Counts tied to final run; totals and per-request averages cross-checked |
| Reproducible code archive | Solution README, dependency/config templates, staged archive | Fresh ZIP listing/extraction and documented rerun |
| Required chat transcript and agent traces | Root `log.txt`, staged tool traces, transcript ZIP | Exact outer ZIP entries and archive integrity; secret/unrelated-session scan |
| Submission and interview process | Final checklist only | Check official upload guidance; no upload/finalization without explicit authorization; track interview |

## Stages and exit conditions

1. **Bootstrap and reconnaissance.** Read official instructions, verify Git/data/runtime, preserve root instructions, maintain state/log, and map requirements. Exit: safe `main` setup and committed bootstrap. **Complete:** canonical checkout and official dataset parity verified; two bootstrap commits preserved.
2. **Domain and ingestion.** Define typed requests/evidence and load all CSV, briefs, SQLite tables, and media metadata. Exit: all inputs validate without mutation. **Complete:** typed requests and six evidence records, immutable source provenance, strict input checks, all eight read-only databases, briefs, and media paths.
3. **Temporal evidence.** Apply `as_of`, report authority/settlement rules, and effective dates. Exit: cutoff/version/capacity regressions pass. **Complete:** publication cutoffs apply to all evidence; outcome resolution respects authority and replacement language, secondary resolution retains valid settled measurements through pending updates, and capacity requires both reported and effective dates. Equal-authority conflicts return ambiguous results.
4. **Contract, metrics, and constraint readiness.** Extract typed rules with provenance, calculate objectives and evaluate secondary/additional constraints using cutoff-resolved evidence. Exit: each calculation has explicit readiness and all unresolved rules remain blocked. **Complete:** deterministic contracts for 500 cases; Decimal CPO, net value, and confirmed-outcome calculation paths; generic secondary comparison; additional hard-rule results; full readiness report. No optimizer or submission output was generated.
5. **Constraints and allocation.** Build eligible candidates, enforce budget/capacity/deadline and indivisibility, optimize the requested objective, and keep unsupported spend unallocated. Exit: representative plans pass an independent auditor.
6. **Creative and comparison analysis.** Ground recommendations in observed media/copy and valid completed tests; propose feasible controlled tests. **Complete with conservative scope:** all media and AB evidence are inventoried and temporally checked; explicit future-test proposals are generated. No keep/edit/create performance claim is emitted where the case-specific comparison does not establish a supported effect. Eleven image notes need a more specific retained visual description; 8 ad rows have no media path.
7. **Auditor and serializer.** Recompute decisions and validate output contract. Exit: all schema and evidence-integrity checks pass.
8. **Full run and evaluation.** Generate output, evaluate 500 requests, and report real usage. Exit: every case has a verdict and no fabricated metrics.
9. **Packaging.** Build reproducible code and transcript archives, inspect/extract/validate, prepare final checklist. Exit: artifacts satisfy official filenames and contents; no submission without user approval.

## Task 06 checkpoint — creative and experimentation engine

- `code/campaign_ledger/creative_engine.py` adds typed, provenance-aware `CreativeObservation`, `CreativeRecommendation`, and `ExperimentProposal` models plus conservative validation helpers. `code/creative_main.py` generates the reproducible creative and experiment artifacts.
- Media inventory covers 88 existing assets (60 JPGs and 28 MP4s), each split newline media path, all 221 ad rows (213 with media and 8 with blank media path), dimensions or duration, and visual-inspection state. Images were reviewed in contact sheets. All 28 videos have timestamped sample coverage across 127 unique segment ranges (all 594 source segment metric rows remain linked). Eleven assets still need more specific retained visual detail; no asset is uninspected or missing from disk.
- The 210 AB rows resolve into 98 comparisons. They include arm-linked copy/CTA/media, explicit source role when available, changed/held-fixed declarations, scope and assignment metadata, and case-specific cutoff resolution. There are 30 randomized design candidates and 68 unresolved/descriptive comparisons. The report makes zero causal performance claims and does not pool repeated arm deliveries. Primary and secondary evidence is resolved for 3,488 case-specific delivery appearances; full records retain selected/rejected source IDs, windows, language/audience fields, and segment metrics.
- Coverage assesses all 500 requests against request language and compiled contracts, including objective/secondary status, allocation/audit state, selected candidate references, missing media, historical comparisons, and future test applicability. Counts: 270 creative asks, 2 new-creative asks, 219 completed-comparison asks, 222 test/experiment mentions. These categories can overlap.
- Fifty-six future experiment proposals have request-specific questions, arms, changed element, metrics, constraints, rollout remaining budget, and source references. Feasibility: 3 feasible on documented minimums (case_50, case_88, case_138), 1 infeasible due to documented sample/deadline conditions (case_459), 52 unresolved because source pricing/sample/duration is incomplete. The IKEA proposal uses $22/arm + $6 setup and settles Jan 31; the Cadbury proposal uses $23/arm, no setup, and settles Dec 13. Postman's $28 standard option misses its Feb 25 deadline (Feb 26 result); the $22 accelerated option lacks 3 eligible people per arm (13 available vs 16 required). Experiment costs are not charged to rollout allocations.
- No keep/edit/create performance recommendation is emitted without a case-specific cutoff-valid comparison and audited outcome support. The 56 future-test proposals do not imply completed results. Eleven visual notes need specific follow-up; language setting and ad copy are both captured but semantic language match remains review-required rather than inferred from ASCII.
- Gemini configuration check: `.env` has a configured key and model name (the key was not read or printed); AI Studio redirected to sign-in, so active project/model quota and current RPM/TPM/RPD usage could not be verified. No Gemini requests were needed or sent; actual token usage is zero. Do not use Gemini until quota is accessible and a specific semantic case materially benefits.
- Validation: `PYTHONPATH=code python code/creative_main.py`; candidate and safety reports rerun; 86 tests pass; compilation and `git diff --check` pass. Allocation results remain 400 audit PASS (398 funded, 2 verified no-feasible), 14 pending, 44 ambiguous, and 42 unavailable. No output.csv or push.
- Next task: Final Decision Assembly, Independent Audit and Output Generation.

## Temporal precedence decisions

- Every evidence publication date must be on or before the request `as_of` date. Delivery rows are visible only on or after their `delivery_date`; A/B and video records use their `reported_on` date.
- For outcome reports, explicit replacement language supersedes earlier reports for the same delivery and event. Operational/rolling dashboards and dashboard placeholders are rejected. Otherwise, final reports rank above signed reconciliations, which rank above ordinary reports. Preliminary, open-review, partial, future-settling, and weak snapshot records remain pending. A null count without evidence that it is pending is unavailable. Different values at equal authority without supersession produce `ambiguous`.
- A missing outcome `settles_on` is not itself pending. A numeric outcome with a future settlement date remains pending until the date passes; a numeric report with no settlement date can be confirmed when its definition is authoritative.
- Secondary reports use the latest published valid measurement with a positive denominator and a settlement date that has passed (or no settlement date). A newer pending/null update cannot erase an older valid measurement. A null measurement is pending only when a settlement date indicates an open window; otherwise it is unavailable. A zero numerator with a positive denominator is measured zero; a zero denominator is unavailable.
- An ad limit is eligible only if published by `as_of` and effective by the allocation date (defaulting to `as_of`). The latest `(effective_on, reported_on)` record wins; conflicting values at equal precedence are ambiguous. Its `reason`, effective date, and provenance remain attached. Known future releases are rejected until effective.
- All resolvers return the cutoff, selected or ambiguous candidate source IDs, rejected source IDs with reasons, and effective date when relevant. Resolver logic does not calculate metrics or allocations.

## Resource policy

The initial user directive provides two work windows (Day 1 18:00–01:00 IST and Day 2 10:00–18:00 IST) and a conservative Gemini free-tier policy. The official source in the checked out organizer repository lists the challenge closing at **December 13, 2026, 12:30 UTC (18:00 IST)** and the AI interview closing at **December 13, 2026, 13:30 UTC (19:00 IST)**; confirm the live challenge page's upload slots and deadline before packaging. Keep the plan lean and preserve a runnable checkpoint.

Gemini is optional. Before any API call, verify the active project/model quota, use configurable conservative limits and caching, make sequential bounded calls, and keep deterministic execution available without API access. Do not use an LLM to choose report versions, allocate budget, or perform verifiable arithmetic.

## Git and completion rules

Use only `main`; preserve organizer history; `upstream` is organizer and `origin` is the verified-empty personal repository. Do not push until local history, status, remotes, and remote refs are verified, and never force-push. Use explicit paths and conventional commits. Keep submission artifacts, `.env`, environments, caches, and generated archives untracked.

Current milestone: Task 05.2 unallocated-decision recovery and audit coverage complete; next planned task is the Creative and Experimentation Engine. Verified no-feasible-candidate outcomes are distinct from evidence holds.


## Contract precedence and extraction

- Campaign brief qualifying-outcome language supplies a default definition and is retained as provenance; structured request fields supply case values. Case-specific question language is extracted only for scoped, explicit rules. Conflicts are surfaced in field/contract status rather than silently reconciled.
- Dates and numeric fields retain their source excerpts; financial input fields preserve `null` when missing. The compiler does not infer outcome values, incentive costs, test costs, or attribution windows from absent evidence.
- Deterministic extraction produces internal JSONL via `PYTHONPATH=code python3 code/contract_main.py`; `internal-artifacts/` is ignored by Git and separate from official `dataset/output.csv`.
- Gemini enrichment is an optional adapter, disabled by default; it requires an API key, explicit quota verification, and positive daily budget. No Gemini requests were made for this checkpoint.


## Objective metrics and constraint evaluation

- Cost per qualifying outcome uses eligible, cutoff-visible delivery spend divided by temporally resolved counts for the exact request success event. A zero count has an undefined ratio. Outcome report definitions must support the contract unit, any deduplication key, and an explicit measurement/attribution window.
- Net value uses per-ad signed contribution times qualifying outcomes, less visible media spend and only explicitly per-outcome incentives. Fixed incentives are supported by the Decimal helper when their basis is known. Request values without a declared unit and missing incentive costs remain blocked; no absence is treated as zero. The campaign briefs define budgets/testing allowances; the two net-contribution briefs name the objective and deductions after returns/ad spend but do not define numeric contribution per outcome or incentive terms.
- Maximum-confirmed-outcomes sums temporally confirmed qualifying events only; pending evidence stays pending and forecasts are not used.
- Secondary rates use Decimal numerator/denominator ratios and compare against percentage thresholds divided by 100, without rounding. Multiple delivery cohorts are not pooled without compatible windows and evidence of disjoint cohorts; current results report the aggregate as ambiguous/unavailable.
- Additional constraints are typed. Minimum outcome gates can be evaluated only when a reliable count exists. Booking/block gates require a plan and remain unresolved in this non-optimizer stage. At Task 04, the generic metric evaluator did not map the two live-mode zero-misroute rules; Task 05.1 maps them only to the exact matching same-delivery report when the request explicitly requires that check.
- `PYTHONPATH=code python3 code/metric_main.py` writes internal JSONL and Markdown readiness files. Current corpus checkpoint: 1/500 ready, 30 pending evidence, 52 missing economic inputs, 417 ambiguous due evidence/cohort issues; the single ready case is case_433. No final CSV was generated.

## Candidate generation and allocation (Task 05)

- Candidate generation enumerates request-linked scope × campaign-ad combinations and retains ineligible, unsupported, and evidence-incomplete combinations with reason codes. A funded candidate requires an eligible scope and one cutoff-visible historical delivery for that exact ad/scope, confirmed outcome evidence, passing secondary evidence, applicable caps, capacity, and candidate-level business gates.
- `code/campaign_ledger/candidate_engine.py` contains typed candidates, optimizer decisions, and typed audit results. `code/candidate_main.py` generates `internal-artifacts/readiness_diagnostic.md` and `candidate_coverage.md` without creating the competition output file.
- The 417 request-level ambiguous assessments are all unsafe multi-delivery cohort pooling (408 also have ambiguous secondary pooling; 9 have pending secondary evidence). They are not source-instruction contradictions. Candidate-level single-delivery calculations reduce ambiguity when evidence and constraints support a specific ad/scope; no pooled result is promoted without disjointness proof.
- The 52 net-value requests decompose into 36 with a structured value but no incentive, 10 with explicit incentive and cutoff-selected per-ad contribution terms, and six with request-level signed contributions but no incentive. The 10 complete per-ad economics cases can be evaluated by candidate; other cases remain blocked. Missing values are never interpreted as zero.
- Formulations: CPO selects the lowest confirmed historical cost/outcome candidate and forecasts linearly at its observed delivery rate; max outcomes selects the greatest projected qualifying count and labels it as a forecast; net value selects the highest positive net contribution per dollar using signed per-ad contribution, explicit incentive, and media spend. All use Decimal arithmetic and remain within request budget, scope/ad caps, and recorded outcome capacity.
- The deterministic optimizer selects one placement because cohort disjointness is not established. It supports complete blocks/no-partial, maximum bookings, minimum confirmed outcome gates, and positive-net-value gates. The explicit live-mode misroute rule maps only to a same-delivery, cutoff-valid `live_mode_misrouting_rate` report; other unsupported zero-tolerance rules remain pending. A missing selected secondary report prevents a passing audit.
- The auditor recomputes budget arithmetic, forecast arithmetic/objective, scope eligibility, ad/campaign compatibility, cutoff-selected delivery/outcome/secondary evidence, signed contribution source, effective cap, allocation restrictions, capacity, and unresolved gates. Audit states include pass/fail/ambiguous/pending/unavailable. Original Task 05 run: 252 full-budget, 145 partial, 103 blocked; 387 pass, 26 pending, 44 ambiguous, and 43 unavailable. Task 05.1 corrected measured-zero handling and the explicit live-mode metric mapping; see current results below.
- Original coverage snapshot: 7,803 candidates; 694 valid, 35 allocation-time, 98 ambiguous, 81 pending, 103 failed constraints, 96 missing economics, 3,701 without historical evidence, and 2,995 rejected ineligible scopes. These are candidate combinations, not case counts. Task 05.1 updates these statuses below.
- Original regression suite: 50 tests passed. Task 05.1 adds measured-zero, explicit zero-misroute mapping, and independent-candidate regressions. No Gemini calls or final `output.csv` generation.

## Allocation safety review (Task 05.1)

- The ten originally funded decisions with pending audit state all use selected secondary reports with numerator 0 and positive denominator. Their evidence status is `MEASURED_ZERO`, not pending; their null `settles_on` is not pending by itself. Corrected audit status is PASS for all ten; no alternate selection was needed.
- Source rows: case_170 `secondary-report_2110` 0/175; case_258 `_1618` 0/330; case_300 `_2197` 0/210; case_353 `_1714` 0/216; case_376 `_2242` 0/220; case_386 `_2435` 0/655; case_416 `_2447` 0/497; case_525 `_1299` 0/380; case_536 `_2326` 0/220; case_578 `_1348` 0/380. All satisfy `live_mode_misrouting_rate <= 2%` at their request cutoffs.
- The two zero-live-mode-misroute gates map to matching same-delivery records. Case_382 ad_107 has 0/376 live-mode misroutes and passes its separate 95/100 first-attempt floor; it is funded at $140 and audits PASS. Case_429 has zero misroutes for both ads, but first-attempt rates 93/100 and 92/100 fail its separate >=94% floor, so it remains unallocated.
- The typed mapping requires a `zero_tolerance` constraint whose source excerpt explicitly names live-mode misroutes and a cutoff-valid `live_mode_misrouting_rate` record. Other optional metrics are not promoted to mandatory constraints.
- Final 500-decision audit: 398 PASS, 14 pending, 44 ambiguous, 44 unavailable, 0 failed. Decision states separately: 253 allocated, 145 partial, 102 blocked; budgets conserve. All 398 funded decisions individually pass primary and secondary checks and the independent audit.
- The 14 pending decisions are blocked for missing effective scope/ad caps. The 44 ambiguous decisions are blocked for candidate evidence issues, primarily outcome-unit incompatibility. The 44 unavailable decisions comprise 43 net-value requests with incomplete economics and case_429 with no candidate meeting its secondary floor. Full per-case review: `internal-artifacts/allocation_safety_review.md`.
- Among 102 blocked cases, none has a feasible valid/allocation-time alternative. case_382 is the single recovered case through evidence mapping for its explicit zero-misroute rule. No previously funded allocation was rejected. Pending alternatives do not downgrade a separate selected, passing candidate.
- Regression suite: 54 tests passed. `code/safety_review_main.py`, `code/candidate_main.py`, compilation, and `git diff --check` passed. No Gemini calls and no `output.csv` generation.

## Unallocated recovery and audit coverage (Task 05.2)

- Re-ran all 500 requests and generated `internal-artifacts/allocation_safety_review.md`, including per-case diagnostics for all 102 unallocated requests, candidate statuses, constraint results, alternatives, and treatment.
- The 14 spending-cap cases have no ad-limit records for their eligible ad/scope pairs and no effective scope cap. Challenge instructions describe `ad_limits` as ad-specific spend/fulfillment limits and scopes as carrying eligibility/spend limits; they do not state that an absent row means unlimited. All 14 remain conservative holds; no future capacity was used.
- All 44 ambiguous cases remain held. Candidate-level records are individual delivery-specific and are not pooled; the current ambiguity is a contract/report counting-unit mismatch, with some additional repeated-cohort overlap. A bounded semantic-review queue with exact per-case questions and rough token estimates is in the internal report. No calls were made and no quota was queried; no model response is treated as evidence. No candidate alternative has a verified pass under the current contract mapping.
- The semantic queue estimate is 17,156 tokens for one bounded review per case (rough input estimate plus a 40-token response budget per case), not actual usage or a quota reading. Check active quota before any future API call.
- Of the 43 original net-value blockers, case_470 has complete explicit source economics: $5.85 and $7.10 per qualifying order for ad_101/ad_102, $0.60 per-order incentive, and an explicit whole-order/request calculation. Both candidate projections fail the positive-net-value gate, so it is now a verified no-spend decision. The other 42 remain missing one or more required economic inputs; request values without declared units and absent incentives remain unknown.
- case_429 is also a verified no-feasible-candidate decision: both eligible ads fail the explicit >=94% first-attempt floor. It has no allocation; budget remains unallocated.
- Added `DecisionStatus.VERIFIED_NO_FEASIBLE` and independent PASS for a complete evidenced candidate set that fails feasibility gates. This applies only to case_429 and case_470. Evidence-deficient cases remain pending, ambiguous, or unavailable; status totals are not padded.
- Final totals: 500 requests; 398 funded decisions audit PASS; 2 verified no-feasible decisions audit PASS; 14 pending holds; 44 ambiguous; 42 unavailable for missing net-value economics. Decision statuses: 253 allocated, 145 partial, 100 blocked, 2 verified no-feasible. Every budget conserves; all funded allocations remain individually audited.
- No Gemini request was made and active quota was not queried. The 44-case semantic queue is documented, but model use is deferred until quota and any required follow-up are deliberately established. No `output.csv` or push.
- Regression suite: 55 tests passed. See Task 05.2 commit for code and docs updates.

## Phase 1 Finalization (Stages 7 & 8 — Auditor, Serializer, Evaluation)

- Completed `code/campaign_ledger/submission.py` and `code/submission_main.py`:
  - Role-aware, deduplicated evidence provenance (`_collect_evidence_refs`) for all emitted candidates (funded and blocked), creative recommendations, and `rejected:` records.
  - Secondary metric percentage serialization (`actual_value * 100`, `unit: "percent"`) with accurate `confirmed`/`pending`/`ambiguous`/`unavailable` status and `meets_limit` semantics.
  - Primary metric semantics using `calculated_value` only (no raw `numerator` fallback) and real `unit`/`currency`.
  - Wired `experiment_integrity.jsonl` (via `creative_coverage.jsonl`) and `experiment_proposals.jsonl` into `comparisons_json` without fabricating causality or deducting test costs from rollout budgets.
  - Multi-dimensional evaluation (`evaluate_cases`) distinguishing `VALIDATED_FUNDED` (398), `VERIFIED_NO_FEASIBLE` (2), `SAFELY_BLOCKED_PENDING_EVIDENCE` (14), `SAFELY_BLOCKED_EVIDENCE_INCOMPLETE` (42), `REVIEW_REQUIRED` (44), and `INVALID` (0), plus a dedicated manual review queue (`evaluation/manual_review_queue.json`, `evaluation/manual_review_queue.md`).
  - Strict CSV/JSON validator (`validate_rows`, `validate_csv_file`) verifying 500 rows, UTF-8/LF, exact schema, and budget conservation.
- Regression suite: `code/tests/test_submission.py` added; full suite 113 tests pass.
- Stage 7/8 Final Integration complete: unified `code/main.py` and standalone `code/evaluation/main.py` implemented, tested (117/117 passing), and verified byte-for-byte identical across `PYTHONHASHSEED=1` and `PYTHONHASHSEED=77`.
- Gemini AI Integration complete: `gemini_client.py` (`google-genai` SDK), `semantic_analysis.py` (strict schema/provenance/financial-safety validation), `semantic_main.py`, `--enable-gemini` in `code/main.py`, `usage_report.json`/`usage_report.md`, and `ai_vs_deterministic.md`.
