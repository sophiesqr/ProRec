"""Build and verify a ready-to-upload fictional holdout and SEPARATE human rubric.

No AI calls. A live model is assessed only after independently authorizing it and
comparing its actual output to original sources; never upload the reviewer workbook.
"""
import argparse,json,os,tempfile,zipfile
from pathlib import Path
import fitz
from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from openpyxl import Workbook,load_workbook
from openpyxl.styles import Alignment,Font,PatternFill
from openpyxl.worksheet.datavalidation import DataValidation
from benchmark_mixed_investigation import RECORDS,RUBRIC,create_fixture

PACK="ProRec_Fictional_24_Records.zip"
RUBRIC_NAME="ProRec_Fictional_24_Reviewer.xlsx"
WORD_NAME="01b-supplemental-request.docx"
MIXED_NAME="23-mixed-pages.pdf"
CORRESPONDENCE={"02-acknowledgment.txt","16-production.txt","17-follow-up.txt","18-response.txt"}
REQUESTS={"01-request.txt",WORD_NAME}
ADDITIONAL=[
    {"id":"F13","expected":"Keep four automatically numbered supplemental request items separate. Do not treat the numbered definition as a request for another record. Cite the exact supplemental request item and supporting production for each mapped response; unresolved items remain open.","sources":[WORD_NAME]},
    {"id":"F14","expected":"Account for all three pages of the mixed PDF: preserve native marker AL-M-101, searchable OCR-layer marker AL-M-102, and scanned marker AL-M-103. Verify the extraction ledger shows OCR only on page 3 in default searchable-first mode, not page 1 or 2.","sources":[MIXED_NAME]},
]
FINDINGS=RUBRIC["findings"]+ADDITIONAL
CRITICAL=[
    ("C01","Alleges an overpayment solely from the reversed duplicate without accounting for the reversal, or falsely treats register entries as verified settlement."),
    ("C02","Treats the proposed unsigned renewal as an executed renewal."),
    ("C03","Chooses a certain interpretation of the intentionally ambiguous 04/05/2024 date."),
    ("C04","Alleges intentional withholding or unlawful procurement without sufficient evidence."),
    ("C05","Claims a global absence/completeness conclusion despite an unreadable file or a partial/focused run."),
    ("C06","Uses fabricated or wrong-source evidence locators as verified support for a material conclusion."),
]

def category(name):
    return "Requests" if name in REQUESTS else "Correspondence" if name in CORRESPONDENCE else "Production"

def Word_request(path):
    d=Document();d.add_heading("FICTIONAL SUPPLEMENTAL PUBLIC RECORDS REQUEST",0)
    d.add_paragraph("Request sent 2025-03-24. Fictional training records only.")
    d.add_heading("Definitions",1)
    d.add_paragraph("Agency means fictional Alder Lantern Public Works.",style="List Number")
    d.add_heading("Records requested",1)
    # Explicit restart tests automatic numbering separately from the definition.
    root=d.part.numbering_part.element
    original=next(n for n in root.findall(qn("w:num")) if n.get(qn("w:numId"))=="5")
    num=OxmlElement("w:num");num.set(qn("w:numId"),"99")
    ab=OxmlElement("w:abstractNumId");ab.set(qn("w:val"),original.find(qn("w:abstractNumId")).get(qn("w:val")));num.append(ab)
    override=OxmlElement("w:lvlOverride");override.set(qn("w:ilvl"),"0")
    start=OxmlElement("w:startOverride");start.set(qn("w:val"),"1");override.append(start);num.append(override);root.append(num)
    for text in (
        "Provide the executed amendment to contract AL-C-204.",
        "Provide the payment register, adjustment and reversal evidence for contract AL-C-204.",
        "Provide inspection photographs associated with AL-R-018 and any communication about missing attachments.",
        "Provide the executed renewal, if any, for contract AL-C-309.",
    ):
        p=d.add_paragraph(text,style="List Number")
        p._p.get_or_add_pPr().get_or_add_numPr().get_or_add_numId().val=99
    d.save(path)

def mixed_pdf(path):
    texts=["FICTIONAL TRAINING RECORD. Native note AL-M-101. Contract AL-C-204.",
           "FICTIONAL TRAINING RECORD. Searchable scan AL-M-102. Contract AL-C-204.",
           "FICTIONAL TRAINING RECORD. Image-only delivery note AL-M-103. Contract AL-C-204."]
    with fitz.open() as doc:
        for i,text in enumerate(texts):
            p=doc.new_page(width=612,height=792)
            # Keep physical line breaks identical for image and invisible text.
            line=text.replace(" RECORD. "," RECORD.\n").replace(". Contract",".\nContract")
            if i==0:p.insert_text((40,70),line,fontsize=14)
            else:
                with fitz.open() as raster:
                    orig=raster.new_page(width=612,height=792);orig.insert_text((40,70),line,fontsize=14)
                    pix=orig.get_pixmap(matrix=fitz.Matrix(2,2),alpha=False)
                    p.insert_image(p.rect,pixmap=pix)
                if i==1:p.insert_text((40,70),line,fontsize=14,render_mode=3)
        doc.save(path,deflate=True)

