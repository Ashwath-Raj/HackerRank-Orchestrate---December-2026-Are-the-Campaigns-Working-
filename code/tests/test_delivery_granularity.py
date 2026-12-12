import unittest
from pathlib import Path
from campaign_ledger.candidate_engine import generate_candidates
from campaign_ledger.contract_compiler import compile_dataset
from campaign_ledger.ingestion import load_dataset

ROOT = Path(__file__).resolve().parents[2]

class DeliveryGranularityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dataset = load_dataset(ROOT / "dataset")
        cls.contracts = compile_dataset(cls.dataset.requests, cls.dataset.briefs)

    def test_repeated_delivery_pair_becomes_individual_candidates(self):
        selected = None
        for request in self.dataset.requests:
            scopes = [s for s in self.dataset.tables["case_scopes"] if s["case_id"] == request.case_id and int(s["eligible"] or 0) == 1]
            ads = [a for a in self.dataset.tables["ads"] if a["campaign_id"] == request.campaign_id]
            for scope in scopes:
                for ad in ads:
                    deliveries = [d for d in self.dataset.evidence.deliveries if d.scope_id == str(scope["scope_id"]) and d.ad_id == str(ad["ad_id"]) and d.delivery_date <= request.as_of]
                    if len(deliveries) > 1:
                        selected = (request, scope, ad, deliveries)
                        break
                if selected:
                    break
            if selected:
                break
        self.assertIsNotNone(selected, "Fixture must contain a repeated ad/scope delivery pair")
        request, scope, ad, deliveries = selected
        contract = next(c for c in self.contracts if c.case_id == request.case_id)
        candidates = generate_candidates((request,), (contract,), self.dataset)
        matching = [c for c in candidates if c.scope_id == str(scope["scope_id"]) and c.ad_id == str(ad["ad_id"])]
        self.assertEqual(len(matching), len(deliveries))
        self.assertEqual(len({c.candidate_id for c in matching}), len(deliveries))
        self.assertTrue(all(len(c.historical_delivery_ids) == 1 for c in matching))
        self.assertEqual({c.historical_delivery_ids[0] for c in matching}, {d.delivery_id for d in deliveries})

    def test_candidate_ids_are_unique(self):
        candidates = generate_candidates(self.dataset.requests, self.contracts, self.dataset)
        ids = [c.candidate_id for c in candidates]
        self.assertEqual(len(ids), len(set(ids)))
        for candidate in candidates:
            if candidate.historical_delivery_ids:
                self.assertEqual(len(candidate.historical_delivery_ids), 1)

if __name__ == "__main__":
    unittest.main()
