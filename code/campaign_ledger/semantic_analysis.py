"""Structured Gemini semantic reasoning with strict provenance and safety validation."""
from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .gemini_client import GeminiClient, GeminiError, UsageTracker

ALLOWED_CATEGORIES = frozenset(
    {
        "creative_semantic_analysis",
        "ambiguous_campaign_interpretation",
        "evidence_synthesis",
    }
)

FORBIDDEN_FINANCIAL_KEYS = frozenset(
    {
        "allocation_usd",
        "allocated_budget_usd",
        "unallocated_budget_usd",
        "spend_cap_usd",
        "maximum_spend_usd",
        "net_value_usd",
        "roi",
        "override_verdict",
        "override_audit",
        "authorized_spend",
        "fund_campaign",
    }
)

PROMPT_VERSION = "semantic-v1"

SEMANTIC_RESPONSE_SCHEMA: dict[str, Any] = {
    "type": "OBJECT",
    "properties": {
        "case_id": {"type": "STRING"},
        "analysis_category": {"type": "STRING", "enum": sorted(ALLOWED_CATEGORIES)},
        "structured_conclusion": {
            "type": "OBJECT",
            "properties": {
                "summary": {"type": "STRING"},
                "key_points": {"type": "ARRAY", "items": {"type": "STRING"}},
                "missing_information": {"type": "ARRAY", "items": {"type": "STRING"}},
                "suggested_manual_review_rationale": {"type": "STRING"},
            },
            "required": ["summary", "key_points", "missing_information"],
        },
        "evidence_ids": {"type": "ARRAY", "items": {"type": "STRING"}},
        "reasoning_summary": {"type": "STRING"},
        "uncertainty": {"type": "STRING"},
        "confidence": {"type": "NUMBER"},
    },
    "required": [
        "case_id",
        "analysis_category",
        "structured_conclusion",
        "evidence_ids",
        "reasoning_summary",
        "uncertainty",
        "confidence",
    ],
}


class SemanticValidationError(ValueError):
    """Raised when a model proposal violates schema, provenance, or safety rules."""


@dataclass(frozen=True, slots=True)
class SemanticProposal:
    case_id: str
    analysis_category: str
    structured_conclusion: dict[str, Any]
    evidence_ids: tuple[str, ...]
    reasoning_summary: str
    uncertainty: str
    confidence: float
    model_id: str
    execution_id: str
    cached: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "case_id": self.case_id,
            "analysis_category": self.analysis_category,
            "structured_conclusion": self.structured_conclusion,
            "evidence_ids": list(self.evidence_ids),
            "reasoning_summary": self.reasoning_summary,
            "uncertainty": self.uncertainty,
            "confidence": self.confidence,
            "model_id": self.model_id,
            "execution_id": self.execution_id,
            "cached": self.cached,
        }


def _has_forbidden_keys(obj: Any) -> str | None:
    if isinstance(obj, dict):
        for k, v in obj.items():
            if str(k).lower() in FORBIDDEN_FINANCIAL_KEYS:
                return str(k)
            nested = _has_forbidden_keys(v)
            if nested:
                return nested
    elif isinstance(obj, list):
        for item in obj:
            nested = _has_forbidden_keys(item)
            if nested:
                return nested
    return None


