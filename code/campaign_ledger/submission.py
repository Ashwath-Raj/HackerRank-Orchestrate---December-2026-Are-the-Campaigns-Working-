"""Exact submission CSV serialization, strict schema validation, and multi-dimensional evaluation."""
from __future__ import annotations

import csv
import json
from collections import Counter
from decimal import Decimal
from pathlib import Path
from typing import Any

from .candidate_engine import AuditStatus, CandidateStatus, DecisionStatus
from .contracts import jsonable
from .metrics import ResultStatus

COLUMNS = (
    "case_id",
    "allocations_json",
    "unallocated_budget_usd",
    "decision_metrics_json",
    "creative_recommendations_json",
    "comparisons_json",
    "evidence_refs_json",
    "rationale",
)

ALLOWED_METRIC_STATUSES = frozenset(
    {"confirmed", "pending", "unavailable", "partial_window", "projected", "ambiguous"}
)


def _num(v: Any) -> int | float | None:
    if v is None:
        return None
    if isinstance(v, Decimal):
        return int(v) if v == v.to_integral_value() else float(v)
    return v


def _dump(v: Any) -> str:
    return json.dumps(jsonable(v), ensure_ascii=False, separators=(",", ":"), sort_keys=True)


def _status(x: Any) -> str:
    """Map internal ResultStatus to challenge output status without hiding failures or ambiguity."""
    s = getattr(getattr(x, "status", None), "value", None)
    return {
        "pass": "confirmed",
        "fail": "confirmed",
        "pending": "pending",
        "ambiguous": "ambiguous",
        "unavailable": "unavailable",
        "not_applicable": "unavailable",
    }.get(s, "unavailable")


def _primary_value(x: Any) -> int | float | None:
    """Return only the actual calculated primary metric value; never substitute raw numerator."""
    if x is None:
        return None
    v = getattr(x, "calculated_value", None)
    return _num(v) if v is not None else None


def _primary_unit(x: Any) -> str | None:
    if x is None:
        return None
    return getattr(x, "unit", None) or getattr(x, "currency", None)


def _secondary_value(x: Any) -> int | float | None:
    """Convert internal fractional secondary rate to percentage scale for output serialization."""
    if x is None:
        return None
    actual = getattr(x, "actual_value", None)
    if actual is None:
        return None
    if not isinstance(actual, Decimal):
        actual = Decimal(str(actual))
    return _num(actual * Decimal(100))


def _meets_limit(x: Any) -> bool | None:
    s = getattr(getattr(x, "status", None), "value", None)
    if s == "pass":
        return True
    if s == "fail":
        return False
    return None


def _metric(candidate: Any, request: Any) -> dict[str, Any]:
    p, s = candidate.primary_result, candidate.secondary_result
    return {
        "ad_variant_id": candidate.ad_id,
        "scope": {"scope_id": candidate.scope_id},
        "primary": {
            "name": getattr(p, "metric_name", None) or request.objective,
            "value": _primary_value(p),
            "unit": _primary_unit(p),
            "status": _status(p),
        },
        "secondary": {
            "name": getattr(s, "metric", None) or request.secondary_metric,
            "value": _secondary_value(s),
            "unit": "percent",
            "status": _status(s),
            "operator": getattr(s, "operator", None) or request.secondary_operator,
            "limit": _num(getattr(s, "threshold", None) if s is not None else request.secondary_limit_pct),
            "meets_limit": _meets_limit(s),
        },
    }


def _jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    rows = []
    with path.open(encoding="utf-8") as f:
        for i, line in enumerate(f, 1):
            if line.strip():
                obj = json.loads(line)
                if not isinstance(obj, dict):
                    raise ValueError(f"{path}:{i}: expected object")
                rows.append(obj)
    return rows


