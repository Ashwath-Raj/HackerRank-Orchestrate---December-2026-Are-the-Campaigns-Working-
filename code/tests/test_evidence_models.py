from __future__ import annotations

import unittest
from pathlib import Path

from campaign_ledger.ingestion import DatasetError, load_dataset, load_evidence_models


ROOT = Path(__file__).resolve().parents[2]


class EvidenceDomainModelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.dataset = load_dataset(ROOT / "dataset")

    def test_all_six_evidence_sources_are_typed_and_keep_source_rows(self) -> None:
        evidence = self.dataset.evidence
        self.assertEqual(len(evidence.deliveries), 2155)
        self.assertEqual(len(evidence.outcome_reports), 4571)
        self.assertEqual(len(evidence.secondary_reports), 2193)
        self.assertEqual(len(evidence.ad_limits), 792)
        self.assertEqual(len(evidence.ab_tests), 210)
        self.assertEqual(len(evidence.video_segment_metrics), 594)
        report = next(row for row in evidence.outcome_reports if row.report_id == "outcome-report_2065")
        self.assertIsNone(report.count)
        self.assertEqual(report.provenance.source_id, report.report_id)
        self.assertEqual(report.provenance.original_row["count"], None)
        self.assertEqual(report.settles_on.isoformat(), "2026-12-15")

    def test_ab_test_provenance_identifier_is_composite(self) -> None:
        record = self.dataset.evidence.ab_tests[0]
        self.assertEqual(
            record.provenance.source_id,
            f"{record.comparison_id}/{record.arm_id}/{record.delivery_id}",
        )
        self.assertEqual(record.provenance.original_row["held_fixed"], record.held_fixed)

    def test_invalid_count_and_date_values_fail_validation(self) -> None:
        tables = dict(self.dataset.tables)
        outcomes = [dict(row) for row in tables["outcome_reports"]]
        outcomes[0]["count"] = "not-a-count"
        tables["outcome_reports"] = tuple(outcomes)
        with self.assertRaisesRegex(DatasetError, "invalid integer"):
            load_evidence_models(tables)

        tables = dict(self.dataset.tables)
        reports = [dict(row) for row in tables["secondary_reports"]]
        reports[0]["reported_on"] = "2026-02-30"
        tables["secondary_reports"] = tuple(reports)
        with self.assertRaisesRegex(DatasetError, "ISO date"):
            load_evidence_models(tables)

        tables = dict(self.dataset.tables)
        limits = [dict(row) for row in tables["ad_limits"]]
        limits[0]["max_spend_usd"] = "NaN"
        tables["ad_limits"] = tuple(limits)
        with self.assertRaisesRegex(DatasetError, "finite and nonnegative"):
            load_evidence_models(tables)

    def test_duplicate_evidence_identifiers_fail_validation(self) -> None:
        tables = dict(self.dataset.tables)
        reports = list(tables["outcome_reports"])
        reports.append(reports[0])
        tables["outcome_reports"] = tuple(reports)
        with self.assertRaisesRegex(DatasetError, "duplicate report_id"):
            load_evidence_models(tables)


if __name__ == "__main__":
    unittest.main()