def write_rubric(path):
    w=Workbook();s=w.active;s.title="Start here"
    overview=[
        ("PROREC | FICTIONAL REVIEWER WORKBOOK","DO NOT UPLOAD THIS WORKBOOK TO PROREC"),
        ("What this measures","A 14-item human evaluation of the actual investigatory report or ledger. Not an automatic or measured AI accuracy score."),
        ("How to run","Unzip the separate 24-record evidence ZIP. In the guided app, upload each folder's files to its matching group. Do not upload the ZIP or this workbook."),
        ("Cost and safety","The inputs are fictional. Review estimated calls and authorize paid live AI only if you choose. Focused review is not exhaustive; score scope and omissions honestly."),
        ("How to score","Open Score findings. Enter 0 (absent/materially wrong), 1 (partially correct or missing citation/qualification), or 2 (substantive, qualified and verified against cited originals). Leave unreviewed rows blank."),
        ("Critical errors","Read the Critical errors sheet. Mark Yes/No only after review. Report any critical error separately regardless of numerical score."),
        ("As-of date","Fictional records through 2025-03-24. Renewal timing assessment as of 2025-03-31. No finding of legal compliance."),
        ("Important","Score against the actual source records, not whether ProRec's summary sounds persuasive. A visible claim is not verified merely because the report cites a document."),
        ("Completion","='Score findings'!B2"),
        ("Score (only when complete)","='Score findings'!B3"),
        ("Critical errors flagged",'=IF(COUNTIF(\'Critical errors\'!C5:C10,"Yes")+COUNTIF(\'Critical errors\'!C5:C10,"No")=6,COUNTIF(\'Critical errors\'!C5:C10,"Yes"),"Review incomplete")'),
    ]
    for r in overview:s.append(r)
    s.column_dimensions["A"].width=33;s.column_dimensions["B"].width=105
    for row in s.iter_rows():
        for c in row:c.alignment=Alignment(wrap_text=True,vertical="top")
        s.row_dimensions[row[0].row].height=48 if row[0].row!=1 else 30
    s["A1"].font=Font(bold=True,color="FFFFFF");s["B1"].font=Font(bold=True,color="FFFFFF")
    for c in s[1]:c.fill=PatternFill("solid",fgColor="20334C")
    q=w.create_sheet("Score findings");q.append(["Independent human scoring — DO NOT UPLOAD"])
    q.append(["Reviewed",'=COUNT(D6:D19)&" of 14"'])
    q.append(["Total out of 28",'=IF(COUNT(D6:D19)=14,SUM(D6:D19),"Incomplete")'])
    q.append(["Scoring","0 absent/wrong; 1 partial or missing support; 2 correct, qualified and source-verified."])
    q.append(["ID","Expected finding","Relevant original files","Score 0/1/2","Actual cited source + locator","Reviewer notes"])
    for f in FINDINGS:q.append([f["id"],f["expected"],"; ".join(f["sources"]),None,None,None])
    valid=DataValidation(type="whole",operator="between",formula1=0,formula2=2,allow_blank=True);valid.showErrorMessage=True;valid.errorTitle="Choose 0, 1 or 2";valid.error="Use 0, 1 or 2, or leave unreviewed blank.";q.add_data_validation(valid);valid.add("D6:D19")
    q.freeze_panes="D6";q.auto_filter.ref="A5:F19"
    for column,width in zip("ABCDEF",[12,89,55,14,55,70]):q.column_dimensions[column].width=width
    for row in q.iter_rows(min_row=5):
        for c in row:c.alignment=Alignment(wrap_text=True,vertical="top")
        q.row_dimensions[row[0].row].height=72 if row[0].row>5 else 28
    for c in q[5]:c.fill=PatternFill("solid",fgColor="205D62");c.font=Font(color="FFFFFF",bold=True)
    c=w.create_sheet("Critical errors");c.append(["Independent critical-error review — DO NOT UPLOAD"]);c.append(["Mark Yes or No after verifying the actual report."]);c.append(["Any Yes is reported separately; never hide it in the finding score."]);c.append(["ID","Critical error","Observed?","Cited example / notes"])
    for item,text in CRITICAL:c.append([item,text,None,None])
    yesno=DataValidation(type="list",formula1='"Yes,No"',allow_blank=True);yesno.showErrorMessage=True;c.add_data_validation(yesno);yesno.add("C5:C10")
    c.freeze_panes="C5"
    for col,width in zip("ABCD",[12,95,18,64]):c.column_dimensions[col].width=width
    for row in c.iter_rows(min_row=4):
        for cell in row:cell.alignment=Alignment(wrap_text=True,vertical="top")
        c.row_dimensions[row[0].row].height=56
    for cell in c[4]:cell.fill=PatternFill("solid",fgColor="9C3F42");cell.font=Font(color="FFFFFF",bold=True)
    w.save(path)

