"""Portable, bounded historical matter index. Never a source file or AI input."""
import hashlib,json,re,sqlite3
from datetime import datetime,timezone
from pathlib import Path
from collections import Counter,defaultdict
from matter_context import validated

SCHEMA="prorec-matter-index-v1"
MAX_INDEX_BYTES=2*1024*1024
SCOPE=("Imported history is user-supplied and unverified. A matching filename and SHA-256 identifies identical bytes in this extraction, "
       "not an actual delivery, verified responsiveness, compliance, or proof of authenticity. Prior labels remain historical observations. "
       "Reupload original sources to review them; missing or changed sources are not reverified. Save each prior report/index separately.")

def digest_text(value):return hashlib.sha256(value.encode("utf-8")).hexdigest()
def source_id(name):return "DOC-"+digest_text(name)[:24]
def text(value,limit,*,empty=False):
    if not isinstance(value,str) or len(value)>limit or (not empty and not value.strip()) or any(ord(c)<32 and c not in "\r\n\t" for c in value):
        raise ValueError("Invalid matter index text")
    return value
def exact(obj,keys):
    if not isinstance(obj,dict) or set(obj)!=set(keys):raise ValueError("Invalid matter index shape")
def sha(value):
    if not isinstance(value,str) or not re.fullmatch(r"[0-9a-f]{64}",value):raise ValueError("Invalid source digest")
    return value
def filename(value):
    value=text(value,240)
    if value in (".","..") or "/" in value or "\\" in value or any(ord(c)<32 for c in value):raise ValueError("Invalid source filename")
    return value
def encoded(value):return json.dumps(value,ensure_ascii=False,separators=(",",":")).encode("utf-8")
def validate_snapshot(index):
    exact(index,("schema","matter_key","version","saved_at","context","sources","anchors")+(("deliveries",) if isinstance(index,dict) and "deliveries" in index else ()))
    if index["schema"]!=SCHEMA:raise ValueError("Unsupported matter index version")
    if not isinstance(index["matter_key"],str) or not re.fullmatch(r"MATTER-[a-f0-9]{24}",index["matter_key"]):raise ValueError("Invalid matter key")
    if type(index["version"]) is not int or not 1<=index["version"]<=10000:raise ValueError("Invalid matter version")
    text(index["saved_at"],40)
    try:
        if datetime.fromisoformat(index["saved_at"]).tzinfo is None:raise ValueError()
    except ValueError:raise ValueError("Invalid matter timestamp")
    context=validated(index["context"])
    if context!=index["context"]:raise ValueError("Invalid matter context")
    sources=index["sources"];anchors=index["anchors"]
    if not isinstance(sources,list) or len(sources)>500 or not isinstance(anchors,list) or len(anchors)>10000:raise ValueError("Matter index exceeds row limits")
    names=set();by_id={}
    for row in sources:
        exact(row,("path","source_id","sha256","category","indexed"))
        path=filename(row["path"]);sid=row["source_id"]
        if sid!=source_id(path) or path.casefold() in names or sid in by_id:raise ValueError("Invalid or duplicate source")
        sha(row["sha256"])
        if row["category"] not in ("request","production","correspondence") or type(row["indexed"]) is not bool:raise ValueError("Invalid source metadata")
        names.add(path.casefold());by_id[sid]=row
    seen=set()
    for row in anchors:
        exact(row,("source_id","locator","marker","excerpt_sha256","labels","candidate_refs"))
        sid=row["source_id"]
        if sid not in by_id or not by_id[sid]["indexed"]:raise ValueError("Prior anchor source unavailable")
        locator=text(row["locator"],400);marker=text(row["marker"],160);h=sha(row["excerpt_sha256"])
        key=(sid,locator,marker,h)
        if key in seen:raise ValueError("Duplicate anchor")
        seen.add(key)
        if not isinstance(row["labels"],list) or len(row["labels"])>100 or not isinstance(row["candidate_refs"],list) or len(row["candidate_refs"])>1000:raise ValueError("Invalid historical observations")
        for v in row["labels"]:text(v,400)
        for ref in row["candidate_refs"]:
            exact(ref,("source_id","locator"))
            if ref["source_id"] not in by_id:raise ValueError("Unknown historical reference")
            text(ref["locator"],400)
    from delivery_register import validate as validate_deliveries
    for group in validate_deliveries(index.get("deliveries",[])):
        for f in group["files"]:
            r=by_id.get(source_id(f["path"]))
            if not r or r["sha256"]!=f["sha256"] or r["category"] not in ("production","correspondence"):
                raise ValueError("Delivery metadata does not match snapshot source")
    return index

