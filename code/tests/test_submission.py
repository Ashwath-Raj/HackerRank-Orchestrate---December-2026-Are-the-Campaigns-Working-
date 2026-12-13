"""Regression tests for submission serialization, evidence provenance, and evaluation."""
from __future__ import annotations

import csv
import json
import subprocess
import sys
import tempfile
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

from campaign_ledger.candidate_engine import (
    AllocationCandidate,
    AllocationDecision,
    AllocationItem,
    AuditResult,
    AuditStatus,
    CandidateStatus,
    DecisionStatus,
)
from campaign_ledger.contracts import (
    AllocationRestrictions,
    CompiledField,
    RuleStatus,
)
from campaign_ledger.metrics import ConstraintResult, MetricResult, Readiness, ResultStatus
from campaign_ledger.submission import (
    build_rows,
    evaluate_cases,
    validate_csv_file,
    validate_rows,
    write_output_csv,
)


def _dummy_restrictions() -> AllocationRestrictions:
    f = CompiledField(False, RuleStatus.NOT_STATED)
    return AllocationRestrictions(f, f, f, f, f, ())


def _make_request(case_id: str = "case_1", budget: str = "100", op: str = "<=", limit_pct: str = "6"):
    return SimpleNamespace(
        case_id=case_id,
        campaign_id="camp_1",
        objective="cost_per_outcome",
        secondary_metric="late_rate",
        secondary_operator=op,
        secondary_limit_pct=Decimal(limit_pct),
        budget_usd=Decimal(budget),
        as_of=date(2026, 12, 1),
    )


def _make_candidate(
    *,
    case_id: str = "case_1",
    ad_id: str = "ad_1",
    scope_id: str = "scope_1",
    status: CandidateStatus = CandidateStatus.VALID,
    eligible: bool = True,
    primary: MetricResult | None = None,
    secondary: ConstraintResult | None = None,
    additional: tuple[ConstraintResult, ...] = (),
    evidence_refs: tuple[str, ...] = ("request:case_1", "scope:scope_1", "ad:ad_1"),
    max_spend: Decimal | None = Decimal("100"),
) -> AllocationCandidate:
    return AllocationCandidate(
        candidate_id=f"{case_id}:{ad_id}:{scope_id}",
        case_id=case_id,
        campaign_id="camp_1",
        ad_id=ad_id,
        scope_id=scope_id,
        country="US",
        region="West",
        audience="all",
        platform="meta",
        channel="social",
        eligible=eligible,
        historical_delivery_ids=("del_1",),
        historical_spend_usd=Decimal("50"),
        confirmed_outcomes=10,
        expected_outcomes_per_usd=Decimal("0.2"),
        historical_cost_per_outcome_usd=Decimal("5"),
        contribution_per_outcome_usd=None,
        incentive_per_outcome_usd=None,
        maximum_spend_usd=max_spend,
        scope_maximum_spend_usd=max_spend,
        remaining_outcome_capacity=None,
        required_block_usd=None,
        primary_result=primary,
        secondary_result=secondary,
        additional_constraints=additional,
        allocation_restrictions=_dummy_restrictions(),
        status=status,
        rejection_reasons=(),
        evidence_references=evidence_refs,
        cutoff="2026-12-01",
    )


