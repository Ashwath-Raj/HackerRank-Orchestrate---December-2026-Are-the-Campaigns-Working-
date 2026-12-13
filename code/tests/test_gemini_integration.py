"""Mocked tests for Gemini client, semantic validation, safety boundaries, and usage accounting."""
from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from campaign_ledger.gemini_client import (
    GeminiAuthError,
    GeminiClient,
    GeminiConfigurationError,
    GeminiRateLimitError,
    GeminiResponseError,
    GeminiTimeoutError,
    UsageTracker,
    resolve_gemini_config,
)
from campaign_ledger.semantic_analysis import (
    SemanticValidationError,
    build_semantic_tasks,
    run_semantic_analysis,
    validate_semantic_proposal,
)
from campaign_ledger.submission import write_evaluation_reports


class _FakeSDKModels:
    def __init__(self, handler):
        self._handler = handler
        self.calls = 0

    def generate_content(self, **kwargs):
        self.calls += 1
        return self._handler(self.calls, kwargs)


class _FakeSDKClient:
    def __init__(self, handler):
        self.models = _FakeSDKModels(handler)


class GeminiClientTests(unittest.TestCase):
    def test_missing_api_key_or_model_raises_config_error(self):
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(GeminiConfigurationError):
                resolve_gemini_config(None)
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(GeminiConfigurationError):
                GeminiClient(api_key="", model="m", cache_path=Path(td) / "c.sqlite")
            with self.assertRaises(GeminiConfigurationError):
                GeminiClient(api_key="k", model="", cache_path=Path(td) / "c.sqlite")

    def test_auth_rate_limit_timeout_and_malformed_errors(self):
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            # Auth error (no retry)
            sdk_auth = _FakeSDKClient(lambda _c, _k: (_ for _ in ()).throw(RuntimeError("403 API key not valid")))
            client = GeminiClient(api_key="k", model="m", cache_path=td_path / "a.sqlite", sdk_client=sdk_auth)
            tracker = UsageTracker(provider="google-genai", model="m", enabled=True)
            with self.assertRaises(GeminiAuthError):
                client.generate_json(prompt="p", prompt_version="v1", tracker=tracker)
            self.assertEqual(tracker.failed_requests, 1)
            self.assertEqual(sdk_auth.models.calls, 1)

            # Rate limit (retried max_retries=1)
            sdk_rate = _FakeSDKClient(lambda _c, _k: (_ for _ in ()).throw(RuntimeError("429 RESOURCE_EXHAUSTED")))
            client_r = GeminiClient(api_key="k", model="m", cache_path=td_path / "r.sqlite", max_retries=1, sdk_client=sdk_rate)
            tracker_r = UsageTracker(provider="google-genai", model="m", enabled=True)
            with self.assertRaises(GeminiRateLimitError):
                client_r.generate_json(prompt="p", prompt_version="v1", tracker=tracker_r)
            self.assertEqual(tracker_r.retry_count, 1)
            self.assertEqual(tracker_r.failed_requests, 1)
            self.assertEqual(sdk_rate.models.calls, 2)

            # Timeout
            sdk_to = _FakeSDKClient(lambda _c, _k: (_ for _ in ()).throw(TimeoutError("timed out")))
            client_t = GeminiClient(api_key="k", model="m", cache_path=td_path / "t.sqlite", max_retries=0, sdk_client=sdk_to)
            with self.assertRaises(GeminiTimeoutError):
                client_t.generate_json(prompt="p", prompt_version="v1")

            # Empty response
            sdk_empty = _FakeSDKClient(lambda _c, _k: SimpleNamespace(text="   ", usage_metadata=None))
            client_e = GeminiClient(api_key="k", model="m", cache_path=td_path / "e.sqlite", sdk_client=sdk_empty)
            with self.assertRaises(GeminiResponseError):
                client_e.generate_json(prompt="p", prompt_version="v1")

    def test_valid_response_token_extraction_and_cache_hit(self):
        with tempfile.TemporaryDirectory() as td:
            cache = Path(td) / "cache.sqlite"
            sdk = _FakeSDKClient(
                lambda _c, _k: SimpleNamespace(
                    text='{"ok": true}',
                    usage_metadata=SimpleNamespace(
                        prompt_token_count=4,
                        candidates_token_count=1,
                        thoughts_token_count=49,
                        total_token_count=54,
                    ),
                )
            )
            client = GeminiClient(api_key="k", model="gemini-test", cache_path=cache, sdk_client=sdk)
            tracker = UsageTracker(provider="google-genai", model="gemini-test", enabled=True)
            r1 = client.generate_json(prompt="hello", prompt_version="v1", tracker=tracker)
            r2 = client.generate_json(prompt="hello", prompt_version="v1", tracker=tracker)
            self.assertFalse(r1.cached)
            self.assertTrue(r2.cached)
            self.assertEqual(sdk.models.calls, 1)
            self.assertEqual(tracker.successful_requests, 1)
            self.assertEqual(tracker.cache_hits, 1)
            self.assertEqual(tracker.input_tokens, 4)
            self.assertEqual(tracker.output_tokens, 1)
            self.assertEqual(tracker.thoughts_tokens, 49)
            self.assertEqual(tracker.total_tokens, 54)
            self.assertEqual(r2.thoughts_tokens, 49)
            self.assertEqual(r2.total_tokens, 54)

            # Verify usage_report.json and usage_report.md represent thoughts_tokens accurately
            artifacts_dir = Path(td) / "artifacts"
            eval_dir = Path(td) / "eval"
            artifacts_dir.mkdir()
            (artifacts_dir / "gemini_usage.json").write_text(json.dumps(tracker.to_dict()), encoding="utf-8")
            write_evaluation_reports(
                eval_dir,
                [],
                {
                    "total_cases": 1,
                    "verdict_counts": {},
                    "blocker_category_counts": {},
                    "audit_status_counts": {},
                    "decision_status_counts": {},
                    "candidate_status_counts": {},
                    "top_rejection_reasons": {},
                    "manual_review_cases": [],
                },
                artifacts_dir=artifacts_dir,
            )
            usage_json = json.loads((eval_dir / "usage_report.json").read_text(encoding="utf-8"))
            self.assertEqual(usage_json["thoughts_tokens"], 49)
            self.assertEqual(usage_json["total_tokens"], 54)
            usage_md = (eval_dir / "usage_report.md").read_text(encoding="utf-8")
            self.assertIn("Thoughts tokens: 49", usage_md)
            self.assertIn("Total tokens: 54", usage_md)


