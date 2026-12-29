"""Conservative numbered-request candidate inventory, independent of model summaries.
No synthetic completeness claims; only explicit markers within supplied request text.
"""
import math,re
from collections import Counter,defaultdict
from report_focus import model_tables,table_kind

ITEM=re.compile(r"(?im)^\s*(?:(?:Request|Item|No\.)\s+)?(?:\(?([1-9]\d{0,2}(?:\.\d{1,3})*)[.)]|\(([1-9]\d{0,2})\))\s+(\S[^\n]*)")
SECTION=re.compile(r"(?im)^\s*(?:(?:[IVX]+|\d+)[.)]\s*)?(definitions(?: and instructions)?|instructions(?: to custodian)?|scope(?: of request)?|records requested|requested records|documents requested|requested documents|records sought|documents sought|requested public records|public records requested|public records request|requests?|request items|part [IVX0-9]+[. :–—-]+[A-Za-z][^\r\n]{0,90}|exhibits?|attachments?)\s*:?\s*$")
def context_type(section,numbered_heading=False):
    if numbered_heading:return "numbered heading — verify item role"
    if section and re.fullmatch(r"\s*(?:definitions(?: and instructions)?|instructions(?: to custodian)?|scope(?: of request)?|exhibits?|attachments?)\s*:?\s*",section,re.I):
        return "definition/instruction/scope candidate — not necessarily a requested record"
    return "request item candidate"

def numbered_items(requests):
    items=[];sections={}
    for e in requests:
        headings=[(m.start(),m[1]) for m in SECTION.finditer(e.text)]
        current=sections.get(e.source_id)
        marker=getattr(e,"word_list_marker",None)
        if marker and e.text.strip():
            section=getattr(e,"word_section_hint",None) or current
            start=len(e.text)-len(e.text.lstrip());end=len(e.text.rstrip())
            items.append({"source_id":e.source_id,"locator":e.locator,"marker":marker,
                "marker_origin":"derived Word list label; verify visible numbering","section_hint":section,
                "item_role_hint":context_type(section,getattr(e,"word_heading",False)),"text":e.text[start:end][:1500],"start":start,"end":end})
        else:
            for m in ITEM.finditer(e.text):
                number=m[1] or m[2]
                excerpt=m[3].strip()
                if len(excerpt)<8:continue
                preceding=[name for offset,name in headings if offset<m.start()]
                section=preceding[-1] if preceding else current
                items.append({"source_id":e.source_id,"locator":e.locator,"marker":number,
                              "marker_origin":"explicit source text","section_hint":section,"item_role_hint":context_type(section),
                              "text":excerpt[:1500],"start":m.start(),"end":m.end()})
        if headings:sections[e.source_id]=headings[-1][1]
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

def normalized_marker(value):
    # Accept an explicit item/no. label or stand-alone decimal marker only.
    # Do not confuse a request date, request number, or a range with an item.
    text=" ".join(str(value or "").replace("*","").replace("`","").split())
    standalone=re.fullmatch(r"\(?([0-9]+(?:\.[0-9]+)*)[.):]?",text)
    if standalone:return standalone[1]
    label=re.fullmatch(r"(?:(?:original|supplemental|request)\s+)?(?:item|no\.|number|request)\s*([0-9]+(?:\.[0-9]+)*)[.):]?",text,re.I)
    return label[1] if label else None

def anchored_row_marker(label):
    """O-/S- labels are considered only alongside a unique exact request anchor."""
    normal=normalized_marker(label)
    if normal:return normal
    text=" ".join(str(label or "").replace("*","").replace("`","").split())
    prefixed=re.fullmatch(r"(?:O|S)-([1-9]\d{0,2}(?:\.\d{1,3})*)",text,re.I)
    return prefixed[1] if prefixed else None