class SubmissionTests(unittest.TestCase):
    def test_blocked_case_preserves_evidence_provenance_and_honest_detail(self):
        req = _make_request("case_b")
        data = SimpleNamespace(requests=(req,))
        p1 = MetricResult(
            "case_b", "net_value", "net_value", Decimal("200"), Decimal("50"), "USD", None, "USD",
            ResultStatus.UNAVAILABLE, Readiness.MISSING_ECONOMIC_INPUT, ("outcome:out_1",), "missing incentive",
        )
        s1 = ConstraintResult(
            "secondary_metric", "secondary", "late_rate", "<=", Decimal("6"),
            Decimal("18") / Decimal("498"), ResultStatus.PASS, ("secondary:sec_1",), (), "ok", "2026-12-01", 18, 498, 7,
        )
        s2 = ConstraintResult(
            "secondary_metric", "secondary", "late_rate", "<=", Decimal("6"),
            Decimal("20") / Decimal("500"), ResultStatus.PASS, ("secondary:sec_2",), (), "ok", "2026-12-01", 20, 500, 7,
        )
        c1 = _make_candidate(case_id="case_b", ad_id="ad_1", status=CandidateStatus.MISSING_ECONOMICS, primary=p1, secondary=s1)
        c2 = _make_candidate(case_id="case_b", ad_id="ad_2", status=CandidateStatus.MISSING_ECONOMICS, primary=p1, secondary=s2)
        d = AllocationDecision(
            "case_b", "net_value", DecisionStatus.BLOCKED, Decimal("100"), Decimal("0"), Decimal("100"),
            (), None, "Blocked due to missing economics.",
            AuditResult(AuditStatus.UNAVAILABLE, (), (), ("missing economics",), Decimal("0"), Decimal("100"), None),
        )
        with tempfile.TemporaryDirectory() as td:
            rows = build_rows(data, (c1, c2), (d,), Path(td))
        self.assertEqual(len(rows), 1)
        row = rows[0]
        ref_map = {r["source_id"]: r["detail"] for r in row["evidence_refs_json"]}
        self.assertIn("outcome:out_1", ref_map)
        self.assertIn("secondary:sec_1", ref_map)
        self.assertIn("secondary:sec_2", ref_map)
        for detail in ref_map.values():
            self.assertNotIn("selected allocation", detail)
            self.assertIn("no allocation selected", detail)
        # Primary must NOT fall back to numerator (200)!
        self.assertIsNone(row["decision_metrics_json"][0]["primary"]["value"])
        self.assertEqual(row["decision_metrics_json"][0]["primary"]["status"], "unavailable")
        # Secondary must be percentage scale!
        sec = row["decision_metrics_json"][0]["secondary"]
        self.assertEqual(sec["unit"], "percent")
        self.assertEqual(sec["limit"], 6)
        self.assertAlmostEqual(sec["value"], 18 / 498 * 100, places=9)
        self.assertTrue(sec["meets_limit"])
        self.assertEqual(sec["status"], "confirmed")

    def test_funded_case_deduplicates_refs_and_marks_rejected_honestly(self):
        req = _make_request("case_f")
        data = SimpleNamespace(requests=(req,))
        p = MetricResult(
            "case_f", "cost_per_outcome", "cost_per_qualifying_outcome", Decimal("50"), 10, "USD per outcome",
            Decimal("5"), "USD", ResultStatus.PASS, Readiness.READY,
            ("request:case_f", "outcome:out_f1"), "ok",
        )
        s = ConstraintResult(
            "secondary_metric", "secondary", "late_rate", "<=", Decimal("6"),
            Decimal("0"), ResultStatus.PASS, ("secondary:sec_f1", "rejected:sec_old:after_cutoff"), (), "ok", "2026-12-01", 0, 100, 7,
        )
        gate = ConstraintResult(
            "hard_1", "zero_tolerance", "live_mode_misrouting_rate", "==", 0,
            Decimal("0"), ResultStatus.PASS, ("secondary:sec_zero",), (), "ok", "2026-12-01", 0, 50, 7,
        )
        c = _make_candidate(
            case_id="case_f", ad_id="ad_1", primary=p, secondary=s, additional=(gate,),
            evidence_refs=("request:case_f", "ad:ad_1", "scope:scope_1"),
        )
        item = AllocationItem(c.candidate_id, "case_f", "ad_1", "scope_1", Decimal("100"), Decimal("20"), None, "forecast")
        d = AllocationDecision(
            "case_f", "cost_per_outcome", DecisionStatus.ALLOCATED, Decimal("100"), Decimal("100"), Decimal("0"),
            (item,), Decimal("5"), "Selected.",
            AuditResult(AuditStatus.PASS, ("ok",), (), (), Decimal("100"), Decimal("0"), Decimal("5")),
        )
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            (td_path / "creative_recommendations.jsonl").write_text(
                json.dumps({
                    "case_id": "case_f",
                    "ad_id": "ad_1",
                    "creative_element": "headline",
                    "proposed_change": "Shorten headline",
                    "evidence_references": ["media/img1.jpg", "ad:ad_1"],
                }) + "\n",
                encoding="utf-8",
            )
            rows = build_rows(data, (c,), (d,), td_path)
        refs = rows[0]["evidence_refs_json"]
        sids = [r["source_id"] for r in refs]
        self.assertEqual(len(sids), len(set(sids)))
        ref_map = {r["source_id"]: r["detail"] for r in refs}
        self.assertIn("media/img1.jpg", ref_map)
        self.assertIn("secondary:sec_zero", ref_map)
        self.assertIn("Rejected or excluded", ref_map["rejected:sec_old:after_cutoff"])
        self.assertNotIn("Supports the selected", ref_map["rejected:sec_old:after_cutoff"])
        self.assertEqual(rows[0]["decision_metrics_json"][0]["secondary"]["value"], 0)
        self.assertEqual(rows[0]["decision_metrics_json"][0]["primary"]["value"], 5)
        self.assertEqual(rows[0]["decision_metrics_json"][0]["primary"]["unit"], "USD per outcome")

    def test_secondary_statuses_and_boundary_operators(self):
        cases = [
            # (status, actual_frac, op, limit, expected_status, expected_meets, expected_val)
            (ResultStatus.PASS, Decimal("0.06"), "<=", Decimal("6"), "confirmed", True, 6),
            (ResultStatus.PASS, Decimal("0.06"), ">=", Decimal("6"), "confirmed", True, 6),
            (ResultStatus.FAIL, Decimal("0.08"), "<=", Decimal("6"), "confirmed", False, 8),
            (ResultStatus.FAIL, Decimal("0.04"), ">=", Decimal("6"), "confirmed", False, 4),
            (ResultStatus.PENDING, None, "<=", Decimal("6"), "pending", None, None),
            (ResultStatus.AMBIGUOUS, None, "<=", Decimal("6"), "ambiguous", None, None),
            (ResultStatus.UNAVAILABLE, None, "<=", Decimal("6"), "unavailable", None, None),
            (ResultStatus.PASS, Decimal("0"), "<=", Decimal("6"), "confirmed", True, 0),
        ]
        for idx, (st, frac, op, lim, exp_st, exp_meets, exp_val) in enumerate(cases):
            req = _make_request(f"c_{idx}", op=op, limit_pct=str(lim))
            data = SimpleNamespace(requests=(req,))
            s = ConstraintResult("sec", "secondary", "rate", op, lim, frac, st, ("secondary:s1",), (), "x", "2026-12-01")
            c = _make_candidate(case_id=f"c_{idx}", status=CandidateStatus.FAILED_CONSTRAINT, secondary=s)
            d = AllocationDecision(
                f"c_{idx}", "cost_per_outcome", DecisionStatus.BLOCKED, Decimal("100"), Decimal("0"), Decimal("100"),
                (), None, "Blocked.",
                AuditResult(AuditStatus.UNAVAILABLE, (), (), (), Decimal("0"), Decimal("100"), None),
            )
            with tempfile.TemporaryDirectory() as td:
                rows = build_rows(data, (c,), (d,), Path(td))
            sec = rows[0]["decision_metrics_json"][0]["secondary"]
            self.assertEqual(sec["status"], exp_st)
            self.assertEqual(sec["meets_limit"], exp_meets)
            self.assertEqual(sec["value"], exp_val)
            self.assertEqual(sec["unit"], "percent")

    def test_primary_measured_zero_vs_missing_calculated_value(self):
        req = _make_request("c_zero")
        data = SimpleNamespace(requests=(req,))
        p_zero = MetricResult(
            "c_zero", "max_confirmed_outcomes", "confirmed_qualifying_outcomes", 0, None, "outcomes",
            Decimal("0"), None, ResultStatus.PASS, Readiness.READY, ("outcome:o0",), "zero",
        )
        p_missing = MetricResult(
            "c_zero", "net_value", "net_value", Decimal("150"), Decimal("50"), "USD",
            None, "USD", ResultStatus.UNAVAILABLE, Readiness.MISSING_ECONOMIC_INPUT, ("outcome:o1",), "missing",
        )
        c1 = _make_candidate(case_id="c_zero", ad_id="ad_1", status=CandidateStatus.FAILED_CONSTRAINT, primary=p_zero)
        c2 = _make_candidate(case_id="c_zero", ad_id="ad_2", status=CandidateStatus.MISSING_ECONOMICS, primary=p_missing)
        d = AllocationDecision(
            "c_zero", "max_confirmed_outcomes", DecisionStatus.BLOCKED, Decimal("100"), Decimal("0"), Decimal("100"),
            (), None, "Blocked.",
            AuditResult(AuditStatus.UNAVAILABLE, (), (), (), Decimal("0"), Decimal("100"), None),
        )
        with tempfile.TemporaryDirectory() as td:
            rows = build_rows(data, (c1, c2), (d,), Path(td))
        m1, m2 = rows[0]["decision_metrics_json"]
        self.assertEqual(m1["primary"]["value"], 0)
        self.assertEqual(m1["primary"]["status"], "confirmed")
        self.assertIsNone(m2["primary"]["value"])
        self.assertEqual(m2["primary"]["status"], "unavailable")

    def test_evaluation_verdicts_and_strict_csv_validation(self):
        r1 = _make_request("case_funded")
        r2 = _make_request("case_nofeas")
        r3 = _make_request("case_pending")
        r4 = _make_request("case_ambig")
        r5 = _make_request("case_unavail")
        data = SimpleNamespace(requests=(r1, r2, r3, r4, r5))

        p_ok = MetricResult("case_funded", "cost_per_outcome", "cost_per_qualifying_outcome", Decimal("50"), 10, "USD per outcome", Decimal("5"), "USD", ResultStatus.PASS, Readiness.READY, ("outcome:o1",), "ok")
        p_amb = MetricResult("case_ambig", "cost_per_outcome", "primary", Decimal("50"), None, None, None, "USD", ResultStatus.AMBIGUOUS, Readiness.AMBIGUOUS_DEFINITION, ("outcome:o4",), "unit mismatch")
        s_ok = ConstraintResult("sec", "secondary", "late_rate", "<=", Decimal("6"), Decimal("0.04"), ResultStatus.PASS, ("secondary:s1",), (), "ok", "2026-12-01")
        s_fail = ConstraintResult("sec", "secondary", "late_rate", "<=", Decimal("6"), Decimal("0.10"), ResultStatus.FAIL, ("secondary:s2",), (), "fail", "2026-12-01")
        s_pend = ConstraintResult("sec", "secondary", "late_rate", "<=", Decimal("6"), None, ResultStatus.PENDING, ("secondary:s3",), (), "pend", "2026-12-01")
        s_unav = ConstraintResult("sec", "secondary", "late_rate", "<=", Decimal("6"), None, ResultStatus.UNAVAILABLE, ("secondary:s5",), (), "unav", "2026-12-01")

        c1 = _make_candidate(case_id="case_funded", primary=p_ok, secondary=s_ok)
        c2 = _make_candidate(case_id="case_nofeas", status=CandidateStatus.FAILED_CONSTRAINT, primary=p_ok, secondary=s_fail)
        c3 = _make_candidate(case_id="case_pending", status=CandidateStatus.PENDING_EVIDENCE, primary=p_ok, secondary=s_pend)
        c4 = _make_candidate(case_id="case_ambig", status=CandidateStatus.AMBIGUOUS_EVIDENCE, primary=p_amb, secondary=s_ok)
        c5 = _make_candidate(case_id="case_unavail", status=CandidateStatus.MISSING_ECONOMICS, primary=p_ok, secondary=s_unav)

        a1 = AuditResult(AuditStatus.PASS, ("ok",), (), (), Decimal("100"), Decimal("0"), Decimal("5"))
        a2 = AuditResult(AuditStatus.PASS, ("all failed",), (), (), Decimal("0"), Decimal("100"), None)
        a3 = AuditResult(AuditStatus.PENDING, (), (), ("pending",), Decimal("0"), Decimal("100"), None)
        a4 = AuditResult(AuditStatus.AMBIGUOUS, (), (), ("ambiguous",), Decimal("0"), Decimal("100"), None)
        a5 = AuditResult(AuditStatus.UNAVAILABLE, (), (), ("unavailable",), Decimal("0"), Decimal("100"), None)

        d1 = AllocationDecision("case_funded", "cost_per_outcome", DecisionStatus.ALLOCATED, Decimal("100"), Decimal("100"), Decimal("0"), (AllocationItem(c1.candidate_id, "case_funded", "ad_1", "scope_1", Decimal("100"), Decimal("20"), None, "f"),), Decimal("5"), "ok", a1)
        d2 = AllocationDecision("case_nofeas", "cost_per_outcome", DecisionStatus.VERIFIED_NO_FEASIBLE, Decimal("100"), Decimal("0"), Decimal("100"), (), None, "all failed", a2)
        d3 = AllocationDecision("case_pending", "cost_per_outcome", DecisionStatus.BLOCKED, Decimal("100"), Decimal("0"), Decimal("100"), (), None, "pending", a3)
        d4 = AllocationDecision("case_ambig", "cost_per_outcome", DecisionStatus.BLOCKED, Decimal("100"), Decimal("0"), Decimal("100"), (), None, "ambiguous", a4)
        d5 = AllocationDecision("case_unavail", "cost_per_outcome", DecisionStatus.BLOCKED, Decimal("100"), Decimal("0"), Decimal("100"), (), None, "unavailable", a5)

        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            rows = build_rows(data, (c1, c2, c3, c4, c5), (d1, d2, d3, d4, d5), td_path)
            self.assertEqual(validate_rows(rows, data, (c1, c2, c3, c4, c5), (d1, d2, d3, d4, d5)), [])
            csv_path = td_path / "out.csv"
            write_output_csv(rows, csv_path)
            self.assertEqual(validate_csv_file(csv_path, data, (c1, c2, c3, c4, c5), (d1, d2, d3, d4, d5)), [])

        evals, summary = evaluate_cases(
            rows, data, (c1, c2, c3, c4, c5), (d1, d2, d3, d4, d5),
            {"case_funded": a1, "case_nofeas": a2, "case_pending": a3, "case_ambig": a4, "case_unavail": a5},
        )
        verdicts = {e["case_id"]: e["verdict"] for e in evals}
        self.assertEqual(verdicts["case_funded"], "VALIDATED_FUNDED")
        self.assertEqual(verdicts["case_nofeas"], "VERIFIED_NO_FEASIBLE")
        self.assertEqual(verdicts["case_pending"], "SAFELY_BLOCKED_PENDING_EVIDENCE")
        self.assertEqual(verdicts["case_ambig"], "REVIEW_REQUIRED")
        self.assertEqual(verdicts["case_unavail"], "SAFELY_BLOCKED_EVIDENCE_INCOMPLETE")
        self.assertEqual(set(summary["manual_review_cases"]), {"case_pending", "case_ambig", "case_unavail"})
        self.assertEqual(len(summary["manual_review_queue"]), 3)

    def test_comparisons_integration_preserves_rollout_budget_and_integrity(self):
        req = _make_request("case_cmp", budget="150")
        data = SimpleNamespace(requests=(req,))
        p = MetricResult("case_cmp", "cost_per_outcome", "cost_per_qualifying_outcome", Decimal("50"), 10, "USD per outcome", Decimal("5"), "USD", ResultStatus.PASS, Readiness.READY, ("outcome:o1",), "ok")
        s = ConstraintResult("sec", "secondary", "late_rate", "<=", Decimal("6"), Decimal("0.04"), ResultStatus.PASS, ("secondary:s1",), (), "ok", "2026-12-01")
        c = _make_candidate(case_id="case_cmp", primary=p, secondary=s, max_spend=Decimal("100"))
        a = AuditResult(AuditStatus.PASS, ("ok",), (), (), Decimal("100"), Decimal("50"), Decimal("5"))
        d = AllocationDecision("case_cmp", "cost_per_outcome", DecisionStatus.PARTIAL, Decimal("150"), Decimal("100"), Decimal("50"), (AllocationItem(c.candidate_id, "case_cmp", "ad_1", "scope_1", Decimal("100"), Decimal("20"), None, "f"),), Decimal("5"), "ok", a)

        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            (td_path / "creative_coverage.jsonl").write_text(
                json.dumps({"case_id": "case_cmp", "completed_comparison_required": True, "comparison_ids": ["ab-test_99"]}) + "\n",
                encoding="utf-8",
            )
            (td_path / "experiment_integrity.jsonl").write_text(
                json.dumps({
                    "comparison_id": "ab-test_99",
                    "status": "descriptive_or_unresolved",
                    "causal_claim_permitted": False,
                    "arms": [
                        {"arm_id": "arm_01", "deliveries": [{"changed_element": "headline", "held_fixed": "audience"}]},
                        {"arm_id": "arm_02", "deliveries": [{"changed_element": "headline", "held_fixed": "audience"}]},
                    ],
                    "case_resolutions": [{"case_id": "case_cmp", "deliveries": [{"arm_id": "arm_01", "delivery_id": "del_1", "primary_value": 10, "primary_status": "confirmed", "secondary_status": "confirmed", "secondary_values": [{"numerator": 1, "denominator": 25}]}]}],
                }) + "\n",
                encoding="utf-8",
            )
            (td_path / "experiment_proposals.jsonl").write_text(
                json.dumps({
                    "case_id": "case_cmp",
                    "control_arm": "Current",
                    "treatment_arm": "New opening",
                    "changed_element": "opening",
                    "held_fixed": ["audience", "CTA"],
                    "test_cost_usd": 40,
                    "rollout_budget_available_usd": 50,
                    "minimum_test_budget_sufficient": True,
                    "deadline_feasible": True,
                    "primary_metric": "cost_per_outcome",
                    "secondary_metric": "late_rate",
                }) + "\n",
                encoding="utf-8",
            )
            rows = build_rows(data, (c,), (d,), td_path)
            self.assertEqual(validate_rows(rows, data, (c,), (d,)), [])
        row = rows[0]
        # Test cost (40) is NOT deducted from unallocated rollout budget (50).
        self.assertEqual(row["unallocated_budget_usd"], 50)
        self.assertEqual(len(row["comparisons_json"]), 2)
        analyzed, proposed = row["comparisons_json"]
        self.assertEqual(analyzed["status"], "analyzed")
        self.assertIn("causal claim not permitted", analyzed["finding"])
        self.assertEqual(proposed["status"], "proposed")
        self.assertEqual(proposed["estimated_cost_usd"], 40)
        self.assertTrue(proposed["fits_budget"])
        self.assertTrue(proposed["fits_deadline"])