class SemanticSafetyBoundaryTests(unittest.TestCase):
    def _valid_payload(self, **overrides):
        base = {
            "case_id": "case_55",
            "analysis_category": "ambiguous_campaign_interpretation",
            "structured_conclusion": {
                "summary": "Unit wording requires manual confirmation.",
                "key_points": ["Contract expects person; report mentions order."],
                "missing_information": ["Explicit deduplication rule"],
            },
            "evidence_ids": ["request:case_55"],
            "reasoning_summary": "Compared request unit with report wording.",
            "uncertainty": "Cannot verify unit equivalence without source confirmation.",
            "confidence": 0.72,
        }
        base.update(overrides)
        return json.dumps(base)

    def test_rejects_unknown_evidence_case_id_confidence_and_financial_override(self):
        allowed = {"request:case_55", "contract:case_55"}
        # Unknown evidence ID
        with self.assertRaises(SemanticValidationError):
            validate_semantic_proposal(
                self._valid_payload(evidence_ids=["fabricated:999"]),
                expected_case_id="case_55",
                expected_category="ambiguous_campaign_interpretation",
                allowed_evidence_ids=allowed,
                model_id="m",
                execution_id="e1",
                cached=False,
            )
        # Wrong case_id
        with self.assertRaises(SemanticValidationError):
            validate_semantic_proposal(
                self._valid_payload(case_id="case_999"),
                expected_case_id="case_55",
                expected_category="ambiguous_campaign_interpretation",
                allowed_evidence_ids=allowed,
                model_id="m",
                execution_id="e1",
                cached=False,
            )
        # Fabricated financial/override field
        with self.assertRaises(SemanticValidationError):
            validate_semantic_proposal(
                self._valid_payload(
                    structured_conclusion={
                        "summary": "Approve",
                        "key_points": [],
                        "missing_information": [],
                        "allocation_usd": 100,
                    }
                ),
                expected_case_id="case_55",
                expected_category="ambiguous_campaign_interpretation",
                allowed_evidence_ids=allowed,
                model_id="m",
                execution_id="e1",
                cached=False,
            )
        # Invalid confidence
        with self.assertRaises(SemanticValidationError):
            validate_semantic_proposal(
                self._valid_payload(confidence=1.5),
                expected_case_id="case_55",
                expected_category="ambiguous_campaign_interpretation",
                allowed_evidence_ids=allowed,
                model_id="m",
                execution_id="e1",
                cached=False,
            )
        # Top-level forbidden key (AUDIT-01)
        with self.assertRaises(SemanticValidationError):
            validate_semantic_proposal(
                self._valid_payload(allocation_usd=50),
                expected_case_id="case_55",
                expected_category="ambiguous_campaign_interpretation",
                allowed_evidence_ids=allowed,
                model_id="m",
                execution_id="e1",
                cached=False,
            )
        # Unexpected top-level extra field (AUDIT-01)
        with self.assertRaises(SemanticValidationError):
            validate_semantic_proposal(
                self._valid_payload(extra_field="unexpected"),
                expected_case_id="case_55",
                expected_category="ambiguous_campaign_interpretation",
                allowed_evidence_ids=allowed,
                model_id="m",
                execution_id="e1",
                cached=False,
            )
        # Nested forbidden key inside list (AUDIT-01)
        with self.assertRaises(SemanticValidationError):
            validate_semantic_proposal(
                self._valid_payload(
                    structured_conclusion={
                        "summary": "ok",
                        "key_points": [{"net_value_usd": 10}],
                        "missing_information": [],
                    }
                ),
                expected_case_id="case_55",
                expected_category="ambiguous_campaign_interpretation",
                allowed_evidence_ids=allowed,
                model_id="m",
                execution_id="e1",
                cached=False,
            )
        # Valid response with exact permitted keys
        ok = validate_semantic_proposal(
            self._valid_payload(),
            expected_case_id="case_55",
            expected_category="ambiguous_campaign_interpretation",
            allowed_evidence_ids=allowed,
            model_id="m",
            execution_id="e1",
            cached=False,
        )
        self.assertEqual(ok.case_id, "case_55")

    def test_max_cases_limits_unique_cases_preserving_all_categories(self):
        with tempfile.TemporaryDirectory() as td:
            artifacts = Path(td)
            (artifacts / "blocker_analysis.json").write_text(
                json.dumps(
                    {
                        "unallocated_cases": [
                            {"case_id": "case_a", "classification": "REVIEW_REQUIRED", "rejection_reasons": [], "root_cause": "amb"},
                            {"case_id": "case_b", "classification": "REVIEW_REQUIRED", "rejection_reasons": [], "root_cause": "amb"},
                        ]
                    }
                ),
                encoding="utf-8",
            )
            (artifacts / "creative_recommendations.jsonl").write_text(
                json.dumps({"case_id": "case_a", "ad_id": "ad_1", "evidence_references": ["media/x.jpg"]}) + "\n",
                encoding="utf-8",
            )
            (artifacts / "creative_coverage.jsonl").write_text(
                json.dumps({"case_id": "case_a", "completed_comparison_required": True, "comparison_ids": ["ab_1"]}) + "\n",
                encoding="utf-8",
            )
            data = SimpleNamespace(
                requests=(
                    SimpleNamespace(case_id="case_a", objective="cpo", success_event="ev", secondary_metric="sec", question="q"),
                    SimpleNamespace(case_id="case_b", objective="cpo", success_event="ev", secondary_metric="sec", question="q"),
                )
            )
            all_tasks = build_semantic_tasks(data, artifacts, max_cases=None)
            self.assertEqual(len(all_tasks), 4)
            # Limit 1 selects case_a and retains all 3 of its categories
            lim1 = build_semantic_tasks(data, artifacts, max_cases=1)
            self.assertEqual(len(lim1), 3)
            self.assertEqual({t["case_id"] for t in lim1}, {"case_a"})
            self.assertEqual(
                {t["analysis_category"] for t in lim1},
                {"ambiguous_campaign_interpretation", "creative_semantic_analysis", "evidence_synthesis"},
            )
            # Stable selection across repeated runs
            self.assertEqual(lim1, build_semantic_tasks(data, artifacts, max_cases=1))
            # Limit 0 returns empty
            self.assertEqual(build_semantic_tasks(data, artifacts, max_cases=0), [])
            # Negative limit raises ValueError
            with self.assertRaises(ValueError):
                build_semantic_tasks(data, artifacts, max_cases=-1)

    def test_mocked_semantic_pipeline_and_cache_determinism(self):
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            artifacts = td_path / "artifacts"
            artifacts.mkdir()
            (artifacts / "blocker_analysis.json").write_text(
                json.dumps(
                    {
                        "unallocated_cases": [
                            {
                                "case_id": "case_55",
                                "classification": "REVIEW_REQUIRED",
                                "rejection_reasons": ["Outcome report definition does not establish the contract counting unit"],
                                "root_cause": "Ambiguous counting unit",
                            }
                        ]
                    }
                ),
                encoding="utf-8",
            )
            data = SimpleNamespace(
                requests=(
                    SimpleNamespace(
                        case_id="case_55",
                        objective="cost_per_outcome",
                        success_event="confirmed_guide_download",
                        secondary_metric="failed_guide_delivery_rate",
                        question="Which ad should we fund?",
                    ),
                )
            )
            sdk = _FakeSDKClient(
                lambda _c, _k: SimpleNamespace(
                    text=self._valid_payload(),
                    usage_metadata=SimpleNamespace(prompt_token_count=50, candidates_token_count=20, total_token_count=70),
                )
            )
            client = GeminiClient(api_key="k", model="gemini-mock", cache_path=artifacts / "cache.sqlite", sdk_client=sdk)
            p1, r1, t1 = run_semantic_analysis(data=data, artifacts_dir=artifacts, client=client, max_cases=1)
            p2, r2, t2 = run_semantic_analysis(data=data, artifacts_dir=artifacts, client=client, max_cases=1)
            self.assertEqual(len(p1), 1)
            self.assertEqual(len(r1), 0)
            self.assertEqual(sdk.models.calls, 1)
            self.assertEqual(t1.successful_requests, 1)
            self.assertEqual(t2.cache_hits, 1)
            self.assertEqual(t2.successful_requests, 0)
            self.assertEqual([x.to_dict()["structured_conclusion"] for x in p1], [x.to_dict()["structured_conclusion"] for x in p2])


if __name__ == "__main__":
    unittest.main()
