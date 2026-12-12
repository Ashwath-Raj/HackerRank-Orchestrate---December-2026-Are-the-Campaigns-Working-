from pathlib import Path
from types import SimpleNamespace
import unittest

from creative_main import VISUAL
from campaign_ledger.creative_recommendations import (
    _peer_brand,
    _peer_folder_matches,
    build_creative_recommendations,
    extract_creative_change,
    extract_experiment_change,
)


class CreativeRecommendationTests(unittest.TestCase):
    def setUp(self):
        self.request = SimpleNamespace(
            case_id="case_1", campaign_id="campaign_client",
            question="Design a test that compares a clearer opening. Propose a follow-up creative test.",
            success_event="qualified_order", secondary_metric="return_rate",
        )
        self.briefs = {
            "campaign_client": SimpleNamespace(path=Path("client.md")),
            "campaign_peer": SimpleNamespace(path=Path("peer-brand.md")),
        }
        self.ads = {
            "ad_1": {"ad_id": "ad_1", "campaign_id": "campaign_client", "media_path": "media/client/opening.mp4", "ad_copy": "Shop now", "cta": "Buy"},
            "ad_2": {"ad_id": "ad_2", "campaign_id": "campaign_peer", "media_path": "media/peer-brand/visual.jpg", "ad_copy": "Try it", "cta": "Learn"},
        }
        self.observations = [
            {"case_id": None, "ad_id": "ad_1", "campaign_id": "campaign_client", "media_path": "media/client/opening.mp4",
             "observation_type": "video_segment_visual", "detail": "A person demonstrates the product in the opening scene.",
             "source_location": "segment 0-2000 ms; sampled at 1000 ms", "timestamp_ms": 1000,
             "directly_observed": True, "verification_status": "timestamped_visual_sample", "provenance": ["video_segment_metrics.sqlite:delivery_1:0-2000"]},
            {"case_id": None, "ad_id": "ad_2", "campaign_id": "campaign_peer", "media_path": "media/peer-brand/visual.jpg",
             "observation_type": "visual_scene_and_product", "detail": "A product close-up beside a price card.",
             "source_location": "contact-sheet visual review", "timestamp_ms": None,
             "directly_observed": True, "verification_status": "verified_visual_review", "provenance": ["ads.sqlite:ads:ad_2"]},
        ]

    def test_explicit_test_becomes_source_linked_test_recommendation(self):
        experiment = {"case_id": "case_1", "changed_element": "opening", "comparison_question": "clearer opening",
                      "treatment_arm": "Current creative with clearer opening", "feasibility_status": "unresolved_missing_cost_sample_or_duration_evidence"}
        rows = build_creative_recommendations([self.request], self.briefs, self.ads, self.observations, [experiment])
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["recommendation_type"], "test")
        self.assertEqual(rows[0]["ad_id"], "ad_1")
        self.assertIn("media/client/opening.mp4", rows[0]["evidence_references"])
        self.assertIn("no historical performance lift", " ".join(rows[0]["limitations"]))

    def test_peer_brand_is_extracted_from_engagement_clause(self):
        q = "Can we use Anker soundcore to set an engagement target for the next creative test? Suggest one idea from the peer creative."
        self.assertEqual(_peer_brand(q), "Anker soundcore")
        self.assertTrue(_peer_folder_matches("anker-soundcore", "Anker soundcore"))
        self.assertFalse(_peer_folder_matches("target", "Anker soundcore"))

    def test_peer_inspiration_uses_exact_named_peer_asset(self):
        self.request.question = "Can we use Anker soundcore to set an engagement target? Suggest one idea from the peer creative."
        # Put Target first to catch substring false positives from the word "target".
        target = dict(self.observations[1], ad_id="ad_target", campaign_id="campaign_target", media_path="media/target/airpods.jpg", detail="Target holiday headphones product still.")
        anker = dict(self.observations[1], ad_id="ad_anker", campaign_id="campaign_peer", media_path="media/anker-soundcore/open-ear.jpg", detail="Open-ear earbuds worn by a runner outdoors.")
        rows = build_creative_recommendations([self.request], self.briefs, self.ads, [target, anker], [])
        self.assertEqual(len(rows), 1)
        self.assertIsNone(rows[0]["ad_id"])
        self.assertIn("media/anker-soundcore/open-ear.jpg", rows[0]["evidence_references"])
        self.assertNotIn("media/target/airpods.jpg", rows[0]["evidence_references"])
        self.assertIn("Anker soundcore", rows[0]["reason"])

    def test_geographic_suffix_is_removed_for_peer_folder_lookup(self):
        self.assertTrue(_peer_folder_matches("gong-cha", "Gong cha Vietnam"))

    def test_approval_keep_requires_cue_in_ad_or_visual(self):
        self.request.question = "Placement approval requires the shipped creative to use Shop now. Keep the cue visible."
        rows = build_creative_recommendations([self.request], self.briefs, self.ads, self.observations, [])
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["recommendation_type"], "keep")

    def test_no_recommendation_without_verified_observation(self):
        self.observations[0]["verification_status"] = "uninspected"
        experiment = {"case_id": "case_1", "changed_element": "opening", "comparison_question": "clearer opening",
                      "treatment_arm": "Current creative with clearer opening", "feasibility_status": "unresolved"}
        rows = build_creative_recommendations([self.request], self.briefs, self.ads, self.observations, [experiment])
        self.assertEqual(rows, [])

    def test_generic_visual_fallback_is_not_used(self):
        self.observations[0]["detail"] = "Visual review completed; no campaign-specific detail was retained in the structured review notes."
        experiment = {"case_id": "case_1", "changed_element": "opening", "comparison_question": "clearer opening",
                      "treatment_arm": "Current creative with clearer opening", "feasibility_status": "unresolved"}
        rows = build_creative_recommendations([self.request], self.briefs, self.ads, self.observations, [experiment])
        self.assertEqual(rows, [])

    def test_draft_question_is_converted_to_an_actionable_treatment(self):
        self.assertEqual(
            extract_creative_change("The draft creative question is ‘should the ad show a passing test result before the demo preview?’"),
            "Show a passing test result before the demo preview in the creative.",
        )
        self.assertEqual(
            extract_creative_change("The draft creative question is ‘could an isolated first-flavor shot improve qualified orders?’"),
            "Use an isolated first-flavor shot as the opening visual.",
        )

    def test_explicit_model_check_treatment_is_extracted(self):
        q = "IKEA wants a New York City test that surfaces the eligible dresser model check before people request a free kit."
        self.assertEqual(
            extract_creative_change(q),
            "Surface the eligible dresser model check before people request a free kit.",
        )

    def test_model_check_opening_shorthand_is_extracted(self):
        q = "Approve the next IKEA bookings in New York City and Chicago, then tell us whether the balance can buy the model-check opening test in New York City."
        self.assertEqual(
            extract_creative_change(q),
            "Open with the eligible dresser model check.",
        )

    def test_anker_visual_note_is_specific_for_peer_recommendations(self):
        detail = VISUAL["anker-soundcore"].casefold()
        self.assertIn("open-ear", detail)
        self.assertNotIn("no campaign-specific detail was retained", detail)

    def test_larger_product_crop_is_extracted_before_flight_context(self):
        q = "CHAGEE wants to know whether a larger product crop helps people place and collect an oolong tiramisu drink order. Design a test for the next pickup flight."
        self.assertEqual(extract_creative_change(q), "Use a larger product crop for the featured product.")

    def test_vague_administrative_fragments_are_rejected(self):
        self.assertIsNone(extract_creative_change("Design a test for the next pickup flight."))
        self.assertIsNone(extract_creative_change("Give a follow-up test for the eligible edit."))

    def test_concrete_cost_example_is_extracted(self):
        self.assertEqual(
            extract_creative_change("Design a comparison that tests whether a concrete cost-ownership example makes the offer clearer."),
            "Show a concrete cost-ownership example in the creative.",
        )


    def test_day1_corpus_treatments_are_extracted(self):
        cases = {
            "Recommend a text-only A/B test for the workspace prompt.": "Test a text-only workspace prompt against the current approved prompt.",
            "should the ZIP availability check appear before the basket example?": "Place the zip availability check before the basket example in the creative.",
            "would a more explicit model check avoid low-quality starts?": "Make the model check more explicit in the opening creative.",
            "can the first shot show the ear fit while holding the use case fixed?": "Show the ear fit in the first shot; keep the use case fixed.",
            "should the sizing guide show its audience more explicitly?": "Make the intended audience explicit in the sizing guide.",
            "would showing the correct parlour name first reduce location errors?": "Show the correct parlour name first in the creative.",
            "What A/B test would show whether leading with compatibility helps?": "Lead with compatibility in the creative treatment.",
            "would stating PIN-code eligibility reduce mismatched clicks?": "State pin-code eligibility clearly in the creative.",
            "should test mode be shown before the first payment interaction?": "Show test mode before the first payment interaction in the creative.",
            "should retailer availability appear before the festive montage?": "Place retailer availability before the festive montage in the creative.",
            "would showing the exact workflow earlier change qualified orders?": "Show the exact workflow earlier in the creative.",
            "a clearer booking cue": "Make the booking cue clearer before the booking action.",
            "when should the workflow check appear in the ad?": "Test the position of the workflow-check cue within the ad.",
        }
        for question, expected in cases.items():
            with self.subTest(question=question):
                self.assertEqual(extract_creative_change(question), expected)

    def test_day1_visual_notes_cover_all_generic_brand_assets(self):
        for brand in ("anker-soundcore", "best-buy", "dunkin", "ford-pro-uk", "gong-cha-vietnam", "google-pixel", "lindt", "square", "new-balance", "meesho"):
            with self.subTest(brand=brand):
                detail = VISUAL[brand].casefold()
                self.assertNotIn("no campaign-specific detail was retained", detail)
                self.assertGreaterEqual(len(detail.split()), 8)

    def test_day1_ambiguous_experiment_fragments_stay_suppressed(self):
        for question in (
            "Give a follow-up test for the eligible edit.",
            "Recommend a test that could qualify them earlier.",
            "Design a test for the next pickup flight.",
        ):
            with self.subTest(question=question):
                self.assertIsNone(extract_creative_change(question))

    def test_noncreative_experiment_variables_are_preserved_separately(self):
        q = "Inspect the served playback windows and the latest handoff. Propose a clean next test for the placement."
        self.assertEqual(extract_experiment_change(q, "placement"), "placement")
        self.assertIsNone(extract_creative_change(q))
        q2 = "Can the Postman team run a meaningful opening-copy test by the February 25 readout?"
        self.assertEqual(extract_experiment_change(q2, "opening-copy test"), "Test an alternate opening-copy treatment against the current approved copy.")

    def test_lovable_eligible_edit_resolves_to_single_field_copy_change(self):
        q = "The Northeast Lovable account must reserve one workspace creative. The edits came from the same master, so check the portion that actually ran and the current handoff. Explain what the readout supports and give a follow-up test for the eligible edit."
        expected = "Add the opening line: ‘Run the required workflow before publishing your first project.’ Keep CTA, media, audience, placement and offer fixed."
        self.assertEqual(extract_experiment_change(q, "eligible edit"), expected)
        self.assertIsNone(extract_creative_change(q))


if __name__ == "__main__":
    unittest.main()