class PipelineEntryPointTests(unittest.TestCase):
    CODE_ROOT = Path(__file__).resolve().parent.parent
    REPO_ROOT = CODE_ROOT.parent

    def test_main_help_exits_zero(self):
        proc = subprocess.run(
            [sys.executable, str(self.CODE_ROOT / "main.py"), "--help"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("--dataset", proc.stdout)
        self.assertIn("--evaluation", proc.stdout)

    def test_main_propagates_nonzero_exit_on_missing_dataset(self):
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            proc = subprocess.run(
                [
                    sys.executable,
                    str(self.CODE_ROOT / "main.py"),
                    "--dataset",
                    str(td_path / "does_not_exist"),
                    "--artifacts",
                    str(td_path / "artifacts"),
                    "--output",
                    str(td_path / "output.csv"),
                    "--evaluation",
                    str(td_path / "eval"),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertNotEqual(proc.returncode, 0)

    def test_standalone_evaluation_rejects_malformed_csv(self):
        dataset_dir = self.REPO_ROOT / "dataset"
        if not dataset_dir.exists():
            self.skipTest("dataset directory not present alongside extracted code")
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            bad_csv = td_path / "bad.csv"
            bad_csv.write_text("case_id,wrong_col\ncase_1,1\n", encoding="utf-8")
            proc = subprocess.run(
                [
                    sys.executable,
                    str(self.CODE_ROOT / "evaluation" / "main.py"),
                    "--dataset",
                    str(dataset_dir),
                    "--csv",
                    str(bad_csv),
                    "--evaluation",
                    str(td_path / "eval"),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertNotEqual(proc.returncode, 0)

    def test_unified_main_and_standalone_evaluation_with_temp_dirs(self):
        dataset_dir = self.REPO_ROOT / "dataset"
        if not dataset_dir.exists():
            self.skipTest("dataset directory not present alongside extracted code")
        dataset_snapshot = {
            p.name: p.stat().st_mtime_ns for p in sorted(dataset_dir.iterdir()) if p.is_file()
        }
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            artifacts_dir = td_path / "artifacts"
            out_csv = td_path / "output.csv"
            eval_dir = td_path / "evaluation"
            proc = subprocess.run(
                [
                    sys.executable,
                    str(self.CODE_ROOT / "main.py"),
                    "--dataset",
                    str(dataset_dir),
                    "--artifacts",
                    str(artifacts_dir),
                    "--output",
                    str(out_csv),
                    "--evaluation",
                    str(eval_dir),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertTrue(out_csv.exists())
            with out_csv.open(encoding="utf-8", newline="") as f:
                rows = list(csv.DictReader(f))
            self.assertEqual(len(rows), 500)
            for fname in (
                "evaluation.md",
                "usage_report.md",
                "evaluation.jsonl",
                "evaluation_summary.json",
                "manual_review_queue.md",
                "manual_review_queue.json",
            ):
                self.assertTrue((eval_dir / fname).exists(), f"missing {fname}")

            # Re-run standalone evaluation directly against the generated CSV.
            eval_only_dir = td_path / "eval_standalone"
            eval_proc = subprocess.run(
                [
                    sys.executable,
                    str(self.CODE_ROOT / "evaluation" / "main.py"),
                    "--dataset",
                    str(dataset_dir),
                    "--artifacts",
                    str(artifacts_dir),
                    "--csv",
                    str(out_csv),
                    "--evaluation",
                    str(eval_only_dir),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(eval_proc.returncode, 0, eval_proc.stderr)
            summary = json.loads((eval_only_dir / "evaluation_summary.json").read_text(encoding="utf-8"))
            self.assertEqual(summary["total_cases"], 500)
            self.assertEqual(summary["verdict_counts"].get("INVALID", 0), 0)

        after_snapshot = {
            p.name: p.stat().st_mtime_ns for p in sorted(dataset_dir.iterdir()) if p.is_file()
        }
        self.assertEqual(dataset_snapshot, after_snapshot)


if __name__ == "__main__":
    unittest.main()
