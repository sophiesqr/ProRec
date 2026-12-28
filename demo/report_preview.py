"""Offline report-design demonstration: all records and analysis are fictional.
No AI or external service is called. This exercises the actual ProRec exporters.
Run from repo root: python demo/report_preview.py /tmp/prorec-report-preview
"""
import json,sqlite3,sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from dify_backend import DifyClient
from hybrid_investigation import investigate
from ai_report_export import export

from fictional_demo import RECORDS,DRAFT

def main(folder):
    folder=Path(folder);folder.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory() as directory:
        dbpath=Path(directory)/"preview.db"
        with sqlite3.connect(dbpath) as db:
            db.executescript("CREATE TABLE documents(id TEXT,path TEXT,status TEXT,present INTEGER); CREATE TABLE units(id INTEGER,doc_id TEXT,locator TEXT,text TEXT,status TEXT,method TEXT);")
            for sid,(filename,lines) in RECORDS.items():
                db.execute("INSERT INTO documents VALUES(?,?,?,1)",(sid,filename,"complete"))
                for n,line in enumerate(lines,1):
                    db.execute("INSERT INTO units(doc_id,locator,text,status,method) VALUES(?,?,?,?,?)",(sid,f"line:{n}",line,"ok","native"))
        req=["SYN-REQUEST","SYN-FOLLOW"]
        with patch.dict("os.environ",{"DIFY_API_URL":"https://api.dify.ai/v1","DIFY_API_KEY":"offline-fictional-preview"}),patch.object(DifyClient,"reconcile",return_value={"report":DRAFT}):
            ledger=investigate(dbpath,req,[sid for sid in RECORDS if sid not in req],Path(directory)/"ledger.json",authorized=True,max_runs=1)
        ledger["illustrative_preview"]=True
        ledger["manifest"]["documents"]=[dict(d,role="correspondence") if d["id"] in ("SYN-MAIL","SYN-REPLY") else d for d in ledger["manifest"]["documents"]]
        # Original model output here is entirely curated for design-review purposes.
        # No external workflow was invoked.
        review=ledger["citation_review"]
        if review["unresolved"]:raise AssertionError(review)
        for kind in ("docx","pdf","md"):
            (folder/f"ProRec_Illustrative_Investigation.{kind}").write_bytes(export(ledger,kind))
        (folder/"fictional_ledger.json").write_text(json.dumps(ledger,indent=2))
        print(f"{review['count']} verified fictional source citations; {len(ledger['evidence_relationships']['groups'])} exact identifier connections")
if __name__=="__main__":main(sys.argv[1])