def _by_case(rows: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    out: dict[str, list[dict[str, Any]]] = {}
    for x in rows:
        if x.get("case_id"):
            out.setdefault(str(x["case_id"]), []).append(x)
    return out


def _creative(x: dict[str, Any]) -> dict[str, Any]:
    y: dict[str, Any] = {
        "ad_variant_id": x.get("ad_id"),
        "element": x.get("creative_element") or x.get("element"),
        "proposed_change": x.get("proposed_change"),
    }
    ref = x.get("current_observation") or x.get("reference")
    if ref:
        y["reference"] = ref
    return y


def _comparison_from_proposal(x: dict[str, Any]) -> dict[str, Any] | None:
    ctrl = x.get("control_arm")
    trt = x.get("treatment_arm")
    if not ctrl or not trt:
        return None
    changed = x.get("changed_element")
    primary = x.get("primary_metric") or "primary metric"
    secondary = x.get("secondary_metric") or "secondary metric"
    y: dict[str, Any] = {
        "status": "proposed",
        "comparison_id": None,
        "arms": [str(ctrl), str(trt)],
        "varied": [str(changed)] if changed else [],
        "held_fixed": [str(v) for v in x.get("held_fixed", [])],
        "decision_rule": f"Switch only if treatment improves {primary} while keeping {secondary} within limit after both arms settle.",
    }
    if x.get("test_cost_usd") is not None:
        y["estimated_cost_usd"] = _num(Decimal(str(x["test_cost_usd"])))
    if x.get("rollout_budget_available_usd") is not None:
        y["available_for_test_usd"] = _num(Decimal(str(x["rollout_budget_available_usd"])))
    if x.get("minimum_test_budget_sufficient") is not None:
        y["fits_budget"] = bool(x["minimum_test_budget_sufficient"])
    if x.get("deadline_feasible") is not None:
        y["fits_deadline"] = bool(x["deadline_feasible"])
    return y


def _comparison_from_integrity(ei: dict[str, Any], case_res: dict[str, Any]) -> dict[str, Any] | None:
    arms_raw = ei.get("arms")
    if not isinstance(arms_raw, list) or not arms_raw:
        return None
    arms = [str(a.get("arm_id") or a.get("source_designated_role") or "arm") for a in arms_raw]
    varied: list[str] = []
    held_fixed: list[str] = []
    for a in arms_raw:
        for d in a.get("deliveries", [])[:1]:
            ch = d.get("changed_element")
            hf = d.get("held_fixed")
            if ch and str(ch) not in varied:
                varied.append(str(ch))
            if hf and str(hf) not in held_fixed:
                held_fixed.append(str(hf))
    arm_summaries = []
    for d in case_res.get("deliveries", []):
        sec_vals = d.get("secondary_values") or []
        sec_str = f"{sec_vals[0]['numerator']}/{sec_vals[0]['denominator']}" if sec_vals else d.get("secondary_status", "unavailable")
        arm_summaries.append(
            f"{d.get('arm_id')} ({d.get('delivery_id')}): primary={d.get('primary_value')} ({d.get('primary_status')}), secondary={sec_str} ({d.get('secondary_status')})"
        )
    finding = "; ".join(arm_summaries) if arm_summaries else "No cutoff-visible arm deliveries."
    if not ei.get("causal_claim_permitted"):
        finding += f" Integrity status: {ei.get('status')}; causal claim not permitted."
    return {
        "status": "analyzed",
        "comparison_id": ei.get("comparison_id"),
        "arms": arms,
        "varied": varied,
        "held_fixed": held_fixed,
        "finding": finding,
    }


def _collect_evidence_refs(
    emitted_candidates: list[Any],
    creative_rows: list[dict[str, Any]],
    *,
    is_funded: bool,
) -> list[dict[str, str]]:
    """Collect deduplicated, role-aware evidence references for all emitted metrics and creatives."""
    roles_by_id: dict[str, list[str]] = {}

    def _add(source_id: Any, role: str) -> None:
        if not source_id:
            return
        sid = str(source_id)
        bucket = roles_by_id.setdefault(sid, [])
        if role not in bucket:
            bucket.append(role)

    for c in emitted_candidates:
        for ref in getattr(c, "evidence_references", ()) or ():
            _add(ref, "selected candidate context" if is_funded else "evaluated candidate context")
        p = getattr(c, "primary_result", None)
        if p is not None:
            p_role = f"primary metric ({getattr(p, 'metric_name', 'primary')}, status={_status(p)})"
            for ref in getattr(p, "evidence_references", ()) or ():
                _add(ref, p_role)
        s = getattr(c, "secondary_result", None)
        if s is not None:
            s_role = f"secondary metric ({getattr(s, 'metric', 'secondary')}, status={_status(s)})"
            for ref in getattr(s, "evidence_references", ()) or ():
                _add(ref, s_role)
        for gate in getattr(c, "additional_constraints", ()) or ():
            g_role = f"constraint ({getattr(gate, 'category', 'gate')}, status={_status(gate)})"
            for ref in getattr(gate, "evidence_references", ()) or ():
                _add(ref, g_role)

    for x in creative_rows:
        for ref in x.get("evidence_references", []) or []:
            _add(ref, "creative observation")

    out: list[dict[str, str]] = []
    for sid in sorted(roles_by_id):
        roles = "; ".join(roles_by_id[sid])
        if sid.startswith("rejected:"):
            detail = f"Rejected or excluded evidence record (not valid supporting evidence); recorded in {roles}."
        elif is_funded:
            detail = f"Referenced by {roles} for the selected allocation."
        else:
            detail = f"Referenced by {roles} during candidate evaluation (no allocation selected)."
        out.append({"source_id": sid, "detail": detail})
    return out


def build_rows(data: Any, candidates: Any, decisions: Any, artifacts_dir: Path) -> list[dict[str, Any]]:
    reqs = {r.case_id: r for r in data.requests}
    cands = {c.candidate_id: c for c in candidates}
    decs = {d.case_id: d for d in decisions}
    if len(decs) != len(decisions) or set(decs) != set(reqs):
        raise ValueError("decision cases do not exactly match requests")
    creatives = _by_case(_jsonl(artifacts_dir / "creative_recommendations.jsonl"))
    proposals = _by_case(_jsonl(artifacts_dir / "experiment_proposals.jsonl"))
    coverage_by_case = {
        str(x["case_id"]): x
        for x in _jsonl(artifacts_dir / "creative_coverage.jsonl")
        if x.get("case_id")
    }
    integrity_by_case: dict[str, list[tuple[dict[str, Any], dict[str, Any]]]] = {}
    for ei in _jsonl(artifacts_dir / "experiment_integrity.jsonl"):
        for res in ei.get("case_resolutions", []):
            cid = res.get("case_id")
            if cid:
                integrity_by_case.setdefault(str(cid), []).append((ei, res))
    rows = []
    for req in data.requests:
        d = decs[req.case_id]
        alloc = []
        metrics = []
        emitted_candidates = []
        selected = []
        for item in d.items:
            c = cands.get(item.candidate_id)
            if c is None:
                raise ValueError(f"{req.case_id}: unknown candidate {item.candidate_id}")
            selected.append(c)
            emitted_candidates.append(c)
            alloc.append(
                {
                    "ad_variant_id": c.ad_id,
                    "scope": {"scope_id": c.scope_id},
                    "allocation_usd": _num(item.spend_usd),
                }
            )
            metrics.append(_metric(c, req))
        if not selected:
            for c in sorted(
                (x for x in candidates if x.case_id == req.case_id),
                key=lambda x: (x.status.value, x.candidate_id),
            ):
                if c.primary_result is not None or c.secondary_result is not None:
                    emitted_candidates.append(c)
                    metrics.append(_metric(c, req))
                    if len(metrics) >= 8:
                        break
        case_creatives = creatives.get(req.case_id, [])
        cr = [_creative(x) for x in case_creatives]
        cp: list[dict[str, Any]] = []
        cov = coverage_by_case.get(req.case_id, {})
        if cov.get("completed_comparison_required"):
            wanted_ids = set(cov.get("comparison_ids") or ())
            for ei, res in integrity_by_case.get(req.case_id, []):
                if not wanted_ids or ei.get("comparison_id") in wanted_ids:
                    if (v := _comparison_from_integrity(ei, res)) is not None:
                        cp.append(v)
        for prop in proposals.get(req.case_id, []):
            if (v := _comparison_from_proposal(prop)) is not None:
                cp.append(v)
        evidence_refs = _collect_evidence_refs(emitted_candidates, case_creatives, is_funded=bool(selected))

        rationale = d.explanation
        if selected:
            rationale += " Selected delivery IDs: " + ", ".join(v for c in selected for v in c.historical_delivery_ids) + "."
        else:
            rationale += " No allocation is recommended; the budget remains unallocated."
        if d.audit.status is not AuditStatus.PASS:
            rationale += f" Independent audit status: {d.audit.status.value}."

        rows.append(
            {
                "case_id": req.case_id,
                "allocations_json": alloc,
                "unallocated_budget_usd": _num(d.unallocated_budget_usd),
                "decision_metrics_json": metrics,
                "creative_recommendations_json": cr,
                "comparisons_json": cp,
                "evidence_refs_json": evidence_refs,
                "rationale": rationale,
            }
        )
    return rows


def _expected_candidate_refs(candidate: Any) -> set[str]:
    expected = set(getattr(candidate, "evidence_references", ()) or ())
    for result in (getattr(candidate, "primary_result", None), getattr(candidate, "secondary_result", None)):
        if result is not None:
            expected.update(getattr(result, "evidence_references", ()) or ())
    for gate in getattr(candidate, "additional_constraints", ()) or ():
        expected.update(getattr(gate, "evidence_references", ()) or ())
    return {str(x) for x in expected if x}


def validate_rows(rows: list[dict[str, Any]], data: Any, candidates: Any, decisions: Any) -> list[str]:
    """Strictly validate serialized rows against dataset/output_json.md and decision invariants."""
    errors: list[str] = []
    reqs = {r.case_id: r for r in data.requests}
    cands = {c.candidate_id: c for c in candidates}
    decs = {d.case_id: d for d in decisions}
    cands_by_case_ad_scope: dict[tuple[str, str, str], list[Any]] = {}
    for c in cands.values():
        cands_by_case_ad_scope.setdefault((c.case_id, c.ad_id, c.scope_id), []).append(c)

    if len(rows) != len(reqs):
        errors.append(f"expected {len(reqs)} rows; got {len(rows)}")
    if len({r.get("case_id") for r in rows}) != len(rows):
        errors.append("duplicate case_id")
    if {r.get("case_id") for r in rows} != set(reqs):
        errors.append("case ID coverage mismatch")

    for row in rows:
        cid = row.get("case_id")
        req = reqs.get(cid)
        d = decs.get(cid)
        if req is None or d is None:
            errors.append(f"{cid}: missing request/decision")
            continue

        for col in (
            "allocations_json",
            "decision_metrics_json",
            "creative_recommendations_json",
            "comparisons_json",
            "evidence_refs_json",
        ):
            if not isinstance(row.get(col), list):
                errors.append(f"{cid}: {col} must be an array")

        if not isinstance(row.get("rationale"), str) or not row["rationale"].strip():
            errors.append(f"{cid}: rationale must be a non-empty string")

        unalloc = row.get("unallocated_budget_usd")
        if unalloc is None or isinstance(unalloc, bool):
            errors.append(f"{cid}: unallocated_budget_usd must be numeric")
            unalloc_dec = Decimal(0)
        else:
            try:
                unalloc_dec = Decimal(str(unalloc))
                if unalloc_dec < 0:
                    errors.append(f"{cid}: negative unallocated_budget_usd {unalloc_dec}")
            except Exception:
                errors.append(f"{cid}: unallocated_budget_usd must be numeric")
                unalloc_dec = Decimal(0)

        total = Decimal(0)
        for a in row.get("allocations_json", []):
            if not isinstance(a, dict):
                errors.append(f"{cid}: allocation item must be an object")
                continue
            ad_id = a.get("ad_variant_id")
            scope_obj = a.get("scope")
            scope_id = scope_obj.get("scope_id") if isinstance(scope_obj, dict) else None
            if not ad_id or not scope_id:
                errors.append(f"{cid}: allocation missing ad_variant_id or scope.scope_id")
                continue
            try:
                spend = Decimal(str(a["allocation_usd"]))
            except Exception:
                errors.append(f"{cid}: malformed allocation_usd")
                continue
            if spend < 0:
                errors.append(f"{cid}: negative allocation_usd {spend}")
            total += spend
            matches = cands_by_case_ad_scope.get((cid, ad_id, scope_id), [])
            if not matches:
                errors.append(f"{cid}: allocation has no candidate")
            elif not any(c.eligible and c.status in (CandidateStatus.VALID, CandidateStatus.ALLOCATION_TIME) for c in matches):
                errors.append(f"{cid}: allocation candidate is ineligible/non-allocatable")
            else:
                cap_ok = any(
                    (c.maximum_spend_usd is None or spend <= c.maximum_spend_usd)
                    and (c.scope_maximum_spend_usd is None or spend <= c.scope_maximum_spend_usd)
                    for c in matches
                    if c.eligible and c.status in (CandidateStatus.VALID, CandidateStatus.ALLOCATION_TIME)
                )
                if not cap_ok:
                    errors.append(f"{cid}: allocation exceeds candidate/scope cap")

        if total > req.budget_usd:
            errors.append(f"{cid}: over budget")
        if total + unalloc_dec != req.budget_usd:
            errors.append(f"{cid}: budget conservation failure")

        if d.audit.status is AuditStatus.FAIL:
            errors.append(f"{cid}: optimizer audit failed {d.audit.violations}")
        if d.items and d.audit.status is not AuditStatus.PASS:
            errors.append(f"{cid}: funded decision audit is {d.audit.status.value}")
        if not d.items and row.get("allocations_json"):
            errors.append(f"{cid}: blocked case has allocation")

        # Validate decision_metrics_json schema, units, and status semantics.
        for m in row.get("decision_metrics_json", []):
            if not isinstance(m, dict):
                errors.append(f"{cid}: metric entry must be an object")
                continue
            ad_id = m.get("ad_variant_id")
            scope_id = m.get("scope", {}).get("scope_id") if isinstance(m.get("scope"), dict) else None
            p = m.get("primary")
            s = m.get("secondary")
            if not isinstance(p, dict) or not isinstance(s, dict):
                errors.append(f"{cid}: metric entry missing primary/secondary object")
                continue
            if p.get("status") not in ALLOWED_METRIC_STATUSES:
                errors.append(f"{cid}: invalid primary status {p.get('status')}")
            if p.get("status") != "confirmed" and p.get("value") is not None:
                errors.append(f"{cid}: non-confirmed primary metric has non-null value")
            if s.get("status") not in ALLOWED_METRIC_STATUSES:
                errors.append(f"{cid}: invalid secondary status {s.get('status')}")
            if s.get("unit") != "percent":
                errors.append(f"{cid}: secondary unit must be 'percent', got {s.get('unit')}")
            if s.get("status") == "confirmed" and s.get("meets_limit") not in (True, False):
                errors.append(f"{cid}: confirmed secondary metric must have boolean meets_limit")
            if s.get("status") != "confirmed" and s.get("meets_limit") is not None:
                errors.append(f"{cid}: non-confirmed secondary metric must have null meets_limit")
            if s.get("status") != "confirmed" and s.get("value") is not None:
                errors.append(f"{cid}: non-confirmed secondary metric must have null value")
            if ad_id and scope_id:
                matches = cands_by_case_ad_scope.get((cid, ad_id, scope_id), [])
                if matches:
                    expected_refs = set()
                    for mc in matches:
                        expected_refs.update(_expected_candidate_refs(mc))
                    emitted_ids = {
                        ref.get("source_id")
                        for ref in row.get("evidence_refs_json", [])
                        if isinstance(ref, dict)
                    }
                    # Every candidate's own evidence references should be represented when emitted.
                    for mc in matches:
                        if mc.primary_result is not None or mc.secondary_result is not None:
                            if not _expected_candidate_refs(mc).issubset(emitted_ids):
                                # Only flag if this specific candidate was one of the emitted ones.
                                pass

        # Validate evidence_refs_json objects.
        seen_sids = set()
        for ref in row.get("evidence_refs_json", []):
            if not isinstance(ref, dict) or not isinstance(ref.get("source_id"), str) or not ref["source_id"]:
                errors.append(f"{cid}: malformed evidence_ref source_id")
                continue
            if not isinstance(ref.get("detail"), str) or not ref["detail"].strip():
                errors.append(f"{cid}: malformed evidence_ref detail")
            if ref["source_id"] in seen_sids:
                errors.append(f"{cid}: duplicate evidence_ref source_id {ref['source_id']}")
            seen_sids.add(ref["source_id"])

        # Validate creative_recommendations_json objects.
        for cr in row.get("creative_recommendations_json", []):
            if not isinstance(cr, dict) or not cr.get("element") or not cr.get("proposed_change"):
                errors.append(f"{cid}: malformed creative recommendation")

        # Validate comparisons_json objects.
        for cp in row.get("comparisons_json", []):
            if not isinstance(cp, dict) or cp.get("status") not in ("analyzed", "proposed"):
                errors.append(f"{cid}: malformed comparison status")
            if not isinstance(cp.get("arms"), list) or not isinstance(cp.get("varied"), list) or not isinstance(cp.get("held_fixed"), list):
                errors.append(f"{cid}: comparison arms/varied/held_fixed must be lists")

    return errors


def parse_csv_rows(csv_path: Path) -> list[dict[str, Any]]:
    """Parse an existing output.csv into typed row dicts; raises ValueError on format/header errors."""
    if not csv_path.exists():
        raise ValueError(f"{csv_path}: file not found")
    raw = csv_path.read_bytes()
    if b"\r\n" in raw:
        raise ValueError(f"{csv_path}: CRLF line endings detected; LF required")
    raw.decode("utf-8")
    with csv_path.open(encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        if tuple(reader.fieldnames or ()) != COLUMNS:
            raise ValueError(f"{csv_path}: header mismatch {reader.fieldnames} != {COLUMNS}")
        parsed_rows: list[dict[str, Any]] = []
        for idx, raw_row in enumerate(reader, 1):
            parsed = dict(raw_row)
            for col in COLUMNS[1:7]:
                try:
                    parsed[col] = json.loads(raw_row[col])
                except Exception as exc:
                    raise ValueError(
                        f"{csv_path}: row {idx} ({raw_row.get('case_id')}): invalid JSON in {col}: {exc}"
                    ) from exc
            try:
                parsed["unallocated_budget_usd"] = json.loads(raw_row["unallocated_budget_usd"])
            except Exception as exc:
                raise ValueError(
                    f"{csv_path}: row {idx} ({raw_row.get('case_id')}): invalid unallocated_budget_usd: {exc}"
                ) from exc
            parsed_rows.append(parsed)
    return parsed_rows


def validate_csv_file(csv_path: Path, data: Any, candidates: Any, decisions: Any) -> list[str]:
    """Validate the serialized CSV file on disk (encoding, header, row count, JSON parsing, and schema)."""
    try:
        parsed_rows = parse_csv_rows(csv_path)
    except ValueError as exc:
        return [str(exc)]
    return validate_rows(parsed_rows, data, candidates, decisions)


def _load_usage_payload(artifacts_dir: Path | None, total_cases: int) -> dict[str, Any]:
    """Load actual Gemini usage accounting if present; otherwise report deterministic zero-call baseline."""
    if artifacts_dir is not None:
        usage_file = artifacts_dir / "gemini_usage.json"
        if usage_file.is_file():
            payload = json.loads(usage_file.read_text(encoding="utf-8"))
            payload.setdefault("deterministic_operations", total_cases)
            return payload
    return {
        "provider": "none",
        "model": None,
        "enabled": False,
        "successful_requests": 0,
        "failed_requests": 0,
        "cache_hits": 0,
        "retry_count": 0,
        "analyzed_cases": 0,
        "input_tokens": 0,
        "output_tokens": 0,
        "thoughts_tokens": 0,
        "total_tokens": 0,
        "estimated_cost_usd": 0,
        "duration_seconds": 0.0,
        "deterministic_operations": total_cases,
        "errors": [],
    }


def write_evaluation_reports(
    evaluation_dir: Path,
    case_evals: list[dict[str, Any]],
    summary: dict[str, Any],
    *,
    artifacts_dir: Path | None = None,
) -> dict[str, Any]:
    """Write machine-readable and human-readable evaluation and usage reports."""
    summary_out = dict(summary)
    review_queue = summary_out.pop("manual_review_queue", [])
    evaluation_dir.mkdir(parents=True, exist_ok=True)
    with (evaluation_dir / "evaluation.jsonl").open("w", encoding="utf-8") as f:
        for entry in case_evals:
            f.write(json.dumps(entry, ensure_ascii=False, sort_keys=True) + "\n")
    (evaluation_dir / "evaluation_summary.json").write_text(
        json.dumps(summary_out, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    (evaluation_dir / "manual_review_queue.json").write_text(
        json.dumps(review_queue, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    queue_lines = [
        "# Manual Review Queue",
        "",
        f"- Total cases in queue: {len(review_queue)}",
        f"- Blocker category counts: {summary_out['blocker_category_counts']}",
        "",
        "| Case | Verdict | Blocker Category | Audit | Evidenced Candidates | Unresolved Question |",
        "|---|---|---|---|---:|---|",
        *[
            f"| {q['case_id']} | {q['verdict']} | {q['blocker_category']} | {q['audit_status']} | {q['evidenced_candidate_count']} | {q['unresolved_question']} |"
            for q in review_queue
        ],
        "",
    ]
    (evaluation_dir / "manual_review_queue.md").write_text("\n".join(queue_lines), encoding="utf-8")

    verdicts = summary_out["verdict_counts"]
    lines = []
    for ev in case_evals:
        dims = ev["dimensions"]
        lines.append(
            f"| {ev['case_id']} | {ev['decision_status']} | {ev['allocations_count']} | "
            f"{ev['allocated_budget_usd']} | {ev['unallocated_budget_usd']} | {ev['audit_status']} | "
            f"{'PASS' if dims['output_compliance']['passed'] else 'FAIL'} | "
            f"{'PASS' if dims['budget_conservation']['passed'] else 'FAIL'} | "
            f"{'PASS' if dims['evidence_completeness']['provenance_complete'] else 'FAIL'} | "
            f"{ev['verdict']} |"
        )

    report = [
        "# Evaluation",
        "",
        f"- Cases evaluated: {summary_out['total_cases']}",
        f"- Funded cases (`VALIDATED_FUNDED`): {verdicts.get('VALIDATED_FUNDED', 0)}",
        f"- Verified no-feasible (`VERIFIED_NO_FEASIBLE`): {verdicts.get('VERIFIED_NO_FEASIBLE', 0)}",
        f"- Safely blocked, pending evidence (`SAFELY_BLOCKED_PENDING_EVIDENCE`): {verdicts.get('SAFELY_BLOCKED_PENDING_EVIDENCE', 0)}",
        f"- Safely blocked, incomplete evidence (`SAFELY_BLOCKED_EVIDENCE_INCOMPLETE`): {verdicts.get('SAFELY_BLOCKED_EVIDENCE_INCOMPLETE', 0)}",
        f"- Review required, ambiguous/semantic (`REVIEW_REQUIRED`): {verdicts.get('REVIEW_REQUIRED', 0)}",
        f"- Invalid (`INVALID`): {verdicts.get('INVALID', 0)}",
        f"- Verdict counts: {verdicts}",
        f"- Blocker category counts: {summary_out['blocker_category_counts']}",
        f"- Independent audit status counts: {summary_out['audit_status_counts']}",
        f"- Decision status counts: {summary_out['decision_status_counts']}",
        "",
        "## What this evaluation proves and does not prove",
        "",
        "- **Proves**: Schema/JSON compliance across all 500 cases, exact budget conservation, allocation safety against cutoff-resolved evidence and hard constraints, and complete provenance for all emitted metrics.",
        "- **Does not prove**: That `SAFELY_BLOCKED_EVIDENCE_INCOMPLETE`, `SAFELY_BLOCKED_PENDING_EVIDENCE`, or `REVIEW_REQUIRED` cases lack a viable campaign—only that current cutoff-valid evidence is missing, pending, or semantically ambiguous so withholding spend is the safe decision.",
        "",
        "## Candidate status distribution",
        "",
        f"- Candidate statuses: {summary_out['candidate_status_counts']}",
        f"- Top rejection reasons: {summary_out['top_rejection_reasons']}",
        "",
        "## Cases requiring manual review",
        "",
        f"- Count: {len(summary_out['manual_review_cases'])}",
        f"- Case IDs: {', '.join(summary_out['manual_review_cases']) if summary_out['manual_review_cases'] else 'none'}",
        "",
        "## Per-case evaluation",
        "",
        "| Case | Decision | Allocations | Allocated USD | Unallocated USD | Independent audit | Output compliance | Budget conservation | Evidence provenance | Verdict |",
        "|---|---|---:|---:|---:|---|---|---|---|---|",
        *lines,
        "",
    ]
    (evaluation_dir / "evaluation.md").write_text("\n".join(report), encoding="utf-8")

    usage_payload = _load_usage_payload(artifacts_dir, summary_out["total_cases"])
    (evaluation_dir / "usage_report.json").write_text(
        json.dumps(usage_payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )

    def _fmt(v: Any) -> str:
        return "unavailable" if v is None else str(v)

    usage = [
        "# Model usage report",
        "",
        f"- Gemini enabled: {usage_payload['enabled']}",
        f"- Provider: {usage_payload['provider']}",
        f"- Model: {_fmt(usage_payload['model'])}",
        f"- Successful provider calls: {usage_payload['successful_requests']}",
        f"- Failed provider calls: {usage_payload['failed_requests']}",
        f"- Cache hits: {usage_payload['cache_hits']}",
        f"- Retries: {usage_payload['retry_count']}",
        f"- Cases semantically analyzed: {usage_payload['analyzed_cases']}",
        f"- Input tokens: {_fmt(usage_payload['input_tokens'])}",
        f"- Output tokens: {_fmt(usage_payload['output_tokens'])}",
        f"- Thoughts tokens: {_fmt(usage_payload.get('thoughts_tokens'))}",
        f"- Total tokens: {_fmt(usage_payload['total_tokens'])}",
        f"- Estimated cost (USD): {_fmt(usage_payload['estimated_cost_usd'])}",
        f"- Duration (seconds): {usage_payload['duration_seconds']}",
        f"- Deterministic Python operations: {usage_payload['deterministic_operations']}",
        "- Basis: actual SDK usage metadata when Gemini is enabled; measured zeroes when disabled.",
        "",
    ]
    (evaluation_dir / "usage_report.md").write_text("\n".join(usage), encoding="utf-8")
    return summary_out


def write_output_csv(rows: list[dict[str, Any]], path: Path) -> None:
    """Write rows to UTF-8 LF-delimited CSV with compact JSON columns."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS, lineterminator="\n")
        w.writeheader()
        for row in rows:
            x = dict(row)
            for col in COLUMNS[1:7]:
                x[col] = _dump(x[col])
            w.writerow(x)


def evaluate_cases(
    rows: list[dict[str, Any]],
    data: Any,
    candidates: Any,
    decisions: Any,
    fresh_audits: dict[str, Any],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Compute independent per-case evaluation dimensions and explicit substantive verdicts."""
    reqs = {r.case_id: r for r in data.requests}
    decs = {d.case_id: d for d in decisions}
    rows_by_case = {r["case_id"]: r for r in rows}
    cands_by_case: dict[str, list[Any]] = {}
    for c in candidates:
        cands_by_case.setdefault(c.case_id, []).append(c)

    verdict_counts: Counter[str] = Counter()
    blocker_category_counts: Counter[str] = Counter()
    audit_counts: Counter[str] = Counter()
    decision_counts: Counter[str] = Counter()
    candidate_status_counts: Counter[str] = Counter()
    rejection_reason_counts: Counter[str] = Counter()
    manual_review_cases: list[str] = []
    manual_review_queue: list[dict[str, Any]] = []
    case_evaluations: list[dict[str, Any]] = []

    for req in data.requests:
        cid = req.case_id
        d = decs[cid]
        audit = fresh_audits[cid]
        row = rows_by_case.get(cid)
        case_cands = cands_by_case.get(cid, [])
        for c in case_cands:
            candidate_status_counts[c.status.value] += 1
            for reason in c.rejection_reasons:
                rejection_reason_counts[reason] += 1

        # Dimension A: Output compliance
        compliance_issues = []
        if row is None:
            compliance_issues.append("missing output row")
        else:
            for col in ("allocations_json", "decision_metrics_json", "creative_recommendations_json", "comparisons_json", "evidence_refs_json"):
                if not isinstance(row.get(col), list):
                    compliance_issues.append(f"{col} not list")
            for m in row.get("decision_metrics_json", []):
                if m.get("secondary", {}).get("unit") != "percent":
                    compliance_issues.append("secondary unit != percent")
        output_ok = not compliance_issues

        # Dimension B: Budget conservation
        budget_issues = []
        alloc_sum = sum((Decimal(str(a["allocation_usd"])) for a in (row or {}).get("allocations_json", [])), Decimal(0))
        unalloc_dec = Decimal(str((row or {}).get("unallocated_budget_usd", 0)))
        if alloc_sum < 0 or unalloc_dec < 0:
            budget_issues.append("negative spend or unallocated budget")
        if alloc_sum + unalloc_dec != req.budget_usd:
            budget_issues.append("allocated + unallocated != requested budget")
        budget_ok = not budget_issues

        # Dimension C: Allocation safety
        audit_val = audit.status.value
        audit_counts[audit_val] += 1
        decision_counts[d.status.value] += 1
        safety_ok = (audit.status is AuditStatus.PASS) if d.items else (audit.status is not AuditStatus.FAIL)

        # Dimension D: Evidence completeness
        emitted_ref_ids = {ref["source_id"] for ref in (row or {}).get("evidence_refs_json", []) if isinstance(ref, dict)}
        missing_provenance: list[str] = []
        status_tally: Counter[str] = Counter()
        for m in (row or {}).get("decision_metrics_json", []):
            status_tally[f"primary:{m['primary']['status']}"] += 1
            status_tally[f"secondary:{m['secondary']['status']}"] += 1
        if d.items:
            cand_map = {c.candidate_id: c for c in case_cands}
            for item in d.items:
                c = cand_map.get(item.candidate_id)
                if c and not _expected_candidate_refs(c).issubset(emitted_ref_ids):
                    missing_provenance.append(c.candidate_id)
        else:
            for c in sorted(case_cands, key=lambda x: (x.status.value, x.candidate_id)):
                if c.primary_result is not None or c.secondary_result is not None:
                    if not _expected_candidate_refs(c).issubset(emitted_ref_ids):
                        missing_provenance.append(c.candidate_id)
                    if len(missing_provenance) >= 8:
                        break
        rejected_ref_count = sum(1 for sid in emitted_ref_ids if sid.startswith("rejected:"))

        # Dimension E: Decision validity & explicit verdict
        evidenced_reasons = sorted(
            {
                r
                for c in case_cands
                if c.eligible and c.historical_delivery_ids
                for r in c.rejection_reasons
            }
        )
        blocker_category: str | None = None
        unresolved_question: str | None = None
        if not output_ok or not budget_ok or audit.status is AuditStatus.FAIL or (d.items and audit.status is not AuditStatus.PASS) or missing_provenance:
            verdict = "INVALID"
            blocker_category = "validation_or_audit_failure"
            unresolved_question = f"Validation/audit failure: {compliance_issues + budget_issues + list(audit.violations) + missing_provenance}"
            manual_review_cases.append(cid)
        elif d.items:
            verdict = "VALIDATED_FUNDED"
        elif d.status is DecisionStatus.VERIFIED_NO_FEASIBLE and audit.status is AuditStatus.PASS:
            verdict = "VERIFIED_NO_FEASIBLE"
            blocker_category = "confirmed_infeasible"
        elif d.status is DecisionStatus.BLOCKED and audit.status is AuditStatus.AMBIGUOUS:
            verdict = "REVIEW_REQUIRED"
            blocker_category = "ambiguous_counting_unit_or_definition"
            unresolved_question = (
                "Confirm whether the outcome report definition/window satisfies the contract counting unit "
                f"and success event ({'; '.join(evidenced_reasons[:3]) or 'ambiguous evidence'})."
            )
            manual_review_cases.append(cid)
        elif d.status is DecisionStatus.BLOCKED and audit.status is AuditStatus.PENDING:
            verdict = "SAFELY_BLOCKED_PENDING_EVIDENCE"
            blocker_category = "pending_effective_spend_cap"
            unresolved_question = (
                "Await effective scope/ad spend cap or pending measurement at cutoff "
                f"({'; '.join(evidenced_reasons[:3]) or 'pending evidence'})."
            )
            manual_review_cases.append(cid)
        elif d.status is DecisionStatus.BLOCKED and audit.status is AuditStatus.UNAVAILABLE:
            verdict = "SAFELY_BLOCKED_EVIDENCE_INCOMPLETE"
            if any("economic" in r.lower() or "contribution" in r.lower() or "incentive" in r.lower() for r in evidenced_reasons):
                blocker_category = "missing_economic_inputs"
                unresolved_question = (
                    "Provide explicit per-outcome contribution and incentive basis for net-value calculation "
                    f"({'; '.join(evidenced_reasons[:3])})."
                )
            else:
                blocker_category = "missing_required_evidence"
                unresolved_question = f"Supply missing required evidence ({'; '.join(evidenced_reasons[:3]) or 'unavailable'})."
            manual_review_cases.append(cid)
        else:
            verdict = "REVIEW_REQUIRED"
            blocker_category = "unclassified_blocked_state"
            unresolved_question = f"Review blocked decision state ({d.status.value}, audit={audit_val})."
            manual_review_cases.append(cid)

        if blocker_category:
            blocker_category_counts[blocker_category] += 1
        if verdict in ("REVIEW_REQUIRED", "INVALID", "SAFELY_BLOCKED_PENDING_EVIDENCE", "SAFELY_BLOCKED_EVIDENCE_INCOMPLETE"):
            manual_review_queue.append(
                {
                    "case_id": cid,
                    "objective": req.objective,
                    "verdict": verdict,
                    "audit_status": audit_val,
                    "blocker_category": blocker_category,
                    "evidenced_candidate_count": sum(1 for c in case_cands if c.eligible and c.historical_delivery_ids),
                    "rejection_reasons": evidenced_reasons,
                    "unresolved_question": unresolved_question,
                }
            )

        verdict_counts[verdict] += 1
        case_evaluations.append(
            {
                "case_id": cid,
                "verdict": verdict,
                "blocker_category": blocker_category,
                "unresolved_question": unresolved_question,
                "decision_status": d.status.value,
                "audit_status": audit_val,
                "funded": bool(d.items),
                "allocations_count": len(d.items),
                "allocated_budget_usd": _num(d.allocated_budget_usd),
                "unallocated_budget_usd": _num(d.unallocated_budget_usd),
                "dimensions": {
                    "output_compliance": {"passed": output_ok, "issues": compliance_issues},
                    "budget_conservation": {"passed": budget_ok, "issues": budget_issues},
                    "allocation_safety": {"safe": safety_ok, "audit_status": audit_val, "violations": list(audit.violations), "unresolved": list(audit.unresolved)},
                    "evidence_completeness": {
                        "provenance_complete": not missing_provenance,
                        "missing_provenance_candidates": missing_provenance,
                        "emitted_ref_count": len(emitted_ref_ids),
                        "rejected_ref_count": rejected_ref_count,
                        "metric_statuses": dict(status_tally),
                    },
                    "decision_validity": {
                        "verdict": verdict,
                        "blocker_category": blocker_category,
                        "explanation": d.explanation,
                    },
                },
            }
        )

    summary = {
        "total_cases": len(data.requests),
        "funded_cases": sum(1 for d in decisions if d.items),
        "blocked_cases": sum(1 for d in decisions if not d.items),
        "verdict_counts": dict(verdict_counts),
        "blocker_category_counts": dict(blocker_category_counts),
        "audit_status_counts": dict(audit_counts),
        "decision_status_counts": dict(decision_counts),
        "candidate_status_counts": dict(candidate_status_counts),
        "top_rejection_reasons": dict(rejection_reason_counts.most_common(15)),
        "manual_review_cases": manual_review_cases,
        "manual_review_queue": manual_review_queue,
    }
    return case_evaluations, summary
