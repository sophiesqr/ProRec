"""User-attested delivery groups. File identity and receipt are separate facts."""
import json
from collections import defaultdict
from datetime import date

KINDS=("new custodian delivery","previously delivered copy","requester or independent copy","duplicate copy","clearer scan or replacement","unknown")
MAX_BYTES=48000
FIELDS=("kind","custodian","request_ref","date","timezone","basis")
SCOPE=("User-entered provenance, not independently verified receipt, responsiveness or legal timeliness. "
       "Upload dates, matching bytes and new filenames do not establish delivery. Only explicitly reported new-delivery groups with custodian, request, date and basis are listed as receipt leads; "
       "older, duplicate, requester-supplied and clearer copies do not create a new receipt lead. Compare each with cited original delivery evidence. No conclusion about another custodian.")

def clean_text(v,limit):
    if not isinstance(v,str) or len(v)>limit or any(ord(c)<32 and c not in "\t\r\n" for c in v):
        raise ValueError("Invalid delivery metadata")
    return v.strip()

def normalize_fields(row):
    result={key:clean_text(row.get(key,""),1000 if key=="basis" else 200) for key in FIELDS}
    if result["kind"] not in KINDS:raise ValueError("Invalid delivery kind")
    if result["date"]:
        try:
            if date.fromisoformat(result["date"]).isoformat()!=result["date"]:raise ValueError()
        except ValueError:raise ValueError("Delivery date must be YYYY-MM-DD or blank")
    return result

def seal(rows,source_manifest):
    """Bind notes to the categorized filename + digest, never an inferred event."""
    if not isinstance(rows,list) or len(rows)>100:raise ValueError("Too many delivery groups")
    out=[]
    for row in rows:
        if not isinstance(row,dict) or set(row)!={"paths",*FIELDS}:raise ValueError("Invalid delivery group")
        paths=row["paths"]
        if not isinstance(paths,list) or not paths or len(paths)>500 or any(not isinstance(p,str) for p in paths) or len(set(paths))!=len(paths):raise ValueError("Invalid delivery filenames")
        files=[]
        for p in sorted(paths):
            record=source_manifest.get(p)
            if record is None or record["category"] not in ("production","correspondence"):raise ValueError("Delivery notes must refer to categorized supplied records or correspondence")
            files.append({"path":p,"sha256":record["sha256"]})
        out.append(dict(normalize_fields(row),files=files))
    return validate(out)

def validate(rows):
    if not isinstance(rows,list) or len(rows)>100:raise ValueError("Invalid delivery register")
    import re
    for row in rows:
        if not isinstance(row,dict) or set(row)!={"files",*FIELDS}:raise ValueError("Invalid delivery register shape")
        if any(row[k]!=v for k,v in normalize_fields(row).items()):raise ValueError("Invalid normalized delivery fields")
        files=row["files"]
        if not isinstance(files,list) or not files or len(files)>500:raise ValueError("Invalid receipt filenames")
        seen=set()
        for f in files:
            if not isinstance(f,dict) or set(f)!={"path","sha256"}:raise ValueError("Invalid delivery source")
            p=clean_text(f["path"],240)
            if p!=f["path"] or not p or "/" in p or "\\" in p or p in (".","..") or p in seen:raise ValueError("Invalid delivery filename")
            if not isinstance(f["sha256"],str) or not re.fullmatch(r"[0-9a-f]{64}",f["sha256"]):raise ValueError("Invalid delivery digest")
            seen.add(p)
    if len(json.dumps(rows,ensure_ascii=False).encode("utf-8"))>MAX_BYTES:raise ValueError("Delivery metadata exceeds size limit")
    return rows

def review(current,baseline=None,current_version=1):
    """Separate reported receipt leads from all other copies. Deduplicate exact attested groups, not real-world events."""
    validate(current)
    labeled=[]
    if baseline:
        for snapshot in baseline.get("history",[])+[baseline]:
            labeled.extend((snapshot["version"],r) for r in validate(snapshot.get("deliveries",[])))
    labeled.extend((current_version,r) for r in current)
    leads={}
    rows=[]
    for version,r in labeled:
        qualifies=r["kind"]=="new custodian delivery" and all(r[k] for k in ("custodian","request_ref","date","basis"))
        row=dict(r,version=version,qualification="Unverified reported receipt lead" if qualifies else "No new reported receipt lead")
        rows.append(row)
        if qualifies:
            key=tuple(r[k] for k in ("custodian","request_ref","date","timezone","basis"))
            dest=leads.setdefault(key,{"custodian":r["custodian"],"request_ref":r["request_ref"],"date":r["date"],"timezone":r["timezone"],"basis":r["basis"],"versions":[],"files":[]})
            if version not in dest["versions"]:dest["versions"].append(version)
            for f in r["files"]:
                if f not in dest["files"]:dest["files"].append(f)
    return {"scope":SCOPE,"rows":rows,"receipt_leads":list(leads.values()),"receipt_lead_count":len(leads)}