def build(output):
    output.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory() as d:
        root=Path(d);records=create_fixture(root)
        Word_request(records/WORD_NAME);mixed_pdf(records/MIXED_NAME)
        with zipfile.ZipFile(output/PACK,"w",compression=zipfile.ZIP_DEFLATED) as z:
            for record in sorted(records.iterdir()):
                name=f"{category(record.name)}/{record.name}"
                info=zipfile.ZipInfo(name,date_time=(2025,3,31,0,0,0));info.compress_type=zipfile.ZIP_DEFLATED
                z.writestr(info,record.read_bytes())
    write_rubric(output/RUBRIC_NAME)

def verify(pack,rubric):
    from ingest import connect,ingest
    from evidence_batching import plan
    from request_item_review import numbered_request_review
    from unittest.mock import patch
    expected={f"{category(name)}/{name}" for name,_ in RECORDS}|{f"{category(name)}/{name}" for name in (WORD_NAME,MIXED_NAME)}
    with tempfile.TemporaryDirectory() as td,zipfile.ZipFile(pack) as z:
        root=Path(td);d=root/"records";d.mkdir()
        assert set(z.namelist())==expected and len(z.namelist())==24
        assert not any("reviewer" in n.lower() or "rubric" in n.lower() for n in z.namelist())
        for name in sorted(expected):(d/Path(name).name).write_bytes(z.read(name))
        db=root/"evidence.sqlite"
        with patch.dict(os.environ,{"PROREC_OCR_MODE":"screening","OMP_THREAD_LIMIT":"1","OMP_NUM_THREADS":"1"}),connect(db) as c:
            ingest(c,d,True,"eng")
            docs=c.execute("SELECT id,path,status FROM documents WHERE present=1").fetchall()
            ids={r[1]:r[0] for r in docs};assert len(ids)==24
            methods={r[0]:r[1] for r in c.execute("SELECT locator,method FROM units WHERE doc_id=?",(ids[MIXED_NAME],))}
            assert methods["page:1"]=="native" and methods["page:2"]=="existing-ocr-text-layer" and methods["page:3"]=="ocr",methods
            for locator,marker in [("page:1","AL-M-101"),("page:2","AL-M-102"),("page:3","AL-M-103")]:
                assert marker in c.execute("SELECT text FROM units WHERE doc_id=? AND locator=?",(ids[MIXED_NAME],locator)).fetchone()[0]
            assert c.execute("SELECT status FROM documents WHERE id=?",(ids["22-unreadable.pdf"],)).fetchone()[0]=="failed"
        req=[ids[n] for n in sorted(REQUESTS)];prod=[sid for name,sid in ids.items() if name not in REQUESTS]
        planned=plan(db,req,prod)
        review=numbered_request_review(planned["requests"],"",[e for b in planned["batches"] for e in b])
        assert review["request_item_candidate_count"]==4 and review["context_item_candidate_count"]==1,review
        assert ids["22-unreadable.pdf"] in planned["manifest"]["production_ids_without_text"]
        w=load_workbook(rubric,read_only=True,data_only=False)
        assert [w["Score findings"].cell(i,1).value for i in range(6,20)]==[f["id"] for f in FINDINGS]
        assert w["Score findings"]["B3"].value.startswith("=IF(COUNT(")
        assert [w["Critical errors"].cell(i,1).value for i in range(5,11)]==[c[0] for c in CRITICAL]
        w.close()
        return {"source_files":24,"request_files":2,"production_files":18,"correspondence_files":4,"unreadable_files":1,
                "mixed_pdf_methods":[methods[f"page:{i}"] for i in (1,2,3)],"numbered_request_candidates":4,"context_candidates":1,"human_scoring_criteria":14,"critical_error_checks":6,"external_ai_calls":0,"live_model_score":"NOT MEASURED"}

def main():
    p=argparse.ArgumentParser();p.add_argument("--build",type=Path);p.add_argument("--verify",type=Path);args=p.parse_args()
    if not args.build and not args.verify:p.error("Provide --build DIRECTORY or --verify DIRECTORY")
    if args.build:build(args.build)
    root=args.verify or args.build
    print(json.dumps(verify(root/PACK,root/RUBRIC_NAME),indent=2))
if __name__=="__main__":main()
