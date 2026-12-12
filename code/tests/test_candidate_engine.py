import unittest
from dataclasses import replace
from pathlib import Path

from campaign_ledger.candidate_engine import (
    AuditStatus, DecisionStatus, audit_decision, generate_candidates, optimize_dataset,
)
from campaign_ledger.contract_compiler import compile_dataset
from campaign_ledger.ingestion import load_dataset
from campaign_ledger.metrics import assess_dataset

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


if __name__ == "__main__":
    unittest.main()
