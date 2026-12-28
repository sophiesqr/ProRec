"""Offline ranked retrieval with request coverage and bounded multi-hop identifier expansion."""
import heapq,math,re
from collections import Counter,defaultdict
from evidence_batching import terms
from dify_backend import PACKET_HEADER,encode_evidence,MAX_BYTES

MAX_LINK_HOPS=3

def identifiers(text):
    return {v.casefold() for v in re.findall(r"\b[A-Za-z0-9]+(?:[-_/][A-Za-z0-9]+)+\b",text)
            if any(c.isdigit() for c in v) and any(c.isalpha() for c in v)}

def retrieve(query,evidence,*,budget=24000,request_queries=None,diversify_sources=False):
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
    ranked_position={n:i for i,(_,n) in enumerate(ranked)}
    explicit_ids=set().union(*(identifiers(t) for t in [query,*queries]))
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
    def add(n,depth=0,parent=None,token=None,requested_identifier=None,sample=False):
        nonlocal used
        if n in included:return True
        extra=sizes[n]+int(bool(selected))
        if used+extra>budget:
            rejected.add(n)
            return False
        selected.append(evidence[n]);included.add(n);used+=extra
        provenance[n]={"source":ref(n),"selection":"SOURCE SAMPLE" if sample else "DIRECT MATCH" if parent is None else "LINKED CANDIDATE",
            "hops":depth,"linked_from":ref(parent) if parent is not None else None,
            "shared_identifier":token,"requested_identifier":requested_identifier}
        expand(n,depth)
        return True
    # Prioritize explicit identifiers, rare matches first. One request page can list
    # dozens of record IDs; selecting just one lexical hit for that page is insufficient.
    # A source can satisfy several candidate identifiers, so do not spend bytes twice.
    for identifier in sorted(explicit_ids,key=lambda t:(len(postings.get(t,[])),t)):
        candidates=postings.get(identifier,[])
        if any(n in included for n in candidates):continue
        for n in sorted(candidates,key=lambda n:(ranked_position.get(n,len(ranked)),sizes[n],n)):
            if add(n,requested_identifier=identifier):break
    if diversify_sources:
        # Bounded coverage sample consumes at most 30% of the packet in addition
        # to exact identifier priority. No assumption of relevance or completeness.
        by_source=defaultdict(list)
        for i,e in enumerate(evidence):by_source[e.source_id].append(i)
        covered={evidence[i].source_id for i in included}
        sample_start=used;sample_allowance=int(budget*.30)
        for sid,units in sorted(by_source.items()):
            if sid in covered:continue
            for i in sorted(units,key=lambda n:(ranked_position.get(n,len(ranked)),sizes[n],n)):
                if used-sample_start+sizes[i]+1>sample_allowance or used+sizes[i]+1>budget:continue
                if add(i,sample=True):break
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
    request_identifier_coverage=[]
    for identifier in sorted(explicit_ids):
        candidates=postings.get(identifier,[])
        chosen=[n for n in candidates if n in included]
        request_identifier_coverage.append({"identifier":identifier,
            "candidate_units":len(candidates),"selected_units":len(chosen),
            "omitted_candidate_units":len(candidates)-len(chosen),
            "status":"CANDIDATES INCLUDED" if chosen else "CANDIDATES OMITTED" if candidates else "NO EXACT MATCH - REVIEW REQUIRED",
            "selected_sources":[ref(n) for n in chosen]})
    identifier_matches=sum(r["candidate_units"]>0 for r in request_identifier_coverage)
    identifier_selected=sum(r["selected_units"]>0 for r in request_identifier_coverage)
    return {"evidence":selected,"selection_provenance":list(provenance.values()),
            "request_identifier_coverage":request_identifier_coverage,
            "manifest":{"total_units":len(evidence),"matching_units":len(direct),
            "selected_units":len(selected),"omitted_units":len(evidence)-len(selected),
            "omitted_matching_units":len(direct-included),"linked_candidate_units":len(linked_candidates),
            "source_sample_units":sum(p["selection"]=="SOURCE SAMPLE" for p in provenance.values()),"linked_selected_units":len(selected_links),"max_link_hops":MAX_LINK_HOPS,
            "deepest_selected_link":max((p["hops"] for p in selected_links),default=0),
            "request_units_with_candidates":sum(bool(r) for r in per_request),
            "request_units_with_selected_candidates":sum(any(n in included for _,n in r) for r in per_request),
            "request_units":len(queries),"requested_identifiers":len(explicit_ids),
            "requested_identifiers_with_candidates":identifier_matches,
            "requested_identifiers_with_selected_candidates":identifier_selected,
            "requested_identifiers_with_candidates_omitted":identifier_matches-identifier_selected,
            "requested_identifiers_without_exact_match":len(explicit_ids)-identifier_matches,
            "exhaustive":len(selected)==len(evidence),
            "warning":"Weighted lexical and bounded multi-hop exact identifier retrieval only. Candidate links are not verified relationships. Omitted evidence may be responsive; no global absence or fulfillment conclusions."}}
