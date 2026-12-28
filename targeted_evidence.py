"""Offline targeted retrieval with explicit omissions; never establishes absence."""
import re
from evidence_batching import terms
from dify_backend import packet,MAX_BYTES

def retrieve(query,evidence,*,budget=24000):
    if not 1000<=budget<=MAX_BYTES: raise ValueError("Invalid budget")
    q=terms(query)
    if not q: raise ValueError("Nonempty search terms required")
    ranked=[]
    for n,e in enumerate(evidence):
        overlap=q & terms(e.text+" "+str(e.source_id))
        if overlap: ranked.append((len(overlap),n,e))
    ranked.sort(key=lambda x:(-x[0],x[1]))
    selected=[]; included=set()
    for score,n,e in ranked:
        try: fits=len(packet(selected+[e]))<=budget
        except ValueError: fits=False
        if fits:
            selected.append(e); included.add(n)
    return {"evidence":selected,"manifest":{"total_units":len(evidence),"matching_units":len(ranked),"selected_units":len(selected),"omitted_units":len(evidence)-len(selected),"omitted_matching_units":len(ranked)-len(selected),"exhaustive":len(selected)==len(evidence),"warning":"Lexical retrieval only. Omitted evidence may be responsive. No absence or fulfillment conclusion authorized by retrieval alone."}}
