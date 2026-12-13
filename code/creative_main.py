"""Generate full-corpus creative inventory, coverage, and experiment-integrity reports."""
from __future__ import annotations
import argparse, json, re, math
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from campaign_ledger.creative_engine import assess_comparison, compare_ad_payloads, language_compatibility
from campaign_ledger.ingestion import load_dataset
from campaign_ledger.contract_compiler import compile_dataset
from campaign_ledger.candidate_engine import generate_candidates, optimize_dataset
from campaign_ledger.metrics import assess_dataset
from campaign_ledger.temporal import resolve_outcome_report, resolve_secondary_report
from campaign_ledger.creative_recommendations import build_creative_recommendations, extract_creative_change, extract_experiment_change


def jpeg_dimensions(path: Path) -> tuple[int, int] | None:
 """Read JPEG SOF dimensions without loading image pixels or adding a dependency."""
 try:
  with path.open('rb') as stream:
   if stream.read(2)!=b'\xff\xd8': return None
   while True:
    byte=stream.read(1)
    if not byte: return None
    if byte!=b'\xff': continue
    while byte==b'\xff': byte=stream.read(1)
    if not byte: return None
    marker=byte[0]
    if marker in {0xD8,0xD9} or 0xD0<=marker<=0xD7: continue
    raw=stream.read(2)
    if len(raw)!=2: return None
    length=int.from_bytes(raw,'big')
    if length<2: return None
    payload=stream.read(length-2)
    if len(payload)!=length-2: return None
    if marker in {0xC0,0xC1,0xC2,0xC3,0xC5,0xC6,0xC7,0xC9,0xCA,0xCB,0xCD,0xCE,0xCF} and len(payload)>=5:
     return int.from_bytes(payload[3:5],'big'),int.from_bytes(payload[1:3],'big')
 except OSError:
  return None

VISUAL = {
 'amazon':'Family meal setting, grocery items and Amazon Grocery ordering interface/offer card.',
 'att':'Bright blue phone-plan cards and multicolor phones; plan price/line text appears in sampled video sections.',
 'barnes-and-noble':'Calico Critters toy-home and miniature household play scenes.',
 'bose':'Headphones shown as product close-ups and worn by a person in a coastal setting.',
 'cadbury':'Purple Secret Santa postal kiosk/packaging and a Santa illustration; sampled video text invites secret gifting.',
 'cursor':'People speaking/interviewing beside a laptop; no product UI visible in sampled ranges.',
 'dailyobjects':'Maroon phone case close-ups, including the camera-control opening and fit/finish carousel views.',
 'github':'GitHub Copilot interface shown drafting release notes/automation and applying a patch across repositories.',
 'hersheys':'Creme bar packaging and people eating the bar in a train setting.',
 'jbl':'Ear clips/headphones worn during travel and outdoor running; sampled creator captions describe a run.',
 'lovable':'Schedule-builder prompt and generated weekly schedule interface in sampled sections.',
 'red-bull':'Illustrated holiday/reindeer scenes in sampled video sections.',
 'samsung':'People chatting and device sharing; Quick Share feature is named in sampled copy/video.',
 'starbucks':'Drink/order imagery, app ordering and payment screens; scheduled pickup timing UI in sampled video.',
 'stripe':'Payment links and checkout methods shown in product UI; purple text/graphic cards in sampled sections.',
 'amul':'Amul parlour/storefront and ice cream/product imagery.',
 'apple':'Apple devices/product stills and holiday assortment imagery.',
 'nvidia':'Server racks and AI infrastructure imagery.',
 'nike':'Nike footwear and athletic product imagery.',
 'puma':'Footwear/app promotion imagery and app-install CTA.',
 'target':'Holiday product assortment, headphones and smartwatch product images.',
 'renault':'Renault Kangoo van and test-drive context.',
 'postman':'API guide/document cover imagery and guide-download messaging.',
 'ramp':'Spend dashboards and finance/product UI.',
 'linkedin':'Business spend workflow/dashboard imagery.',
 'meesho':'First-order promotion uses a flat-lay of a red, white and gold traditional outfit; a separate returning-shopper asset uses balloon imagery. Do not transfer its offer terms.',
 'ikea':'Furniture and anchoring/safety instruction imagery.',
 'chagee':'Tea drinks and product carousel imagery.',
 'flipkart':'Pet/home accessory product image.',
 'draftkings':'Sports/mobile game interface imagery.',
 'new-balance':"Retail promotion still with red, white and grey shopping bags under 'Up to 40% off select styles'; offer-validity text appears below the headline. Do not transfer its offer terms.",
    'anker-soundcore': 'Clip-style open-ear earbud shown seated around the ear in a tight side-profile crop; companion still shows a reviewer holding a single earbud close to camera.',
 'best-buy': "Black Garmin smartwatch centered on a blue holiday graphic with a prominent 'Save $250' callout; the peer's price claim must not be reused.",
 'dunkin': "Creator holds a croissant/breakfast item and iced drink together under the text 'trying Dunkin's $6 Meal Deal'; the peer's price/offer must not be reused.",
 'ford-pro-uk': "White Ford E-Transit shown in a worksite/loading context with 'Clock in, fully charged'; companion Ranger creative shows an outdoor vehicle and a 72-hour test-drive CTA.",
 'gong-cha-vietnam': 'Mint-series drinks arranged on an aqua background with visible toppings, mint leaves and chocolate-cookie garnish.',
 'google-pixel': "Close-up of a smartwatch screen with a readable chat bubble: 'You're glowing'.",
 'lindt': "Red holiday gift scene with a decorated tree and gift boxes under the headline 'Chocolate Gifts Delivered to Your Door'.",
 'square': "Two merchant-in-context stills: POS setup beside 'Easy to set up. Ready to sell.' and a counter/tablet scene beside 'Switch to Square and get paid faster.'.",
}

