"""Fictional 100-page native-layout holdout (no AI or external calls)."""
import json,time,tempfile
from pathlib import Path
import fitz
from ingest import pdf_units

def main():
    with tempfile.TemporaryDirectory() as folder:
        path=Path(folder)/"synthetic_layout_holdout.pdf"
        with fitz.open() as doc:
            for n in range(100):
                page=doc.new_page(width=612,height=792)
                page.insert_text((72,72),"Fictional procurement record with enough visible native text to be indexed.",fontsize=12)
                if n%5==0:
                    page.insert_text((70,180),"Signature:",fontsize=11);page.draw_line((70,165),(250,165),width=.7)
                elif n%5==1:
                    page.insert_text((75,165),"Fictional typed signatory",fontsize=11);page.draw_line((70,170),(250,170),width=.7);page.insert_text((70,186),"Signature:",fontsize=11)
                elif n%5==2:
                    page.insert_text((75,165),"SYNTHETIC CONCEALED VALUE",fontsize=11);page.draw_rect(fitz.Rect(70,149,265,170),color=None,fill=(0,0,0))
                elif n%5==3:
                    page.draw_rect(fitz.Rect(70,149,265,170),color=None,fill=(0,0,0));page.insert_text((75,165),"VISIBLE WHITE HEADER",color=(1,1,1),fontsize=11)
            doc.save(path)
        start=time.monotonic();units=list(pdf_units(path,False,"eng"));elapsed=time.monotonic()-start
        observations=[json.loads(t) for _,m,_,t in units if m=="metadata"]
        kinds={k:sum(1 for row in observations for x in row["observations"] if x["kind"]==k) for k in {x["kind"] for row in observations for x in row["observations"]}}
        summary={"pages":sum(1 for _,m,_,_ in units if m!="metadata"),"candidate_counts":kinds,
            "concealed_sample_excluded":all("SYNTHETIC CONCEALED VALUE" not in t for _,_,_,t in units),
            "white_headers_preserved":sum("VISIBLE WHITE HEADER" in t for _,m,_,t in units if m!="metadata"),
            "elapsed_seconds":round(elapsed,3),"scope":"Synthetic simple native PDF fixtures only. Candidate counts are not real-world accuracy or certified signature/redaction detection."}
        print(json.dumps(summary,indent=2))
        assert summary["pages"]==100 and kinds["apparent signature line needing review"]==20 and kinds["dark rectangular region"]==40
        assert summary["concealed_sample_excluded"] and summary["white_headers_preserved"]==20
if __name__=="__main__":main()
