# No-Gemini Baseline vs Gemini-Assisted Mode Comparison

## Summary

| Dimension | Deterministic Baseline (No-Gemini) | Gemini-Assisted (`--enable-gemini --gemini-max-cases 5`) |
|---|---|---|
| Provider / Model | `none` / `null` | `google-genai` / `gemini-3.8-flash` |
| Cases semantically analyzed | 0 | 4 succeeded, 1 failed (`case_55`: `ServerError`) |
| Valid structured proposals | 0 | 4 (`case_76`, `case_77`, `case_121`, `case_126`) |
| Rejected / failed proposals | 0 | 1 (`case_55`: transient `ServerError`, failed closed) |
| API requests / cache hits / retries | 0 / 0 / 0 | 4 successful, 1 failed / 0 cache hits / 2 retries |
| Token usage (in / out / total) | 0 / 0 / 0 | 1,226 / 1,135 / 4,384 |
| Estimated cost (USD) | 0 | `unavailable` (no pricing schedule configured) |
| Funded allocations (`VALIDATED_FUNDED`) | 398 | 398 (unchanged) |
| Verified no-feasible (`VERIFIED_NO_FEASIBLE`) | 2 | 2 (unchanged) |
| Pending holds (`SAFELY_BLOCKED_PENDING_EVIDENCE`) | 14 | 14 (unchanged) |
| Ambiguous (`REVIEW_REQUIRED`) | 44 | 44 (unchanged) |
| Incomplete economics (`SAFELY_BLOCKED_EVIDENCE_INCOMPLETE`) | 42 | 42 (unchanged) |
| Invalid (`INVALID`) | 0 | 0 (unchanged) |

## Semantic Insights vs Deterministic Authority

- **What Gemini added**: For the 4 validated `REVIEW_REQUIRED` cases (`case_76`, `case_77`, `case_121`, `case_126`), `gemini-3.8-flash` produced structured summaries, missing-information checklists, uncertainty statements, and manual-review rationales citing only supplied `request:<case_id>` and `contract:<case_id>` identifiers.
- **Safety boundaries preserved**: Final allocations, `unallocated_budget_usd`, `decision_metrics_json`, `audit_status`, and `verdict` classifications did not change. The transient `ServerError` on `case_55` was recorded in `semantic_rejections.jsonl` without affecting deterministic evaluation or output validity.
