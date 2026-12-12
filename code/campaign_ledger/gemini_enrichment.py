"""Fail-closed optional Gemini enrichment seam; never called by compilation."""
from __future__ import annotations
import hashlib, json, os, sqlite3, time, urllib.error, urllib.request
from pathlib import Path
from typing import Any

MODEL = "gemini-3.8-flash"
SCHEMA_VERSION = "contract-enrichment-v1"
ALLOWED_FIELDS = {"counting_unit", "attribution_requirements", "measurement_windows", "hard_constraints", "allocation_restrictions", "test_requirements", "forecast_assumptions"}

class EnrichmentDisabled(RuntimeError): pass
class InvalidEnrichment(ValueError): pass

def validate_response(raw: str, allowed: set[str], source_text: str) -> dict[str, Any]:
    try: data=json.loads(raw)
    except json.JSONDecodeError as e: raise InvalidEnrichment("response is not JSON") from e
    if not isinstance(data,dict) or set(data)!={"fields"} or not isinstance(data["fields"],list): raise InvalidEnrichment("unexpected response shape")
    for item in data["fields"]:
        if not isinstance(item,dict) or set(item)!={"field","value","evidence_excerpt"}: raise InvalidEnrichment("unexpected field shape")
        if item["field"] not in allowed: raise InvalidEnrichment("field is not unresolved/allowed")
        if not isinstance(item["evidence_excerpt"],str) or item["evidence_excerpt"] not in source_text: raise InvalidEnrichment("evidence excerpt not present in source")
    return data

class GeminiEnricher:
    def __init__(self, cache: Path, daily_budget: int | None = None):
        self.cache=cache; self.budget=daily_budget if daily_budget is not None else int(os.getenv("CAMPAIGN_LEDGER_GEMINI_DAILY_BUDGET","0"))
        if self.budget < 0: raise ValueError("daily budget must be nonnegative")
    def enrich(self, prompt: str, unresolved_fields: set[str], source_text: str) -> dict[str,Any]:
        allowed=unresolved_fields & ALLOWED_FIELDS
        if not allowed: return {"fields":[]}
        if not os.getenv("GEMINI_API_KEY") or os.getenv("CAMPAIGN_LEDGER_GEMINI_QUOTA_VERIFIED") != "1" or self.budget <= 0:
            raise EnrichmentDisabled("API key, verified quota, and positive daily budget are required")
        digest=hashlib.sha256((MODEL+SCHEMA_VERSION+prompt+"\0"+source_text+"\0"+",".join(sorted(allowed))).encode()).hexdigest()
        self.cache.parent.mkdir(parents=True,exist_ok=True)
        db=sqlite3.connect(self.cache); db.execute("CREATE TABLE IF NOT EXISTS cache (hash TEXT PRIMARY KEY, response TEXT, usage TEXT)")
        found=db.execute("SELECT response FROM cache WHERE hash=?",(digest,)).fetchone()
        if found: db.close(); return validate_response(found[0],allowed,source_text)
        day=time.strftime("%Y-%m-%d",time.gmtime()); used=db.execute("SELECT COUNT(*) FROM cache WHERE hash LIKE ?",("budget:"+day+"%",)).fetchone()[0]
        # Budget ledger is stored separately so cache hits do not consume quota.
        db.execute("CREATE TABLE IF NOT EXISTS usage (day TEXT, hash TEXT PRIMARY KEY, calls INTEGER, prompt_tokens INTEGER, output_tokens INTEGER, total_tokens INTEGER, error TEXT)")
        used=db.execute("SELECT COUNT(*) FROM usage WHERE day=?",(day,)).fetchone()[0]
        if used>=self.budget: db.close(); raise EnrichmentDisabled("daily request budget exhausted")
        schema={"type":"OBJECT","properties":{"fields":{"type":"ARRAY","items":{"type":"OBJECT","properties":{"field":{"type":"STRING","enum":sorted(allowed)},"value":{},"evidence_excerpt":{"type":"STRING"}},"required":["field","value","evidence_excerpt"],"propertyOrdering":["field","value","evidence_excerpt"]}}},"required":["fields"]}
        body={"contents":[{"parts":[{"text":prompt+"\nSource:\n"+source_text}]}],"generationConfig":{"responseMimeType":"application/json","responseSchema":schema}}
        request=urllib.request.Request(f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent",data=json.dumps(body).encode(),headers={"Content-Type":"application/json","x-goog-api-key":os.environ["GEMINI_API_KEY"]},method="POST")
        last=""; usage={}
        for attempt in range(3):
            try:
                with urllib.request.urlopen(request,timeout=30) as response: payload=json.loads(response.read())
                text=payload["candidates"][0]["content"]["parts"][0]["text"]; usage=payload.get("usageMetadata",{})
                parsed=validate_response(text,allowed,source_text); break
            except urllib.error.HTTPError as e:
                bodytext=e.read().decode("utf-8","replace"); last=f"HTTP {e.code}"
                if e.code==429 and "quota" in bodytext.lower(): break
                if e.code not in (429,500,502,503,504) or attempt==2: break
                time.sleep(0.5*(2**attempt))
            except (urllib.error.URLError, TimeoutError, KeyError, IndexError, json.JSONDecodeError, InvalidEnrichment) as e:
                last=type(e).__name__
                if isinstance(e,InvalidEnrichment) or attempt==2: break
                time.sleep(0.5*(2**attempt))
        else: parsed=None
        if "parsed" not in locals(): parsed=None
        usage_values=(int(usage.get("promptTokenCount",0)),int(usage.get("candidatesTokenCount",0)),int(usage.get("totalTokenCount",0)))
        if parsed is None:
            db.execute("INSERT OR REPLACE INTO usage VALUES (?,?,?,?,?,?,?)",(day,digest,1,*usage_values,last or "request failed")); db.commit(); db.close(); raise EnrichmentDisabled("Gemini request failed safely: "+(last or "unknown error"))
        db.execute("INSERT INTO cache VALUES (?,?,?)",(digest,json.dumps(parsed),json.dumps(usage))); db.execute("INSERT OR REPLACE INTO usage VALUES (?,?,?,?,?,?,?)",(day,digest,1,*usage_values,"")); db.commit(); db.close(); return parsed
