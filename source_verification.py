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


def reference_candidates(report):
    """Recognize canonical citation markup and the live workflow's DOC line/page citations."""
    import re
    seen=[]
    for m in re.finditer(r"\[Source:\s*([^\]|]+)\s*\|\s*Locator:\s*([^\]]+)\]",report):
        seen.append((m.start(),m.end()))
        source,locator=(v.strip() for v in m.groups())
        yield {"source_id":source,"locator":locator,"locators":[locator],"syntax":"canonical"}
    natural=r"(?<![A-Za-z0-9-])((?:DOC|SYN)-[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*)\s*,\s*(lines?|pages?)\s*:?\s*(\d+)(?:\s*[-–—]\s*(\d+))?(?![\d-])"
    for m in re.finditer(natural,report,re.I):
        if any(a<=m.start()<b for a,b in seen):continue
        source,kind,start,end=m.groups();kind=kind.casefold().rstrip("s")
        first=int(start);last=int(end) if end else first
        # Avoid exhausting resources or assuming a reversed/huge range is valid.
        locs=[f"{kind}:{n}" for n in range(first,last+1)] if 0<first<=last and last-first<200 else []
        display=f"{kind}:{first}"+(f"–{last}" if end else "")
        yield {"source_id":source,"locator":display,"locators":locs,"syntax":"line/page citation"}

def verify_report_references(report,evidence):
    """Verify the cited original locator(s); this does not verify factual entailment."""
    index={(str(e.source_id),str(e.locator)) for e in evidence}
    refs=[]
    for candidate in reference_candidates(report):
        locators=candidate.pop("locators")
        missing=[loc for loc in locators if (candidate["source_id"],loc) not in index]
        refs.append({**candidate,"status":"LOCATOR FOUND" if locators and not missing else "REVIEW REQUIRED","missing_locators":missing})
    return {"references":refs,"count":len(refs),"unresolved":sum(r["status"]!="LOCATOR FOUND" for r in refs),
            "status":"REVIEW REQUIRED" if not refs or any(r["status"]!="LOCATOR FOUND" for r in refs) else "LOCATORS FOUND",
            "limitation":"Canonical and explicit line/page citations checked; uncited claims, quotations and factual entailment not verified."}
