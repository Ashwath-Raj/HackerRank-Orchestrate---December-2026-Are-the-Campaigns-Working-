import unittest
from dataclasses import replace
from pathlib import Path

from campaign_ledger.candidate_engine import (
    AuditStatus, DecisionStatus, audit_decision, generate_candidates, optimize_dataset,
)
from campaign_ledger.contract_compiler import compile_dataset
from campaign_ledger.ingestion import load_dataset
from campaign_ledger.metrics import assess_dataset
from campaign_ledger.temporal import EvidenceStatus, resolve_secondary_report

ROOT = Path(__file__).resolve().parents[2]


class CandidateEngineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = load_dataset(ROOT / "dataset")
        cls.contracts = compile_dataset(cls.data.requests, cls.data.briefs)
        cls.candidates = generate_candidates(cls.data.requests, cls.contracts, cls.data)
        cls.decisions = optimize_dataset(cls.data.requests, cls.contracts, cls.candidates, cls.data)

    def test_request_level_ambiguity_is_cohort_pooling(self):
        assessments = assess_dataset(self.data.requests, self.contracts, self.data)
        ambiguous = [a for a in assessments if a.readiness.value == "ambiguous_definition"]
        self.assertEqual(len(ambiguous), 417)
        self.assertTrue(all("Multiple delivery cohorts" in a.primary.explanation for a in ambiguous))
        self.assertEqual(sum(a.primary.objective == "cost_per_outcome" for a in ambiguous), 389)
        self.assertEqual(sum(a.primary.objective == "max_confirmed_outcomes" for a in ambiguous), 28)

    def test_full_run_conserves_budget_and_covers_every_request(self):
        self.assertEqual(len(self.decisions), 500)
        requests = {r.case_id: r for r in self.data.requests}
        for decision in self.decisions:
            self.assertEqual(decision.allocated_budget_usd + decision.unallocated_budget_usd, requests[decision.case_id].budget_usd)
            self.assertGreaterEqual(decision.allocated_budget_usd, 0)
            self.assertGreaterEqual(decision.unallocated_budget_usd, 0)

    def test_complete_failed_candidate_sets_are_verified_no_spend(self):
        decisions = {d.case_id: d for d in self.decisions}
        for case_id in ("case_429", "case_470"):
            decision = decisions[case_id]
            self.assertEqual(decision.status, DecisionStatus.VERIFIED_NO_FEASIBLE)
            self.assertFalse(decision.items)
            self.assertEqual(decision.audit.status, AuditStatus.PASS)
            self.assertIn("complete evidenced candidate set", " ".join(decision.audit.checks))

    def test_independent_audit_recomputes_selected_evidence(self):
        request = next(r for r in self.data.requests if r.case_id == "case_433")
        contract = next(c for c in self.contracts if c.case_id == request.case_id)
        decision = next(d for d in self.decisions if d.case_id == request.case_id)
        self.assertIn(decision.status, (DecisionStatus.ALLOCATED, DecisionStatus.PARTIAL))
        self.assertEqual(decision.audit.status, AuditStatus.PASS)
        item = replace(decision.items[0], forecast_outcomes=decision.items[0].forecast_outcomes + 1)
        corrupted = replace(decision, items=(item,))
        audit = audit_decision(request, contract, self.candidates, corrupted, self.data)
        self.assertEqual(audit.status, AuditStatus.FAIL)
        self.assertTrue(any("forecast" in reason or "objective" in reason for reason in audit.violations))

    def test_net_value_without_supported_economics_is_not_allocated(self):
        net_decisions = [d for d in self.decisions if d.objective == "net_value"]
        self.assertEqual(len(net_decisions), 52)
        for decision in net_decisions:
            if decision.items:
                self.assertIsNotNone(decision.items[0].forecast_net_value_usd)
                self.assertGreater(decision.items[0].forecast_net_value_usd, 0)

    def test_candidate_ids_and_statuses_are_deterministic(self):
        again = generate_candidates(self.data.requests, self.contracts, self.data)
        self.assertEqual([(x.candidate_id, x.status, x.rejection_reasons) for x in self.candidates],
                         [(x.candidate_id, x.status, x.rejection_reasons) for x in again])
        self.assertGreater(len(self.candidates), 0)
        self.assertTrue(any(c.status.value == "rejected" and c.rejection_reasons for c in self.candidates))

    def test_measured_zero_secondary_is_valid_evidence_and_funded_audit_passes(self):
        original_pending = {"case_170", "case_258", "case_300", "case_353", "case_376",
                            "case_386", "case_416", "case_525", "case_536", "case_578"}
        reqs = {r.case_id: r for r in self.data.requests}
        candidates = {c.candidate_id: c for c in self.candidates}
        decisions = {d.case_id: d for d in self.decisions}
        self.assertEqual({case for case in original_pending if decisions[case].items}, original_pending)
        for case_id in original_pending:
            decision = decisions[case_id]
            self.assertEqual(decision.audit.status, AuditStatus.PASS)
            item = decision.items[0]
            candidate = candidates[item.candidate_id]
            self.assertEqual(candidate.secondary_result.status.value, "pass")
            resolution = resolve_secondary_report(
                self.data.evidence.secondary_reports,
                candidate.historical_delivery_ids[0],
                reqs[case_id].secondary_metric,
                reqs[case_id].as_of,
            )
            self.assertEqual(resolution.status, EvidenceStatus.MEASURED_ZERO)
            self.assertEqual(len(resolution.records), 1)

    def test_unrelated_pending_alternative_does_not_invalidate_funded_candidate(self):
        candidates = {c.candidate_id: c for c in self.candidates}
        decisions = {d.case_id: d for d in self.decisions}
        for case_id, pending_ad in (("case_525", "ad_107"), ("case_578", "ad_107")):
            decision = decisions[case_id]
            selected = candidates[decision.items[0].candidate_id]
            alternative = next(c for c in self.candidates if c.case_id == case_id and c.ad_id == pending_ad)
            self.assertEqual(decision.audit.status, AuditStatus.PASS)
            self.assertEqual(selected.secondary_result.status.value, "pass")
            self.assertEqual(alternative.secondary_result.status.value, "pass")
            self.assertNotEqual(alternative.status.value, "valid")
            # The alternative's pending/failed primary evidence must not leak into
            # the selected candidate's independent audit.
            self.assertEqual(selected.candidate_id, decision.items[0].candidate_id)
        decision = decisions["case_85"]
        selected = candidates[decision.items[0].candidate_id]
        pending_alternative = next(c for c in self.candidates if c.case_id == "case_85" and c.ad_id == "ad_174")
        self.assertEqual(decision.audit.status, AuditStatus.PASS)
        self.assertEqual(selected.secondary_result.status.value, "pass")
        self.assertEqual(pending_alternative.secondary_result.status.value, "pending")

    def test_no_allocated_decision_has_nonpassing_secondary_result(self):
        by_id = {c.candidate_id: c for c in self.candidates}
        for decision in self.decisions:
            for item in decision.items:
                candidate = by_id[item.candidate_id]
                self.assertEqual(candidate.secondary_result.status.value, "pass")
                self.assertEqual(decision.audit.status, AuditStatus.PASS)

    def test_explicit_live_mode_zero_gate_uses_only_matching_cutoff_metric(self):
        by_decision = {d.case_id: d for d in self.decisions}
        by_candidate = {c.candidate_id: c for c in self.candidates}
        stripe = by_decision["case_382"]
        self.assertTrue(stripe.items)
        self.assertEqual(stripe.audit.status, AuditStatus.PASS)
        selected = by_candidate[stripe.items[0].candidate_id]
        zero_gate = next(x for x in selected.additional_constraints if x.category == "zero_tolerance")
        self.assertEqual(zero_gate.status.value, "pass")
        self.assertIn("secondary:secondary-report_1182", zero_gate.evidence_references)

        failed_floor = by_decision["case_429"]
        self.assertFalse(failed_floor.items)
        for candidate in (c for c in self.candidates if c.case_id == "case_429" and c.eligible and c.historical_delivery_ids):
            zero_gate = next(x for x in candidate.additional_constraints if x.category == "zero_tolerance")
            self.assertEqual(zero_gate.status.value, "pass")
            self.assertEqual(candidate.secondary_result.status.value, "fail")


if __name__ == "__main__":
    unittest.main()
