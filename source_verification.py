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


# Deliberately bounded, explicit source-locator grammar. Never resolve a short
# hash prefix or infer a source for an unanchored number.
SIMPLE=r"(?:lines?|pages?|paragraphs?|rows?)"
TABLE=r"table\s*:?\s*\d+\s*(?:/\s*)?rows?\s*:?\s*"
RANGE=r"\d+(?:\s*[-–—]\s*\d+)?"
LOCATOR_PATTERN=(r"(?:`?"+SIMPLE+r"\s*:?\s*\d+(?:/part:\d+)?`?(?:\s*[-–—]\s*`?(?:"+SIMPLE+r"\s*:?\s*)?\d+`?)?|"+TABLE+RANGE+r"|sheet:[^;|\n]+?/row:\d+)")
def expand_locator(raw):
    """Expand explicit page/paragraph/row lists and ranges; retain canonical locators."""
    import re
    text=str(raw).replace("`","").strip()
    if re.fullmatch(r"sheet:.+/row:\d+(?:/part:\d+)?",text):return [text]
    result=[];prior=None
    for item in re.split(r"\s*;\s*|\s*,\s*|\s+and\s+",text,flags=re.I):
        item=item.strip()
        if not item:continue
        table=re.fullmatch(r"table\s*:?\s*(\d+)\s*(?:/\s*)?rows?\s*:?\s*(\d+)(?:\s*[-–—]\s*(\d+))?",item,re.I)
        simple=re.fullmatch(r"("+SIMPLE+r")\s*:?\s*(\d+)(/part:\d+)?(?:\s*[-–—]\s*(?:"+SIMPLE+r"\s*:?\s*)?(\d+))?",item,re.I)
        inherited=re.fullmatch(r"(\d+)(?:\s*[-–—]\s*(\d+))?",item) if prior else None
        if table:
            kind=f"table:{table[1]}/row";a=int(table[2]);b=int(table[3] or table[2]);part=""
        elif simple:
            kind=simple[1].lower().rstrip("s");a=int(simple[2]);b=int(simple[4] or simple[2]);part=simple[3] or ""
        elif inherited:
            kind=prior;a=int(inherited[1]);b=int(inherited[2] or inherited[1]);part=""
        else:
            result.append(item);prior=None;continue
        if not 0<a<=b or b-a>500 or len(result)+b-a+1>1000:return []
        result.extend(f"{kind}:{n}"+part for n in range(a,b+1));prior=kind
    return result

def adjacent_quote(report,index):
    """Only recognize an explicitly marked quotation immediately before a citation."""
    import re
    match=re.search(r'(?:“([^”\n]{3,500})”|"([^"\n]{3,500})")\s*[.,;:]?\s*\(?\s*$',report[max(0,index-520):index])
    return (match[1] or match[2]) if match else ""