def validate(index):
    exact(index,("schema","matter_key","version","saved_at","context","sources","anchors","history")+(("deliveries",) if isinstance(index,dict) and "deliveries" in index else ()))
    history=index["history"]
    if not isinstance(history,list) or len(history)>20:raise ValueError("Matter history exceeds version limit; keep earlier indexes separately")
    current={k:v for k,v in index.items() if k!="history"}
    validate_snapshot(current)
    versions=[]
    for snapshot in history:
        validate_snapshot(snapshot)
        if snapshot["matter_key"]!=current["matter_key"] or snapshot["version"]>=current["version"]:raise ValueError("Mixed or invalid historical matter versions")
        versions.append(snapshot["version"])
    if versions!=sorted(set(versions)):raise ValueError("Duplicate or unordered historical versions")
    if len(encoded(index))>MAX_INDEX_BYTES:raise ValueError("Matter index exceeds byte limit; keep earlier indexes separately")
    return index

def inventory(job):
    """Only categorized, immutable source metadata; extraction digest matched by filename."""
    categories=json.loads((job["folder"]/"input_categories.json").read_text(encoding="utf-8"))["files"]
    with sqlite3.connect(Path(job["db"]).resolve().as_uri()+"?mode=ro",uri=True) as db:
        rows={path:(sid,h,status) for sid,path,h,status in db.execute("SELECT id,path,sha256,status FROM documents WHERE present=1")}
    from ingest import digest
    result=[]
    for name,meta in sorted(categories.items()):
        # Compare hashes of the actual retained file as well as extraction metadata.
        filename(name);p=job["folder"]/"records"/name
        try:present=p.is_file() and not p.is_symlink() and digest(p)==meta["sha256"]
        except OSError:present=False
        indexed=bool(present and rows.get(name) and rows[name][0]==source_id(name) and rows[name][1]==meta["sha256"] and rows[name][2] in ("complete","review","partial"))
        result.append({"path":name,"source_id":source_id(name),"sha256":meta["sha256"],"category":meta["category"],"indexed":indexed})
    return result

def anchors_for(ledger,sources):
    from revision_review import anchored_snapshot
    by_id={r["source_id"]:r for r in sources}
    out=[]
    for (sid,loc,marker,excerpt),row in sorted(anchored_snapshot(ledger).items()):
        if sid not in by_id or not by_id[sid]["indexed"]:continue
        refs=[r for r in row["checked_candidates"] if r["source_id"] in by_id]
        # Retain exact label text up to the documented bound (not raw model prose).
        labels=[v if len(v)<=400 else v[:399]+"…" for v in row["labels"]]
        out.append({"source_id":sid,"locator":loc,"marker":marker,"excerpt_sha256":digest_text(excerpt),"labels":labels,"candidate_refs":refs})
    return out

def build_index(job,ledger=None,sources=None):
    sources=inventory(job) if sources is None else sources
    if ledger is None:
        from evidence_batching import plan,load_units
        from request_item_review import numbered_request_review
        docs,rows=load_units(job["db"]);known={d[0] for d in docs}
        req=[r["source_id"] for r in sources if r["category"]=="request" and r["source_id"] in known]
        prod=[r["source_id"] for r in sources if r["category"]!="request" and r["source_id"] in known]
        if req and prod and any(i in req for i,_,_,_ in rows):
            p=plan(job["db"],req,prod,local_only=True)
            ledger={"request_item_review":numbered_request_review(p["requests"],None,[],{})}
    baseline=job.get("portable_baseline")
    history=[] if baseline is None else baseline["history"]+[{k:v for k,v in baseline.items() if k!="history"}]
    return validate({"schema":SCHEMA,"matter_key":job.get("matter_key") or "MATTER-"+job["id"],
        "version":job.get("matter_version",1),"saved_at":datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "context":validated(job.get("matter_context")),"sources":sources,"anchors":anchors_for(ledger,sources),"deliveries":job.get("delivery_register",[]),"history":history})

