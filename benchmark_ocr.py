"""Synthetic OCR benchmark using the same raster limits as ProRec Cloud.
No live AI. Distinguish correct extraction, deferred image text and review status.
"""
import argparse,io,json,os,platform,sqlite3,subprocess,sys,tempfile,time
from pathlib import Path
import fitz
from PIL import Image,ImageDraw,ImageFont
from browser_preflight import preflight

ROOT=Path(__file__).resolve().parent

def image(lines):
    im=Image.new("RGB",(1224,792),"white")
    font=ImageFont.truetype("DejaVuSans.ttf",30)
    ImageDraw.Draw(im).multiline_text((40,40),"\n".join(lines),font=font,fill="black",spacing=12)
    b=io.BytesIO();im.save(b,format="PNG");return b.getvalue()

def run(n,workload,mode):
    with tempfile.TemporaryDirectory(prefix="prorec-ocr-") as tmp:
        root=Path(tmp); records=root/"records";records.mkdir()
        engine=root/"ingest.py"
        code=(ROOT/"ingest.py").read_text()
        old="scale=min(2.5,3500/max(page.rect.width,page.rect.height))"
        new="scale=min(2.5,2200/max(page.rect.width,page.rect.height),(3000000/(page.rect.width*page.rect.height))**0.5)"
        if old not in code:raise RuntimeError("Cloud raster configuration changed")
        engine.write_text(code.replace(old,new))
        expected={}
        for i in range(n):
            name=f"record-{i:05d}.pdf"
            with fitz.open() as doc:
                for j in range(1,4):
                    ident=f"SYN-{i:05d}-{j:02d}"
                    lines=["SYNTHETIC ONLY - NOT AN ACTUAL GOVERNMENT RECORD",
                        "Fictional Alder Lantern Records Bureau",
                        f"Record identifier: {ident}",
                        "Fictional Violet Compass Works administrative register.",
                        "The fictional register records a contract, an invoice,",
                        "an approval, a payment reference, and a custodian note.",
                        "All entities, amounts, dates and events are fictional.",
                        "No actual transaction or legal conclusion is represented."]
                    if i==0:lines.append("Request: provide contract and invoice records.")
                    page=doc.new_page(width=612,height=792)
                    category="native"
                    hidden=None
                    if i>0 and (workload=="scanned" or workload=="mixed" and (i*3+j)%5==0):
                        page.insert_image(fitz.Rect(0,0,612,396),stream=image(lines));category="scan"
                    else:
                        page.insert_text((36,50),"\n".join(lines),fontsize=10)
                        if i>0 and workload=="hybrid":
                            hidden=f"IMG-{i:05d}-{j:02d}"
                            page.insert_image(fitz.Rect(36,240,576,590),stream=image(["SYNTHETIC IMAGE ATTACHMENT",f"Image-only identifier: {hidden}"]))
                            category="hybrid"
                    expected[(name,f"page:{j}")]=(ident,category,hidden)
                doc.save(records/name,garbage=3,deflate=True)
        db=root/"evidence.sqlite"
        start=time.perf_counter()
        p=subprocess.run([sys.executable,str(engine),"--db",str(db),"ingest",str(records),"--ocr"],
            env=dict(os.environ,PROREC_OCR_MODE=mode,OMP_THREAD_LIMIT="1",OMP_NUM_THREADS="1"),capture_output=True,text=True,timeout=900)
        elapsed=time.perf_counter()-start
        if p.returncode:raise RuntimeError(p.stderr[-2000:])
        with sqlite3.connect(db) as c:
            docs=c.execute("SELECT id,path,status FROM documents WHERE present=1 ORDER BY path").fetchall()
            units=c.execute("SELECT d.path,u.locator,u.method,u.status,u.text FROM units u JOIN documents d ON d.id=u.doc_id WHERE d.present=1").fetchall()
        counts={"native":0,"scan":0,"hybrid":0}; found=dict(counts)
        missing=[];hidden_found=hidden_total=deferred=0;methods={}
        observed=set()
        for path,loc,method,status,text in units:
            if (path,loc) not in expected:continue
            ident,category,hidden=expected[(path,loc)]
            observed.add((path,loc));counts[category]+=1
            methods[method]=methods.get(method,0)+1
            if ident in text:found[category]+=1
            else:missing.append({"file":path,"locator":loc,"expected_id":ident,"status":status})
            if hidden:
                hidden_total+=1;hidden_found+=int(hidden in text)
            deferred+=int(method=="native-image-ocr-deferred")
        statuses={}
        for _,_,s in docs:statuses[s]=statuses.get(s,0)+1
        result={"documents":n,"pages":n*3,"workload":workload,"mode":mode,"seconds":round(elapsed,3),
            "input_bytes":sum(p.stat().st_size for p in records.iterdir()),"page_types":counts,"page_ids_recovered":found,
            "image_only_ids_recovered":hidden_found,"image_only_ids_total":hidden_total,"ocr_deferred_pages":deferred,
            "document_statuses":statuses,"methods":methods,"missing_page_ids":missing,"external_calls":0}
        assert len(docs)==n and len(observed)==len(expected),result
        preview=preflight(db,[docs[0][0]],[d[0] for d in docs[1:]])
        result["strict_extraction_preflight"]=preview["strict_extraction_preflight"]
        result["planned_batches"]=preview["batch_workflow_calls"]
        print(json.dumps(result),flush=True)
        # Image-only content is intentionally missed by screening and must remain flagged.
        assert not missing and all(s in ("complete","review") for _,_,s in docs),result
        if workload=="hybrid" and mode=="screening":
            assert deferred==hidden_total and hidden_found==0 and not preview["strict_extraction_preflight"],result
        if workload=="hybrid" and mode=="comprehensive":
            assert hidden_found==hidden_total,result

def main():
    p=argparse.ArgumentParser();p.add_argument("--large",type=int,default=100);a=p.parse_args()
    if not 2<=a.large<=500:p.error("Invalid scale")
    print(json.dumps({"scope":"Synthetic OCR only; same raster limits, not Render hardware","platform":platform.platform(),"cpus":os.cpu_count(),"commit":os.environ.get("GITHUB_SHA"),"tesseract":subprocess.check_output(["tesseract","--version"],text=True).splitlines()[0]}),flush=True)
    for n,workload,mode in [(10,"scanned","screening"),(10,"hybrid","screening"),(10,"hybrid","comprehensive"),(a.large,"mixed","screening")]:
        run(n,workload,mode)
if __name__=="__main__":main()