def validate_semantic_proposal(
    raw_text: str,
    *,
    expected_case_id: str,
    expected_category: str,
    allowed_evidence_ids: set[str],
    model_id: str,
    execution_id: str,
    cached: bool,
) -> SemanticProposal:
    """Validate structured Gemini JSON against schema, allowed evidence IDs, and safety boundaries."""
    try:
        payload = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise SemanticValidationError(f"invalid JSON: {exc}") from exc

    if not isinstance(payload, dict):
        raise SemanticValidationError("proposal must be a JSON object")

    required = {
        "case_id",
        "analysis_category",
        "structured_conclusion",
        "evidence_ids",
        "reasoning_summary",
        "uncertainty",
        "confidence",
    }
    forbidden_anywhere = _has_forbidden_keys(payload)
    if forbidden_anywhere:
        raise SemanticValidationError(f"forbidden financial/override field in response: {forbidden_anywhere}")

    extra = set(payload.keys()) - required
    if extra:
        raise SemanticValidationError(f"unexpected top-level fields: {sorted(extra)}")

    missing = required - set(payload.keys())
    if missing:
        raise SemanticValidationError(f"missing required fields: {sorted(missing)}")

    if payload["case_id"] != expected_case_id:
        raise SemanticValidationError(f"case_id mismatch: {payload['case_id']} != {expected_case_id}")
    if payload["analysis_category"] != expected_category or expected_category not in ALLOWED_CATEGORIES:
        raise SemanticValidationError(f"invalid analysis_category: {payload['analysis_category']}")

    conclusion = payload["structured_conclusion"]
    if not isinstance(conclusion, dict) or not isinstance(conclusion.get("summary"), str) or not conclusion["summary"].strip():
        raise SemanticValidationError("structured_conclusion must be an object with non-empty summary")
    forbidden = _has_forbidden_keys(conclusion)
    if forbidden:
        raise SemanticValidationError(f"forbidden financial/override field in conclusion: {forbidden}")

    ev_ids = payload["evidence_ids"]
    if not isinstance(ev_ids, list) or not ev_ids:
        raise SemanticValidationError("evidence_ids must be a non-empty list")
    cleaned_ids: list[str] = []
    for eid in ev_ids:
        if not isinstance(eid, str) or eid not in allowed_evidence_ids:
            raise SemanticValidationError(f"unknown or unsupported evidence_id: {eid!r}")
        if eid not in cleaned_ids:
            cleaned_ids.append(eid)

    for text_field in ("reasoning_summary", "uncertainty"):
        if not isinstance(payload[text_field], str) or not payload[text_field].strip():
            raise SemanticValidationError(f"{text_field} must be a non-empty string")

    conf = payload["confidence"]
    if isinstance(conf, bool) or not isinstance(conf, (int, float)) or not (0.0 <= float(conf) <= 1.0):
        raise SemanticValidationError(f"confidence must be between 0.0 and 1.0, got {conf!r}")

    return SemanticProposal(
        case_id=expected_case_id,
        analysis_category=expected_category,
        structured_conclusion=conclusion,
        evidence_ids=tuple(cleaned_ids),
        reasoning_summary=payload["reasoning_summary"].strip(),
        uncertainty=payload["uncertainty"].strip(),
        confidence=float(conf),
        model_id=model_id,
        execution_id=execution_id,
        cached=cached,
    )


def _jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def build_semantic_tasks(
    data: Any,
    artifacts_dir: Path,
    *,
    max_cases: int | None = None,
) -> list[dict[str, Any]]:
    """Select high-value, non-sensitive semantic tasks from already-extracted artifacts."""
    reqs = {r.case_id: r for r in data.requests}
    blocker_path = artifacts_dir / "blocker_analysis.json"
    creatives = _jsonl(artifacts_dir / "creative_recommendations.jsonl")
    creative_by_case: dict[str, list[dict[str, Any]]] = {}
    for cr in creatives:
        if cr.get("case_id"):
            creative_by_case.setdefault(str(cr["case_id"]), []).append(cr)

    coverage_by_case = {
        str(x["case_id"]): x
        for x in _jsonl(artifacts_dir / "creative_coverage.jsonl")
        if x.get("case_id")
    }

    tasks: list[dict[str, Any]] = []
    seen_pairs: set[tuple[str, str]] = set()

    # 1. Ambiguous campaign interpretation (REVIEW_REQUIRED cases from blocker_analysis.json).
    if blocker_path.exists():
        blocker = json.loads(blocker_path.read_text(encoding="utf-8"))
        for rec in blocker.get("unallocated_cases", []):
            if rec.get("classification") == "REVIEW_REQUIRED":
                cid = rec["case_id"]
                req = reqs.get(cid)
                if req is None:
                    continue
                allowed = {f"request:{cid}", f"contract:{cid}"}
                for r in rec.get("rejection_reasons", []):
                    if isinstance(r, str):
                        allowed.add(f"request:{cid}")
                cov = coverage_by_case.get(cid, {})
                media_paths = cov.get("media_paths")
                if isinstance(media_paths, list):
                    for mid in media_paths:
                        allowed.add(str(mid))
                comp_ids = cov.get("comparison_ids")
                if isinstance(comp_ids, list):
                    for comp_id in comp_ids:
                        allowed.add(str(comp_id))
                tasks.append(
                    {
                        "case_id": cid,
                        "analysis_category": "ambiguous_campaign_interpretation",
                        "allowed_evidence_ids": sorted(allowed),
                        "context": {
                            "case_id": cid,
                            "objective": req.objective,
                            "success_event": req.success_event,
                            "secondary_metric": req.secondary_metric,
                            "question": req.question,
                            "rejection_reasons": rec.get("rejection_reasons", []),
                            "root_cause": rec.get("root_cause"),
                        },
                    }
                )
                seen_pairs.add((cid, "ambiguous_campaign_interpretation"))

    # 2. Creative semantic analysis (cases with grounded creative recommendations).
    for cid, cr_list in sorted(creative_by_case.items()):
        req = reqs.get(cid)
        if req is None:
            continue
        allowed = {f"request:{cid}"}
        items = []
        for cr in cr_list:
            for ref in cr.get("evidence_references", []):
                if ref:
                    allowed.add(str(ref))
            items.append(
                {
                    "ad_id": cr.get("ad_id"),
                    "creative_element": cr.get("creative_element"),
                    "current_observation": cr.get("current_observation"),
                    "proposed_change": cr.get("proposed_change"),
                }
            )
        tasks.append(
            {
                "case_id": cid,
                "analysis_category": "creative_semantic_analysis",
                "allowed_evidence_ids": sorted(allowed),
                "context": {
                    "case_id": cid,
                    "objective": req.objective,
                    "secondary_metric": req.secondary_metric,
                    "creative_items": items,
                },
            }
        )
        seen_pairs.add((cid, "creative_semantic_analysis"))

    # 3. Evidence synthesis (cases with completed comparison ask + creative observations).
    for cid, cov in sorted(coverage_by_case.items()):
        if not cov.get("completed_comparison_required") or cid not in creative_by_case:
            continue
        if (cid, "evidence_synthesis") in seen_pairs:
            continue
        req = reqs.get(cid)
        if req is None:
            continue
        allowed = {f"request:{cid}"}
        for comp_id in cov.get("comparison_ids", []):
            allowed.add(str(comp_id))
        for cr in creative_by_case[cid]:
            for ref in cr.get("evidence_references", []):
                if ref:
                    allowed.add(str(ref))
        tasks.append(
            {
                "case_id": cid,
                "analysis_category": "evidence_synthesis",
                "allowed_evidence_ids": sorted(allowed),
                "context": {
                    "case_id": cid,
                    "objective": req.objective,
                    "comparison_ids": cov.get("comparison_ids", []),
                    "allocation_decision_status": cov.get("allocation_decision_status"),
                    "allocation_audit_status": cov.get("allocation_audit_status"),
                },
            }
        )

    if max_cases is not None:
        if max_cases < 0:
            raise ValueError("max_cases must be non-negative")
        if max_cases == 0:
            return []
        selected_case_ids: list[str] = []
        selected_set: set[str] = set()
        for task in tasks:
            cid = task["case_id"]
            if cid not in selected_set:
                if len(selected_case_ids) >= max_cases:
                    continue
                selected_case_ids.append(cid)
                selected_set.add(cid)
        return [task for task in tasks if task["case_id"] in selected_set]
    return tasks


