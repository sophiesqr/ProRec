"""Reproducible synthetic native-PDF extraction and offline planning benchmark.
No external model calls. Not a Render, OCR or legal accuracy benchmark.
"""
import argparse,json,os,platform,resource,sqlite3,subprocess,sys,tempfile,time
from pathlib import Path
import fitz
from evidence_batching import plan
from global_evidence_index import build_index
from targeted_evidence import retrieve
from louisiana_compliance import screen

ROOT=Path(__file__).resolve().parent

def run(n):
    with tempfile.TemporaryDirectory(prefix="prorec-scale-") as tmp:
        root=Path(tmp);records=root/"records";records.mkdir()
        for i in range(n):
            with fitz.open() as doc:
                for j in range(1,4):
                    page=doc.new_page()
                    ident=f"SYN-{i:06d}-{j:03d}"
                    text=("SYNTHETIC TEST RECORD — NOT AN ACTUAL GOVERNMENT RECORD\n"
                          f"Fictional Alder Lantern Records Bureau | {ident}\n"
                          +"\n".join((["Request: provide contracts and invoices, including SYN-C-000001."] if i==0 else
                          [f"Fictional Violet Compass Works contract SYN-C-{i:06d}.",
                           f"Fictional invoice SYN-I-{i:06d} refers to contract SYN-C-{i:06d}.",
                           "Fictional amount: 1200 test dollars. No actual transaction."])))
                    page.insert_text((40,70),text,fontsize=10)
                doc.save(records/f"record-{i:06d}.pdf",deflate=True)
        total_bytes=sum(p.stat().st_size for p in records.iterdir())
        db=root/"evidence.sqlite"
        start=time.perf_counter()
        proc=subprocess.run([sys.executable,str(ROOT/"ingest.py"),"--db",str(db),"ingest",str(records),"--ocr"],
                            env=dict(os.environ,PROREC_OCR_MODE="screening",OMP_THREAD_LIMIT="1",OMP_NUM_THREADS="1"),
                            capture_output=True,text=True,timeout=600)
        ingestion=time.perf_counter()-start
        if proc.returncode:raise RuntimeError(proc.stderr[-3000:])
        with sqlite3.connect(db) as conn:
            docs=conn.execute("SELECT id,path,status FROM documents WHERE present=1 ORDER BY path").fetchall()
            units=conn.execute("SELECT d.path,u.locator,u.text FROM units u JOIN documents d ON d.id=u.doc_id WHERE d.present=1").fetchall()
            unique_hashes=conn.execute("SELECT count(DISTINCT sha256) FROM documents WHERE present=1").fetchone()[0]
            methods=dict(conn.execute("SELECT method,count(*) FROM units GROUP BY method"))
        recovered=sum(f"SYN-{int(Path(p).stem.split('-')[-1]):06d}-{int(loc.split(':')[1]):03d}" in txt for p,loc,txt in units if loc.startswith("page:"))
        assert len(docs)==unique_hashes==n and all(d[2]=="complete" for d in docs), "Extraction incomplete"
        assert len(units)==recovered==n*3, "Source-specific identifier recovery failed"
        start=time.perf_counter()
        result=plan(db,[docs[0][0]],[d[0] for d in docs[1:]])
        planning=time.perf_counter()-start
        evidence=[e for b in result["batches"] for e in b]
        start=time.perf_counter()
        index=build_index(result["requests"],result["batches"])
        selection=retrieve(" ".join(e.text for e in result["requests"]),evidence,budget=120000,request_queries=[e.text for e in result["requests"]])
        legal=screen(result["requests"],evidence)
        analysis=time.perf_counter()-start
        assert len(evidence)==(n-1)*3==index["production_units_indexed"]==legal["production_units_screened"]
        return {"documents":n,"pages":n*3,"input_bytes":total_bytes,"unique_hashes":unique_hashes,
                "recovered_page_ids":recovered,"methods":methods,"ingestion_seconds":round(ingestion,3),
                "planning_seconds":round(planning,3),"offline_index_retrieval_screen_seconds":round(analysis,3),
                "batch_count":len(result["batches"]),"within_current_batch_limit":len(result["batches"])<=10,
                "retrieval_coverage":selection["manifest"],"external_workflow_calls":0,
                "peak_self_rss_linux_kib":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                "peak_child_rss_linux_kib":resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss}

def main():
    ap=argparse.ArgumentParser();ap.add_argument("--sizes",nargs="+",type=int,default=[10,100,500]);ap.add_argument("--repeats",type=int,default=1);a=ap.parse_args()
    if any(n<2 or n>1000 for n in a.sizes) or not 1<=a.repeats<=3:ap.error("Invalid benchmark sizes or repeats")
    print(json.dumps({"scope":"Synthetic native PDF ingestion plus offline planning/indexing; no live AI or browser uploads",
        "platform":platform.platform(),"python":sys.version,"cpu_count":os.cpu_count(),"commit":os.environ.get("GITHUB_SHA")}),flush=True)
    for n in a.sizes:
        for repeat in range(1,a.repeats+1):
            print(json.dumps({"repeat":repeat,**run(n)}),flush=True)
if __name__=="__main__":main()
