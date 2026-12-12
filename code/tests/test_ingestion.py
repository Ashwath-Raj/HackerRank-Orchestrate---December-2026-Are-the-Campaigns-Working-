from __future__ import annotations

import csv
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

from campaign_ledger.domain import Dataset
from campaign_ledger.ingestion import (
    DatasetError,
    REQUEST_COLUMNS,
    load_dataset,
    load_requests,
    validate_relationships,
)


ROOT = Path(__file__).resolve().parents[2]


class DatasetIngestionTests(unittest.TestCase):
    def test_complete_dataset_loads_and_relationships_resolve(self) -> None:
        dataset = load_dataset(ROOT / "dataset")
        self.assertEqual(len(dataset.requests), 500)
        self.assertEqual(len({request.case_id for request in dataset.requests}), 500)
        self.assertEqual(len(dataset.sample_requests), 37)
        self.assertEqual(len(dataset.briefs), 30)
        self.assertEqual(len(dataset.tables), 8)

    def test_optional_blank_is_distinct_from_numeric_zero(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "requests.csv"
            with path.open("w", encoding="utf-8", newline="") as stream:
                writer = csv.writer(stream)
                writer.writerow(REQUEST_COLUMNS)
                writer.writerow(("case_zero", "campaign_01", "q", "2026-12-01", "", "0", "net_value", "event", "0", "", "rate", "<=", "0"))
            request = load_requests(path)[0]
        self.assertEqual(request.budget_usd, Decimal("0"))
        self.assertEqual(request.outcome_value_usd, Decimal("0"))
        self.assertIsNone(request.incentive_cost_usd)
        self.assertIsNone(request.decision_deadline)

    def test_duplicate_request_ids_are_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "requests.csv"
            row = ("case_dup", "campaign_01", "q", "2026-12-01", "", "10", "net_value", "event", "", "", "rate", "<=", "10")
            with path.open("w", encoding="utf-8", newline="") as stream:
                writer = csv.writer(stream)
                writer.writerow(REQUEST_COLUMNS)
                writer.writerow(row)
                writer.writerow(row)
            with self.assertRaisesRegex(DatasetError, "duplicate case_id"):
                load_requests(path)

    def test_malformed_header_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "requests.csv"
            path.write_text("case_id,campaign_id\n", encoding="utf-8")
            with self.assertRaisesRegex(DatasetError, "unexpected CSV header"):
                load_requests(path)

    def test_invalid_date_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "requests.csv"
            row = ("case_bad", "campaign_01", "q", "not-a-date", "", "10", "net_value", "event", "", "", "rate", "<=", "10")
            with path.open("w", encoding="utf-8", newline="") as stream:
                writer = csv.writer(stream)
                writer.writerow(REQUEST_COLUMNS)
                writer.writerow(row)
            with self.assertRaisesRegex(DatasetError, "as_of must be an ISO date"):
                load_requests(path)

    def test_unknown_delivery_scope_is_rejected(self) -> None:
        dataset = load_dataset(ROOT / "dataset")
        tables = dict(dataset.tables)
        deliveries = [dict(row) for row in tables["delivery_report"]]
        deliveries[0]["scope_id"] = "scope_missing"
        tables["delivery_report"] = tuple(deliveries)
        broken = Dataset(dataset.requests, dataset.sample_requests, dataset.briefs, tables)
        with self.assertRaisesRegex(DatasetError, "unknown scope or ad"):
            validate_relationships(broken)


if __name__ == "__main__":
    unittest.main()
