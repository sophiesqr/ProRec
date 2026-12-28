"""Exact repeated source-content leads, never automatic record deduplication."""
import hashlib,re,sqlite3,unicodedata
from collections import defaultdict
from pathlib import Path

SCOPE=("Identical file-byte digests or identical normalized extracted text are duplicate-content leads only. "
       "A repeated record may be a legitimate overlapping production, revision, template or repeated exhibit. "
       "Text matches do not verify identical visual pages, transactions or payments. All source locators remain in the evidence plan; nothing is automatically removed.")

def screen(database,production,manifest):
    """Use all usable local production units; retain every original locator."""
    roles={d["id"]:d.get("role") for d in manifest.get("documents",[])}
    groups=defaultdict(list);byte_groups=defaultdict(list)
    for e in production:
        if roles.get(e.source_id) not in ("production","correspondence"):continue
        normalized=" ".join(unicodedata.normalize("NFC",e.text).split())
        # Suppress routine small boilerplate lines; this is a discovery filter,
        # never an extraction or coverage exclusion.
        if len(normalized)<160 or sum(c.isalnum() for c in normalized)<100:continue
        key=hashlib.sha256(normalized.encode("utf-8")).hexdigest()
        groups[key].append({"source_id":e.source_id,"locator":e.locator,"quote":e.text[:240]})
    with sqlite3.connect(Path(database).resolve().as_uri()+"?mode=ro",uri=True) as db:
        # Older test fixtures can lack checksums; do not infer byte duplicates.
        columns={r[1] for r in db.execute("PRAGMA table_info(documents)")}
        if "sha256" in columns:
            for sid,digest in db.execute("SELECT id,sha256 FROM documents WHERE present=1 AND sha256 IS NOT NULL"):
                if roles.get(sid) in ("production","correspondence") and isinstance(digest,str) and re.fullmatch(r"[0-9a-fA-F]{64}",digest):
                    byte_groups[digest.lower()].append(sid)
    results=[];files=[]
    for digest,refs in groups.items():
        distinct={(r["source_id"],r["locator"]):r for r in refs}
        if len(distinct)>1:results.append({"group_id":"TXT-"+digest[:12],"unit_count":len(distinct),"records":list(distinct.values())})
    for digest,ids in byte_groups.items():
        if len(set(ids))>1:files.append({"group_id":"FILE-"+digest[:12],"file_count":len(set(ids)),"source_ids":sorted(set(ids))})
    results.sort(key=lambda x:(-x["unit_count"],x["group_id"]));files.sort(key=lambda x:(-x["file_count"],x["group_id"]))
    return {"scope":SCOPE,"identical_file_groups":files,"repeated_text_groups":results,
            "file_group_count":len(files),"text_group_count":len(results)}
