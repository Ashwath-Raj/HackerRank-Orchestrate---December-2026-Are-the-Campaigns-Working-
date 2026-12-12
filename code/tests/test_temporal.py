from __future__ import annotations

import unittest
from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from types import MappingProxyType

from campaign_ledger.domain import SourceProvenance
from campaign_ledger.ingestion import load_dataset
from campaign_ledger.temporal import (
    EvidenceStatus,
    resolve_ab_tests,
    resolve_ad_limit,
    resolve_delivery,
    resolve_outcome_report,
    resolve_secondary_report,
    resolve_video_segment_metrics,
)


ROOT = Path(__file__).resolve().parents[2]


class TemporalEvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.evidence = load_dataset(ROOT / "dataset").evidence

    @staticmethod
    def day(value: str) -> date:
        return date.fromisoformat(value)

    def test_delivery_visibility_uses_delivery_date_boundary(self) -> None:
        before = resolve_delivery(self.evidence.deliveries, "delivery_1003", self.day("2026-12-04"))
        on_date = resolve_delivery(self.evidence.deliveries, "delivery_1003", self.day("2026-12-05"))
        self.assertEqual(before.status, EvidenceStatus.UNAVAILABLE)
        self.assertEqual(on_date.status, EvidenceStatus.CONFIRMED)

    def test_outcome_publication_and_settlement_boundaries(self) -> None:
        event = "fulfilled_featured_multipack_order"
        pending = resolve_outcome_report(self.evidence.outcome_reports, "delivery_1003", event, self.day("2026-12-14"))
        final = resolve_outcome_report(self.evidence.outcome_reports, "delivery_1003", event, self.day("2026-12-16"))
        self.assertEqual(pending.status, EvidenceStatus.PENDING)
        self.assertIsNone(pending.records[0].count)
        self.assertIn("outcome-report_2066", {r.source_id for r in pending.rejected})
        self.assertEqual(final.status, EvidenceStatus.CONFIRMED)
        self.assertEqual(final.records[0].count, 22)
        settlement_day = resolve_outcome_report(
            self.evidence.outcome_reports, "delivery_1003", event, self.day("2026-12-15")
        )
        self.assertEqual(settlement_day.status, EvidenceStatus.PENDING)
        self.assertIsNone(settlement_day.records[0].count)

    def test_numeric_value_with_future_settlement_remains_pending(self) -> None:
        original = next(r for r in self.evidence.outcome_reports if r.report_id == "outcome-report_2197")
        unfinished = replace(original, settles_on=self.day("2026-01-28"))
        result = resolve_outcome_report(
            (unfinished,), "delivery_1061", original.event, self.day("2026-01-27")
        )
        self.assertEqual(result.status, EvidenceStatus.PENDING)
        self.assertEqual(result.records[0].count, 23)

    def test_null_outcome_without_pending_or_settlement_evidence_is_unavailable(self) -> None:
        original = next(r for r in self.evidence.outcome_reports if r.report_id == "outcome-report_2197")
        unknown = replace(original, count=None, settles_on=None, measurement_definition=None)
        result = resolve_outcome_report((unknown,), unknown.delivery_id, unknown.event, self.day("2026-01-27"))
        self.assertEqual(result.status, EvidenceStatus.UNAVAILABLE)

    def test_missing_settlement_date_does_not_make_signed_reconciliation_pending(self) -> None:
        result = resolve_outcome_report(
            self.evidence.outcome_reports, "delivery_1061", "confirmed_eligible_kit_request", self.day("2026-01-27")
        )
        self.assertEqual(result.status, EvidenceStatus.CONFIRMED)
        self.assertEqual(result.source_ids, ("outcome-report_2197",))
        self.assertIsNone(result.records[0].settles_on)

    def test_explicit_signed_replacement_beats_newer_operational_dashboard(self) -> None:
        result = resolve_outcome_report(
            self.evidence.outcome_reports, "delivery_1061", "confirmed_eligible_kit_request", self.day("2026-01-29")
        )
        self.assertEqual(result.status, EvidenceStatus.CONFIRMED)
        self.assertEqual(result.source_ids, ("outcome-report_2200",))
        self.assertEqual(result.records[0].count, 13)
        rejection_map = {r.source_id: r.reason for r in result.rejected}
        self.assertIn("superseded by explicit replacement", rejection_map["outcome-report_2197"])
        self.assertIn("operational rolling dashboard", rejection_map["outcome-report_5211"])

    def test_equal_authority_conflicting_outcome_reports_are_ambiguous(self) -> None:
        original = next(r for r in self.evidence.outcome_reports if r.report_id == "outcome-report_2197")
        conflicting = replace(
            original,
            report_id="outcome-report_conflict",
            count=24,
            provenance=SourceProvenance(
                "outcome_reports.sqlite", "outcome_reports", "outcome-report_conflict",
                MappingProxyType({**dict(original.provenance.original_row), "report_id": "outcome-report_conflict", "count": 24}),
            ),
        )
        result = resolve_outcome_report(
            (*self.evidence.outcome_reports, conflicting), "delivery_1061", "confirmed_eligible_kit_request", self.day("2026-01-26")
        )
        self.assertEqual(result.status, EvidenceStatus.AMBIGUOUS)
        self.assertEqual(result.source_ids, ())
        self.assertEqual(set(result.candidate_source_ids), {"outcome-report_2197", "outcome-report_conflict"})
        self.assertTrue(result.ambiguity)

    def test_secondary_pending_report_does_not_erase_valid_measurement(self) -> None:
        result = resolve_secondary_report(
            self.evidence.secondary_reports,
            "delivery_947",
            "correct_practice_org_share_of_workflow_starts",
            self.day("2026-11-14"),
        )
        self.assertEqual(result.status, EvidenceStatus.CONFIRMED)
        self.assertEqual(result.source_ids, ("secondary-report_2518",))
        self.assertIn("secondary-report_2517", {r.source_id for r in result.rejected})
        final = resolve_secondary_report(
            self.evidence.secondary_reports,
            "delivery_947",
            "correct_practice_org_share_of_workflow_starts",
            self.day("2026-11-18"),
        )
        self.assertEqual(final.source_ids, ("secondary-report_2519",))
        self.assertEqual((final.records[0].numerator, final.records[0].denominator), (85, 98))

    def test_secondary_measured_zero_is_distinct_from_pending(self) -> None:
        pending = resolve_secondary_report(
            self.evidence.secondary_reports, "delivery_04", "seven_day_uninstall_rate", self.day("2026-06-07")
        )
        zero = resolve_secondary_report(
            self.evidence.secondary_reports, "delivery_04", "seven_day_uninstall_rate", self.day("2026-06-08")
        )
        self.assertEqual(pending.status, EvidenceStatus.PENDING)
        self.assertIsNone(pending.records[0].numerator)
        self.assertEqual(zero.status, EvidenceStatus.MEASURED_ZERO)
        self.assertEqual((zero.records[0].numerator, zero.records[0].denominator), (0, 28))

    def test_missing_secondary_evidence_and_zero_denominator_are_unavailable(self) -> None:
        result = resolve_secondary_report(
            self.evidence.secondary_reports, "no-delivery", "no-metric", self.day("2026-12-31")
        )
        self.assertEqual(result.status, EvidenceStatus.UNAVAILABLE)
        source = next(r for r in self.evidence.secondary_reports if r.delivery_id == "delivery_04")
        invalid = replace(source, numerator=0, denominator=0, settles_on=None)
        result = resolve_secondary_report((invalid,), source.delivery_id, source.metric, self.day("2026-12-31"))
        self.assertEqual(result.status, EvidenceStatus.UNAVAILABLE)
        unknown = replace(source, numerator=None, denominator=28, settles_on=None)
        result = resolve_secondary_report((unknown,), source.delivery_id, source.metric, self.day("2026-12-31"))
        self.assertEqual(result.status, EvidenceStatus.UNAVAILABLE)

    def test_ad_limit_requires_reported_and_effective_capacity(self) -> None:
        before_release = resolve_ad_limit(
            self.evidence.ad_limits, "scope_1017", "ad_50", self.day("2026-12-17")
        )
        self.assertEqual(before_release.status, EvidenceStatus.CONFIRMED)
        self.assertEqual(before_release.source_ids, ("ad-limit_429",))
        self.assertEqual(before_release.records[0].max_spend_usd, 0)
        self.assertIn("ad-limit_430", {r.source_id for r in before_release.rejected})
        after_release = resolve_ad_limit(
            self.evidence.ad_limits, "scope_1017", "ad_50", self.day("2026-12-21")
        )
        self.assertEqual(after_release.source_ids, ("ad-limit_430",))
        self.assertEqual(after_release.effective_on, self.day("2026-12-21"))
        self.assertIn("Next release", after_release.records[0].reason)

    def test_reported_limit_after_cutoff_is_not_visible_even_if_effective(self) -> None:
        result = resolve_ad_limit(
            self.evidence.ad_limits, "scope_1017", "ad_50", self.day("2026-12-16"), self.day("2026-12-21")
        )
        self.assertEqual(result.source_ids, ("ad-limit_429",))
        self.assertIn("ad-limit_430", {r.source_id for r in result.rejected})

    def test_conflicting_limits_at_equal_precedence_are_ambiguous(self) -> None:
        original = next(r for r in self.evidence.ad_limits if r.limit_id == "ad-limit_428")
        conflicting = replace(
            original,
            limit_id="ad-limit_conflict",
            max_spend_usd=Decimal("126"),
            provenance=SourceProvenance(
                "ad_limits.sqlite", "ad_limits", "ad-limit_conflict",
                MappingProxyType({**dict(original.provenance.original_row), "limit_id": "ad-limit_conflict", "max_spend_usd": 126}),
            ),
        )
        result = resolve_ad_limit(
            (original, conflicting), original.scope_id, original.ad_id, self.day("2026-12-11")
        )
        self.assertEqual(result.status, EvidenceStatus.AMBIGUOUS)
        self.assertEqual(set(result.candidate_source_ids), {"ad-limit_428", "ad-limit_conflict"})

    def test_ab_and_video_evidence_obey_publication_cutoff_and_are_deterministic(self) -> None:
        ab = self.evidence.ab_tests[0]
        before = resolve_ab_tests(self.evidence.ab_tests, ab.comparison_id, ab.reported_on - timedelta(days=1))
        on_date = resolve_ab_tests(self.evidence.ab_tests, ab.comparison_id, ab.reported_on)
        self.assertEqual(before.status, EvidenceStatus.UNAVAILABLE)
        self.assertEqual(on_date.status, EvidenceStatus.CONFIRMED)
        self.assertEqual(resolve_ab_tests(self.evidence.ab_tests, ab.comparison_id, ab.reported_on).source_ids, on_date.source_ids)

        segment = self.evidence.video_segment_metrics[0]
        before_segment = resolve_video_segment_metrics(
            self.evidence.video_segment_metrics, segment.delivery_id, segment.reported_on - timedelta(days=1)
        )
        on_segment_date = resolve_video_segment_metrics(self.evidence.video_segment_metrics, segment.delivery_id, segment.reported_on)
        self.assertEqual(before_segment.status, EvidenceStatus.UNAVAILABLE)
        self.assertEqual(on_segment_date.status, EvidenceStatus.CONFIRMED)
        self.assertTrue(on_segment_date.source_ids)

    def test_provenance_and_rejections_are_preserved(self) -> None:
        result = resolve_outcome_report(
            self.evidence.outcome_reports, "delivery_1061", "confirmed_eligible_kit_request", self.day("2026-01-29")
        )
        self.assertEqual(result.records[0].provenance.source_id, "outcome-report_2200")
        self.assertEqual(result.records[0].provenance.original_row["count"], 13)
        self.assertEqual(result.cutoff, self.day("2026-01-29"))
        self.assertTrue(result.rejected)


if __name__ == "__main__":
    unittest.main()