def run_semantic_analysis(
    *,
    data: Any,
    artifacts_dir: Path,
    client: GeminiClient,
    max_cases: int | None = None,
    use_cache: bool = True,
) -> tuple[list[SemanticProposal], list[dict[str, Any]], UsageTracker]:
    """Execute bounded Gemini semantic reasoning and validate every response."""
    execution_id = f"exec_{uuid.uuid4().hex[:12]}"
    tracker = UsageTracker(
        provider="google-genai",
        model=client.model,
        enabled=True,
        deterministic_operations=len(data.requests),
    )
    tasks = build_semantic_tasks(data, artifacts_dir, max_cases=max_cases)
    proposals: list[SemanticProposal] = []
    rejections: list[dict[str, Any]] = []
    analyzed_case_ids: set[str] = set()

    for task in tasks:
        cid = task["case_id"]
        cat = task["analysis_category"]
        allowed = set(task["allowed_evidence_ids"])
        prompt = (
            "You are a marketing analytics semantic reviewer. Analyze ONLY the supplied JSON context. "
            "Do NOT invent metrics, spend caps, budgets, or override deterministic safety/audit verdicts. "
            "Every entry in evidence_ids MUST be copied verbatim from allowed_evidence_ids.\n"
            f"category={cat}\n"
            f"allowed_evidence_ids={json.dumps(task['allowed_evidence_ids'])}\n"
            f"context={json.dumps(task['context'], ensure_ascii=False, sort_keys=True)}"
        )
        try:
            call_res = client.generate_json(
                prompt=prompt,
                prompt_version=PROMPT_VERSION,
                response_schema=SEMANTIC_RESPONSE_SCHEMA,
                tracker=tracker,
                use_cache=use_cache,
            )
            analyzed_case_ids.add(cid)
            proposal = validate_semantic_proposal(
                call_res.text,
                expected_case_id=cid,
                expected_category=cat,
                allowed_evidence_ids=allowed,
                model_id=call_res.model,
                execution_id=execution_id,
                cached=call_res.cached,
            )
            proposals.append(proposal)
        except (GeminiError, SemanticValidationError) as exc:
            rejections.append(
                {
                    "case_id": cid,
                    "analysis_category": cat,
                    "error_type": type(exc).__name__,
                    "reason": str(exc),
                }
            )

    tracker.analyzed_cases = len(analyzed_case_ids)
    return proposals, rejections, tracker
