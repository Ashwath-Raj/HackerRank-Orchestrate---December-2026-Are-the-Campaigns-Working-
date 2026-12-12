import json
import unittest
from pathlib import Path
from collections import Counter
from campaign_ledger.ingestion import load_dataset
from campaign_ledger.contract_compiler import compile_dataset
from campaign_ledger.contracts import jsonable, CountingUnit, RuleStatus
from campaign_ledger.gemini_enrichment import validate_response, InvalidEnrichment, GeminiEnricher, EnrichmentDisabled

ROOT=Path(__file__).resolve().parents[2]

class ContractCompilerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data=load_dataset(ROOT/'dataset')
        cls.contracts=compile_dataset(cls.data.requests,cls.data.briefs)
        cls.by_id={c.case_id:c for c in cls.contracts}

    def test_full_dataset_has_structural_contracts_and_provenance(self):
        self.assertEqual(len(self.contracts),500)
        for c in self.contracts:
            obj=jsonable(c)
            self.assertEqual(obj['case_id'],c.case_id)
            self.assertIn('source_type',json.dumps(obj))
            self.assertTrue(c.decision_deadline.value)

    def test_objective_operator_distribution_and_missing_economics(self):
        self.assertEqual(Counter(c.objective.value.value for c in self.contracts), {'cost_per_outcome':418,'net_value':52,'max_confirmed_outcomes':30})
        self.assertEqual(Counter(c.secondary_operator.value.value for c in self.contracts), {'<=':490, '>=':10})
        self.assertEqual(sum(c.economics.outcome_value_usd.status is RuleStatus.NOT_STATED for c in self.contracts),464)
        self.assertEqual(sum(c.economics.incentive_cost_usd.status is RuleStatus.NOT_STATED for c in self.contracts),490)

    def test_explicit_unit_deduplication_and_signed_terms(self):
        target=self.by_id['case_36']
        self.assertEqual(target.counting_unit.value.outcome_unit,CountingUnit.UNIT)
        self.assertEqual([x.amount_per_outcome_usd for x in target.economics.signed_contributions],[__import__('decimal').Decimal('22'),__import__('decimal').Decimal('25')])
        self.assertEqual([x.ad_id for x in target.economics.signed_contributions],['ad_09','ad_11'])

    def test_gemini_response_requires_allowed_fields_and_verbatim_evidence(self):
        good='{"fields":[{"field":"counting_unit","value":"unit","evidence_excerpt":"Count one unit"}]}'
        self.assertEqual(len(validate_response(good,{'counting_unit'},'Count one unit')['fields']),1)
        with self.assertRaises(InvalidEnrichment): validate_response(good,{'measurement_windows'},'Count one unit')

    def test_gemini_disabled_without_quota(self):
        import os
        old=os.environ.pop('CAMPAIGN_LEDGER_GEMINI_QUOTA_VERIFIED',None)
        try:
            with self.assertRaises(EnrichmentDisabled): GeminiEnricher(ROOT/'/tmp/cache.sqlite',0).enrich('p',{'counting_unit'},'x')
        finally:
            if old: os.environ['CAMPAIGN_LEDGER_GEMINI_QUOTA_VERIFIED']=old

if __name__=='__main__': unittest.main()