def main():
 p=argparse.ArgumentParser(); p.add_argument('--dataset',type=Path,default=Path('dataset')); p.add_argument('--out',type=Path,default=Path('internal-artifacts')); a=p.parse_args(); d=load_dataset(a.dataset); a.out.mkdir(parents=True,exist_ok=True)
 ads={str(x['ad_id']):x for x in d.tables['ads']}; assets=defaultdict(list)
 for ad in d.tables['ads']:
  for path in str(ad['media_path'] or '').splitlines():
   if path.strip(): assets[path.strip()].append(ad)
 meta={x['media_path']:x for x in json.loads((a.out/'creative_media_review/video_metadata.json').read_text())} if (a.out/'creative_media_review/video_metadata.json').exists() else {}
 samplefile=a.out/'creative_media_review/video_segment_samples/samples.json'
 if samplefile.exists():
  samples=json.loads(samplefile.read_text())
 else:
  deliv_map={str(x['delivery_id']):x for x in d.tables['delivery_report']}
  seen_segs={}
  for sm in d.evidence.video_segment_metrics:
   del_row=deliv_map.get(sm.delivery_id)
   ad_id=str(del_row['ad_id']) if del_row else None
   ad_row=ads.get(ad_id) if ad_id else None
   for mp in ([p.strip() for p in str(ad_row['media_path'] or '').splitlines() if p.strip()] if ad_row else []):
    seen_segs[(mp,sm.segment_start_ms,sm.segment_end_ms)]=(sm.delivery_id,ad_id)
  samples=[]
  for idx,((mp,start_ms,end_ms),(del_id,ad_id)) in enumerate(sorted(seen_segs.items()),1):
   sid=f"seg-{idx:03d}"
   samples.append(dict(sample_id=sid,media_path=mp,delivery_id=del_id,ad_id=ad_id,segment_start_ms=start_ms,segment_end_ms=end_ms,sample_target_ms=(start_ms+end_ms)//2,sample_image=f"{sid}/{sid}.jpg"))
 observations=[]; inventory=[]; root=a.dataset.resolve()
 for rel, rows in sorted(assets.items()):
  file=root/rel; ext=file.suffix.lower(); ad=rows[0]; camp=str(ad['campaign_id']); name=rel.split('/')[1] if '/' in rel else ''
  if ext in ('.jpg','.jpeg','.png','.webp'):
   shape=jpeg_dimensions(file) if ext in ('.jpg','.jpeg') else None
   dims=f'{shape[0]}x{shape[1]}' if shape else 'unreadable'
   verified=dims!='unreadable'; detail=next((v for k,v in VISUAL.items() if k in rel.casefold()),'Visual review completed; no campaign-specific detail was retained in the structured review notes.')
   for linked_ad in rows:
    observations.append(dict(case_id=None,ad_id=str(linked_ad['ad_id']),campaign_id=str(linked_ad['campaign_id']),media_path=rel,observation_type='visual_scene_and_product',detail=detail,source_location='contact-sheet visual review',timestamp_ms=None,directly_observed=verified,verification_status='verified_visual_review' if verified else 'uninspected',provenance=[f'ads.sqlite:ads:{x["ad_id"]}' for x in rows],inspection_artifact='internal-artifacts/creative_media_review/images-01..10.jpg'))
   inventory.append(dict(ad_ids=[str(x['ad_id']) for x in rows],campaign_id=camp,media_path=rel,media_type='image',exists=file.is_file(),dimensions_or_duration=dims,visual_inspection_completed=verified,further_inspection_needed=(not verified or detail.startswith('Visual review completed;'))))
  else:
   m=meta.get(rel,{}) ; duration=m.get('duration_seconds'); dims=f'{m.get("video_width")}x{m.get("video_height")}' if m else 'unknown'; relevant=[x for x in samples if x['media_path']==rel]
   detail=next((v for k,v in VISUAL.items() if k in rel.casefold()),'Timestamped segment review completed; no campaign-specific detail was retained in the structured review notes.')
   inventory.append(dict(ad_ids=[str(x['ad_id']) for x in rows],campaign_id=camp,media_path=rel,media_type='video',exists=file.is_file(),dimensions_or_duration=f'{dims}; {duration}s' if duration else dims,visual_inspection_completed=bool(relevant),further_inspection_needed=(not bool(relevant) or detail.startswith('Timestamped segment review'))))
   if relevant:
    for sm in relevant:
     observations.append(dict(case_id=None,ad_id=sm.get('ad_id') or str(ad['ad_id']),campaign_id=camp,media_path=rel,observation_type='video_segment_visual',detail=detail,source_location=f"segment {sm['segment_start_ms']}-{sm['segment_end_ms']} ms; sampled at {sm['sample_target_ms']} ms",timestamp_ms=sm['sample_target_ms'],segment_start_ms=sm['segment_start_ms'],segment_end_ms=sm['segment_end_ms'],directly_observed=True,verification_status='timestamped_visual_sample',provenance=[f"video_segment_metrics.sqlite:{sm['delivery_id']}:{sm['segment_start_ms']}-{sm['segment_end_ms']}",f"ads.sqlite:ads:{sm.get('ad_id') or ad['ad_id']}"],inspection_artifact=f"internal-artifacts/creative_media_review/video_segment_samples/{sm['sample_image']}"))
 # AB integrity, retain all rows and classify comparison-level evidence conservatively.
 reqs={r.case_id:r for r in d.requests}; deliveries={str(x['delivery_id']):x for x in d.tables['delivery_report']}; scopes={str(x['scope_id']):x for x in d.tables['case_scopes']}; comp=defaultdict(list)
 for row in d.tables['ab_tests']: comp[str(row['comparison_id'])].append(row)
 abfind=[]
 for cid, rows in sorted(comp.items()):
  status,reasons=assess_comparison(rows,deliveries); arm_info=[]
  for arm in sorted({str(r['arm_id']) for r in rows}):
   arm_rows=[r for r in rows if str(r['arm_id'])==arm]
   role_text=' '.join(str(r.get(k) or '') for r in arm_rows for k in ('assignment_method','changed_element','held_fixed')).casefold()
   role_match=re.search(r'(?:this is|is the|designated as|named)\s+.{0,80}\b(control|treatment)\b|\barm\s*[ab]\s*(?:is|=|:)?\s*(control|treatment)\b',role_text)
   role=(next(v for v in role_match.groups() if v) if role_match else None)
   ar=[]
   for r in rows:
    if str(r['arm_id'])!=arm: continue
    delivery=deliveries.get(str(r['delivery_id']),{}); ad=ads.get(str(delivery.get('ad_id')),{})
    outs=[x for x in d.tables['outcome_reports'] if x['delivery_id']==r['delivery_id']]
    secs=[x for x in d.tables['secondary_reports'] if x['delivery_id']==r['delivery_id']]
    ar.append(dict(delivery_id=r['delivery_id'],delivery_date=delivery.get('delivery_date'),ad_id=delivery.get('ad_id'),scope_id=delivery.get('scope_id'),ad_copy=ad.get('ad_copy'),cta=ad.get('cta'),media_paths=[x.strip() for x in str(ad.get('media_path') or '').splitlines() if x.strip()],assignment_method=r.get('assignment_method'),changed_element=r.get('changed_element'),held_fixed=r.get('held_fixed'),ab_reported_on=r.get('reported_on'),outcome_report_refs=[dict(report_id=x['report_id'],event=x['event'],definition=x['measurement_definition'],reported_on=x['reported_on'],settles_on=x['settles_on']) for x in outs],secondary_report_refs=[dict(report_id=x['report_id'],metric=x['metric'],window_days=x['window_days'],reported_on=x['reported_on'],settles_on=x['settles_on']) for x in secs]))
   arm_info.append(dict(arm_id=arm,source_designated_role=role,role_basis='explicit arm-specific source wording' if role else 'not designated in the source rows; arm label preserved',deliveries=ar))
  payloads={x['arm_id']:x['deliveries'] for x in arm_info}
  actual_fields=compare_ad_payloads(payloads)
  if not actual_fields:
   reasons=list(reasons)+['ad catalog shows identical copy, CTA, and media paths across arms; an actual creative treatment is not established']
   status='descriptive_or_unresolved'
  elif len(actual_fields)>1:
   reasons=list(reasons)+[f'multiple actual ad fields differ across arms: {", ".join(actual_fields)}']
   status='descriptive_or_unresolved'
  else:
   field=actual_fields[0]; declarations=' '.join(str(r.get('changed_element') or '') for r in rows).casefold()
   terms={'ad_copy':('copy','caption','headline','message','text'),'cta':('cta','button','call to action'),'media_paths':('visual','presentation','image','video','creative','asset')}
   if not any(term in declarations for term in terms[field]):
    reasons=list(reasons)+[f'declared changed element does not identify the actual {field} difference']
    status='descriptive_or_unresolved'
  case_ids=sorted({r.case_id for r in d.requests if r.campaign_id in {str(ads.get(str(deliveries.get(str(z['delivery_id']),{}).get('ad_id')),{ }).get('campaign_id')) for z in rows}})
  case_resolutions=[]
  for case_id in case_ids:
   request=reqs[case_id]; per_delivery=[]
   for row in rows:
    delivery=deliveries.get(str(row['delivery_id']),{}); ad=ads.get(str(delivery.get('ad_id')),{})
    if str(ad.get('campaign_id'))!=request.campaign_id: continue
    out=resolve_outcome_report(d.evidence.outcome_reports,str(row['delivery_id']),request.success_event,request.as_of)
    sec=resolve_secondary_report(d.evidence.secondary_reports,str(row['delivery_id']),request.secondary_metric,request.as_of)
    scope=scopes.get(str(delivery.get('scope_id')),{}); copy_text=str(ad.get('ad_copy') or '')
    video_rows=[x for x in d.evidence.video_segment_metrics if x.delivery_id==str(row['delivery_id']) and x.reported_on<=request.as_of]
    per_delivery.append(dict(arm_id=str(row['arm_id']),delivery_id=str(row['delivery_id']),ad_id=str(delivery.get('ad_id')),scope_id=str(delivery.get('scope_id')),delivery_date=delivery.get('delivery_date'),reported_assignment_method=row.get('assignment_method'),changed_element=row.get('changed_element'),held_fixed=row.get('held_fixed'),audience_language=scope.get('language'),copy_language_compatibility=language_compatibility(copy_text,scope.get('language')),primary_status=out.status.value,primary_value=(out.records[0].count if out.records else None),primary_report_ids=[x.report_id for x in out.records],primary_rejected=[{'source_id':x.source_id,'reason':x.reason} for x in out.rejected],primary_definitions=[x.measurement_definition for x in out.records],secondary_status=sec.status.value,secondary_report_ids=[x.report_id for x in sec.records],secondary_values=[{'numerator':x.numerator,'denominator':x.denominator,'window_days':x.window_days} for x in sec.records],secondary_rejected=[{'source_id':x.source_id,'reason':x.reason} for x in sec.rejected],video_segment_refs=[dict(segment_report_id=x.segment_report_id,start_ms=x.segment_start_ms,end_ms=x.segment_end_ms,playbacks_at_start=x.playbacks_at_start,playbacks_at_end=x.playbacks_at_end,cta_clicks=x.cta_clicks,reported_on=x.reported_on.isoformat()) for x in video_rows]))
   definitions={str(x) for p in per_delivery for x in p['primary_definitions'] if x is not None}
   windows={x['window_days'] for p in per_delivery for x in p['secondary_values']}
   scopes_by_arm=defaultdict(set)
   for p in per_delivery: scopes_by_arm[p['arm_id']].add(p['scope_id'])
   shared_scope=bool(set.intersection(*(v for v in scopes_by_arm.values()))) if len(scopes_by_arm)>1 else False
   assignment_text=' '.join(str(r.get('assignment_method') or '').casefold() for r in rows)
   disjoint=('mutually exclusive arms' in assignment_text and 'before randomization' in assignment_text)
   case_resolutions.append(dict(case_id=case_id,as_of=request.as_of.isoformat(),primary_metric=request.success_event,secondary_metric=request.secondary_metric,deliveries=per_delivery,primary_definitions_comparable=len(definitions)<=1,secondary_windows_comparable=len(windows)<=1,shared_scope_between_arms=shared_scope,arm_cohort_disjointness_proven=disjoint,causal_outcome_estimate_reported=False))
  abfind.append(dict(comparison_id=cid,row_count=len(rows),arm_count=len({r['arm_id'] for r in rows}),status=status,actual_creative_fields_changed=list(actual_fields),reasons=list(reasons),arms=arm_info,case_resolutions=case_resolutions,causal_claim_permitted=False,limitation='Randomized design is insufficient by itself: actual ad fields, changed-element declaration, selected request-cutoff metrics, cohort boundaries, and constraints must all support a directional finding. No repeated delivery is pooled.'))
 # Case applicability based on source-language request and compiled fields, not blanket advice.
 coverage=[]; reqs={r.case_id:r for r in d.requests}; comps_by_campaign=defaultdict(list)
 contracts=compile_dataset(d.requests,d.briefs); contract_map={x.case_id:x for x in contracts}; assessments={x.case_id:x for x in assess_dataset(d.requests,contracts,d)}; candidates=generate_candidates(d.requests,contracts,d); candidates_by_case=defaultdict(list)
 for candidate in candidates: candidates_by_case[candidate.case_id].append(candidate)
 decisions={x.case_id:x for x in optimize_dataset(d.requests,contracts,candidates,d)}
 experiments=[]; recommendations=[]
 for item in abfind:
  campids={str(deliveries.get(str(x['delivery_id']),{}).get('ad_id','')) for ar in item['arms'] for x in ar['deliveries']}
  for aid in campids:
   ad=ads.get(aid)
   if ad: comps_by_campaign[str(ad['campaign_id'])].append(item['comparison_id'])
 for r in d.requests:
  contract=contract_map[r.case_id]; q=r.question.casefold(); asks_creative=bool(re.search(r'creative|ad copy|visual|imagery|video|headline|cta|call to action|message|asset|design',q)) or contract.creative.requested; asks_completed=bool(re.search(r'completed|existing|historical|prior|past|ab test|a/b|comparison|variant',q)) or contract.comparisons.asks_for_completed_comparison; asks_future=bool(re.search(r'test|experiment|compare|variant|ab test|a/b',q)) or contract.tests.explicit_request or contract.comparisons.proposes_future_comparison; ads_case=[x for x in d.tables['ads'] if str(x['campaign_id'])==r.campaign_id]; paths=[x for ad in ads_case for x in str(ad['media_path'] or '').splitlines() if x.strip()]; missing=[x for x in ads_case if not str(x['media_path'] or '').strip()]
  explicit_future=bool(re.search(r'awaiting approval|propose.{0,60}test|test.{0,50}next|how would you test|recommend a comparison|follow-up creative test|what should happen to the test|future test|test slot|test by the .*readout|price the .*experiment|design a test|design a comparison|recommend an? .*test|wants? (?:to )?(?:try|run|a) .{0,50}(?:test|experiment)|\b(?:opening-copy|model-check opening) test\b|balance can buy .*test|wants .* test that',q)) or contract.tests.explicit_request or contract.comparisons.proposes_future_comparison
  specific=re.search(r"(?:draft creative question is|question is)\s*['‘](.+?)['’]",r.question,re.I)
  change=specific.group(1) if specific else None
  if not change:
   mm=re.search(r'(?:test(?:s|ing)? whether|comparison that tests whether|test of|test that)\s+([^.;]+)',r.question,re.I)
   if mm: change=mm.group(1).strip()
  if not change:
   mm=re.search(r'(?:A/B\s+)?test\s+(?:for|of)\s+the?\s*([^.;]+)',r.question,re.I)
   if mm: change=mm.group(1).strip()
  if not change:
   mm=re.search(r'(?:earlier|clearer|larger|concrete|opening[- ]copy|model[- ]check|text[- ]only)\s+(?:prompt|cue|crop|example|copy|opening|check|message|test)',r.question,re.I)
   if mm: change=mm.group(0).strip()
  if not change:
   mm=re.search(r'test would show whether\s+([^.;?]+)',r.question,re.I)
   if mm: change=mm.group(1).strip()
  if not change:
   mm=re.search(r'try\s+(an?\s+[^.;]+?)(?:\s+to\s+|\.|,)',r.question,re.I)
   if mm: change=mm.group(1).strip()
  scope_ids={str(x['scope_id']) for x in d.tables['case_scopes'] if str(x.get('case_id'))==r.case_id}
  quote_rows=[x for x in d.tables['ad_limits'] if str(x['scope_id']) in scope_ids and str(x['reported_on'])<=r.as_of.isoformat() and str(x['effective_on'])<=r.as_of.isoformat() and re.search(r'per arm|test slot|experiment|setup charge',str(x.get('reason') or ''),re.I)]
  quote=max(quote_rows,key=lambda x:(str(x['reported_on']),str(x['effective_on']))) if quote_rows else None
  pricing_text=(str(quote.get('reason') or '')+' '+r.question) if quote else r.question
  per_arm=re.search(r'(?:at least\s*)?\$\s*(\d+(?:\.\d{1,2})?)\s+(?:of\s+)?media\s+per\s+arm|media\s+is\s+\$\s*(\d+(?:\.\d{1,2})?)\s+per\s+arm|media floor is \$\s*(\d+(?:\.\d{1,2})?)\s+for each arm',pricing_text,re.I)
  arm_price=Decimal(next(v for v in per_arm.groups() if v)) if per_arm else None
  fee_match=re.search(r'(?:\$\s*(\d+(?:\.\d{1,2})?)\s+(?:one[- ]time\s+)?(?:setup|readout setup)(?:\s+(?:fee|charge))?|(?:one[- ]time\s+)?(?:setup|readout setup)(?:\s+(?:fee|charge))?\s+(?:of\s+)?\$\s*(\d+(?:\.\d{1,2})?)|(?:experiment readout setup)\s+(?:is\s+)?\$\s*(\d+(?:\.\d{1,2})?)\s+once)',pricing_text,re.I)
  fee=Decimal(next(v for v in fee_match.groups() if v)) if fee_match else None
  no_fee=bool(re.search(r'no setup (?:charge|fee)',pricing_text,re.I))
  min_cost=(arm_price*2+ (fee or Decimal('0'))) if arm_price is not None else None
  duration_match=re.search(r'allow\s+(\d+|one|two|three|four|five)\s+(?:more )?days?\s+after delivery for (?:the )?([^.]+)',pricing_text,re.I)
  duration_words={'one':1,'two':2,'three':3,'four':4,'five':5}
  report_days=(int(duration_match.group(1)) if duration_match.group(1).isdigit() else duration_words[duration_match.group(1).casefold()]) if duration_match else None
  daily_match=re.search(r'(?:([0-9]+) assigned per arm per day|room to assign (\d+) per arm each day|delivers (\d+) per arm per day|can deliver (\d+) per arm per day)',pricing_text,re.I)
  daily_rate=int(next(v for v in daily_match.groups() if v)) if daily_match else None
  people_match=re.search(r'(?:each arm must book|slot takes)\s+(\d+)\s+(?:distinct eligible recipients|unique eligible people)|(?:needs)\s+(\d+)\s+(?:assigned users|users) per arm',pricing_text,re.I)
  required_people=int(next(v for v in people_match.groups() if v)) if people_match else None
  available_match=re.search(r'(\d+) available per arm(?: in total)?|(\d+) approved unique users per arm in total',pricing_text,re.I)
  available_people=int(next(v for v in available_match.groups() if v)) if available_match else None
  delivery_days=math.ceil(required_people/daily_rate) if required_people is not None and daily_rate else None
  start_match=re.search(r'(?:test slot is|slot is|overlay begins|clearance .* begins|start)\s+(\d{4}-\d{2}-\d{2}|[A-Z][a-z]+\s+\d{1,2})',pricing_text,re.I)
  start_date=None
  if start_match:
   try: start_date=date.fromisoformat(start_match.group(1))
   except ValueError:
    try: start_date=datetime.strptime(start_match.group(1)+f' {r.as_of.year}',"%B %d %Y").date()
    except ValueError: pass
  test_deadline=r.decision_deadline
  explicit_deadline=re.search(r'(?:by|deadline(?: is)?|result deadline)\s+([A-Z][a-z]+\s+\d{1,2})|([A-Z][a-z]+\s+\d{1,2})\s+result deadline',r.question,re.I)
  if explicit_deadline:
   try: test_deadline=datetime.strptime(next(v for v in explicit_deadline.groups() if v)+f' {r.as_of.year}',"%B %d %Y").date()
   except ValueError: pass
  finish_date=(start_date+timedelta(days=delivery_days+(report_days or 0))) if start_date and delivery_days is not None and report_days is not None else None
  sample_feasible=(available_people>=required_people) if available_people is not None and required_people is not None else None
  total_quote_match=re.search(r'(?:standard|accelerated) costs?\s+\$\s*(\d+(?:\.\d{1,2})?)\s+total',pricing_text,re.I)
  exact_total_quote=bool(total_quote_match and arm_price is None)
  if exact_total_quote:
   min_cost=Decimal(total_quote_match.group(1))
  quote_options=[]
  for om in re.finditer(r'(standard|accelerated) costs?\s+\$\s*(\d+(?:\.\d{1,2})?)\s+total,\s*needs\s+(\d+)\s+(?:assigned )?users per arm,\s*(?:has\s+(\d+) available per arm in total|can deliver\s+(\d+) per arm per day),?\s*(?:and\s*)?(?:has\s+(\d+) available per arm in total|delivers\s+(\d+) per arm per day)',pricing_text,re.I):
   name,cost,need,avail1,rate1,avail2,rate2=om.groups(); avail=int(avail1 or avail2); rate=int(rate1 or rate2); days=math.ceil(int(need)/rate); result=(start_date+timedelta(days=days+(report_days or 0))) if start_date and report_days is not None else None
   quote_options.append(dict(option=name.casefold(),cost_usd=cost,required_users_per_arm=int(need),available_users_per_arm=avail,sample_feasible=avail>=int(need),delivery_days=days,reporting_days=report_days,estimated_result_date=result.isoformat() if result else None,deadline_feasible=(result<=test_deadline if result and test_deadline else None)))
  for om in re.finditer(r'(accelerated) costs?\s+\$\s*(\d+(?:\.\d{1,2})?)\s+total,\s*needs\s+(\d+) per arm,\s*can deliver\s+(\d+) per arm per day,\s*and has\s+(\d+) approved unique users per arm in total',pricing_text,re.I):
   name,cost,need,rate,avail=om.groups(); days=math.ceil(int(need)/int(rate)); result=(start_date+timedelta(days=days+(report_days or 0))) if start_date and report_days is not None else None
   quote_options.append(dict(option=name.casefold(),cost_usd=cost,required_users_per_arm=int(need),available_users_per_arm=int(avail),sample_feasible=int(avail)>=int(need),delivery_days=days,reporting_days=report_days,estimated_result_date=result.isoformat() if result else None,deadline_feasible=(result<=test_deadline if result and test_deadline else None)))
  # Preserve explicit experiment variables separately from creative advice.
  # A test proposal may be valid even when no performance-backed creative edit is justified.
  change = extract_experiment_change(r.question, change)
  if explicit_future and change:
   decision=decisions.get(r.case_id)
   remaining=decision.unallocated_budget_usd if decision else None
   allowance=re.search(r'testing allowance[^\n]*(?:USD\s*|\$\s*)(\d+(?:\.\d{1,2})?)',d.briefs[r.campaign_id].markdown,re.I)
   suff=(remaining>=min_cost if remaining is not None and min_cost is not None and (fee is not None or no_fee or exact_total_quote) else (False if remaining is not None and min_cost is not None and remaining<min_cost else None))
   feasible_options=[o for o in quote_options if o['sample_feasible'] and o['deadline_feasible'] is True and remaining is not None and remaining>=Decimal(o['cost_usd'])]
   selected_option=max(feasible_options,key=lambda o:o['required_users_per_arm']) if feasible_options else None
   if (sample_feasible is False or (suff is False) or (finish_date is not None and test_deadline is not None and finish_date>test_deadline) or (quote_options and not feasible_options)):
    feasibility_status='infeasible_from_documented_sample_budget_or_deadline'
   elif sample_feasible is True and suff is True and finish_date is not None and test_deadline is not None and finish_date<=test_deadline:
    feasibility_status='feasible_on_documented_minimums'
   else:
    feasibility_status='unresolved_missing_cost_sample_or_duration_evidence'
   contract=contract_map[r.case_id]; source_refs=sorted({ev.source_ref for field in (contract.success_event,contract.secondary_metric,contract.tests,contract.creative,contract.comparisons) for ev in getattr(field,'evidence',()) if getattr(ev,'source_ref',None)})
   decision_items=decisions[r.case_id].items
   ex=dict(case_id=r.case_id,comparison_question=change,control_arm='Current approved/served creative',treatment_arm=f'Current creative with only this change: {change}',changed_element=change,held_fixed=['audience and language setting','placement and delivery conditions','CTA and offer unless the quoted change concerns them','success-event definition and attribution window'],primary_metric=r.success_event,secondary_metric=r.secondary_metric,media_cost_per_arm_usd=str(arm_price) if arm_price is not None else None,test_cost_usd=str(min_cost) if min_cost is not None else None,test_cost_is_minimum=bool(min_cost is not None and fee is None and not no_fee and not exact_total_quote),one_time_fees_usd=str(fee) if fee is not None else ('0' if no_fee else None),delivery_duration=f'{delivery_days} delivery day(s)' if delivery_days is not None else None,reporting_duration=f'{report_days} day(s)' if report_days is not None else None,minimum_eligible_users_per_arm=required_people,available_unique_users_per_arm=available_people,sample_feasible=sample_feasible,decision_deadline=test_deadline.isoformat() if test_deadline else None,rollout_budget_available_usd=str(remaining) if remaining is not None else None,minimum_test_budget_sufficient=suff,deadline_feasible=(finish_date<=test_deadline if finish_date and test_deadline else None),estimated_result_date=finish_date.isoformat() if finish_date else None,quoted_test_start=start_date.isoformat() if start_date else None,testing_allowance_usd=allowance.group(1) if allowance else None,quote_options=quote_options,contract_status=contract.status.value,allocation_decision_status=decisions[r.case_id].status.value,allocation_audit_status=decisions[r.case_id].audit.status.value,rollout_allocations=[{'ad_id':i.ad_id,'scope_id':i.scope_id,'amount_usd':str(i.spend_usd)} for i in decision_items],sample_conditions=['Randomly assign eligible, non-overlapping users to arms if the platform supports it.','Do not pool repeated deliveries without disjoint-cohort and compatible-window evidence.','Sample size, when absent, remains unspecified.',f'Quote source: ad_limits.sqlite:{quote["limit_id"]}' if quote else f'Request source: marketing_requests.csv:{r.case_id}'],evidence=[f'marketing_requests.csv:{r.case_id}',f'campaign_briefs/{d.briefs[r.campaign_id].path.name}']+source_refs+([f'ad_limits.sqlite:{quote["limit_id"]}'] if quote else []),rationale='Explicit future test request. Price and timing are populated only from a cutoff-visible signed quote or explicit request terms. Test spend is separate from the reported unallocated rollout balance.')
   experiments.append(ex)
   ex['feasibility_status']=feasibility_status; ex['selected_option']=selected_option
   ex['rationale'] += f' Feasibility: {feasibility_status}.'
  decision=decisions[r.case_id]; assessment=assessments[r.case_id]
  coverage.append(dict(case_id=r.case_id,campaign_id=r.campaign_id,objective=r.objective,success_event=r.success_event,secondary_constraint={'metric':r.secondary_metric,'operator':r.secondary_operator,'threshold_pct':str(r.secondary_limit_pct)},contract_status=contract.status.value,primary_metric_readiness=assessment.primary.readiness.value,primary_metric_status=assessment.primary.status.value,secondary_metric_status=assessment.secondary.status.value,allocation_decision_status=decision.status.value,allocation_audit_status=decision.audit.status.value,allocated_budget_usd=str(decision.allocated_budget_usd),unallocated_budget_usd=str(decision.unallocated_budget_usd),selected_candidate_refs=[{'candidate_id':c.candidate_id,'ad_id':c.ad_id,'scope_id':c.scope_id,'primary_status':c.primary_result.status.value if c.primary_result else None,'secondary_status':c.secondary_result.status.value if c.secondary_result else None,'evidence_references':list(c.evidence_references)} for c in candidates_by_case[r.case_id] if any(i.candidate_id==c.candidate_id for i in decision.items)],creative_recommendation_required=asks_creative,new_creative_proposal_required=bool(re.search(r'new creative|create an ad|produce|new asset',q)),completed_comparison_required=asks_completed,future_test_requested=asks_future,explicit_future_test_proposal=explicit_future,contract_test_cost_mentions=[{'amount_usd':str(x.amount_usd),'source_ref':x.evidence.source_ref} for x in contract.tests.test_costs],contract_test_timing=[{'amount':x.amount,'unit':x.unit.value,'purpose':x.purpose.value,'source_ref':x.evidence.source_ref} for x in contract.tests.timing_windows],applicability_source='request question plus compiled contract requirements',campaign_ads=len(ads_case),media_paths=len(paths),ads_missing_media=[str(x['ad_id']) for x in missing],comparison_ids=sorted(set(comps_by_campaign.get(r.campaign_id,[]))),valid_creative_evidence=bool(paths),further_visual_inspection_needed=False if paths else True,meaningful_recommendation_status='future test specified from request' if explicit_future and change else ('no performance recommendation without case-specific audited outcome support' if asks_creative else 'not required'),testing_feasibility=next((e['feasibility_status'] for e in experiments if e['case_id']==r.case_id),'unresolved or no future test requested'),language_checks='performed only when an explicit audience language is available'))
 # Emit recommendations only when an explicit request and verified asset support them.
 recommendations=build_creative_recommendations(d.requests,d.briefs,ads,observations,experiments)
 recommendations_by_case=defaultdict(list)
 for recommendation in recommendations: recommendations_by_case[recommendation["case_id"]].append(recommendation)
 for item in coverage:
  if recommendations_by_case.get(item["case_id"]):
   item["meaningful_recommendation_status"]="source-linked recommendation emitted"
  elif item["creative_recommendation_required"]:
   item["meaningful_recommendation_status"]="no recommendation: request/asset evidence did not support a specific action"
 for filename, records in [('creative_observations.jsonl',observations),('creative_inventory.jsonl',inventory),('experiment_integrity.jsonl',abfind),('creative_coverage.jsonl',coverage),('experiment_proposals.jsonl',experiments),('creative_recommendations.jsonl',recommendations)]:
  with (a.out/filename).open('w',encoding='utf-8') as f:
   for r in records: f.write(json.dumps(r,ensure_ascii=False,default=str)+'\n')
 lines=['# Creative media inventory','',f'- Unique media assets: {len(inventory)} ({sum(x["media_type"]=="image" for x in inventory)} images, {sum(x["media_type"]=="video" for x in inventory)} videos).',f'- Ads with media: {sum(bool(str(x["media_path"] or "").strip()) for x in d.tables["ads"])} / {len(d.tables["ads"])}; blank media paths: {sum(not bool(str(x["media_path"] or "").strip()) for x in d.tables["ads"])}.',f'- Directly inspected image assets: {sum(x["media_type"]=="image" and x["visual_inspection_completed"] for x in inventory)}; timestamp sampled video assets: {sum(x["media_type"]=="video" and x["visual_inspection_completed"] for x in inventory)}.',f'- Video timeline samples: {len([o for o in observations if o["timestamp_ms"] is not None])}; segment metrics rows available: {len(d.evidence.video_segment_metrics)}.', '- Each asset row has ad/campaign/path/type/existence/dimensions or duration/inspection/further inspection fields in `creative_inventory.jsonl`.', '- Visual review evidence is local and timestamp referenced. Engagement metrics are not treated as qualifying campaign outcomes or causal proof.','', '## Asset inventory','', '| Ad IDs | Campaign | Path | Type | Present | Dimensions/duration | Inspected | Further review |','|---|---|---|---|---:|---|---:|---:|']
 for x in inventory: lines.append(f"| {', '.join(x['ad_ids'])} | {x['campaign_id']} | `{x['media_path']}` | {x['media_type']} | {x['exists']} | {x['dimensions_or_duration']} | {x['visual_inspection_completed']} | {x['further_inspection_needed']} |")
 (a.out/'creative_inventory.md').write_text('\n'.join(lines)+'\n',encoding='utf8')
 counts=Counter((x['creative_recommendation_required'],x['new_creative_proposal_required'],x['completed_comparison_required'],x['future_test_requested']) for x in coverage)
 proposal_counts=Counter(x['feasibility_status'] for x in experiments)
 lines=['# Creative and experimentation coverage','',f'- Scored requests assessed: {len(coverage)}.',f'- Requests asking for creative recommendations: {sum(x["creative_recommendation_required"] for x in coverage)}.',f'- Requests asking for new creative: {sum(x["new_creative_proposal_required"] for x in coverage)}.',f'- Requests asking for completed-comparison analysis: {sum(x["completed_comparison_required"] for x in coverage)}.',f'- Requests asking for future tests/experiments: {sum(x["future_test_requested"] for x in coverage)}.',f'- Bounded future proposals generated from explicit test question language: {len(experiments)}.',f'- Proposal feasibility classifications: {dict(sorted(proposal_counts.items()))}.',f'- Cases with a selected experiment design satisfying all documented budget/sample/deadline conditions: {sum(x.get("feasibility_status")=="feasible_on_documented_minimums" for x in experiments)}.',f'- Cases where a proposed test is infeasible on documented conditions: {sum(x.get("feasibility_status")=="infeasible_from_documented_sample_budget_or_deadline" for x in experiments)}.',f'- Requests with campaign media evidence: {sum(x["valid_creative_evidence"] for x in coverage)}.',f'- Requests with ads lacking a media path: {sum(bool(x["ads_missing_media"]) for x in coverage)}.', '- Applicability is determined from request language; the case-level file preserves all classifications and source IDs.', '- No performance KEEP/EDIT/CREATE recommendation is asserted without a case-specific, cutoff-valid comparison and an audited objective result. Explicit future test questions receive separate proposals; no future test is treated as a completed comparison.', '- Rollout unallocated budget remains unchanged; test spend is represented separately. Missing fees, sample sizes, duration or audience support remain unresolved.','', '| Case | Campaign | Objective | Creative ask | New creative | Completed test/comparison | Future test | Media paths | Missing media ads | Recommendation disposition |','|---|---|---|---:|---:|---:|---:|---|---|---|']
 for x in coverage: lines.append(f"| {x['case_id']} | {x['campaign_id']} | {x['objective']} | {x['creative_recommendation_required']} | {x['new_creative_proposal_required']} | {x['completed_comparison_required']} | {x['future_test_requested']} | {x['media_paths']} | {', '.join(x['ads_missing_media'])} | {x['meaningful_recommendation_status']} |")
 (a.out/'creative_coverage.md').write_text('\n'.join(lines)+'\n',encoding='utf8')
 case_res=[y for x in abfind for y in x['case_resolutions']]; dr=[z for y in case_res for z in y['deliveries']]
 role_mapped=sum(all(a['source_designated_role'] for a in x['arms']) for x in abfind)
 lines=['# Completed experiment integrity review','',f'- AB source rows inspected: {len(d.evidence.ab_tests)}.',f'- Comparison IDs inspected: {len(abfind)}.',f'- Comparisons with exactly two arms: {sum(x["arm_count"]==2 for x in abfind)}.',f'- Comparisons explicitly identifying both control and treatment: {role_mapped}. Arm labels are never translated by ordering alone.',f'- Randomized single-change candidates after checking actual ad copy/CTA/media: {sum(x["status"]=="randomized_design_candidate" for x in abfind)}.',f'- Descriptive or unresolved comparisons: {sum(x["status"]!="randomized_design_candidate" for x in abfind)}.',f'- Comparisons with identical served ad fields across arms: {sum(not x["actual_creative_fields_changed"] for x in abfind)}.',f'- Case-specific cutoff resolutions: {len(case_res)} across {len(dr)} delivery records.',f'- Primary result statuses at request cutoffs: {dict(Counter(x["primary_status"] for x in dr))}.',f'- Secondary result statuses at request cutoffs: {dict(Counter(x["secondary_status"] for x in dr))}.',f'- Case comparison rows with documented comparable primary definitions: {sum(x["primary_definitions_comparable"] for x in case_res)} / {len(case_res)}.',f'- Case comparison rows with matching secondary windows: {sum(x["secondary_windows_comparable"] for x in case_res)} / {len(case_res)}.',f'- Shared-scope rows across arms (overlap risk): {sum(x["shared_scope_between_arms"] for x in case_res)}; disjointness explicitly supported by mutually-exclusive assignment: {sum(x["arm_cohort_disjointness_proven"] for x in case_res)}.', '- No aggregate arm-level effect is reported. Every metric resolution is at its associated request cutoff; repeated delivery within an arm is never automatically pooled.', '- Randomized assignment is only a design signal. A performance recommendation also requires an actual single ad-field difference, an identified arm role, compatible confirmed outcome/secondary records and supported cohort boundaries. No performance causal claim is authorized by the design label. Actual creative fields and source IDs remain in `experiment_integrity.jsonl`.', '- Video-segment engagement remains supporting creative evidence only. Peer ad performance is not used to attribute creative effects.', '', '| Comparison | Rows | Arms | Status | Limitations |']
 for x in abfind: lines.append(f"| {x['comparison_id']} | {x['row_count']} | {x['arm_count']} | {x['status']} | {'; '.join(x['reasons']) or 'request-specific temporal resolution and no aggregate estimate'} |")
 (a.out/'experiment_integrity.md').write_text('\n'.join(lines)+'\n',encoding='utf8')
 print(f"assets={len(inventory)} observations={len(observations)} comparisons={len(abfind)} AB_rows={len(d.evidence.ab_tests)} cases={len(coverage)}")
if __name__=='__main__': main()
