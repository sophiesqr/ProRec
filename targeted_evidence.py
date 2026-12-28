"""Offline ranked retrieval with request coverage and bounded multi-hop identifier expansion."""
import heapq,math,re
from collections import Counter,defaultdict
from evidence_batching import terms
from dify_backend import PACKET_HEADER,encode_evidence,MAX_BYTES

MAX_LINK_HOPS=3

def identifiers(text):
    return {v.casefold() for v in re.findall(r"\b[A-Za-z0-9]+(?:[-_/][A-Za-z0-9]+)+\b",text)
            if any(c.isdigit() for c in v) and any(c.isalpha() for c in v)}

def retrieve(query,evidence,*,budget=24000,request_queries=None):
    if not 1000<=budget<=MAX_BYTES: raise ValueError("Invalid budget")
    q=terms(query)
    if not q: raise ValueError("Nonempty search terms required")
    queries=list(request_queries) if request_queries is not None else [query]
    vectors=[terms(e.text+" "+str(e.source_id)) for e in evidence]
    ids=[identifiers(e.text+" "+str(e.source_id)) for e in evidence]
    postings=defaultdict(list)
    for n,tokens in enumerate(ids):
        for token in sorted(tokens):postings[token].append(n)
    frequency=Counter(t for v in vectors for t in v)
    weights={t:1+math.log((len(evidence)+1)/(f+1)) for t,f in frequency.items()}
    def rank(text):
        tokens=terms(text); exact=identifiers(text)
        scores=[(5*len(exact & iv)+sum(weights[t] for t in sorted(tokens & v)),n)
                for n,(v,iv) in enumerate(zip(vectors,ids))]
        return sorted(((s,n) for s,n in scores if s>0),key=lambda x:(-x[0],x[1]))
    ranked=rank(query)
    per_request=[rank(t) for t in queries]
    direct={n for _,n in ranked}|{n for r in per_request for _,n in r}
    selected=[]; included=set(); used=len(PACKET_HEADER)
    sizes=[len(encode_evidence(e)) for e in evidence]
    pending=[]; linked_candidates=set(); rejected=set(); expanded={}; provenance={}
    def ref(n):
        return {"source_id":evidence[n].source_id,"locator":evidence[n].locator}
    def expand(n,depth):
        if depth>=MAX_LINK_HOPS:return
        # Expand a token at most once at each improving depth. Postings avoid an N² scan.
        for token in sorted(ids[n],key=lambda t:(len(postings[t]),t)):
            if expanded.get(token,MAX_LINK_HOPS+1)<=depth:continue
            expanded[token]=depth
            for other in postings[token]:
                if other in direct or other in included or other in rejected:continue
                linked_candidates.add(other)
                heapq.heappush(pending,(depth+1,len(postings[token]),other,n,token))
    def add(n,depth=0,parent=None,token=None):
        nonlocal used
        if n in included:return True
        extra=sizes[n]+int(bool(selected))
        if used+extra>budget:
            rejected.add(n)
            return False
        selected.append(evidence[n]);included.add(n);used+=extra
        provenance[n]={"source":ref(n),"selection":"DIRECT MATCH" if parent is None else "LINKED CANDIDATE",
            "hops":depth,"linked_from":ref(parent) if parent is not None else None,
            "shared_identifier":token}
        expand(n,depth)
        return True
    # Give each request unit a chance before filling the packet with one topic.
    for ranking in per_request:
        for _,n in ranking:
            if add(n):break
    # Interleave direct matches with bounded link hops from evidence actually selected.
    # Every linked unit has an included predecessor, so no disconnected link is claimed.
    i=0
    while i<len(ranked) or pending:
        if i<len(ranked):
            add(ranked[i][1]);i+=1
        while pending:
            depth,_,n,parent,token=heapq.heappop(pending)
            if n not in included and n not in rejected and add(n,depth,parent,token):break
    selected_links=[p for p in provenance.values() if p["selection"]=="LINKED CANDIDATE"]
    return {"evidence":selected,"selection_provenance":list(provenance.values()),
            "manifest":{"total_units":len(evidence),"matching_units":len(direct),
            "selected_units":len(selected),"omitted_units":len(evidence)-len(selected),
            "omitted_matching_units":len(direct-included),"linked_candidate_units":len(linked_candidates),
            "linked_selected_units":len(selected_links),"max_link_hops":MAX_LINK_HOPS,
            "deepest_selected_link":max((p["hops"] for p in selected_links),default=0),
            "request_units_with_candidates":sum(bool(r) for r in per_request),
            "request_units_with_selected_candidates":sum(any(n in included for _,n in r) for r in per_request),
            "request_units":len(queries),"exhaustive":len(selected)==len(evidence),
            "warning":"Weighted lexical and bounded multi-hop exact identifier retrieval only. Candidate links are not verified relationships. Omitted evidence may be responsive; no global absence or fulfillment conclusions."}}