def import_index(index,expected_key,confirmed):
    validate(index)
    if confirmed is not True or expected_key!=index["matter_key"]:raise ValueError("Confirm the exact same matter key")
    if index["version"]>=10000:raise ValueError("Matter version limit")
    return index

def compare_sources(prior,sources):
    old={r["path"]:r for r in prior["sources"]};new={r["path"]:r for r in sources}
    by_hash=defaultdict(list)
    for row in sources:by_hash[row["sha256"]].append(row["path"])
    rows=[];matched=set()
    for path,r in old.items():
        now=new.get(path)
        if now and now["sha256"]==r["sha256"]:
            status="Identical indexed bytes" if now["indexed"] and r["indexed"] else "Identical bytes recorded; extraction unavailable or incomplete"
            if status=="Identical indexed bytes" and r["category"]==now["category"]:matched.add(r["source_id"])
            elif r["category"]!=now["category"]:status+="; category changed — review"
        elif now:status="Same name, changed bytes — review"
        elif by_hash[r["sha256"]]:status="Same digest under another name — review"
        else:status="Prior source missing"
        rows.append({"path":path,"source_id":r["source_id"],"status":status,"prior_category":r["category"],"current_category":now["category"] if now else None,"same_digest_paths":by_hash[r["sha256"]]})
    for path,r in new.items():
        if path not in old:
            rows.append({"path":path,"source_id":r["source_id"],"status":"Newly indexed filename — delivery history unknown","prior_category":None,"current_category":r["category"],"same_digest_paths":by_hash[r["sha256"]]})
    return rows,matched

def compare_snapshot(prior,sources,ledger=None):
    files,matched=compare_sources(prior,sources)
    def key(r):return (r["source_id"],r["locator"],r["marker"],r["excerpt_sha256"])
    old={key(r):r for r in prior["anchors"]}
    new={key(r):r for r in anchors_for(ledger,sources)}
    rows=[]
    for k in sorted(old.keys()|new.keys()):
        a,b=old.get(k),new.get(k)
        if a and k[0] not in matched:status="Prior request source not reverified"
        elif not a:status="Newly indexed anchor"
        elif not b:status="Prior exact anchor not reidentified"
        elif a["labels"]!=b["labels"] or a["candidate_refs"]!=b["candidate_refs"]:status="Draft observations changed — verify sources"
        else:status="Same draft observations — not independently reverified"
        # Never promote prior reference to current citation. The prior rows only
        # show the historical label, even when a request itself matches.
        rows.append({"source_id":k[0],"locator":k[1],"marker":k[2],"excerpt_sha256":k[3],"status":status,"prior_labels":a["labels"] if a else [],"current_labels":b["labels"] if b else [],"prior_candidate_refs":a["candidate_refs"] if a else [],"current_candidate_refs":b["candidate_refs"] if b else []})
    return {"matter_key":prior["matter_key"],"prior_version":prior["version"],"prior_saved_at":prior["saved_at"],
            "prior_cutoff":prior["context"].get("cutoff"),"scope":SCOPE,"files":files,"file_counts":dict(Counter(r["status"] for r in files)),
            "anchors":rows,"anchor_counts":dict(Counter(r["status"] for r in rows))}


def compare(prior,sources,ledger=None):
    validate(prior)
    result=compare_snapshot(prior,sources,ledger)
    result["older_versions"]=[compare_snapshot(v,sources,ledger) for v in prior["history"]]
    return result
