"""Evaluate metric readiness and constraints for all scored cases."""
from __future__ import annotations
import argparse, json
from collections import Counter
from pathlib import Path
from campaign_ledger.contract_compiler import compile_dataset
from campaign_ledger.contracts import jsonable
from campaign_ledger.ingestion import load_dataset
from campaign_ledger.metrics import assess_dataset

def main() -> int:
    p=argparse.ArgumentParser(); p.add_argument('--dataset',type=Path,default=Path('dataset')); p.add_argument('--out',type=Path,default=Path('internal-artifacts')); a=p.parse_args()
    ds=load_dataset(a.dataset); contracts=compile_dataset(ds.requests,ds.briefs); results=assess_dataset(ds.requests,contracts,ds); a.out.mkdir(parents=True,exist_ok=True)
    with (a.out/'metric_readiness.jsonl').open('w',encoding='utf-8') as f:
        for r in results: f.write(json.dumps(jsonable(r),sort_keys=True)+"\n")
    byobj={};
    for r in results:
        obj=r.primary.objective; row=byobj.setdefault(obj,Counter()); row[r.readiness.value]+=1; row['primary_'+r.primary.status.value]+=1; row['secondary_'+r.secondary.status.value]+=1
    net_requests=[r for r in ds.requests if r.objective=='net_value']
    status_names=('pass','fail','pending','unavailable','ambiguous','not_applicable')
    primary_status={k:sum(r.primary.status.value==k for r in results) for k in status_names}
    secondary_status={k:sum(r.secondary.status.value==k for r in results) for k in status_names}
    missing_attribution_rules=sum(c.attribution_requirements.status.value!='resolved' for c in contracts)
    missing_contract_windows=sum(c.measurement_windows.status.value!='resolved' for c in contracts)
    net_briefs_with_net_contribution=len({c.campaign_id for c in contracts if c.objective.value.value=='net_value' and any('**primary metric**' in line.lower() and 'net contribution' in line.lower() for line in ds.briefs[c.campaign_id].markdown.splitlines())})
    lines=['# Metric readiness and constraint coverage','',f'- Cases assessed: {len(results)}',f'- Ready for future optimizer: {sum(r.readiness.value=="ready" for r in results)}',f'- Partially ready: {sum(r.readiness.value=="partially_ready" for r in results)}',f'- Pending evidence: {sum(r.readiness.value=="pending_evidence" for r in results)}',f'- Missing economic input: {sum(r.readiness.value=="missing_economic_input" for r in results)}',f'- Ambiguous definition: {sum(r.readiness.value=="ambiguous_definition" for r in results)}',f'- Unsupported calculation: {sum(r.readiness.value=="unsupported_calculation" for r in results)}',f'- Primary outcome evidence pending/unavailable: {sum(r.primary.readiness.value=="pending_evidence" for r in results)}',f'- Primary evidence ambiguous/cohort overlap: {sum(r.primary.status.value=="ambiguous" for r in results)}',f'- Cases requiring evidence, semantic, or economic clarification: {sum(r.readiness.value!="ready" for r in results)}',f'- Net-value requests missing structured outcome value: {sum(r.outcome_value_usd is None for r in net_requests)} / {len(net_requests)}',f'- Net-value requests missing structured incentive cost: {sum(r.incentive_cost_usd is None for r in net_requests)} / {len(net_requests)}',f'- Net-value requests with explicit per-ad signed contributions: {sum(bool(c.economics.signed_contributions) for c in contracts if c.objective.value.value=="net_value")} / {len(net_requests)}',f'- Net-value briefs with a net-contribution primary definition: {net_briefs_with_net_contribution} / 30',f'- Contracts without an explicit attribution-rule field: {missing_attribution_rules}',f'- Contracts without an explicit contract measurement window: {missing_contract_windows}','', '## By objective']
    for obj,counts in sorted(byobj.items()):
        lines += ['',f'### {obj}']+[f'- {k}: {v}' for k,v in sorted(counts.items())]
    lines += ['', '## Primary metric statuses']+[f'- {k}: {v}' for k,v in primary_status.items()]+['', '## Secondary constraint statuses']+[f'- {k}: {v}' for k,v in secondary_status.items()]+['', '## Evidence and constraint coverage', '', f'- Primary qualifying outcome unavailable or pending: {sum(r.primary.status in (r.primary.status.PENDING,r.primary.status.UNAVAILABLE) for r in results)}', f'- Primary aggregation ambiguous: {sum(r.primary.status.value=="ambiguous" for r in results)}', f'- Secondary measurements evaluated (pass or fail): {sum(r.secondary.status.value in ("pass","fail") for r in results)}', f'- Secondary blocked/pending/ambiguous: {sum(r.secondary.status.value not in ("pass","fail") for r in results)}', f'- Additional hard constraints extracted: {sum(len(r.additional_constraints) for r in results)}', f'- Additional hard constraints passing or failing: {sum(x.status.value in ("pass","fail") for r in results for x in r.additional_constraints)}', f'- Additional hard constraints unresolved: {sum(x.status.value not in ("pass","fail") for r in results for x in r.additional_constraints)}', '', '## Blocked cases (first reason)']
    lines += [f'- {r.case_id} ({r.primary.objective}): {r.readiness.value}: {r.readiness_reasons[0] if r.readiness_reasons else "not ready due unresolved constraint"}' for r in results if r.readiness.value!='ready']
    lines += ['', '## Limits', '', '- Secondary rates are evaluated at delivery level. Multiple delivery cohorts are not pooled because this dataset does not establish disjointness/overlap compatibility.', '- Additional hard constraints without a typed metric-to-evidence mapping remain unresolved; they never count as passing.', '- Net value remains blocked unless a per-outcome contribution and incentive basis is explicit. Request value fields without declared units are not treated as per-unit amounts.', '- The temporal resolver is the only source of selected outcome and secondary evidence versions.']
    (a.out/'metric_readiness.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    print(f"assessed={len(results)} ready={sum(r.readiness.value=='ready' for r in results)} blocked={sum(r.readiness.value!='ready' for r in results)}")
    return 0
if __name__=='__main__': raise SystemExit(main())
