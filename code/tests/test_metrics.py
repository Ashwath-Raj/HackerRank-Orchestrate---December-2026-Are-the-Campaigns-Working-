import unittest
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from types import MappingProxyType
from campaign_ledger.contract_compiler import compile_contract
from campaign_ledger.domain import Dataset
from campaign_ledger.ingestion import load_dataset
from campaign_ledger.metrics import ResultStatus, Readiness, evaluate_case, evaluate_secondary, calculate_net_value
from campaign_ledger.contracts import jsonable

ROOT=Path(__file__).resolve().parents[2]

class MetricEngineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.ds=load_dataset(ROOT/'dataset')

    def single_delivery_view(self, request, *, count_override=None, settle_override=None):
        scopes={r['scope_id'] for r in self.ds.tables['case_scopes'] if r['case_id']==request.case_id}
        delivery=next(d for d in self.ds.evidence.deliveries if d.scope_id in scopes and d.delivery_date<=request.as_of)
        matching=[r for r in self.ds.evidence.outcome_reports if r.delivery_id==delivery.delivery_id and r.event==request.success_event and r.stage=='outcome']
        report=next(r for r in matching if r.count is not None)
        unit=compile_contract(request,self.ds.briefs[request.campaign_id]).counting_unit.value
        key=getattr(unit,'deduplicate_by',None) or getattr(getattr(unit,'outcome_unit',None),'value','qualifying entity')
        if count_override is not None: report=replace(report,count=count_override,measurement_definition=f'Final settled one qualifying {key} within 7 days of assignment.')
        if settle_override is not None: report=replace(report,settles_on=settle_override,measurement_definition=f'Final result for qualifying {key} within 7 days.')
        if report.measurement_definition is None: report=replace(report,measurement_definition=f'One distinct qualifying {key} within 7 days of an assigned ad click.')
        evid=replace(self.ds.evidence,deliveries=(delivery,),outcome_reports=(report,),secondary_reports=tuple(r for r in self.ds.evidence.secondary_reports if r.delivery_id==delivery.delivery_id and r.metric==request.secondary_metric))
        tables=dict(self.ds.tables); tables['case_scopes']=tuple(r for r in tables['case_scopes'] if r['scope_id']==delivery.scope_id)
        return replace(self.ds,tables=MappingProxyType(tables),evidence=evid),delivery,report

    def test_primary_cost_uses_decimal_and_provenance(self):
        req=next(r for r in self.ds.requests if r.case_id=='case_41')
        ds,d,report=self.single_delivery_view(req)
        c=compile_contract(req,self.ds.briefs[req.campaign_id]); result=evaluate_case(req,c,ds).primary
        self.assertEqual(result.status,ResultStatus.PASS)
        self.assertEqual(result.numerator,d.spend_usd)
        self.assertEqual(result.denominator,report.count)
        self.assertEqual(result.calculated_value,d.spend_usd/Decimal(report.count))
        self.assertIn('outcome:'+report.report_id,result.evidence_references)

    def test_forecast_report_is_not_treated_as_confirmed(self):
        req=next(r for r in self.ds.requests if r.case_id=='case_41')
        ds,delivery,report=self.single_delivery_view(req)
        forecast=replace(report,stage='forecast',measurement_definition='projected outcome within 7 days')
        view=replace(ds,evidence=replace(ds.evidence,outcome_reports=(forecast,)))
        result=evaluate_case(req,compile_contract(req,self.ds.briefs[req.campaign_id]),view).primary
        self.assertIn(result.status,(ResultStatus.PENDING,ResultStatus.UNAVAILABLE))
        self.assertIsNone(result.calculated_value)

    def test_repeated_calculation_is_deterministic(self):
        req=next(r for r in self.ds.requests if r.case_id=='case_41')
        view,_,_=self.single_delivery_view(req)
        contract=compile_contract(req,self.ds.briefs[req.campaign_id])
        first=evaluate_case(req,contract,view).primary
        second=evaluate_case(req,contract,view).primary
        self.assertEqual(first,second)

    def test_zero_outcomes_does_not_produce_zero_cost(self):
        req=next(r for r in self.ds.requests if r.case_id=='case_41')
        ds,_,_=self.single_delivery_view(req,count_override=0)
        result=evaluate_case(req,compile_contract(req,self.ds.briefs[req.campaign_id]),ds).primary
        self.assertIsNone(result.calculated_value); self.assertEqual(result.denominator,0)
        self.assertEqual(result.status,ResultStatus.UNAVAILABLE)

    def test_pending_report_is_not_zero(self):
        req=next(r for r in self.ds.requests if r.case_id=='case_41')
        ds,_,_=self.single_delivery_view(req,settle_override=req.as_of.replace(day=min(req.as_of.day+1,28)))
        result=evaluate_case(req,compile_contract(req,self.ds.briefs[req.campaign_id]),ds).primary
        self.assertIn(result.status,(ResultStatus.PENDING,ResultStatus.UNAVAILABLE))

    def test_multiple_delivery_outcomes_are_not_blindly_pooled(self):
        req=next(r for r in self.ds.requests if r.case_id=='case_41')
        result=evaluate_case(req,compile_contract(req,self.ds.briefs[req.campaign_id]),self.ds).primary
        self.assertEqual(result.status,ResultStatus.AMBIGUOUS)
        self.assertIn('deduplication',result.explanation)

    def test_net_value_with_missing_economic_basis_is_blocked(self):
        req=next(r for r in self.ds.requests if r.objective=='net_value')
        result=evaluate_case(req,compile_contract(req,self.ds.briefs[req.campaign_id]),self.ds).primary
        self.assertIn(result.readiness,(Readiness.MISSING_ECONOMIC_INPUT,Readiness.PENDING_EVIDENCE,Readiness.AMBIGUOUS_DEFINITION))
        self.assertIsNone(result.calculated_value)


    def test_secondary_operators_compare_unrounded_rates(self):
        req=next(r for r in self.ds.requests if r.case_id=='case_36')
        ds,d,_=self.single_delivery_view(req)
        report=next(r for r in ds.evidence.secondary_reports if r.delivery_id==d.delivery_id)
        report=replace(report,numerator=1,denominator=4,window_days=7)
        ds=replace(ds,evidence=replace(ds.evidence,secondary_reports=(report,)))
        le_pass=evaluate_secondary(replace(req,secondary_operator='<=',secondary_limit_pct=Decimal('25')),ds)
        le_fail=evaluate_secondary(replace(req,secondary_operator='<=',secondary_limit_pct=Decimal('24.99')),ds)
        ge_pass=evaluate_secondary(replace(req,secondary_operator='>=',secondary_limit_pct=Decimal('25')),ds)
        ge_fail=evaluate_secondary(replace(req,secondary_operator='>=',secondary_limit_pct=Decimal('25.01')),ds)
        self.assertEqual(le_pass.status,ResultStatus.PASS); self.assertEqual(ge_pass.status,ResultStatus.PASS)
        self.assertEqual(le_fail.status,ResultStatus.FAIL); self.assertEqual(ge_fail.status,ResultStatus.FAIL)
        self.assertEqual(le_pass.actual_value,Decimal('0.25'))


    def test_complete_net_value_uses_signed_contribution_and_explicit_incentive_basis(self):
        original=next(r for r in self.ds.requests if r.case_id=='case_36')
        req=replace(original,incentive_cost_usd=Decimal('0.55'),question=original.question+' Apply the $0.55 incentive per qualifying outcome.')
        ds,d,report=self.single_delivery_view(req)
        contract=compile_contract(req,self.ds.briefs[req.campaign_id])
        result=evaluate_case(req,contract,ds).primary
        contribution=Decimal('22')*Decimal(report.count)
        expected=contribution-d.spend_usd-Decimal('0.55')*Decimal(report.count)
        self.assertEqual(result.readiness,Readiness.READY)
        self.assertEqual(result.calculated_value,expected)
        self.assertIn('incentive_per_outcome',result.formula)

    def test_net_value_uses_explicit_per_outcome_economics_and_decimal(self):
        value=calculate_net_value(signed_contribution_total=Decimal('100.25'),media_spend=Decimal('12.10'),incentive_amount=Decimal('0.55'),qualifying_outcomes=3,incentive_basis='per_outcome')
        self.assertEqual(value,Decimal('86.50'))
        fixed=calculate_net_value(signed_contribution_total=Decimal('100.25'),media_spend=Decimal('12.10'),incentive_amount=Decimal('5.00'),qualifying_outcomes=3,incentive_basis='fixed_total')
        self.assertEqual(fixed,Decimal('83.15'))
        with self.assertRaises(ValueError): calculate_net_value(signed_contribution_total=Decimal(1),media_spend=Decimal(0),incentive_amount=Decimal(0),qualifying_outcomes=1,incentive_basis='unknown')

    def test_max_confirmed_objective_sums_only_resolved_reports(self):
        req=next(r for r in self.ds.requests if r.objective=='max_confirmed_outcomes')
        ds,_,report=self.single_delivery_view(req)
        contract=compile_contract(req,self.ds.briefs[req.campaign_id])
        result=evaluate_case(req,contract,ds).primary
        self.assertEqual(result.status,ResultStatus.PASS)
        self.assertEqual(result.calculated_value,Decimal(report.count))
        self.assertNotIn('forecast',result.metric_name)

    def test_live_mode_zero_tolerance_remains_unresolved_not_passed(self):
        req=next(r for r in self.ds.requests if r.case_id=='case_382')
        contract=compile_contract(req,self.ds.briefs[req.campaign_id])
        self.assertTrue(any(h.kind=='zero_tolerance' and h.value==0 for h in contract.hard_constraints))
        result=evaluate_case(req,contract,self.ds)
        zero=next(c for c in result.additional_constraints if c.category=='zero_tolerance')
        self.assertEqual(zero.status,ResultStatus.UNAVAILABLE)
        self.assertNotEqual(result.readiness,Readiness.READY)

    def test_minimum_outcomes_constraint_is_evaluated_or_blocked(self):
        req=next(r for r in self.ds.requests if 'Require at least' in r.question)
        ds,_,_=self.single_delivery_view(req,count_override=10)
        result=evaluate_case(req,compile_contract(req,self.ds.briefs[req.campaign_id]),ds)
        self.assertTrue(result.additional_constraints)
        self.assertIn(result.additional_constraints[0].status,(ResultStatus.PASS,ResultStatus.FAIL,ResultStatus.UNAVAILABLE))
        if result.additional_constraints[0].status is ResultStatus.PASS:
            self.assertGreaterEqual(result.additional_constraints[0].actual_value,Decimal(str(result.additional_constraints[0].threshold)))

    def test_zero_denominator_and_missing_measurement_are_not_zero(self):
        req=next(r for r in self.ds.requests if r.case_id=='case_36')
        ds,d,_=self.single_delivery_view(req)
        report=next(r for r in ds.evidence.secondary_reports if r.delivery_id==d.delivery_id)
        for invalid in (replace(report,denominator=0),replace(report,numerator=None)):
            view=replace(ds,evidence=replace(ds.evidence,secondary_reports=(invalid,)))
            self.assertEqual(evaluate_secondary(req,view).status,ResultStatus.UNAVAILABLE)

    def test_all_cases_receive_independent_readiness_and_unknown_gates_block(self):
        from campaign_ledger.contract_compiler import compile_dataset
        from campaign_ledger.metrics import assess_dataset
        cs=compile_dataset(self.ds.requests,self.ds.briefs); outcomes=assess_dataset(self.ds.requests,cs,self.ds)
        self.assertEqual(len(outcomes),500)
        self.assertTrue(all(r.readiness is not Readiness.READY or (r.primary.status in (ResultStatus.PASS,ResultStatus.FAIL) and r.secondary.status in (ResultStatus.PASS,ResultStatus.FAIL) and all(c.status in (ResultStatus.PASS,ResultStatus.FAIL) for c in r.additional_constraints)) for r in outcomes))
        self.assertTrue(all(r.secondary.status is not ResultStatus.PASS or r.secondary.actual_value is not None for r in outcomes))

if __name__=='__main__': unittest.main()
