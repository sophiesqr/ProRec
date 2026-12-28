"""Verify explicit source references and verbatim excerpts; not legal entailment."""
import unicodedata

def normalize(s):
    return " ".join(unicodedata.normalize("NFC",s).split())

def verify_claims(claims,evidence):
    index={}
    for e in evidence:
        index.setdefault((e.source_id,e.locator),[]).append(normalize(e.text))
    results=[]
    for claim in claims:
        refs=claim.get("citations") or []
        checks=[]
        for ref in refs:
            key=(ref.get("source_id"),ref.get("locator"))
            quote=ref.get("quote")
            exists=key in index
            matched=exists and isinstance(quote,str) and bool(normalize(quote)) and any(normalize(quote) in text for text in index[key])
            checks.append({"source_id":key[0],"locator":key[1],"source_exists":exists,"excerpt_matches":matched})
        results.append({"claim":claim.get("claim"),"citations":checks,"status":"EXCERPTS VERIFIED" if checks and all(c["excerpt_matches"] for c in checks) else "REVIEW REQUIRED","limitation":"Excerpt matching does not establish that a claim follows from the evidence."})
    return results


def verify_report_references(report,evidence):
    """Check native Markdown citations without claiming factual entailment."""
    import re
    index={(str(e.source_id),str(e.locator)) for e in evidence}
    refs=[]
    for m in re.finditer(r"\[Source:\s*([^\]|]+)\s*\|\s*Locator:\s*([^\]]+)\]",report):
        key=tuple(v.strip() for v in m.groups())
        refs.append({"source_id":key[0],"locator":key[1],"status":"LOCATOR FOUND" if key in index else "REVIEW REQUIRED"})
    return {"references":refs,"count":len(refs),"unresolved":sum(r["status"]!="LOCATOR FOUND" for r in refs),"status":"REVIEW REQUIRED" if not refs or any(r["status"]!="LOCATOR FOUND" for r in refs) else "LOCATORS FOUND","limitation":"Only explicit citation syntax checked; uncited claims, quotations and factual entailment not verified."}
