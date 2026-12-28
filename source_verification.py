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
