"""Offline evidence batching: exhaustive coverage, ranked order, no API calls."""
import re, sqlite3, json
from pathlib import Path
from dify_backend import Evidence, packet, MAX_BYTES, PACKET_HEADER, encode_evidence

def load_units(db_path):
    with sqlite3.connect(Path(db_path).resolve().as_uri()+"?mode=ro",uri=True) as db:
        docs=db.execute("SELECT id,path,status FROM documents WHERE present=1 ORDER BY path").fetchall()
        rows=db.execute("""SELECT d.id,d.path,u.locator,u.text FROM units u JOIN documents d ON d.id=u.doc_id
            WHERE d.present=1 AND d.status IN ('complete','review','partial')
            AND u.status!='error' AND u.method!='metadata' AND length(trim(u.text))>0
            ORDER BY d.path,u.id""").fetchall()
    return docs,rows

def terms(text):
    return set(re.findall(r"[\w-]+",text.casefold()))-{"the","and","for","with","from","that","this","records","provide","request"}

def plan(db_path,request_ids,production_ids,*,budget=MAX_BYTES,uploaded_names=None,rejected_uploads=None,local_only=False,matter_context=None):
    if not 1000<=budget<=MAX_BYTES: raise ValueError("Invalid byte budget")
    req_ids,prod_ids=set(request_ids),set(production_ids)
    if not req_ids or not prod_ids or req_ids & prod_ids: raise ValueError("Explicit disjoint request and production IDs required")
    docs,rows=load_units(db_path)
    known={d[0] for d in docs}
    if not (req_ids|prod_ids)<=known: raise ValueError("Unknown source ID")
    # List labels are separate derived metadata: never prepend them to verbatim
    # evidence or expose metadata as independent source units.
    marker_map={}
    with sqlite3.connect(Path(db_path).resolve().as_uri()+"?mode=ro",uri=True) as db:
        marker_rows=db.execute("SELECT doc_id,locator,text FROM units WHERE method='metadata' AND status='ok' AND locator LIKE 'paragraph:%/list-marker'").fetchall()
    for sid,locator,value in marker_rows:
        if sid not in req_ids:continue
        try:meta=json.loads(value);marker=meta.get("word_list_marker")
        except (ValueError,TypeError,AttributeError):continue
        if isinstance(marker,str) and 0<len(marker)<=80:
            section=meta.get("word_section_hint");section=section[:160] if isinstance(section,str) else None
            marker_map[(sid,locator.rsplit("/",1)[0])]=(marker,section,meta.get("word_heading") is True)
    requests=[Evidence(i,loc,t,*marker_map.get((i,loc.removesuffix("/part:1")),(None,None,False))) for i,p,loc,t in rows if i in req_ids]
    if matter_context and not local_only:
        from matter_context import RequestEvidence
        requests=RequestEvidence(requests,matter_context)
    if not requests: raise ValueError("No usable request text; supply an extractable request before reconciliation")
    if not local_only and len(packet(requests,request=True))>budget: raise ValueError("Request packet too large; split request scope explicitly")
    query=terms(" ".join(e.text for e in requests)) if not local_only else set()
    production=[Evidence(i,loc,t) for i,p,loc,t in rows if i in prod_ids]
    if not local_only:production.sort(key=lambda e:(-len(query & terms(e.text)),e.source_id,e.locator))
    batches=[production] if local_only and production else []; current=[]; used=len(PACKET_HEADER)
    for e in ([] if local_only else production):
        size=len(encode_evidence(e))
        if len(PACKET_HEADER)+size>budget: raise ValueError("Single evidence unit exceeds budget; split with source offsets")
        if current and used+1+size>budget:
            batches.append(current);current=[];used=len(PACKET_HEADER)
        used+=size+int(bool(current))
        current.append(e)
    if current:batches.append(current)
    covered={e.source_id for e in production}
    # Document-level status alone is insufficient: explicitly inventory excluded and nonfinal units.
    with sqlite3.connect(Path(db_path).resolve().as_uri()+"?mode=ro",uri=True) as db:
        issues=db.execute("""SELECT d.id,u.locator,u.method,u.status,
            CASE WHEN length(trim(coalesce(u.text,'')))=0 THEN 1 ELSE 0 END
            FROM units u JOIN documents d ON d.id=u.doc_id
            WHERE d.present=1 AND (u.status NOT IN ('ok','complete') OR u.method='metadata'
                OR length(trim(coalesce(u.text,'')))=0 OR d.status NOT IN ('complete','review','partial'))
            AND NOT (u.method='metadata' AND (u.locator LIKE 'page:%/layout' OR u.locator LIKE 'paragraph:%/list-marker') AND u.status='ok')
            ORDER BY d.path,u.id""").fetchall()
    eligible_keys={(i,loc) for i,_,loc,_ in rows}
    extraction_issues=[{"id":i,"locator":loc,"method":method,"status":status,"empty_text":bool(empty),"included_text":(i,loc) in eligible_keys}
                        for i,loc,method,status,empty in issues if i in req_ids or i in prod_ids]
    rejected={name:reason for name,reason in (rejected_uploads or {}).items() if name not in {p for _,p,_ in docs}}
    return {"requests":requests,"batches":batches,"manifest":{"documents":[{"id":i,"path":p,"status":s,"role":"request" if i in req_ids else "production" if i in prod_ids else "unassigned"} for i,p,s in docs],"extraction_issues":extraction_issues,"request_ids_without_text":sorted(req_ids-{e.source_id for e in requests}),"unindexed_uploads":sorted((set(uploaded_names or [])|set(rejected))-{p for _,p,_ in docs}),"rejected_uploads":rejected,"request_sources":[dict({"source_id":e.source_id,"locator":e.locator},**({"word_list_marker_metadata":e.word_list_marker,"word_section_hint_metadata":e.word_section_hint,"word_numbered_heading_metadata":e.word_heading} if e.word_list_marker else {})) for e in requests],"production_units":len(production),"planned_units":sum(map(len,batches)),"production_ids_without_text":sorted(prod_ids-covered),"batch_count":len(batches),"unassigned_ids":sorted(known-req_ids-prod_ids),"local_only":local_only,"warning":"Local evidence inventory only; no external AI packet or workflow created." if local_only else "Ranking is lexical, not semantic. All eligible production units are retained. Absence in one batch is not absence in the investigation. No workflow calls executed."}}
