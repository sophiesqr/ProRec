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

def plan(db_path,request_ids,production_ids,*,budget=MAX_BYTES,uploaded_names=None,rejected_uploads=None):
    if not 1000<=budget<=MAX_BYTES: raise ValueError("Invalid byte budget")
    req_ids,prod_ids=set(request_ids),set(production_ids)
    if not req_ids or not prod_ids or req_ids & prod_ids: raise ValueError("Explicit disjoint request and production IDs required")
    docs,rows=load_units(db_path)
    known={d[0] for d in docs}
    if not (req_ids|prod_ids)<=known: raise ValueError("Unknown source ID")
    requests=[Evidence(i,loc,t) for i,p,loc,t in rows if i in req_ids]
    if not requests: raise ValueError("No usable request text; supply an extractable request before reconciliation")
    if len(packet(requests,request=True))>budget: raise ValueError("Request packet too large; split request scope explicitly")
    query=terms(" ".join(e.text for e in requests))
    production=[Evidence(i,loc,t) for i,p,loc,t in rows if i in prod_ids]
    production.sort(key=lambda e:(-len(query & terms(e.text)),e.source_id,e.locator))
    batches=[]; current=[]; used=len(PACKET_HEADER)
    for e in production:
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
            AND NOT (u.method='metadata' AND u.locator LIKE 'page:%/layout' AND u.status='ok')
            ORDER BY d.path,u.id""").fetchall()
    eligible_keys={(i,loc) for i,_,loc,_ in rows}
    extraction_issues=[{"id":i,"locator":loc,"method":method,"status":status,"empty_text":bool(empty),"included_text":(i,loc) in eligible_keys}
                        for i,loc,method,status,empty in issues if i in req_ids or i in prod_ids]
    rejected={name:reason for name,reason in (rejected_uploads or {}).items() if name not in {p for _,p,_ in docs}}
    return {"requests":requests,"batches":batches,"manifest":{"documents":[{"id":i,"path":p,"status":s,"role":"request" if i in req_ids else "production" if i in prod_ids else "unassigned"} for i,p,s in docs],"extraction_issues":extraction_issues,"request_ids_without_text":sorted(req_ids-{e.source_id for e in requests}),"unindexed_uploads":sorted((set(uploaded_names or [])|set(rejected))-{p for _,p,_ in docs}),"rejected_uploads":rejected,"request_sources":[{"source_id":e.source_id,"locator":e.locator} for e in requests],"production_units":len(production),"planned_units":sum(map(len,batches)),"production_ids_without_text":sorted(prod_ids-covered),"batch_count":len(batches),"unassigned_ids":sorted(known-req_ids-prod_ids),"warning":"Ranking is lexical, not semantic. All eligible production units are retained. Absence in one batch is not absence in the investigation. No workflow calls executed."}}
