"""One-call explicitly limited initial review when the full batch plan is too large."""
from dify_backend import MAX_BYTES,PACKET_HEADER,encode_evidence
from targeted_evidence import retrieve

def focused_plan(full,budget=MAX_BYTES):
    original=[e for b in full["batches"] for e in b]
    if not original:return None
    requests=full["requests"]
    query=" ".join(e.text for e in requests)
    from request_item_review import numbered_items
    item_queries=[item["text"] for item in numbered_items(requests) if item.get("item_role_hint")=="request item candidate"]
    chosen_result=retrieve(query,original,budget=budget,request_queries=(item_queries+[e.text for e in requests])[:200],diversify_sources=True)
    chosen=list(chosen_result["evidence"])
    # Generic request wording can provide no useful lexical matches. In a limited
    # initial review, use a bounded per-file sample, not a claim of relevance.
    if not chosen:
        used=len(PACKET_HEADER);seen=set()
        for e in original:
            if e.source_id in seen:continue
            n=len(encode_evidence(e))+int(bool(chosen))
            if used+n>budget:continue
            chosen.append(e);seen.add(e.source_id);used+=n
    if not chosen:return None
    included={(e.source_id,e.locator) for e in chosen}
    selected=[{"source_id":e.source_id,"locator":e.locator} for e in chosen]
    omitted=[{"source_id":e.source_id,"locator":e.locator} for e in original if (e.source_id,e.locator) not in included]
    selection={"selected_units":len(selected),"total_units":len(original),"omitted_units":len(omitted),
               "selected_sources":selected,"omitted_sources":omitted,
               "selected_files":len({x["source_id"] for x in selected}),
               "total_production_files":len({e.source_id for e in original}),
               "exhaustive":False,"source_sample_units":chosen_result["manifest"].get("source_sample_units",0),
               "scope":"Initial prioritized evidence review only. Selection uses lexical/identifier retrieval, numbered-request candidates and bounded per-file sampling; relevant evidence may be omitted. No global absence, fulfillment, or compliance findings."}
    manifest=dict(full["manifest"],planned_units=len(chosen),batch_count=1,focused_selection=selection)
    return dict(full,batches=[chosen],manifest=manifest,focus_selection=selection)
