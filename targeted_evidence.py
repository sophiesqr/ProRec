"""Offline ranked retrieval with request coverage and one-hop identifier expansion."""
import math,re
from collections import Counter
from evidence_batching import terms
from dify_backend import PACKET_HEADER,encode_evidence,MAX_BYTES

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
    frequency=Counter(t for v in vectors for t in v)
    weights={t:1+math.log((len(evidence)+1)/(f+1)) for t,f in frequency.items()}
    def rank(text):
        tokens=terms(text); exact=identifiers(text)
        scores=[(5*len(exact & iv)+sum(weights[t] for t in sorted(tokens & v)),n)
                for n,(v,iv) in enumerate(zip(vectors,ids))]
        return sorted(((s,n) for s,n in scores if s>0),key=lambda x:(-x[0],x[1]))
    ranked=rank(query)
    per_request=[rank(t) for t in queries]
    selected=[]; included=set(); used=len(PACKET_HEADER)
    sizes=[len(encode_evidence(e)) for e in evidence]
    def add(n):
        nonlocal used
        if n in included:return True
        extra=sizes[n]+int(bool(selected))
        if used+extra>budget:return False
        selected.append(evidence[n]);included.add(n);used+=extra
        return True
    # Give each request unit a chance before filling the packet with one topic.
    for ranking in per_request:
        for _,n in ranking:
            if add(n):break
    # Follow identifiers in the initial selected evidence, one hop only.
    seed_ids=set().union(*(ids[n] for n in included))
    direct={n for _,n in ranked}
    linked=[(len(seed_ids & iv),n) for n,iv in enumerate(ids) if n not in direct and seed_ids & iv]
    linked.sort(key=lambda x:(-x[0],x[1]))
    # Interleave direct and linked evidence to avoid letting either exhaust the entire budget.
    for i in range(max(len(ranked),len(linked))):
        if i<len(ranked):add(ranked[i][1])
        if i<len(linked):add(linked[i][1])
    return {"evidence":selected,"manifest":{"total_units":len(evidence),"matching_units":len(ranked),
            "selected_units":len(selected),"omitted_units":len(evidence)-len(selected),
            "omitted_matching_units":len(direct-included),"linked_candidate_units":len(linked),
            "linked_selected_units":sum(n in included for _,n in linked),
            "request_units_with_candidates":sum(bool(r) for r in per_request),
            "request_units_with_selected_candidates":sum(any(n in included for _,n in r) for r in per_request),
            "request_units":len(queries),"exhaustive":len(selected)==len(evidence),
            "warning":"Weighted lexical and one-hop identifier retrieval only. Candidate links are not verified relationships. Omitted evidence may be responsive; no global absence or fulfillment conclusions."}}