def reference_candidates(report,source_names=None):
    """Recognize explicit source IDs/unique filenames and source-anchored locators."""
    import re
    source_names=source_names or {}
    by_name={}
    for sid,name in source_names.items():
        by_name.setdefault(str(name).casefold(),[]).append(sid)
    aliases={name:ids[0] for name,ids in by_name.items() if len(ids)==1}
    ids={str(sid).casefold():sid for sid in source_names}
    def resolve(source):
        source=source.strip().strip("`*[]").strip()
        return ids.get(source.casefold(),aliases.get(source.casefold(),source))
    base=r"(?:DOC|SYN)-[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*"
    tokens=sorted((name for name in source_names.values() if str(name).casefold() in aliases),key=len,reverse=True)
    file_pattern=r"[A-Za-z0-9_.-]+\.(?:pdf|txt|docx|xlsx|csv|eml|png|jpg|jpeg|tiff?)"
    source_pattern="(?:" + ("|".join(re.escape(n) for n in tokens)+"|" if tokens else "")+file_pattern+"|"+base+")"
    # Dify reports may wrap IDs and filenames in bold, brackets or inline code.
    wrap=r"(?:\*\*|`|\[)?"
    close=r"(?:\*\*|`|\])?"
    loc=re.compile(LOCATOR_PATTERN,re.I)
    sep=re.compile(r"\s*(?:[;,]|\band\b)\s*",re.I)
    bare=re.compile(RANGE+r"(?![\d/–—-]|\.\d)")
    seen=[]
    def overlaps(a,b):return any(a<y and b>x for x,y in seen)
    def entry(source,raw,a,b,syntax):
        return {"source_id":resolve(source),"locator":raw.strip("`"),"locators":expand_locator(raw),
                "syntax":syntax,"adjacent_quote":adjacent_quote(report,a)}
    # Markdown table writers escape the delimiter as \|. The escape is
    # formatting, not part of the source identifier; accept exactly that
    # optional delimiter escape while keeping ID and locator checks exact.
    for m in re.finditer(r"\[Source:\s*([^\]|]+?)\s*\\?\|\s*Locator:\s*([^\]]+)\]",report,re.I):
        seen.append(m.span());yield entry(m[1],m[2],*m.span(),"canonical")
    natural=re.compile(r"(?<![A-Za-z0-9_.-])"+wrap+r"(?P<source>"+source_pattern+r")"+close+r"\s*(?:[,·:]|\()\s*(?P<loc>"+LOCATOR_PATTERN+r")",re.I)
    for m in natural.finditer(report):
        if overlaps(*m.span()):continue
        source=m["source"];raw=m["loc"];seen.append(m.span());yield entry(source,raw,m.start(),m.end(),"explicit source locator")
        # Explicit locator continuations and bare numeric lists stay source-anchored.
        # Bare values require a preceding plural/range to avoid mistaking a year for a page.
        cursor=m.end()
        first=expand_locator(raw);plural=bool(re.match(r"`?(?:pages|paragraphs|lines|rows)\b",raw,re.I)) or len(first)>1
        kind=first[-1].rsplit(":",1)[0] if first else None
        while True:
            d=sep.match(report,cursor)
            if not d:break
            n=loc.match(report,d.end())
            if n:
                value=n.group();items=expand_locator(value);kind=items[-1].rsplit(":",1)[0] if items else None
                plural=bool(re.match(r"`?(?:pages|paragraphs|lines|rows)\b",value,re.I)) or len(items)>1
            elif plural and kind and (n:=bare.match(report,d.end())):
                value=kind+":"+n.group()
            else:break
            if overlaps(n.start(),n.end()):break
            seen.append(n.span());yield entry(source,value,n.start(),n.end(),"source-anchored locator list");cursor=n.end()
    # An inventory row must identify exactly one source in its first cell.
    offset=0;firstcell=re.compile(r"^\s*\|\s*"+wrap+r"("+source_pattern+r")"+close+r"\s*(?:\||[,·:])",re.I)
    for line in report.splitlines(keepends=True):
        h=firstcell.match(line)
        if h:
            sources={resolve(x.group()) for x in re.finditer(source_pattern,line,re.I)}
            if len(sources)==1:
                for m in loc.finditer(line):
                    a,b=offset+m.start(),offset+m.end()
                    if not overlaps(a,b):
                        seen.append((a,b));yield entry(h[1],m.group(),a,b,"inventory row locator")
        offset+=len(line)

def verify_report_references(report,evidence,source_names=None):
    """Verify cited original locators, not factual entailment or claim completeness."""
    index={(str(e.source_id),str(e.locator)) for e in evidence}
    normalized_units={(sid,single[0]) for sid,loc in index for single in [expand_locator(loc)] if len(single)==1}
    split_pages={(sid,loc.split("/part:",1)[0]) for sid,loc in normalized_units if "/part:" in loc}
    refs=[]
    for candidate in reference_candidates(report,source_names):
        locators=candidate.pop("locators")
        missing=[loc for loc in locators if (candidate["source_id"],loc) not in index and (candidate["source_id"],loc) not in normalized_units and (candidate["source_id"],loc) not in split_pages]
        refs.append({**candidate,"status":"LOCATOR FOUND" if locators and not missing else "REVIEW REQUIRED","missing_locators":missing})
    return {"references":refs,"count":len(refs),"unresolved":sum(r["status"]!="LOCATOR FOUND" for r in refs),
            "status":"REVIEW REQUIRED" if not refs or any(r["status"]!="LOCATOR FOUND" for r in refs) else "LOCATORS FOUND",
            "limitation":"Canonical and explicit page, paragraph, table/row and line citations, including wrapped IDs, unique filenames and bounded locator lists, checked. Uncited claims, quotations and factual entailment not verified."}
