"""Compile all scored requests to internal JSONL and a coverage summary."""
from __future__ import annotations
import argparse, json
from collections import Counter
from pathlib import Path
from campaign_ledger.contract_compiler import compile_dataset
from campaign_ledger.contracts import jsonable
from campaign_ledger.ingestion import load_dataset

def main() -> int:
    p=argparse.ArgumentParser(); p.add_argument("--dataset",type=Path,default=Path("dataset")); p.add_argument("--out",type=Path,default=Path("internal-artifacts")); a=p.parse_args()
    ds=load_dataset(a.dataset); contracts=compile_dataset(ds.requests,ds.briefs); a.out.mkdir(parents=True,exist_ok=True)
    with (a.out/"campaign_contracts.jsonl").open("w",encoding="utf-8") as f:
        for c in contracts: f.write(json.dumps(jsonable(c),ensure_ascii=False,sort_keys=True)+"\n")
    objectives=Counter(c.objective.value.value for c in contracts); ops=Counter(c.secondary_operator.value.value for c in contracts)
    statuses=Counter(c.status.value for c in contracts)
    units=Counter(c.counting_unit.value.outcome_unit.value if hasattr(c.counting_unit.value,"outcome_unit") else "unknown" for c in contracts)
    windows=Counter(w.purpose.value for c in contracts for w in c.measurement_windows.value)
    hard=Counter(h.kind for c in contracts for h in c.hard_constraints)
    alloc=Counter(k for c in contracts for k,v in (("complete_block",c.allocation.complete_block), ("no_partial",c.allocation.no_partial_allocation), ("positive_net_value",c.allocation.positive_net_value_only)) if v.value)
    econ=Counter(k for c in contracts for k,v in (("outcome_value_usd",c.economics.outcome_value_usd),("incentive_cost_usd",c.economics.incentive_cost_usd)) if v.status.value=="not_stated")
    needs=sum(c.needs_gemini_enrichment for c in contracts)
    report=["# Campaign contract coverage", "",f"- Total requests: {len(contracts)}",f"- Compiled contracts: {len(contracts)}",f"- Fully resolved: {statuses['fully_resolved']}",f"- Partially resolved: {statuses['partially_resolved']}",f"- Unresolved: {statuses['unresolved']}",f"- Conflicted: {statuses['conflicted']}","", "## Objective counts"]+[f"- {k}: {v}" for k,v in sorted(objectives.items())]+["", "## Counting unit classifications"]+[f"- {k}: {v}" for k,v in sorted(units.items())]+["", "## Explicit question window counts"]+[f"- {k}: {v}" for k,v in sorted(windows.items())]+["", "## Secondary operator counts"]+[f"- {k}: {v}" for k,v in sorted(ops.items())]+["", "## Allocation rule counts"]+[f"- {k}: {v}" for k,v in sorted(alloc.items())]+["", "## Extra hard constraints"]+[f"- {k}: {v}" for k,v in sorted(hard.items())]+["", "## Missing economic assumptions"]+[f"- {k}: {v}" for k,v in sorted(econ.items())]+["",f"- Cases with creative requirement: {sum(c.creative.requested for c in contracts)}",f"- Cases with test/experiment mention: {sum(c.tests.mentioned for c in contracts)}",f"- Cases requiring Gemini enrichment: {needs}", "", "## Unresolved semantic cases", ""]
    report += [f"- {c.case_id}: {', '.join(c.unresolved_fields)} ({'; '.join(c.ambiguities)})" for c in contracts if c.unresolved_fields or c.status.value=="conflicted"] or ["- None"]
    (a.out/"contract_coverage.md").write_text("\n".join(report)+"\n",encoding="utf-8")
    print(f"compiled={len(contracts)} fully_resolved={statuses['fully_resolved']} partial={statuses['partially_resolved']} unresolved={statuses['unresolved']} conflicted={statuses['conflicted']} gemini={needs}")
    return 0
if __name__=="__main__": raise SystemExit(main())
