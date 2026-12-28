"""Conservative numbered-request candidate inventory, independent of model summaries.
No synthetic completeness claims; only explicit markers within supplied request text.
"""
import math,re
from collections import Counter,defaultdict
from report_focus import model_tables,table_kind

ITEM=re.compile(r"(?im)^\s*(?:(?:Request|Item|No\.)\s+)?(?:\(?([1-9]\d{0,2}(?:\.\d{1,3})*)[.)]|\(([1-9]\d{0,2})\))\s+(\S[^\n]*)")
def numbered_items(requests):
    items=[]
    for e in requests:
        for m in ITEM.finditer(e.text):
            number=m[1] or m[2]
            excerpt=m[3].strip()
            if len(excerpt)<8:continue
            items.append({"source_id":e.source_id,"locator":e.locator,"marker":number,
                          "text":excerpt[:1500],"start":m.start(),"end":m.end()})
    return items

GENERIC={"any","all","each","documents","document","records","record","created","transmitted","applicable","period","between","referencing","memorializing","constituting","concerning","provide","production","request","requested","copies","including","date","dated","dates","january","february","march","april","may","june","july","august","september","october","november","december"}

def candidate_tokens(text):
    from evidence_batching import terms
    return {t for t in terms(text) if t not in GENERIC and not t.isdigit() and len(t)>2}

def add_ranked_candidates(items,production,limit=5):
    """Sparse term postings; every hit is a retrieval lead, never responsiveness."""
    from targeted_evidence import identifiers
    postings=defaultdict(list)
    for i,e in enumerate(production):
        for t in candidate_tokens(e.text)|identifiers(e.text):postings[t].append(i)
    n=len(production)
    for item in items:
        query=candidate_tokens(item["text"]);exact=identifiers(item["text"]);scores=defaultdict(float)
        for t in sorted(query|exact):
            hits=postings.get(t,[])
            if not hits:continue
            # Generic boilerplate has little discriminating value; exact IDs remain.
            if t not in exact and len(hits)>max(20,n*.60):continue
            weight=(5 if t in exact else 1)+math.log((n+1)/(len(hits)+1))
            for i in hits:scores[i]+=weight
        ranked=sorted(scores,key=lambda i:(-scores[i],production[i].source_id,production[i].locator))
        seen=set();selected=[]
        for i in ranked:
            e=production[i]
            if e.source_id in seen:continue
            seen.add(e.source_id);selected.append({"source_id":e.source_id,"locator":e.locator});
            if len(selected)>=limit:break
        item["lexical_candidate_count"]=len(ranked);item["candidate_locations"]=selected

def numbered_request_review(requests,draft,production=()):
    items=numbered_items(requests)
    add_ranked_candidates(items,list(production))
    rows=[]
    for _,_,header,body in model_tables(draft or ""):
        if table_kind(header)=="reconciliation":rows.extend(body)
    # A row count is not an item mapping. Compare only counts; never infer that
    # a particular item is covered or not covered from grouped model wording.
    grouped=bool(items and len(rows)<len(items))
    return {"scope":"Local inventory of explicit numbered item candidates in request text, not a guarantee that all requests were parsed. Word list numbering, subparts, definitions and repeated numbers may need review. Model row count is not proof of one-to-one mapping. Ranked candidate locators are lexical/identifier retrieval leads only; a request copy or unrelated source can match. No match never proves absence.",
            "items":items,"candidate_count":len(items),"model_reconciliation_rows":len(rows),
            "by_source":dict(Counter(item["source_id"] for item in items)),
            "status":"POSSIBLE GROUPING OR OMITTED ITEM-LEVEL ANALYSIS — REVIEW REQUIRED" if grouped else "ITEM-LEVEL COMPLETENESS NOT VERIFIED",
            "requires_review":grouped}