def exact_item_row_links(items, draft, source_names=None, batch_label="consolidated"):
    from source_verification import reference_candidates
    by_source=defaultdict(list)
    for i,item in enumerate(items):
        if item["item_role_hint"]!="request item candidate":continue
        by_source[(item["source_id"],item["locator"].removesuffix("/part:1"))].append(i)
    row_count=0;ambiguous=0;unanchored=0;matches=defaultdict(list)
    def issue(i,reason):items[i].setdefault("mapping_review_reasons",set()).add(reason)
    for _,_,header,rows in model_tables(draft or ""):
        if table_kind(header)!="reconciliation":continue
        for raw,cells in rows:
            row_count+=1;label=cells[0];marker=anchored_row_marker(label)
            requested=next((v for h,v in zip(header,cells) if "requested record" in h.casefold() or "request scope" in h.casefold()),"")
            possible=set()
            for ref in reference_candidates(raw,source_names):
                for loc in ref["locators"]:
                    possible.update(by_source.get((ref["source_id"],loc.removesuffix("/part:1")),()))
            def clean(t):return " ".join(str(t or "").replace("*","").replace("`","").split()).casefold()
            grouped_label=bool(re.search(r"(?i)\bitems\s+\d|\d\s*(?:[-–—/,;+]|\band\b|\bthrough\b|\bto\b)\s*(?:[OS]-)?\d",str(label)))
            exact={i for i in possible if not grouped_label and ( (marker and marker==normalized_marker(items[i]["marker"])) or (requested and clean(requested)==clean(items[i]["text"])))}
            if not possible:
                unanchored+=1;continue
            if len(possible)==1 and len(exact)==1:
                index=next(iter(exact));matches[index].append({"draft_scope":batch_label,"row_number":row_count,"model_item":str(label)[:250]})
            else:
                ambiguous+=1
                for i in possible:issue(i,"A cited row points to multiple request candidates or has a mismatching item marker/wording.")
    # Duplicate rows in one draft do not independently establish a unique match.
    for i,links in matches.items():
        if len(links)>1:
            ambiguous+=len(links)
            issue(i,"Multiple rows in the same draft cite this item; unique mapping withheld.")
        else:
            items[i].setdefault("model_row_candidates",[]).extend(links)
    return {"rows":row_count,"ambiguous_rows":ambiguous,"rows_without_numbered_anchor":unanchored}

def numbered_request_review(requests,draft,production=(),source_names=None,batch_drafts=()):
    items=numbered_items(requests)
    add_ranked_candidates(items,list(production))
    coverage=exact_item_row_links(items,draft,source_names)
    batch_stats=[exact_item_row_links(items,value,source_names,label) for label,value in batch_drafts]
    mapped=sum(bool(i.get("model_row_candidates")) for i in items if i["item_role_hint"]=="request item candidate")
    for i in items:
        reasons=i.pop("mapping_review_reasons",set())
        if i["item_role_hint"]=="request item candidate" and not i.get("model_row_candidates"):
            if not reasons:reasons.add("No unique row cites this exact request item locator with matching item marker or wording.")
        i["mapping_review_reasons"]=sorted(reasons) if i["item_role_hint"]=="request item candidate" else []
        i["model_mapping_status"]=("Context or heading; not automatically treated as a requested record" if i["item_role_hint"]!="request item candidate" else "Exact source + item marker/wording row candidate found; verify" if i.get("model_row_candidates") else "Not independently mapped to a unique model row — review required")
    # A row count is not an item mapping. Compare only counts; never infer that
    # a particular item is covered or not covered from grouped model wording.
    request_candidates=sum(i["item_role_hint"]=="request item candidate" for i in items)
    grouped=bool(request_candidates and (coverage["rows"]<request_candidates if draft else True)) or mapped<request_candidates
    return {"scope":"Local inventory of explicit numbered item candidates and supported derived Word decimal list labels, not a guarantee all requests were parsed. Derived labels are metadata, not quotes. Complex Word lists, subparts, definitions and repeated numbers may need review. Model row count is not proof of one-to-one mapping. Row links require a unique explicit request source locator plus matching item marker or exact wording; unresolved links are review needs, not missing records. A row without a numbered-item anchor may concern unnumbered request text. Ranked candidate locators are lexical/identifier retrieval leads only; a request copy or unrelated source can match. No match never proves absence.",
            "items":items,"candidate_count":len(items),"request_item_candidate_count":request_candidates,"context_item_candidate_count":len(items)-request_candidates,"model_reconciliation_rows":coverage["rows"],"rows_without_numbered_anchor":coverage["rows_without_numbered_anchor"]+sum(x["rows_without_numbered_anchor"] for x in batch_stats),"ambiguous_model_rows":coverage["ambiguous_rows"]+sum(x["ambiguous_rows"] for x in batch_stats),"mapped_item_candidates":mapped,"unmapped_item_candidates":request_candidates-mapped,
            "by_source":dict(Counter(item["source_id"] for item in items)),
            "status":"POSSIBLE GROUPING OR OMITTED ITEM-LEVEL ANALYSIS — REVIEW REQUIRED" if grouped else "ITEM-LEVEL COMPLETENESS NOT VERIFIED",
            "requires_review":grouped}


def display_items(review,limit=40):
    """Prioritize unmapped request candidates without presenting them as gaps."""
    items=review.get("items",[])
    ranked=sorted(items,key=lambda i:0 if i["item_role_hint"]=="request item candidate" and not i.get("model_row_candidates") else 1 if i["item_role_hint"]=="request item candidate" else 2)
    fields=("source_id","locator","marker","marker_origin","section_hint","item_role_hint","text","model_mapping_status","mapping_review_reasons","model_row_candidates")
    return [dict({k:item[k] for k in fields if k in item},candidate_locations=item.get("candidate_locations",[])[:3]) for item in ranked[:limit]]
