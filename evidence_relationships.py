"""Source-linked exact identifier connections. A match is not a causal finding."""
from collections import defaultdict
from targeted_evidence import identifiers

def relationships(requests,production):
    index=defaultdict(lambda:defaultdict(set));req=defaultdict(lambda:defaultdict(set))
    for ev in requests:
        for token in identifiers(ev.text):req[token][ev.source_id].add(ev.locator)
    for ev in production:
        for token in identifiers(ev.text):index[token][ev.source_id].add(ev.locator)
    def nodes(matches):
        return [{"source_id":sid,"locators":sorted(locs)} for sid,locs in sorted(matches.items())]
    groups=[]
    for token,docs in index.items():
        if len(docs)<2:continue # a document referencing itself is not a cross-source connection
        groups.append({"identifier":token,"records":nodes(docs),"requests":nodes(req.get(token,{}))})
    groups.sort(key=lambda g:(not bool(g["requests"]),-len(g["records"]),g["identifier"]))
    return {"groups":groups,
            "scope":"Shared identifier mentions are source-backed retrieval leads, not proof of identity, responsiveness, chronology, causation or wrongdoing. Compare the actual records and their contexts before drawing conclusions."}

def diagram_text(review,*,limit=25):
    groups=review.get("groups",[])
    if not groups:return []
    def clean(v):return str(v).replace("|",r"\|").replace("\n"," ")
    def label(node):return node["source_id"]+", "+", ".join(node["locators"][:4])+(" (more locations in ledger)" if len(node["locators"])>4 else "")
    lines=["## Evidence relationship map",review["scope"],
           "| Linked record | Shared identifier (candidate connection) | Other records mentioning the identifier |",
           "|---|---|---|"]
    for group in groups[:limit]:
        left=label(group["records"][0]);right="; ".join(label(n) for n in group["records"][1:6])
        if len(group["records"])>6:right+=f"; {len(group['records'])-6} additional records in ledger"
        token="← "+group["identifier"].upper()+" →"
        lines.append("| "+" | ".join(clean(x) for x in (left,token,right))+" |")
    if len(groups)>limit:lines.append(f"{len(groups)-limit} additional shared-identifier groups retained in the JSON evidence ledger.")
    return lines+[""]
