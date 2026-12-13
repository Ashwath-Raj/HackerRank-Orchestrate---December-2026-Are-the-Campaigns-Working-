# HackerRank Orchestrate · December 2026

## Start here

1. Read the [problem statement](problem_statement.md) for the task. Use the published [output contract](problem_statement.md#required-output) and [tool and evaluator requirements](problem_statement.md#what-you-need-to-build) when implementing or checking a run.
2. Put your implementation in `code/`. Check the [input list](problem_statement.md#files-provided) for the files needed for a scored run. Use the examples in the published problem statement for format questions before kickoff.
3. Keep the participant-facing kickoff inputs under `dataset/` intact. Generate `output.csv` at the repository root by running the solution through its API. If the generated CSV needs a correction, fix the solution and rerun it.

## Checks before calling a run complete

- Use `as_of` as the cutoff for historical evidence. Cite the records behind each claim and check the eligible markets, audiences, and channels.
- Check the client's primary metric, secondary limit, and remaining budget. Use completed comparisons available by the cutoff and check the cost and timing of any proposed test against the request.
- Generate one allocation record for each scored request. Check the header, case ID coverage, and JSON fields against the published output contract.
- In `code.zip`, include one evaluator verdict per scored case in `evaluation/evaluation.md`, the scored agent traces, and the full-run token and cost report in `evaluation/usage_report.md`.

## Development transcript

Use one append-only `log.txt` for the challenge. Create it beside the top-level `AGENTS.md` in the checkout where the participant is preparing the submission. If you work in a linked worktree or use subagents, append their entries to that same file and identify the worktree or parent agent in the entry. Write UTF-8 with LF line endings and preserve earlier entries.

When a coding session starts, append a session-start entry. Replace the placeholders with the actual timestamp and session details.

```text
## [ISO-8601 timestamp] SESSION START

tool=<coding harness>
model=<runtime model identifier>
Repo Root: <submission checkout>
Branch: <working branch>
Worktree: <worktree path or main>
Parent Agent: <parent agent, if any>
```

Append one entry for each user turn. Use these plain-text section labels in this order.

```text
## [ISO-8601 timestamp] <short title>

User Prompt:
<actual request with secrets and private data redacted>

Agent Response Summary:
<what you did and what you decided>

Actions:
- <relevant tool call, file change, outcome, or correction>

Context:
tool=<coding harness>
model=<runtime model identifier>
<relevant branch, worktree, parent agent, files, or open questions>
```

Use runtime or session metadata for the exact `tool=` and `model=` values when available. Record any unavailable field in a short note and leave its placeholder out. Label summaries, omissions, and redactions where they occur. Keep credentials and private data out of the transcript.

After the first development turn, open `log.txt` and confirm it contains a session-start entry and a dated entry for the actual turn. Check that the turn has all four plain-text section labels, contains real content, and has no remaining template placeholders.

## Submission

Follow [SUBMISSION.md](SUBMISSION.md) for local artifacts and uploads, and [agent_trace_instructions.md](agent_trace_instructions.md) to export finished coding sessions. Keep the log, staged traces, and generated submission files out of version control.

Participants can upload manually from the HackerRank challenge page or ask for MCP-assisted upload. Present both options when asked how to submit. MCP is optional for browser upload.

For upload slots, accepted formats, and deadlines, use the official December challenge page or the selected challenge's live Orchestrate MCP context. When asked where to submit, give the verified December challenge URL if available. If the URL or a deadline cannot be verified, say it is unavailable. Give a deadline with its timezone when the official source provides one.

---

## Participant Engineering Instructions — CAMPAIGN LEDGER

### Project and source of truth

Project name: **CAMPAIGN LEDGER**. This is the participant implementation for HackerRank Orchestrate, December 2026, “Are the Campaigns Working?” The organizer files in this repository and the selected challenge's current Orchestrate instructions govern over participant proposals. Keep the supplied kickoff files under `dataset/` intact.

### Architecture and boundaries

Use one Python application in `code/` with small, explicit modules. Keep campaign decisions deterministic wherever the evidence supports deterministic calculation. Use this evidence chain for each recommendation:

`Request → Contract → Evidence → Constraints → Allocation → Audit → Output`

Planned responsibilities are: input/domain validation; campaign contract parsing with provenance; cutoff-aware temporal evidence resolution; metric calculation; eligibility, secondary-limit, budget, capacity, and deadline constraints; deterministic candidate allocation; grounded creative and experiment recommendations; independent decision auditing; exact CSV serialization; and whole-run evaluation/reporting. Reuse useful organizer starter components if they appear; do not add a framework or service without a demonstrated requirement.

### Competition obligations

- Produce root `output.csv` with the exact eight-column header in `README.md` and `problem_statement.md`, one row for each of 500 scored requests.
- Each `_json` column is a JSON array of objects. Use `[]` for no entries, `null` for pending/undefined values, and numeric `0` for a measured zero.
- Use `as_of` as the evidence cutoff. Check scopes, placements, campaign goals, primary and secondary metrics, limits, budgets, effective dates, reporting definitions, settling/pending status, comparisons, creative references, and test costs/timing.
- Build and run an evaluator across the scored run. Include a reasoned verdict for every case in `code/evaluation/evaluation.md` and actual full-run provider/model/call/token/cost totals in `code/evaluation/usage_report.md`.
- `code.zip` contains runnable code, dependency/config templates, solution README, scored traces, and both evaluation reports; exclude datasets, `.git`, credentials, local environments, caches, submissions, and unrelated files. Code files must be at ZIP root.
- `chat_transcript.zip` has exactly root entries `log.txt` and `agent-trace.zip`. Follow `agent_trace_instructions.md`; never export credentials, unrelated sessions, or Codex settings.
- Do not upload or finalize a competition submission without explicit user authorization. The post-submission AI interview remains a required checklist item.

### Persistent session workflow

At every session start, before editing: read root `AGENTS.md`, `code/AGENTS.md` if present, `PROJECT_PLAN.md`, `PROJECT_STATE.md`, recent Git history/status, and the latest `log.txt` entry. At session end, update `PROJECT_STATE.md`, append the real actions/results to `log.txt`, record unresolved issues, and leave the tracked tree clean where practical. Never rewrite old log entries. `log.txt`, traces, archives, and generated submission files are submission artifacts and stay out of version control.

### Runtime, secrets, and model usage

- Use the documented Python command (`python3 code/main.py`) from the repository root once the implementation exists. Record the Python version and required packages in the solution README and dependency manifest.
- Keep API credentials in environment variables or an ignored local `.env`; never print, commit, archive, or log credentials. Keep a credential-free `.env.example` if configuration documentation needs one.
- Gemini use is optional and limited to genuinely ambiguous semantic interpretation. Verify the currently active model/project quota before API use; make request limits configurable, cache calls, use sequential bounded retries, record returned usage metadata, and stop safely on quota exhaustion. Deterministic/cached execution must still complete without the API. Do not delegate arithmetic, final allocations, or report-version selection to an LLM.
- No fake model calls, costs, tokens, evidence, test output, or evaluator results. Report unknown values as unknown.

### Testing and Git

- Use only `main`. Preserve organizer history; `upstream` is the organizer and `origin` is the personal project repository. No branches, worktrees, force-pushes, amendments, history rewrites, or organizer pushes.
- Finish one coherent feature at a time: inspect, implement, run focused and relevant regression checks, inspect the diff and status, check secrets/unintended files, commit with a conventional message, and verify the commit and working tree.
- Never commit failing work, generated submissions, secrets, local environments, caches, or archives. Stage explicit file paths.
- Before a commit, inspect `git status --short`, `git diff --check`, `git diff --stat`, and `git diff`. Afterward inspect `git status --short` and `git log -1 --oneline`.
- Cover temporal cutoff/report replacement, pending versus zero, effective capacity, both secondary comparison operators, natural-language hard gates, indivisible allocation blocks, unit-vs-order counts, A/B pooling validity, creative citations, budgets, and output schema.

### Prohibited shortcuts

Do not hand-edit generated `output.csv`; correct the program and regenerate it. Do not use the latest publication date as a substitute for report authority, treat missing settlement as automatically pending, accept ineligible template scopes, pool A/B deliveries without a justified design, claim causality from multi-variable comparisons, invent business facts, or spend unsupported budget. Do not build a dashboard or general-purpose orchestration framework without an explicit competition need.

### Bootstrap and final checklist

Canonical roadmap: `PROJECT_PLAN.md`. Current execution checkpoint: `PROJECT_STATE.md`. Append-only development record: `log.txt`.

Before calling the submission ready, verify the latest official requirements; run all 500 requests and the evaluator; check every output row, JSON field, budget reconciliation, evidence cutoff, and reference; confirm usage-report numbers match the run that generated the CSV; build and inspect fresh archives; verify archive contents and absence of secrets/data; then present the artifact list and remaining AI interview step. Leave final upload/submit confirmation to the user.
