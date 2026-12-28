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


def expand_locator(raw):
    """Expand explicit original page/line ranges; keep other canonical locators exact."""
    import re
    result=[]
    for item in str(raw).split(";"):
        item=item.strip().replace("`","")
        m=re.fullmatch(r"(lines?|pages?)\s*:?\s*(\d+)(/part:\d+)?(?:\s*[-–—]\s*(?:(?:lines?|pages?)\s*:?\s*)?(\d+))?",item,re.I)
        if not m:
            if item:result.append(item)
            continue
        kind=m[1].casefold().rstrip("s");start=int(m[2]);last=int(m[4]) if m[4] else start
        if not 0<start<=last or last-start>500:return []
        result.extend(f"{kind}:{i}"+(m[3] or "") for i in range(start,last+1))
    return result

def adjacent_quote(report,index):
    """Only recognize an explicitly marked quotation immediately before a citation."""
    import re
    match=re.search(r'(?:“([^”\n]{3,500})”|"([^"\n]{3,500})")\s*[.,;:]?\s*\(?\s*$',report[max(0,index-520):index])
    return (match[1] or match[2]) if match else ""

def reference_candidates(report,source_names=None):
    """Recognize canonical, natural, and inline-code line/page citations."""
    import re
    source_names=source_names or {}
    by_name={}
    for source_id,name in source_names.items():
        by_name.setdefault(name,[]).append(source_id)
    aliases={name:ids[0] for name,ids in by_name.items() if len(ids)==1}
    def resolve(source):
        source=source.strip().strip("`").strip()
        return aliases.get(source,source)
    base=r"(?:DOC|SYN)-[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*"
    tokens=sorted(aliases,key=len,reverse=True)
    file_pattern=r"[A-Za-z0-9_.-]+\.(?:pdf|txt|docx|xlsx|csv|eml|png|jpg|jpeg|tiff?)"
    source_pattern="(?:"+("|".join(re.escape(n) for n in tokens)+"|" if tokens else "")+file_pattern+"|"+base+")"
    loc_pattern=r"`?(?P<kind>lines?|pages?)\s*:?\s*(?P<start>\d+)`?(?:\s*[-–—]\s*`?(?:(?:lines?|pages?)\s*:?\s*)?(?P<end>\d+)`?)?(?![\d-])"
    seen=[]
    for m in re.finditer(r"\[Source:\s*([^\]|]+)\s*\|\s*Locator:\s*([^\]]+)\]",report):
        seen.append((m.start(),m.end()))
        source,locator=(v.strip().strip("`") for v in m.groups())
        yield {"source_id":resolve(source),"locator":locator,"locators":expand_locator(locator),"syntax":"canonical","adjacent_quote":adjacent_quote(report,m.start())}
    def entry(source,m):
        kind=m["kind"].casefold().rstrip("s");first=int(m["start"]);last=int(m["end"]) if m["end"] else first
        locs=[f"{kind}:{n}" for n in range(first,last+1)] if 0<first<=last and last-first<200 else []
        return {"source_id":resolve(source),"locator":f"{kind}:{first}"+(f"–{last}" if m["end"] else ""),
                "locators":locs,"syntax":"line/page citation"}
    natural=re.compile(r"(?<![A-Za-z0-9-])`?(?P<source>"+source_pattern+r")`?\s*,\s*"+loc_pattern,re.I)
    locator=re.compile(loc_pattern,re.I)
    for m in natural.finditer(report):
        if any(a<=m.start()<b for a,b in seen):continue
        seen.append((m.start(),m.end()))
        yield dict(entry(m["source"],m),adjacent_quote=adjacent_quote(report,m.start()))
        # Additional locators separated by semicolons/commas inherit only the
        # immediately stated source, not a source across unrelated sentences.
        cursor=m.end()
        while True:
            sep=re.match(r"\s*[;,]\s*",report[cursor:])
            if not sep:break
            n=locator.match(report,cursor+sep.end())
            if not n:break
            seen.append((n.start(),n.end()));yield entry(m["source"],n);cursor=n.end()
    # A document-inventory row with exactly one explicit source ID/name in its
    # first cell can cite that document's locators without repeating its name.
    offset=0
    firstcell=re.compile(r"^\s*\|\s*`?("+source_pattern+r")`?\s*\|",re.I)
    for line in report.splitlines(keepends=True):
        h=firstcell.match(line)
        if h:
            sources={resolve(x.group()) for x in re.finditer(source_pattern,line,re.I)}
            if len(sources)==1:
                for m in locator.finditer(line):
                    absolute=offset+m.start()
                    if not any(a<=absolute<b for a,b in seen):
                        seen.append((absolute,offset+m.end()));yield entry(h[1],m)
        offset+=len(line)

def verify_report_references(report,evidence,source_names=None):
    """Verify cited original locators, not factual entailment or claim completeness."""
    index={(str(e.source_id),str(e.locator)) for e in evidence}
    normalized_units={(sid,single[0]) for sid,loc in index for single in [expand_locator(loc)] if len(single)==1}
    split_pages={(sid,loc.split("/part:",1)[0]) for sid,loc in normalized_units if loc.startswith("page:") and "/part:" in loc}
    refs=[]
    for candidate in reference_candidates(report,source_names):
        locators=candidate.pop("locators")
        missing=[loc for loc in locators if (candidate["source_id"],loc) not in index and (candidate["source_id"],loc) not in normalized_units and (candidate["source_id"],loc) not in split_pages]
        refs.append({**candidate,"status":"LOCATOR FOUND" if locators and not missing else "REVIEW REQUIRED","missing_locators":missing})
    return {"references":refs,"count":len(refs),"unresolved":sum(r["status"]!="LOCATOR FOUND" for r in refs),
            "status":"REVIEW REQUIRED" if not refs or any(r["status"]!="LOCATOR FOUND" for r in refs) else "LOCATORS FOUND",
            "limitation":"Canonical and explicit line/page citations, including inline-code and unique filename references, checked. Uncited claims, quotations and factual entailment not verified."}
