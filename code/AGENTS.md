# CAMPAIGN LEDGER — Code Conventions

These implementation conventions supplement the organizer's root `AGENTS.md`.

- Keep Python modules focused on one responsibility and make data flow explicit.
- Preserve source identifiers and provenance when normalizing requests, database rows, reports, and creative assets.
- Treat dates, event definitions, measurement windows, and report settlement/publication fields as part of the evidence, not incidental metadata.
- Use typed data structures at module boundaries and pure functions for deterministic calculations where practical.
- Validate inputs and outputs explicitly; fail closed on unsupported or ambiguous spending decisions.
- Keep calculations independent of LLM text generation. Any model-assisted extraction must retain source text/reference, validation status, and deterministic fallback behavior.
- Do not log secrets or copy dataset media/database contents into logs. Summarize record counts and relevant IDs instead.
- Add regression coverage for each corrected business rule. Run targeted checks and relevant full regression checks before committing.
- Do not add dependencies without a concrete need; declare every runtime dependency and pin versions where reproducibility requires it.
- Keep submission packaging and evaluation output generation reproducible from documented commands.
