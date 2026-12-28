"""Synthetic OCR-layer reuse benchmark; no external AI and no real records."""
import json,os,re,tempfile,time
from pathlib import Path
from unittest.mock import patch
import fitz
import ingest

def fixture(path,searchable=16):
    expected={}
    with fitz.open() as doc:
        for i in range(searchable+2):
            label=f"RECEIPT SXR-{i+101:03d}"
            text=label+"\nFictional total 123"
            with fitz.open() as raster_src:
                p=raster_src.new_page(width=612,height=792)
                p.insert_text((36,80),text,fontsize=17)
                pix=p.get_pixmap(matrix=fitz.Matrix(2,2),alpha=False)
                page=doc.new_page(width=612,height=792)
                page.insert_image(page.rect,pixmap=pix)
            if i<searchable:
                page.insert_text((36,80),text,fontsize=17,render_mode=3)
            elif i==searchable+1:
                page.insert_text((36,40),"Visible cover label",fontsize=10)
            expected[f"page:{i+1}"]=label
        doc.save(path,deflate=True)
    return expected

def old_screening(page,native):
    words=re.findall(r"\b[^\W\d_]{2,}\b",native)
    return "native-image-ocr-deferred" if len(native.strip())>=200 and len(words)>=30 else None

def run(path,expected,legacy=False):
    start=time.perf_counter()
    selector=old_screening if legacy else ingest.reusable_text_layer
    with patch.dict(os.environ,{"PROREC_OCR_MODE":"screening","OMP_THREAD_LIMIT":"1","OMP_NUM_THREADS":"1"}),patch.object(ingest,"reusable_text_layer",side_effect=selector),patch.object(ingest,"ocr",wraps=ingest.ocr) as called:
        results={loc:(method,status,text) for loc,method,status,text in ingest.pdf_units(path,True,"eng") if not loc.endswith("/layout")}
    elapsed=time.perf_counter()-start
    recovered=sum(expected[loc] in text for loc,(method,status,text) in results.items())
    assert len(results)==len(expected) and all(status=="review" for method,status,text in results.values()),results
    assert recovered==len(expected) if legacy else recovered==len(expected)-1,results
    if not legacy:
        assert "Visible cover label" in results["page:18"][2] and results["page:18"][0]=="native-image-ocr-deferred"
    return {"seconds":round(elapsed,3),"ocr_calls":called.call_count,"existing_layers_reused":sum(method=="existing-ocr-text-layer" for method,status,text in results.values()),"identifiers_recovered":recovered}
def main():
    with tempfile.TemporaryDirectory() as td:
        file=Path(td)/"fictional.pdf";expected=fixture(file)
        legacy=run(file,expected,True);current=run(file,expected)
        assert legacy["ocr_calls"]==18 and current["ocr_calls"]==1 and current["existing_layers_reused"]==16,(legacy,current)
        print(json.dumps({"scope":"Fictional searchable OCR PDFs on this machine; not Render or real-world accuracy","pages":18,"previous_screening":legacy,"adaptive_screening":current,"partial_image_only_content_note":"The mixed page contains a visible text heading, not the image-only receipt identifier. Default screening retains the heading and flags the page rather than rerunning OCR; use comprehensive OCR or inspect the original if the missing visual content matters.","external_ai_calls":0},indent=2))
if __name__=="__main__":main()
