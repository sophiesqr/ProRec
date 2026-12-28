"""Synthetic PDF extraction benchmark; no real records or answer keys in inputs."""
import argparse, json, os, random, sqlite3, subprocess, sys, tempfile, time, platform
from pathlib import Path
import fitz
from PIL import Image, ImageDraw, ImageFont
ROOT=Path(__file__).resolve().parent

def corpus(folder,n,pages,mixed):
    scanned=0
    for i in range(n):
        d=fitz.open()
        for j in range(pages):
            p=d.new_page()
            lines=["SYNTHETIC TEST RECORD - NOT AN ACTUAL GOVERNMENT RECORD",
                   f"Fictional agency: Alder Lantern Records Bureau | ID SYN-{i:06d}-{j:03d}",
                   "Fictional custodian: Rowan Example | Reference TEST-ONLY",
                   "This controlled record describes a fictional administrative review.",
                   "The fictional register contains an approval, a reference and a date.",
                   "No actual transaction or legal conclusion is represented here."]
            if mixed and (i*pages+j)%5==0:
                im=Image.new("RGB",(1224,1584),"white")
                draw=ImageDraw.Draw(im)
                try: font=ImageFont.truetype("DejaVuSans.ttf",24)
                except OSError: font=ImageFont.load_default()
                draw.multiline_text((50,80),"\n".join(lines),fill="black",font=font,spacing=15)
                import io
                b=io.BytesIO();im.save(b,format="PNG");p.insert_image(p.rect,stream=b.getvalue());scanned+=1
            else:
                p.insert_text((40,70),"\n".join(lines),fontsize=10)
                # Native text plus a decorative image exercises selective OCR.
                im=Image.new("RGB",(40,40),"gray")
                import io
                b=io.BytesIO();im.save(b,format="PNG");p.insert_image(fitz.Rect(40,180,60,200),stream=b.getvalue())
        d.save(folder/f"SYN-{i:06d}.pdf");d.close()
    return scanned

def run(n,pages,mixed,mode,repeat):
    with tempfile.TemporaryDirectory(prefix="prorec-bench-") as tmp:
        root=Path(tmp); records=root/"records";records.mkdir()
        scanned=corpus(records,n,pages,mixed)
        env=dict(os.environ,PROREC_OCR_MODE=mode,OMP_THREAD_LIMIT="1",OMP_NUM_THREADS="1")
        db=root/"bench.sqlite"
        start=time.perf_counter()
        proc=subprocess.run([sys.executable,str(ROOT/"ingest.py"),"--db",str(db),"ingest",str(records),"--ocr"],env=env,capture_output=True,text=True)
        elapsed=time.perf_counter()-start
        result=dict(documents=n,pages=n*pages,scanned_pages=scanned,mode=mode,repeat=repeat,seconds=round(elapsed,3),returncode=proc.returncode,input_bytes=sum(p.stat().st_size for p in records.iterdir()))
        if proc.returncode==0:
            result["summary"]=json.loads(proc.stdout)
            with sqlite3.connect(db) as conn:
                result["methods"]=dict(conn.execute("SELECT method,count(*) FROM units GROUP BY method"))
                result["identifiers_found"]=sum(bool(conn.execute("SELECT 1 FROM units WHERE text LIKE ? LIMIT 1",(f"%SYN-{i:06d}-{j:03d}%",)).fetchone()) for i in range(n) for j in range(pages))
            statuses=result["summary"]["document_status"]
            result["passed"]=sum(statuses.get(k,0) for k in ("complete","review"))==n and result["identifiers_found"]==n*pages
        else:
            result["passed"]=False;result["error"]=proc.stderr[-2000:]
        return result

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--sizes",type=int,nargs="+",default=[10])
    p.add_argument("--pages",type=int,default=3)
    p.add_argument("--repeats",type=int,default=1)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    if min(a.sizes)<1 or a.pages<1 or a.repeats<1:p.error("Positive sizes required")
    with a.output.open("x",encoding="utf-8") as out:
        print(json.dumps({"kind":"environment","platform":platform.platform(),"python":sys.version,"cpu_count":os.cpu_count(),"scope":"PDF ingestion only; not full investigation or cloud benchmark"}),file=out,flush=True)
        for n in a.sizes:
            for mixed in (False,True):
                for mode in ("comprehensive","screening"):
                    for repeat in range(a.repeats):
                        r=run(n,a.pages,mixed,mode,repeat+1)
                        line=json.dumps(r);print(line,flush=True);print(line,file=out,flush=True)
if __name__=="__main__":main()
