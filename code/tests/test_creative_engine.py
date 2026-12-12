import unittest
import tempfile
from pathlib import Path

from datetime import date
from decimal import Decimal
from campaign_ledger.creative_engine import (assess_comparison, calculate_test_cost,
    language_compatibility, test_deadline_feasible, validate_observation,
    validate_recommendation, CreativeObservation, CreativeRecommendation,
    RecommendationType)
from creative_main import jpeg_dimensions


class CreativeEngineTests(unittest.TestCase):
    def setUp(self):
        self.deliveries = {"d1": {"delivery_date": "2026-01-01"}, "d2": {"delivery_date": "2026-01-01"}}
        self.rows = [
            {"arm_id": "control", "delivery_id": "d1", "assignment_method": "randomized 1:1", "changed_element": "headline", "held_fixed": "audience, CTA, placement"},
            {"arm_id": "treatment", "delivery_id": "d2", "assignment_method": "randomized 1:1", "changed_element": "headline", "held_fixed": "audience, CTA, placement"},
        ]

    def test_randomized_two_arm_single_change_is_only_candidate(self):
        status, reasons = assess_comparison(self.rows, self.deliveries)
        self.assertEqual(status, "randomized_design_candidate")
        self.assertEqual(reasons, ())

    def test_missing_delivery_is_unresolved(self):
        status, reasons = assess_comparison(self.rows, {"d1": self.deliveries["d1"]})
        self.assertEqual(status, "descriptive_or_unresolved")
        self.assertTrue(any("missing" in x for x in reasons))

    def test_nonrandom_assignment_is_not_causal_candidate(self):
        rows = [dict(x, assignment_method="audience expansion") for x in self.rows]
        status, reasons = assess_comparison(rows, self.deliveries)
        self.assertEqual(status, "descriptive_or_unresolved")
        self.assertTrue(any("randomized" in x for x in reasons))

    def test_changed_element_must_be_consistent(self):
        rows = [self.rows[0], dict(self.rows[1], changed_element="image")]
        _, reasons = assess_comparison(rows, self.deliveries)
        self.assertTrue(any("changed-element" in x for x in reasons))

    def test_held_fixed_must_be_consistent(self):
        rows = [self.rows[0], dict(self.rows[1], held_fixed="audience")]
        _, reasons = assess_comparison(rows, self.deliveries)
        self.assertTrue(any("held-fixed" in x for x in reasons))

    def test_multiple_deliveries_per_arm_are_not_pooled(self):
        rows = self.rows + [dict(self.rows[0], delivery_id="d3")]
        _, reasons = assess_comparison(rows, {**self.deliveries, "d3": {}})
        self.assertTrue(any("multiple deliveries" in x for x in reasons))

    def test_missing_changed_element_is_not_supported(self):
        rows = [dict(self.rows[0], changed_element=""), self.rows[1]]
        _, reasons = assess_comparison(rows, self.deliveries)
        self.assertTrue(any("changed-element" in x for x in reasons))

    def test_language_check_needs_both_fields(self):
        self.assertEqual(language_compatibility("Hola", None), "unavailable")

    def test_ascii_alone_does_not_prove_language_compatibility(self):
        self.assertEqual(language_compatibility("Shop the new plan", "English"), "review_required")

    def test_non_english_or_mixed_copy_requires_review(self):
        self.assertEqual(language_compatibility("¡Shop now!", "English"), "review_required")

    def test_unknown_audience_language_stays_unavailable(self):
        self.assertEqual(language_compatibility("Shop now", "unknown"), "unavailable")

    def test_incomplete_arm_count_stays_unresolved(self):
        _, reasons = assess_comparison([self.rows[0]], self.deliveries)
        self.assertTrue(any("exactly two arms" in x for x in reasons))

    def test_inconsistent_assignment_stays_unresolved(self):
        rows = [self.rows[0], dict(self.rows[1], assignment_method="automatic expansion")]
        _, reasons = assess_comparison(rows, self.deliveries)
        self.assertTrue(any("randomized" in x for x in reasons))

    def test_empty_comparison_is_unresolved(self):
        status, _ = assess_comparison([], {})
        self.assertEqual(status, "descriptive_or_unresolved")

    def test_nonempty_single_arm_is_unresolved(self):
        rows = [dict(self.rows[0], arm_id="control"), dict(self.rows[1], arm_id="control")]
        _, reasons = assess_comparison(rows, self.deliveries)
        self.assertTrue(any("exactly two arms" in x for x in reasons))

    def test_image_observation_needs_existing_media_and_provenance(self):
        problems=validate_observation(media_exists=True,directly_observed=True,provenance=["ads.sqlite:ad_1"])
        self.assertEqual(problems,())

    def test_missing_media_is_explicit(self):
        self.assertIn("media file is missing",validate_observation(media_exists=False,directly_observed=True,provenance=[]))

    def test_unsupported_direct_claim_lacks_provenance(self):
        self.assertIn("direct observation lacks provenance",validate_observation(media_exists=True,directly_observed=True,provenance=[]))

    def test_video_timestamp_must_be_inside_segment(self):
        self.assertEqual(validate_observation(media_exists=True,directly_observed=True,provenance=["segment"],timestamp_ms=1200,segment_start_ms=1000,segment_end_ms=1500),())

    def test_video_timestamp_outside_segment_fails(self):
        self.assertTrue(validate_observation(media_exists=True,directly_observed=True,provenance=["segment"],timestamp_ms=1500,segment_start_ms=1000,segment_end_ms=1500))

    def test_test_cost_sums_both_arms_and_fee(self):
        self.assertEqual(calculate_test_cost([Decimal("10"),Decimal("12")],[Decimal("5")]),Decimal("27"))

    def test_missing_test_cost_or_fee_stays_unknown(self):
        self.assertIsNone(calculate_test_cost([Decimal("10"),Decimal("12")]))

    def test_test_deadline_includes_delivery_and_reporting(self):
        self.assertTrue(test_deadline_feasible(date(2026,1,10),5,2,date(2026,1,1)))
        self.assertFalse(test_deadline_feasible(date(2026,1,10),7,3,date(2026,1,1)))

    def test_missing_delivery_or_reporting_time_is_unknown(self):
        self.assertIsNone(test_deadline_feasible(date(2026,1,10),None,2,date(2026,1,1)))

    def test_test_budget_is_separate_from_rollout_budget(self):
        rollout_unallocated=Decimal("40")
        test_cost=calculate_test_cost([Decimal("10"),Decimal("10")],[Decimal("4")])
        self.assertEqual(rollout_unallocated,Decimal("40"))
        self.assertEqual(test_cost,Decimal("24"))

    def test_missing_duration_never_claims_feasibility(self):
        self.assertIsNone(test_deadline_feasible(date(2026,1,10),None,None,date(2026,1,1)))

    def test_recommendation_requires_direct_observation_and_objective_refs(self):
        observation=CreativeObservation("case_1","ad_1","campaign_1","media/a.jpg","product","blue product on table","image region",None,True,"verified_visual_review",("ads.sqlite:ad_1",))
        recommendation=CreativeRecommendation("case_1","ad_1",RecommendationType.EDIT,"product color","blue product on table","retain blue background","test qualified purchases", "qualified_purchase", "return_rate", ("media/a.jpg",), ())
        self.assertEqual(validate_recommendation(recommendation,[observation]),())

    def test_recommendation_without_asset_evidence_is_rejected(self):
        recommendation=CreativeRecommendation("case_1","ad_1",RecommendationType.EDIT,"hook","unknown","change it","generic", "purchase", "return_rate", ("request only",), ())
        self.assertTrue(any("verified observation" in x for x in validate_recommendation(recommendation,[])))

    def test_missing_creative_evidence_stays_unavailable(self):
        recommendation=CreativeRecommendation("case_1","ad_1",RecommendationType.KEEP,"visual","","keep","reason", "purchase", "return_rate", (), ())
        problems=validate_recommendation(recommendation,[])
        self.assertTrue(any("evidence references" in x for x in problems))
        self.assertTrue(any("verified observation" in x for x in problems))

    def test_jpeg_dimensions_are_read_without_pixel_decode(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/"sample.jpg"
            path.write_bytes(bytes.fromhex("FFD8 FFC0 0008 08 0020 0030 03 FFD9"))
            self.assertEqual(jpeg_dimensions(path),(48,32))

    def test_non_jpeg_header_has_no_claimed_dimensions(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/"sample.jpg"
            path.write_bytes(b"not an image")
            self.assertIsNone(jpeg_dimensions(path))


if __name__ == "__main__":
    unittest.main()
