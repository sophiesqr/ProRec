"""Generate the same curated source-backed report used in the public demo.

No external model, service, or user files are accessed.
Run from repo root: python demo/report_preview.py /tmp/prorec-report-preview
"""
import json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from fictional_demo import demo_ledger,demo_export

def main(folder):
    folder=Path(folder);folder.mkdir(parents=True,exist_ok=True)
    ledger=demo_ledger()
    review=ledger["citation_review"]
    assert review["unresolved"]==0,review
    assert ledger["request_item_review"]["mapped_item_candidates"]==14
    for kind in ("docx","pdf","md","xlsx","html"):
        name="ProRec_Illustrative_Verification.html" if kind=="html" else f"ProRec_Illustrative_Investigation.{kind}"
        (folder/name).write_bytes(demo_export(kind))
    (folder/"fictional_ledger.json").write_text(json.dumps(ledger,indent=2))
    print(f"{review['count']} checked fictional citation locators; {len(ledger['evidence_relationships']['groups'])} exact identifier groups")
if __name__=="__main__":main(sys.argv[1])
