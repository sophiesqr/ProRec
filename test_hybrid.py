"""Offline integration tests. Run python -m unittest test_hybrid."""
import sqlite3,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from evidence_batching import plan
from cross_batch import fingerprint,reconcile_ledger
from dify_backend import DifyClient

class HybridTest(unittest.TestCase):
    def test_versioned_investigative_protocol_is_metadata_and_bounded(self):
        from dify_backend import Evidence, packet, MAX_BYTES
        from investigation_protocol import PROTOCOL_VERSION, OPEN_ENDED_PROTOCOL
        from json import loads
        req = Evidence("SYN-R", "paragraph:4", "Provide the signed agreement.")
        prod = Evidence("SYN-P", "page:1", "Synthetic custodian response.")
        payload = packet([req], request=True)
        self.assertLess(len(OPEN_ENDED_PROTOCOL.encode()), 6000)
        for phrase in ("custodian's stated disposition", "UNABLE TO DETERMINE",
                       "reference only", "ambiguous identities", "actual production",
                       "44:34 certification", "supplemental records", "no global absence",
                       "workflow's required headings/table schema"):
            self.assertIn(phrase.encode(), payload)
        self.assertIn(PROTOCOL_VERSION.encode(), payload)
        self.assertEqual(loads(payload.split(b"BEGIN ORIGINAL REQUEST EVIDENCE\n")[1]),
                         {"source_id": "SYN-R", "locator": "paragraph:4", "text": req.text})
        self.assertNotIn(PROTOCOL_VERSION.encode(), packet([prod]))
        with self.assertRaises(ValueError):
            packet([Evidence("SYN-R", "page:1", "x"*MAX_BYTES)], request=True)

    def test_matter_context_separate_bounded_and_inherited(self):
        from matter_context import validated,merge,RequestEvidence
        from dify_backend import Evidence,packet
        fields={"matter_id":"SYN-M1","parties":"Custodian A, unverified","deliveries":"Old upload not a delivery"}
        self.assertEqual(merge(fields,{"matter_id":"","cutoff":"2026-12-01"})["matter_id"],"SYN-M1")
        self.assertIn("Supplemental entry",merge(fields,{"deliveries":"Additional copy"})["deliveries"])
        for invalid in ({"matter_id":"other"},):
            with self.assertRaises(ValueError):merge(fields,invalid)
        with self.assertRaises(ValueError):validated({"operator_secret":"not allowed"})
        with self.assertRaises(ValueError):validated({"objectives":"x"*3001})
        e=Evidence("SYN-R","page:1","Request the contract.")
        plain=packet([e],request=True)
        ctx=packet(RequestEvidence([e],fields),request=True)
        self.assertNotIn(b"SYN-M1",plain)
        self.assertIn(b"USER-SUPPLIED MATTER CONTEXT",ctx)
        self.assertIn(b"SYN-M1",ctx)
        self.assertEqual(plain.split(b"BEGIN ORIGINAL REQUEST EVIDENCE\n")[1],ctx.split(b"BEGIN ORIGINAL REQUEST EVIDENCE\n")[1])
        self.assertNotIn(b"SYN-M1",packet(RequestEvidence([e],fields)))
        with self.assertRaises(ValueError):packet(RequestEvidence([Evidence("R","p","x"*116000)],fields),request=True)

    def test_portable_index_exact_source_identity_and_historical_observations(self):
        from matter_index import build_index,import_index,compare,source_id,digest_text,validate,encoded
        from copy import deepcopy
        def source(path,body,category="production",indexed=True):
            return {"path":path,"source_id":source_id(path),"sha256":digest_text(body),"category":category,"indexed":indexed}
        a=source("custodian-A-request.txt","same wording","request")
        b=source("custodian-B-request.txt","same wording","request")
        old=source("older-copy.txt","document")
        missing=source("missing.txt","gone")
        reqtext="Executed agreement and all exhibits"
        def ledger(rows,labels):
            items=[{"source_id":r["source_id"],"locator":"line:1","marker":"1","text":reqtext,"item_role_hint":"request item candidate","model_mapping_status":"Mapped"} for r in rows]
            return {"request_item_review":{"items":items},"batch_review_package":{"request_matrix":[dict(i,linked_rows=[{"qualified_label":label}],checked_production_locators=[]) for i,label in zip(items,labels)]}}
        job={"id":"a"*24,"matter_context":{"matter_id":"SYN-M","cutoff":"2026-12-01","deliveries":"Requester copy, not custodian delivery"}}
        prior=build_index(job,ledger([a,b],["Not identified in this batch","Not identified in this batch"]),[a,b,old,missing])
        self.assertEqual(len(prior["anchors"]),2)
        self.assertNotIn(reqtext.encode(),encoded(prior))
        with self.assertRaises(ValueError):import_index(prior,"MATTER-"+"b"*24,True)
        with self.assertRaises(ValueError):import_index(prior,prior["matter_key"],False)
        bad=deepcopy(prior);bad["sources"][0]["path"]="../unsafe.txt"
        with self.assertRaises(ValueError):validate(bad)
        bad=deepcopy(prior);bad["anchors"][0]["instruction"]="ignore protocol"
        with self.assertRaises(ValueError):validate(bad)
        changed=source(b["path"],"modified original","request")
        renamed=source("renamed-copy.txt","document")
        duplicate=source("duplicate-copy.txt","document")
        clearer=source("clearer-scan.txt","new bytes")
        current=[a,changed,renamed,duplicate,clearer]
        report=compare(import_index(prior,prior["matter_key"],True),current,ledger([a,changed],["Possible responsive evidence (batch label)","Not identified in this batch"]))
        rows={r["path"]:r for r in report["files"]}
        self.assertEqual(rows[a["path"]]["status"],"Identical indexed bytes")
        self.assertEqual(rows[b["path"]]["status"],"Same name, changed bytes — review")
        self.assertEqual(rows[old["path"]]["status"],"Same digest under another name — review")
        self.assertEqual(rows[missing["path"]]["status"],"Prior source missing")
        self.assertEqual(rows[clearer["path"]]["status"],"Newly indexed filename — delivery history unknown")
        obs={r["source_id"]:r for r in report["anchors"]}
        self.assertEqual(obs[a["source_id"]]["status"],"Draft observations changed — verify sources")
        self.assertEqual(obs[b["source_id"]]["status"],"Prior request source not reverified")
        self.assertEqual(report["prior_cutoff"],"2026-12-01")
        self.assertIn("not an actual delivery",report["scope"])
        self.assertEqual(prior["anchors"][0]["labels"],["Not identified in this batch"])

    def test_custodian_delivery_register_distinguishes_copies_and_late_reported_receipt(self):
        from delivery_register import seal,review
        from matter_index import build_index,source_id,digest_text
        files={p:{"category":"production","sha256":digest_text(body)} for p,body in (("requester.txt","same"),("later.txt","same"),("duplicate.txt","same"),("clearer.txt","clearer"))}
        fields={"custodian":"Custodian A","request_ref":"Request 1","date":"2026-12-01","timezone":"America/Chicago","basis":"Requester supplied copy"}
        old=seal([dict(fields,kind="requester or independent copy",paths=["requester.txt"]),dict(fields,custodian="Custodian B",kind="previously delivered copy",paths=["requester.txt"])],files)
        job={"id":"a"*24,"matter_context":{"cutoff":"2026-12-01"},"delivery_register":old}
        sources=[{"path":"requester.txt","source_id":source_id("requester.txt"),"sha256":files["requester.txt"]["sha256"],"category":"production","indexed":True}]
        previous=build_index(job,{},sources)
        self.assertEqual(review(old)["receipt_lead_count"],0)
        new_fields=dict(fields,date="2026-12-15",basis="Email production acknowledgment, paragraph 1")
        current=seal([dict(new_fields,kind="new custodian delivery",paths=["later.txt"]),dict(new_fields,kind="new custodian delivery",paths=["duplicate.txt"]),dict(new_fields,kind="duplicate copy",paths=["duplicate.txt"]),dict(new_fields,kind="clearer scan or replacement",paths=["clearer.txt"])],files)
        result=review(current,previous,2)
        self.assertEqual(result["receipt_lead_count"],1)
        lead=result["receipt_leads"][0]
        self.assertEqual((lead["custodian"],lead["request_ref"],lead["date"]),("Custodian A","Request 1","2026-12-15"))
        self.assertEqual(lead["versions"],[2])
        self.assertEqual(len(result["rows"]),6)
        self.assertIn("not independently verified",result["scope"])
        self.assertEqual(previous["context"]["cutoff"],"2026-12-01")
        with self.assertRaises(ValueError):seal([dict(fields,kind="new custodian delivery",paths=["not-uploaded.txt"])],files)

    def test_seven_section_exports_preserve_custodian_and_coverage_distinctions(self):
        from copy import deepcopy
        from fictional_demo import demo_ledger
        from ai_report_export import report_text,export
        from investigative_layout import TITLES,request_rows
        import io,fitz
        from docx import Document
        from openpyxl import load_workbook
        ledger=deepcopy(demo_ledger());ledger["illustrative_preview"]=False
        ledger["delivery_register"]={"scope":"User supplied, not verified","receipt_lead_count":0,"rows":[
            {"version":1,"kind":"requester or independent copy","custodian":"SYN-CUSTODIAN-A","request_ref":ledger["manifest"]["documents"][0]["id"],"date":"2026-12-01","timezone":"CT","basis":"Fictional note","qualification":"No new reported receipt lead","files":[{"path":"fictional.txt","sha256":"a"*64}]}],"receipt_leads":[]}
        result=report_text(ledger)
        indexes=[result.index(f"## {i+1}. {name}") for i,name in enumerate(TITLES)]
        self.assertEqual(indexes,sorted(indexes))
        self.assertIn("Not independently determined",result)
        self.assertIn("Not separately established by this local check",result)
        self.assertIn("user-reported custodian(s)",result)
        self.assertIn("Report",result)
        rows=request_rows(ledger)
        self.assertTrue(rows);self.assertTrue(all(r["verified_coverage"]=="Not independently determined" for r in rows))
        self.assertGreater(len({r["source_id"] for r in rows}),1)
        doc=Document(io.BytesIO(export(ledger,"docx")))
        whole="\n".join(p.text for p in doc.paragraphs)
        for h in TITLES:self.assertIn(h,whole)
        with fitz.open(stream=export(ledger,"pdf"),filetype="pdf") as pdf:
            text=" ".join(p.get_text() for p in pdf)
            for h in TITLES:self.assertIn(h,text)
        book=load_workbook(io.BytesIO(export(ledger,"xlsx")),read_only=True)
        self.assertEqual(len(list(book["Production status review"].values)),len(rows)+1)
        self.assertIn("Reported delivery register",book.sheetnames)
        self.assertIn("Reported receipt leads",book.sheetnames)
        book.close()

    def test_execution_guard(self):
        from execution_guard import ExecutionGuard
        g=ExecutionGuard(3)
        with patch.dict("os.environ",{"PROREC_OPERATOR_SECRET":"x"*32}):
            for secret,consent in [("wrong",True),("x"*32,False)]:
                with self.assertRaises(ValueError): g.reserve(secret,2,consent)
            self.assertEqual(g.remaining,3)
            self.assertEqual(g.reserve("x"*32,2,True),1)
            with self.assertRaises(ValueError): g.reserve("x"*32,2,True)
            self.assertEqual(g.remaining,1)
            with self.assertRaises(ValueError): ExecutionGuard().reserve("x"*32,1,True)
    def test_authorized_allowance_snapshot_and_typed_rejection(self):
        from execution_guard import ExecutionGuard,AllowanceExhausted
        with patch.dict("os.environ",{"PROREC_OPERATOR_SECRET":"x"*32}):
            g=ExecutionGuard(2)
            for secret,consent,calls in [("wrong",True,3),("x"*32,False,3),("x"*32,True,31)]:
                with self.assertRaises(ValueError) as caught:g.availability(secret,calls,consent)
                self.assertNotIsInstance(caught.exception,AllowanceExhausted)
                self.assertFalse(hasattr(caught.exception,"remaining"))
            self.assertEqual(g.availability("x"*32,3,True),{"requested_calls":3,"remaining_calls":2,"fits":False,"external_calls_made":0})
            self.assertEqual(g.remaining,2)
            with self.assertRaises(AllowanceExhausted) as caught:g.reserve("x"*32,3,True)
            self.assertEqual(caught.exception.response()["remaining_calls"],2)
            self.assertEqual(caught.exception.response()["external_calls_made"],0)
            self.assertEqual(g.reserve("x"*32,2,True),0)
            self.assertEqual(g.availability("x"*32,1,True)["remaining_calls"],0)
            with self.assertRaises(AllowanceExhausted):g.reserve("x"*32,1,True)
            self.assertEqual(g.remaining,0)
    def test_limited_cross_group(self):
        from dify_backend import Evidence
        from cross_group_synthesis import synthesize_selected
        from unittest.mock import Mock
        req=[Evidence("SYN-R-1","page 1","Provide contract")]
        batches=[[Evidence("SYN-C-1","page 1","contract")],[Evidence("SYN-I-1","page 1","invoice")]]
        groups={"all_groups_reported":True,"groups":[{"group":1,"status":"succeeded","result":{"report":"Synthetic draft 1"}},{"group":2,"status":"succeeded","result":{"report":"Synthetic draft 2"}}]}
        factory=Mock()
        factory.return_value.synthesize.return_value={"report":"[Source: SYN-C-1 | Locator: page 1]"}
        result=synthesize_selected(req,batches,groups,authorized=True,client_factory=factory,budget=1000)
        self.assertEqual(result["coverage"]["omitted_units"],1)
        self.assertIn("NOT GLOBAL FINDINGS",result["status"])
        self.assertNotIn("global_report_candidate",result)
        factory.assert_called_once()
        with self.assertRaises(ValueError): synthesize_selected(req,batches,{"all_groups_reported":False},authorized=True,client_factory=factory)
    def test_oversized_group_context_preserves_originals_and_authorized_call(self):
        from dify_backend import Evidence
        from group_draft_selection import select_group_context,size
        from cross_group_synthesis import synthesize_selected
        from unittest.mock import Mock
        req=[Evidence("SYN-R","page:1","Provide contract and payment")]
        batches=[[Evidence("SYN-C","page:1","contract record")],[Evidence("SYN-P","page:3","payment record")]]
        first="A"*120000+"\nContract amount 1000 [Source: SYN-C | Locator: page:1]\nGeneral background"
        second="B"*120000+"\nPayment amount 1100 [Source: SYN-P | Locator: page:3]"
        groups={"all_groups_reported":True,"groups":[{"group":1,"status":"succeeded","result":{"report":first}},{"group":2,"status":"succeeded","result":{"report":second}}]}
        factory=Mock()
        factory.return_value.synthesize.return_value={"report":"Synthetic discrepancy: payment exceeds contract. [Source: SYN-P | Locator: page:3]"}
        result=synthesize_selected(req,batches,groups,authorized=True,client_factory=factory,budget=1000)
        factory.assert_called_once()
        factory.return_value.synthesize.assert_called_once()
        args=factory.return_value.synthesize.call_args.args
        payload=args[2]
        self.assertLessEqual(size(payload),100000)
        self.assertIn("EXCERPTED",payload["scope"])
        self.assertEqual([g["mode"] for g in payload["groups"]],["EXCERPTS ONLY","EXCERPTS ONLY"])
        self.assertIn("Contract amount 1000",payload["groups"][0]["excerpts"][0]["text"])
        self.assertIn("Payment amount 1100",payload["groups"][1]["excerpts"][0]["text"])
        self.assertEqual([g["omitted_lines"] for g in result["group_draft_coverage"]],[1,1])
        self.assertEqual([g["included_line_numbers"] for g in result["group_draft_coverage"]],[[2,3],[2]])
        self.assertEqual(groups["groups"][0]["result"]["report"],first)
        self.assertEqual(groups["groups"][1]["result"]["report"],second)
        self.assertEqual(result["citation_review"]["unresolved"],0)
        self.assertIn("NOT GLOBAL FINDINGS",result["status"])
        from ai_report_export import report_text
        text=report_text({"limited_cross_group_draft":result})
        self.assertIn("GROUP DRAFT CONTEXT COVERAGE",text)
        self.assertIn("Group 2 | EXCERPTS ONLY | 1 of 2 lines included; 1 omitted",text)
        small=[{"group":1,"status":"succeeded","result":{"report":"Short report"}}]
        full,cov=select_group_context({"scope":"Limited","groups":[]},small,req,limit=1000)
        self.assertEqual(full["groups"][0]["report"],"Short report")
        self.assertEqual(cov[0]["mode"],"FULL DRAFT")
    def test_grouped_guarded_pipeline(self):
        from guarded_investigation import execute
        from execution_guard import ExecutionGuard
        from dify_synthesis import SynthesisClient
        from browser_preflight import preflight
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"synthetic.db"
            with sqlite3.connect(path) as db:
                db.executescript("CREATE TABLE documents(id TEXT,path TEXT,status TEXT,present INTEGER); CREATE TABLE units(id INTEGER,doc_id TEXT,locator TEXT,text TEXT,status TEXT,method TEXT);")
                db.execute("INSERT INTO documents VALUES('SYN-R-1','request.txt','complete',1)")
                db.execute("INSERT INTO units VALUES(0,'SYN-R-1','page:1','Synthetic request: provide contract','ok','native')")
                for i in range(12):
                    source=f"SYN-C-{i}"
                    db.execute("INSERT INTO documents VALUES(?,?,?,1)",(source,source+".txt","complete"))
                    db.execute("INSERT INTO units VALUES(?,?,?,?,?,?)",(i+1,source,"page:1","Synthetic contract "+ "contract "*1300,"ok","native"))
            ids=[f"SYN-C-{i}" for i in range(12)]
            p=preflight(path,["SYN-R-1"],ids)
            self.assertFalse(p["full_evidence_synthesis_fits"])
            self.assertEqual(p["maximum_planned_workflow_calls"],5)
            guard=ExecutionGuard(5)
            with patch.dict("os.environ",{"DIFY_API_URL":"https://api.dify.ai/v1","DIFY_API_KEY":"mock-only","DIFY_SYNTHESIS_API_KEY":"mock-only","PROREC_OPERATOR_SECRET":"x"*32}), patch.object(DifyClient,"reconcile",return_value={"report":"Synthetic batch draft"}) as batch, patch.object(SynthesisClient,"synthesize",return_value={"report":"Synthetic synthesis draft"}) as synth:
                result=execute(path,["SYN-R-1"],ids,Path(tmp)/"ledger.json",guard=guard,secret="x"*32,consent=True,approved_calls=5)
                self.assertEqual(batch.call_count,2)
                self.assertEqual(synth.call_count,3)
                self.assertEqual(guard.remaining,0)
                self.assertIsNone(result["global_report_candidate"])
                self.assertGreater(result["limited_cross_group_draft"]["coverage"]["omitted_units"],0)
                self.assertTrue((Path(tmp)/"ledger.json").is_file())
    def test_linked_retrieval(self):
        from dify_backend import Evidence
        from targeted_evidence import retrieve
        evidence=[Evidence("SYN-A-1","page:1","Synthetic contract references SYN-M-7"),
                  Evidence("SYN-B-2","page:1","SYN-M-7 modification"),
                  Evidence("SYN-C-3","page:1","Unrelated fictional inventory")]
        result=retrieve("contract",evidence,budget=1000)
        self.assertEqual(result["evidence"],evidence[:2])
        self.assertEqual(result["manifest"]["linked_selected_units"],1)
        self.assertEqual(result["manifest"]["omitted_units"],1)
        balanced=[Evidence("SYN-C-1","page:1","contract "*75),
                  Evidence("SYN-C-2","page:1","contract "*75),
                  Evidence("SYN-I-1","page:1","invoice "*20)]
        from dify_backend import packet
        budget=len(packet([balanced[0],balanced[2]]))
        result=retrieve("contract invoice",balanced,budget=budget,request_queries=["contract","invoice"])
        self.assertIn(balanced[0],result["evidence"])
        self.assertIn(balanced[2],result["evidence"])
        self.assertEqual(result["manifest"]["request_units_with_selected_candidates"],2)
        self.assertFalse(result["manifest"]["exhaustive"])
    def test_multi_hop_payment_chain_and_bounded_scope(self):
        from dify_backend import Evidence, packet
        from targeted_evidence import retrieve
        from cross_group_synthesis import synthesize_selected
        from unittest.mock import Mock
        # Fictional request, amendment, invoice and payment distributed across distinct batches.
        req=[Evidence("SYN-REQUEST","page:1","Provide executed contract CN-100.")]
        e=[Evidence("SYN-CONTRACT","page:2","Executed contract CN-100 authorizes amendment AD-200; original amount 1200."),
           Evidence("SYN-AMENDMENT","page:4","AD-200 modifies authorization; invoice INV-300; amended amount 1700."),
           Evidence("SYN-INVOICE","page:6","INV-300 bills 1800; payment voucher PV-400."),
           Evidence("SYN-PAYMENT","page:3","PV-400 transmits 1800; treasury posting TX-500."),
           Evidence("SYN-TREASURY","page:1","TX-500 records bank clearing."),
           Evidence("SYN-DISTRACTOR","page:1","Unrelated contract CN-999 for 600.")]
        result=retrieve(req[0].text,e,budget=2000)
        self.assertTrue(all(item in result["evidence"] for item in e[:4]))
        self.assertNotIn(e[4],result["evidence"])
        self.assertEqual(result["manifest"]["deepest_selected_link"],3)
        provenance={p["source"]["source_id"]:p for p in result["selection_provenance"]}
        for current,parent,identifier,depth in [(1,0,"ad-200",1),(2,1,"inv-300",2),(3,2,"pv-400",3)]:
            self.assertEqual(provenance[e[current].source_id]["linked_from"]["source_id"],e[parent].source_id)
            self.assertEqual(provenance[e[current].source_id]["shared_identifier"],identifier)
            self.assertEqual(provenance[e[current].source_id]["hops"],depth)
        # A constrained packet may omit a complete chain rather than invent an unsupported match.
        big=[Evidence(x.source_id,x.locator,x.text+" filler "*50) for x in e]
        budget=len(packet([big[0],big[1]]))
        small=retrieve(req[0].text,big,budget=max(1000,budget))
        self.assertLess(len(small["evidence"]),len(big))
        self.assertFalse(small["manifest"]["exhaustive"])
        for p in small["selection_provenance"]:
            if p["linked_from"]:
                self.assertIn(p["linked_from"]["source_id"],[x.source_id for x in small["evidence"]])
        # Simulated synthesis cites the chain; an omitted original source is not validated.
        batches=[[x] for x in e]
        groups={"all_groups_reported":True,"groups":[{"group":i,"status":"succeeded","result":{"report":"Synthetic group draft"}} for i in range(1,7)]}
        factory=Mock()
        factory.return_value.synthesize.return_value={"report":"Payment exceeded amended authorization by 100. [Source: SYN-AMENDMENT | Locator: page:4] [Source: SYN-PAYMENT | Locator: page:3] [Source: SYN-TREASURY | Locator: page:1]"}
        draft=synthesize_selected(req,batches,groups,authorized=True,client_factory=factory,budget=2000)
        self.assertEqual(draft["citation_review"]["unresolved"],1)
        self.assertEqual(draft["citation_review"]["references"][-1]["status"],"REVIEW REQUIRED")
        self.assertIn("NOT GLOBAL FINDINGS",draft["status"])
        self.assertEqual(draft["selection_provenance"],result["selection_provenance"])
        from ai_report_export import report_text
        exported=report_text({"limited_cross_group_draft":draft})
        for expected in ("CANDIDATE RELATIONSHIPS","SYN-INVOICE | page:6 -> SYN-PAYMENT | page:3","shared identifier: pv-400 | hop 3","REVIEW REQUIRED"):
            self.assertIn(expected,exported)
    def test_multiple_requested_identifiers_on_one_page(self):
        from dify_backend import Evidence,packet
        from targeted_evidence import retrieve
        from cross_group_synthesis import synthesize_selected
        from unittest.mock import Mock
        request=Evidence("SYN-R","page:1","Provide contracts CN-100 CN-200 CN-300 CN-999.")
        evidence=[Evidence("SYN-C"+str(i),"page:1","Contract CN-100 "+"common "*65) for i in range(8)]
        evidence.extend([Evidence("SYN-RARE-200","page:2","Contract CN-200 "+"rare "*87),
                         Evidence("SYN-RARE-300","page:3","Contract CN-300 "+"rare "*87)])
        budget=len(packet(evidence[-2:]))
        result=retrieve(request.text,evidence,budget=max(1000,budget))
        self.assertEqual(result["evidence"],evidence[-2:])
        rows={row["identifier"]:row for row in result["request_identifier_coverage"]}
        self.assertEqual(rows["cn-100"]["status"],"CANDIDATES OMITTED")
        self.assertEqual(rows["cn-100"]["candidate_units"],8)
        self.assertEqual(rows["cn-999"]["status"],"NO EXACT MATCH - REVIEW REQUIRED")
        self.assertEqual(rows["cn-200"]["selected_sources"],[{"source_id":"SYN-RARE-200","locator":"page:2"}])
        self.assertEqual(result["manifest"]["requested_identifiers_with_selected_candidates"],2)
        self.assertEqual(result["manifest"]["requested_identifiers_with_candidates_omitted"],1)
        self.assertEqual(result["manifest"]["requested_identifiers_without_exact_match"],1)
        factory=Mock()
        factory.return_value.synthesize.return_value={"report":"Synthetic limited draft"}
        groups={"all_groups_reported":True,"groups":[{"group":1,"status":"succeeded","result":{"report":"Synthetic group draft"}}]}
        limited=synthesize_selected([request],[evidence],groups,authorized=True,client_factory=factory,budget=max(1000,budget))
        self.assertEqual(limited["request_identifier_coverage"],result["request_identifier_coverage"])
        from ai_report_export import report_text
        text=report_text({"limited_cross_group_draft":limited})
        for line in ("cn-100 | CANDIDATES OMITTED","cn-999 | NO EXACT MATCH - REVIEW REQUIRED","cn-200 | CANDIDATES INCLUDED"):
            self.assertIn(line,text)
    def test_line_numbered_requests_and_explicit_amount_variance(self):
        from prorec_app_v376 import item_comparisons
        from prorec_app_v393 import explicit_contract_invoice_variances
        from classify_records_v311 import line_heading_candidates
        units=[("request.txt",f"line:{i}",text,[]) for i,text in enumerate(
            ["Fictional request","1. Provide contract CN-100","2. Provide invoice INV-300","3. Provide voucher PV-400"],1)]
        items,_=item_comparisons(units,{}, {},{})
        self.assertEqual([i["number"] for i in items],[1,2,3])
        self.assertEqual([i["locator"] for i in items],["line:2","line:3","line:4"])
        for i in items:
            original=next(text for _,loc,text,_ in units if loc==i["locator"])
            self.assertEqual(original[i["start"]:i["end"]],i["quote"])
        self.assertFalse(item_comparisons([units[1],units[3]],{}, {},{})[0])
        self.assertEqual(line_heading_candidates("Executed contract CN-100, vendor fictional")[0]["kind"],"agreement")
        self.assertFalse(line_heading_candidates("Payment voucher PV-400 is referenced in the ledger."))
        def doc(path,lines):
            return {"path":path,"units":[{"locator":f"line:{i}","text":t,"method":"native"} for i,t in enumerate(lines,1)]}
        docs={"a":doc("contract.txt",["Executed contract CN-100, fictional vendor","Authorized contract amount: $1,200.00"]),
              "b":doc("invoice.txt",["Invoice INV-300 references executed contract CN-100.","Invoice amount: $1,350.00"])}
        manifest={d["path"]:{"category":"production"} for d in docs.values()}
        rows=explicit_contract_invoice_variances(docs,manifest)
        self.assertEqual(len(rows),1)
        self.assertIn("$150.00",rows[0]["text"])
        for ref in rows[0]["evidence"]:
            original=next(u["text"] for d in docs.values() if d["path"]==ref["file"] for u in d["units"] if u["locator"]==ref["locator"])
            self.assertEqual(original[ref["start"]:ref["end"]],ref["quote"])
        docs["b"]["units"][0]["text"]="Invoice INV-300 references executed contract CN-999."
        self.assertEqual(explicit_contract_invoice_variances(docs,manifest),[])
    def test_live_style_line_citations_and_copy_fee_specificity(self):
        from dify_backend import Evidence
        from source_verification import verify_report_references
        from louisiana_compliance import screen
        source="DOC-292fecb55fff62df50d21b9b"
        e=[Evidence(source,f"line:{i}","synthetic") for i in range(1,5)]
        report=f"Contract identified ({source}, lines 2–4). Amount ({source}, line 3). Invented range ({source}, lines 4–6)."
        r=verify_report_references(report,e)
        self.assertEqual(r["count"],3)
        self.assertEqual(r["unresolved"],1)
        self.assertEqual(r["references"][-1]["missing_locators"],["line:5","line:6"])
        response=screen([], [Evidence("SYN-P","line:1","Invoice proof of payment"),Evidence("SYN-C","line:2","Copying fees of $1 per page")])
        fee=next(x for x in response["checks"] if x["id"]=="LA-32-C")
        self.assertEqual(fee["candidate_locations"],[{"source_id":"SYN-C","locator":"line:2"}])
    def test_professional_word_tables_and_aliases(self):
        import io
        from docx import Document
        from ai_report_export import export
        source="DOC-292fecb55fff62df50d21b9b"
        report=f"## 1. Executive Summary\n**Important** finding ({source}, line 3).\n## 2. Inventory\n| Source ID | Classification | Relevant contents and scope |\n|---|---|---|\n| {source} | Contract | Authorized amount $1200 |\n## 3. Request-by-Request Reconciliation Table\n| Request identifier | Requested records | Primary production status | Responsive document identifiers | Established deficiencies | Residual uncertainties or human review requirements | Supporting evidence |\n|---|---|---|---|---|---|---|\n| 1 | CN-100 | **FULLY PRODUCED** | {source} | No specific gap | Verify completeness | [Source: {source} | Locator: line:3] |\nEND OF LEXAUDIT REPORT"
        ledger={"global_status":"SINGLE BATCH DRAFT","global_report_candidate":report,"manifest":{"documents":[{"id":source,"path":"contract.txt","role":"production","status":"complete"}]}}
        d=Document(io.BytesIO(export(ledger,"docx")))
        self.assertEqual([(len(t.rows),len(t.columns)) for t in d.tables],[(2,7),(2,3),(2,4)])
        self.assertEqual(d.tables[0].cell(1,3).text,"contract.txt")
        self.assertIn("contract.txt",d.tables[0].cell(1,6).text)
        self.assertIn(source,d.tables[2].cell(1,0).text)
        self.assertTrue(any(s.page_width>s.page_height for s in d.sections))
        self.assertTrue(any(r.bold and r.text=="Important" for p in d.paragraphs for r in p.runs))
        self.assertFalse(any(p.text.startswith("##") or p.text=="END OF LEXAUDIT REPORT" for p in d.paragraphs))
    def test_temporal_renewal_screen(self):
        from temporal_obligations import screen_temporal_obligations
        from dify_backend import Evidence
        from datetime import date
        contract=[Evidence("SYN-C","line:1","Executed contract CN-100"),
                  Evidence("SYN-C","line:2","This contract expires on December 31, 2025."),
                  Evidence("SYN-C","line:3","The contract must be renewed by 2027-01-01.")]
        as_of=date(2026,12,28)
        r=screen_temporal_obligations([],contract,as_of=as_of)
        self.assertEqual(len(r["findings"]),1)
        row=r["findings"][0]
        self.assertEqual(row["date"],"2025-12-31")
        self.assertEqual(row["clause"]["locator"],"line:2")
        self.assertIn("NO IDENTIFIABLE RENEWAL",row["status"])
        self.assertIn("not supplied or recognized",row["qualification"])
        self.assertIn("Request any renewal",row["followup"])
        extension=Evidence("SYN-A","page:1","Extension agreement referencing contract CN-100. New term pending review.")
        row=screen_temporal_obligations([],contract+[extension],as_of=as_of)["findings"][0]
        self.assertEqual(row["candidate_count"],1)
        self.assertIn("CANDIDATE",row["status"])
        wrong=Evidence("SYN-B","page:1","Extension agreement referencing contract CN-999.")
        self.assertEqual(screen_temporal_obligations([],contract+[wrong],as_of=as_of)["findings"][0]["candidate_count"],0)
        auto=Evidence("SYN-C","line:4","The agreement automatically renews unless notice is provided.")
        self.assertTrue(screen_temporal_obligations([],contract+[auto],as_of=as_of)["findings"][0]["automatic_renewal_language"])
        from ai_report_export import report_text
        text=report_text({"global_report_candidate":"Synthetic draft","temporal_obligations_screen":r})
        self.assertIn("Contract term and renewal follow-up",text)
        self.assertIn("CN-100",text)
        self.assertIn("2025-12-31",text)
    def test_two_timelines_and_open_ended_discovery(self):
        import io
        from docx import Document
        from dify_backend import Evidence,packet
        from event_timelines import timelines
        from discovery_inventory import discover
        from ai_report_export import export
        request=[Evidence("SYN-R","line:1","Public records request dated December 1, 2026.")]
        production=[Evidence("SYN-C","page:1","Contract CN-100 signed on November 30, 2026.\nEffective date: December 1, 2026.\nSignature: ____\nSigned by: Jane Smith"),
                    Evidence("SYN-I","line:2","Invoice INV-300, dated December 5, 2026, references executed contract CN-100."),
                    Evidence("SYN-A","line:1","Response dated December 8, 2026: see attached contract CN-100. [REDACTED]"),
                    Evidence("SYN-A","line:2","Records production sent December 9, 2026."),
                    Evidence("SYN-X","line:1","Miscellaneous note 05/06/2026.")]
        manifest={"documents":[{"id":e.source_id,"path":e.source_id+".txt","role":"request" if e in request else "production","status":"complete"} for e in request+production]}
        t=timelines(request,production,manifest)
        underlying=t["underlying_events"];process=t["records_investigation"];other=t["dates_for_review"]
        self.assertTrue(any(x["event"]=="Contract signature/execution date (stated)" and x["date"]=="2026-11-30" for x in underlying))
        self.assertTrue(any(x["event"]=="Invoice document date" and x["source_id"]=="SYN-I" for x in underlying))
        self.assertTrue(any(x["event"]=="Request document date" and x["source_id"]=="SYN-R" for x in process))
        self.assertTrue(any(x["event"]=="Production sent/provided (stated)" and x["date"]=="2026-12-09" for x in process))
        self.assertTrue(any(x["date_text"]=="05/06/2026" and x["date"] is None for x in other))
        for row in underlying+process+other:
            original=next(e.text for e in request+production if (e.source_id,e.locator)==(row["source_id"],row["locator"]))
            self.assertEqual(original[row["start"]:row["end"]],row["date_text"])
        d=discover(production)
        self.assertTrue(any(x["kind"]=="blank signature field" for x in d["signals"]))
        self.assertTrue(any(x["kind"]=="redaction reference" for x in d["signals"]))
        self.assertTrue(any(x["kind"]=="related record reference" for x in d["signals"]))
        self.assertEqual(d["people_candidates"][0]["name_candidate"],"Jane Smith")
        self.assertIn(b"Investigate beyond preset checks",packet(request,request=True))
        self.assertNotIn(b"INVESTIGATIVE METHOD",packet(production))
        report=Document(io.BytesIO(export({"global_report_candidate":"Synthetic draft","manifest":manifest,"event_timelines":t,"discovery_inventory":d},"docx")))
        tabletext=" ".join(c.text for table in report.tables for row in table.rows for c in row.cells)
        for expected in ("2026-11-30","2026-12-09","Jane Smith","blank signature field","05/06/2026"):
            self.assertIn(expected,tabletext)
    def test_structured_transaction_date_candidates(self):
        from dify_backend import Evidence
        from event_timelines import timelines
        entries=[
            Evidence("SYN-P","sheet:Ledger/row:2",'["V-1", "2025-03-01", "Payment"]'),
            Evidence("SYN-P","sheet:Ledger/row:3",'["V-2", "2025-03-02", "Reversal of V-1"]'),
            Evidence("SYN-P","row:4",'["2025-03-01", "2025-03-04", "Payment"]'),
            Evidence("SYN-P","row:5",'["2025-03-05", "Payment plan"]'),
            Evidence("SYN-P","row:6",'["2025-03-06", "Debit", "Reversal"]'),
        ]
        result=timelines([],entries,{})
        self.assertEqual(len(result["underlying_events"]),2)
        self.assertEqual(len(result["dates_for_review"]),4)
        self.assertTrue(all("settlement unverified" in row["event"] for row in result["underlying_events"]))

    def test_requested_date_range_is_not_confused_with_production_date(self):
        from dify_backend import Evidence
        from event_timelines import timelines
        text="Any fictional documents created or transmitted between, or applicable for any period between, January 1, 2010, to August 31, 2027, referencing a maintenance order."
        req=Evidence("SYN-R","paragraph:1",text)
        copy=Evidence("SYN-P","page:1",text)
        event=Evidence("SYN-P2","line:1","Production sent 2027-02-10")
        result=timelines([req],[copy,event],{"documents":[{"id":"SYN-R","role":"request"},{"id":"SYN-P","role":"production"},{"id":"SYN-P2","role":"production"}]})
        self.assertEqual(len(result["records_investigation"]),1)
        self.assertEqual(result["records_investigation"][0]["date"],"2027-02-10")
        self.assertEqual(len(result["dates_for_review"]),4)
        self.assertTrue(all("scope date" in x["event"] for x in result["dates_for_review"]))

    def test_focused_retrieval_samples_other_files_without_claiming_relevance(self):
        from targeted_evidence import retrieve
        from dify_backend import Evidence
        evidence=[Evidence("SYN-A",f"page:{i}","Invoice "+("record "*80)) for i in range(1,8)]+[Evidence("SYN-B","page:1","Fictional separate correspondence")]
        result=retrieve("invoice",evidence,budget=1800,diversify_sources=True)
        self.assertTrue(any(e.source_id=="SYN-B" for e in result["evidence"]))
        self.assertTrue(any(p["source"]["source_id"]=="SYN-B" and p["selection"]=="SOURCE SAMPLE" for p in result["selection_provenance"]))

    def test_realistic_wrapped_citations_paragraph_lists_and_unknown_prefix(self):
        from dify_backend import Evidence
        from source_verification import verify_report_references
        sid="DOC-aaaaaaaaaaaaaaaaaaaaaaaa";name="2027-01-01 Fictional Request No. 1.docx"
        evidence=[Evidence(sid,f"paragraph:{i}","fictional text") for i in range(1,6)]+[Evidence(sid,"table:1/row:1","fictional"),Evidence(sid,"table:1/row:2","fictional")]
        raw=f"**{sid}**, paragraphs 1–3 and 5–7. [{sid}], paragraph 4. {name}, table 1 rows 1–2. DOC-aaa, paragraph 1."
        review=verify_report_references(raw,evidence,{sid:name})
        self.assertEqual(review["count"],5)
        self.assertEqual(review["unresolved"],2)
        self.assertEqual(review["references"][1]["missing_locators"],["paragraph:6","paragraph:7"])
        self.assertEqual(review["references"][-1]["source_id"],"DOC-aaa")
        self.assertEqual(review["references"][-1]["status"],"REVIEW REQUIRED")

    def test_word_automatic_numbering_preserved_as_separate_metadata(self):
        import json,ingest
        from docx import Document
        from docx.oxml import OxmlElement
        from docx.oxml.ns import qn
        from word_list_markers import extract_word_markers
        from dify_backend import encode_evidence
        from request_item_review import numbered_request_review
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);records=root/"records";records.mkdir()
            d=Document();d.add_heading("Definitions",1);d.add_paragraph("Fictional term means the test vendor.",style="List Number")
            d.add_heading("Records requested",1)
            # Independent list instance restarts at 7; respect its explicit override.
            rootnum=d.part.numbering_part.element
            original=next(n for n in rootnum.findall(qn("w:num")) if n.get(qn("w:numId"))=="5")
            num=OxmlElement("w:num");num.set(qn("w:numId"),"99")
            abstract=OxmlElement("w:abstractNumId");abstract.set(qn("w:val"),original.find(qn("w:abstractNumId")).get(qn("w:val")));num.append(abstract)
            override=OxmlElement("w:lvlOverride");override.set(qn("w:ilvl"),"0")
            start=OxmlElement("w:startOverride");start.set(qn("w:val"),"7");override.append(start);num.append(override);rootnum.append(num)
            for text in ("Provide fictional contracts.","Provide fictional invoices."):
                para=d.add_paragraph(text,style="List Number")
                para._p.get_or_add_pPr().get_or_add_numPr().get_or_add_numId().val=99
            d.add_paragraph("Bullet is not a numbered request.",style="List Bullet")
            info=extract_word_markers(d)
            self.assertEqual(info["markers"],{2:"1.",4:"7.",5:"8."})
            self.assertEqual(info["section_hints"][2],"Definitions")
            self.assertEqual(info["section_hints"][4],"Records requested")
            d.save(records/"fictional-request.docx");(records/"records.txt").write_text("Fictional contracts and invoices.")
            dbpath=root/"db.sqlite"
            with ingest.connect(dbpath) as db:
                ingest.ingest(db,records,False,"eng");ids=dict(db.execute("SELECT path,id FROM documents"))
            result=plan(dbpath,[ids["fictional-request.docx"]],[ids["records.txt"]])
            units={e.locator:e for e in result["requests"]}
            self.assertEqual(units["paragraph:4"].text,"Provide fictional contracts.")
            self.assertEqual(units["paragraph:4"].word_list_marker,"7.")
            self.assertEqual(json.loads(encode_evidence(units["paragraph:4"]))["word_list_marker_metadata"],"7.")
            self.assertEqual(json.loads(encode_evidence(units["paragraph:4"]))["text"],"Provide fictional contracts.")
            from source_view import inspect_source
            viewed=inspect_source(dbpath,records,ids["fictional-request.docx"],"paragraph:4")
            self.assertEqual(viewed["text"],"Provide fictional contracts.")
            self.assertEqual(viewed["word_list_marker_metadata"],"7.")
            self.assertEqual(viewed["word_section_hint_metadata"],"Records requested")

            self.assertFalse(any("list-marker" in x["locator"] for x in result["manifest"]["extraction_issues"]))
            review=numbered_request_review(result["requests"],"")
            self.assertEqual(review["candidate_count"],3)
            self.assertEqual(review["context_item_candidate_count"],1)
            self.assertEqual(review["request_item_candidate_count"],2)
            self.assertIn("derived Word list label",review["items"][1]["marker_origin"])
    def test_local_review_does_not_apply_model_packet_budget(self):
        from local_evidence_review import build
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/"db.sqlite"
            with sqlite3.connect(path) as db:
                db.executescript("CREATE TABLE documents(id TEXT,path TEXT,status TEXT,present INTEGER); CREATE TABLE units(id INTEGER,doc_id TEXT,locator TEXT,text TEXT,status TEXT,method TEXT);")
                db.execute("INSERT INTO documents VALUES('SYN-R','r.txt','complete',1)")
                db.execute("INSERT INTO documents VALUES('SYN-P','p.txt','complete',1)")
                for i in range(20):
                    db.execute("INSERT INTO units VALUES(?,?,?,?,?,?)",(i+1,"SYN-R",f"line:{i+1}",(f"{i+1}. Provide fictional contract."+" filler"*1800),"ok","native"))
                db.execute("INSERT INTO units VALUES(?,?,?,?,?,?)",(21,"SYN-P","line:1","Fictional contract.","ok","native"))
            with self.assertRaises(ValueError):plan(path,["SYN-R"],["SYN-P"])
            review=build(path,["SYN-R"],["SYN-P"])
            self.assertTrue(review["local_only_review"]);self.assertEqual(review["manifest"]["production_units"],1)
            self.assertEqual(review["request_item_review"]["candidate_count"],20)

    def test_repeated_content_leads_preserve_all_sources_and_ignore_short_boilerplate(self):
        from dify_backend import Evidence
        from repeated_evidence import screen
        from ai_report_export import report_text
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/"db.sqlite"
            with sqlite3.connect(path) as db:
                db.execute("CREATE TABLE documents(id TEXT,path TEXT,status TEXT,present INTEGER,sha256 TEXT)")
                for sid,digest in [("SYN-A","a"*64),("SYN-B","a"*64),("SYN-C","b"*64),("SYN-R","a"*64)]:
                    db.execute("INSERT INTO documents VALUES(?,?,?,1,?)",(sid,sid+".pdf","complete",digest))
            text="Fictional procurement configuration record for a fictional vehicle. "*4
            prod=[Evidence("SYN-A","page:1",text),Evidence("SYN-B","page:2",text.replace(" ","  ")),Evidence("SYN-C","page:9",text),
                  Evidence("SYN-A","page:2","short repeated footer"),Evidence("SYN-B","page:3","short repeated footer")]
            manifest={"documents":[{"id":sid,"role":"request" if sid=="SYN-R" else "production"} for sid in ["SYN-A","SYN-B","SYN-C","SYN-R"]]}
            result=screen(path,prod,manifest)
            self.assertEqual(result["identical_file_groups"][0]["source_ids"],["SYN-A","SYN-B"])
            self.assertEqual(result["text_group_count"],1)
            self.assertEqual(result["repeated_text_groups"][0]["unit_count"],3)
            self.assertEqual(len(prod),5)
            report=report_text({"global_report_candidate":"Fictional draft.","repeated_evidence_review":result,"manifest":manifest})
            self.assertIn("Repeated record-content leads",report)
            self.assertIn("[Source: SYN-C | Locator: page:9]",report)

    def test_procurement_chronology_preserves_earlier_approval_counterevidence(self):
        from dify_backend import Evidence
        from procurement_review import screen
        order=Evidence("SYN-P","page:1","Purchase order PO-100\nPurchase order dated 2025-04-01\nContract CT-77")
        later=Evidence("SYN-L","page:1","Procurement approval AP-100\nPurchase order PO-100\nApproved 2025-04-09\nContract CT-77")
        earlier=Evidence("SYN-E","page:1","Procurement approval AP-090\nPurchase order PO-100\nApproved 2025-03-29\nContract CT-77")
        finding=screen([order,later,earlier])["findings"][0]
        self.assertEqual(finding["calendar_days"],8)
        self.assertEqual(finding["link_basis"],"Exact purchase-order reference")
        self.assertEqual(finding["earlier_or_same_day_approvals"],[{"record_id":"AP-090","date":"2025-03-29"}])
        self.assertIn("earlier or same-day",finding["kind"])
        self.assertTrue(any(r["source_id"]=="SYN-E" for r in finding["references"]))
        with_draft=Evidence("SYN-X","page:1","Procurement approval AP-101 (draft)\nPurchase order PO-100\nApproved 2025-04-15")
        self.assertFalse(screen([order,with_draft])["findings"])
        other=Evidence("SYN-O","page:1","Purchase order PO-200\nPurchase order dated 2025-04-03\nContract CT-77")
        linked_only=Evidence("SYN-Q","page:1","Procurement approval AP-200\nContract CT-77\nApproved 2025-04-20")
        self.assertFalse(screen([order,other,linked_only])["findings"])
        from ai_report_export import report_text
        report=report_text({"global_report_candidate":"Fictional draft.","procurement_review":screen([order,later,earlier]),"manifest":{"documents":[]}})
        self.assertIn("Counterevidence: AP-090 2025-03-29",report)
        self.assertIn("[Source: SYN-E | Locator: page:1]",report)

    def test_financial_register_reversals_and_uncertain_duplicates(self):
        import json
        from dify_backend import Evidence
        from financial_review import screen_finance
        rows=[["Voucher","Invoice","Amount","Entry type"],["V-01","I-01","7500","Payment"],["V-02","I-01","7500","Duplicate disbursement"],["V-03","I-01","-7500","Reversal of V-02"],["V-04","I-01","7500","Pending"]]
        evidence=[Evidence("SYN-R",f"sheet:Ledger/row:{i+1}",json.dumps(r)) for i,r in enumerate(rows)]
        evidence.append(Evidence("SYN-I","page:1","Invoice I-01\nAmount: $7,500.00"))
        result=screen_finance(evidence);lead=result["findings"][0]
        self.assertEqual(lead["amounts"]["signed_register_total"],"7500.00")
        self.assertEqual(lead["amounts"]["delta_register_total_minus_invoice"],"0.00")
        self.assertEqual(lead["matched_reversals"],[["V-02","V-03"]])
        self.assertIn("1 row(s)",lead["summary"])
        self.assertNotIn("improper",lead["summary"])
        from ai_report_export import report_text
        from evidence_workbook import evidence_workbook
        from openpyxl import load_workbook
        import io
        ledger={"global_report_candidate":"Fictional draft.","financial_review":result,"manifest":{"documents":[]}}
        report=report_text(ledger)
        self.assertIn("Financial and transaction review leads",report)
        self.assertIn("Net recognized signed entries: 7500.00",report)
        self.assertIn("[Source: SYN-R | Locator: sheet:Ledger/row:4]",report)
        book=load_workbook(io.BytesIO(evidence_workbook(ledger)),read_only=True)
        self.assertEqual(len(list(book["Financial review leads"].values)),2)
        book.close()

        duplicate=Evidence("SYN-R","sheet:Ledger/row:6",json.dumps(rows[1]))
        reviewed=screen_finance(evidence+[duplicate])["findings"][0]
        self.assertIn("arithmetic withheld",reviewed["kind"]);self.assertEqual(reviewed["amounts"],{})

    def test_item_level_mapping_does_not_count_grouped_or_duplicate_rows(self):
        from dify_backend import Evidence
        from request_item_review import numbered_request_review
        requests=[Evidence("SYN-R-A","paragraph:1","Provide fictional invoices.","1."),
                  Evidence("SYN-R-B","paragraph:1","Provide fictional contracts.","1."),
                  Evidence("SYN-R-B","paragraph:2","Provide fictional payments.","2.")]
        header="| Item | Requested records | Status | Supporting evidence |\n|---|---|---|---|\n"
        draft=header+"| 1 | All records | Partial | SYN-R-A, paragraph:1; SYN-R-B, paragraph:1 |\n| 1 | Fictional contracts | Partial | SYN-R-B, paragraph:1 |\n| 2 | Fictional payments | Not found | SYN-R-B, paragraph:2 |\n| 2 | Fictional payments | Partial | SYN-R-B, paragraph:2 |"
        review=numbered_request_review(requests,draft)
        self.assertEqual(review["mapped_item_candidates"],1)
        self.assertEqual(review["unmapped_item_candidates"],2)
        self.assertGreaterEqual(review["ambiguous_model_rows"],3)
        self.assertIn("review required",review["items"][0]["model_mapping_status"])
        self.assertIn("Exact source",review["items"][1]["model_mapping_status"])
        self.assertIn("review required",review["items"][2]["model_mapping_status"])

    def test_request_provenance_and_workbook_status_qualification(self):
        from dify_backend import Evidence,packet
        from request_item_review import numbered_request_review
        from ai_report_export import report_text
        from evidence_workbook import evidence_workbook
        from openpyxl import load_workbook
        import io
        request=[Evidence("SYN-R","paragraph:4","Definition of fictional agency.","1.","Definitions"),
                 Evidence("SYN-R","paragraph:6","Provide signed amendment.","1.","Records requested"),
                 Evidence("SYN-R","paragraph:7","Provide payment register.","2.","Records requested"),
                 Evidence("SYN-R","paragraph:8","Provide photographs.","3.","Records requested"),
                 Evidence("SYN-R","paragraph:9","Provide signed renewal.","4.","Records requested")]
        production=[Evidence("SYN-P","page:1","Fictional amendment and register.")]
        header="| Request item | Requested records | Status | Supporting evidence |\n|---|---|---|---|\n"
        rows=["| S-1 | Signed amendment | FULLY PRODUCED | [Source: SYN-P | Locator: page:1] |",
              "| S-2 | Payment register | PARTIALLY PRODUCED | [Source: SYN-R | Locator: paragraph:7]; [Source: SYN-P | Locator: page:1] |",
              "| S-3 / S-4 | Photos and renewal | NOT PRODUCED | [Source: SYN-R | Locator: paragraphs:8-9] |"]
        draft=header+"\n".join(rows)
        items=numbered_request_review(request,draft,production)
        self.assertEqual(items["mapped_item_candidates"],1)
        self.assertEqual(items["unmapped_item_candidates"],3)
        self.assertEqual(items["context_item_candidate_count"],1)
        self.assertEqual(items["rows_without_numbered_anchor"],1)
        self.assertIn("No unique row cites",items["items"][1]["mapping_review_reasons"][0])
        self.assertIn("multiple request candidates",items["items"][3]["mapping_review_reasons"][0])
        self.assertEqual(items["items"][2]["model_row_candidates"][0]["row_number"],2)
        self.assertIn(b"Every reconciliation row: cite exact request source ID",packet(request,request=True))
        self.assertNotIn(b"Every reconciliation row",packet(production))
        ledger={"global_report_candidate":draft,"strict_extraction_coverage_gate":False,"manifest":{"documents":[{"id":"SYN-R","path":"request.docx"},{"id":"SYN-P","path":"produced.pdf"}]},"request_item_review":items,"batches":[{"report":draft}]}
        display=report_text(ledger)
        self.assertIn("Record identified; completeness unverified",display)
        self.assertIn("Independent request source review (not model findings)",display)
        self.assertIn("[Source: SYN-R | Locator: paragraph:6]",display)
        self.assertNotIn("[Source: SYN-R | Locator: paragraph:6]",draft)
        book=load_workbook(io.BytesIO(evidence_workbook(ledger)),read_only=True)
        sheet=list(book["Request reconciliation"].values)
        self.assertEqual(sheet[0][3:7],("Qualified review status","Scope / qualification","Original status (audit only)","Original reconciliation row (audit only)"))
        self.assertEqual(sheet[1][3],"Record identified; completeness unverified")
        self.assertIn("overall request status unknown",sheet[1][4])
        self.assertIn("FULLY PRODUCED",sheet[1][5])
        self.assertIn("POTENTIAL PARTIAL COVERAGE",sheet[2][3])
        self.assertIn("OVERALL STATUS UNKNOWN",sheet[3][3])
        self.assertIn("overall request status unknown",sheet[4][4])
        self.assertIn("Mapping review reasons",list(book["Numbered request candidates"].values)[0])
        book.close()
        self.assertEqual(ledger["global_report_candidate"],draft)

    def test_word_numbering_affected_by_nested_table_is_not_guessed(self):
        from docx import Document
        from word_list_markers import extract_word_markers
        d=Document();d.add_paragraph("Fictional item",style="List Number")
        d.add_table(rows=1,cols=1).cell(0,0).paragraphs[0].style="List Number"
        d.add_paragraph("Another fictional item",style="List Number")
        info=extract_word_markers(d)
        self.assertEqual(info["markers"],{});self.assertGreaterEqual(info["unresolved_numbered_paragraphs"],2)

    def test_numbered_request_candidates_flag_grouped_rows_and_limited_display(self):
        from dify_backend import Evidence
        from request_item_review import numbered_request_review
        from ai_report_export import qualify_limited_display,report_text
        from evidence_workbook import evidence_workbook
        from openpyxl import load_workbook
        import io
        requests=[Evidence("SYN-R","paragraph:3","1. Provide fictional contract records.\n2. Provide fictional invoices.\n3. Provide fictional payment notes.")]
        draft="## Executive Summary\nThe supplied packet has a potentially responsive record.\n| Request item | Requested records | Status |\n|---|---|---|\n| Entire request | All three categories | PARTIALLY PRODUCED |"
        review=numbered_request_review(requests,draft)
        self.assertEqual(review["candidate_count"],3);self.assertEqual(review["model_reconciliation_rows"],1);self.assertTrue(review["requires_review"])
        altered=qualify_limited_display(draft+' “NOT PRODUCED”')
        self.assertIn("POTENTIAL PARTIAL COVERAGE IN REVIEWED EVIDENCE",altered)
        self.assertIn('“NOT PRODUCED”',altered)
        ledger={"limited_cross_group_draft":{"report":draft,"coverage":{"selected_units":2,"total_units":55}},"strict_extraction_coverage_gate":False,"request_item_review":review,"manifest":{"documents":[],"production_units":55}}
        report=report_text(ledger)
        self.assertIn("REQUEST ITEM COVERAGE CHECK",report)
        self.assertIn("3 numbered candidates detected (3 possible request items; 0 context/heading candidates); 1 model reconciliation rows",report)
        self.assertIn("Overall request fulfillment remains undetermined",report)
        book=load_workbook(io.BytesIO(evidence_workbook(ledger)),read_only=True)
        self.assertEqual(len(list(book["Numbered request candidates"].values)),4)
        book.close()

    def test_inline_code_citations_and_related_context_status_audit(self):
        from dify_backend import Evidence
        from source_verification import verify_report_references
        from report_consistency import review_statuses
        from ai_report_export import report_text
        source="DOC-292fecb55fff62df50d21b9b"
        evidence=[Evidence(source,f"line:{i}","synthetic") for i in range(1,5)]
        raw=f"Original (`{source}`, `line:2`–`line:4`; `line:1`). `contract.txt`, `line:3`. `nonexistent.pdf`, `page:1`.\n| `{source}` | Contract | Authorized amount (`line:2`; `line:3`) |"
        r=verify_report_references(raw,evidence,{source:"contract.txt"})
        self.assertEqual(r["count"],6)
        self.assertEqual(r["unresolved"],1)
        self.assertEqual(r["references"][3]["source_id"],"nonexistent.pdf")
        draft="## 1. Summary\n- **Request 3 — Voucher:** **PARTIALLY PRODUCED.** Only context.\n| Request identifier | Requested records | Primary production status | Responsive document identifiers | Established deficiencies | Residual uncertainties | Supporting evidence |\n|---|---|---|---|---|---|---|\n| 3 | voucher and proof | **PARTIALLY PRODUCED** | correspondence is related context | Neither voucher nor proof of payment is attached. | Verify | citation |"
        findings=review_statuses(draft)
        self.assertEqual(len(findings),1)
        text=report_text({"global_report_candidate":draft,"status_consistency_review":findings})
        self.assertIn("Related records only; requested components not identified (review)",text)
        self.assertIn("Request-status consistency review",text)
        self.assertNotIn("| **PARTIALLY PRODUCED** |",text)
        self.assertNotIn("**PARTIALLY PRODUCED.**",text)
        self.assertIn("Related reference only",text)
        self.assertIn("Production gaps and follow-up checklist",text)
    def test_production_gap_checklist_levels_and_scope(self):
        from production_gaps import production_gaps,checklist_text
        rows=["| Request identifier | Requested records | Primary production status | Responsive document identifiers | Established deficiencies | Residual uncertainties | Supporting evidence |","|---|---|---|---|---|---|---|"]
        for i,status in enumerate(["NOT PRODUCED","REFERENCE ONLY","INCOMPLETE RECORD","PARTIAL ANSWER","PARTIALLY PRODUCED","UNCLEAR","FULLY PRODUCED"],1):
            rows.append(f"| {i} | Fictional record {i} | {status} | context | "+("None" if i==7 else "specific missing component")+" | "+("None" if i==7 else "check original")+" | SYN-P, page:1 |")
        result=production_gaps("\n".join(rows),limited=True)
        self.assertEqual([g["level"] for g in result["groups"]],["missing","reference","incomplete","partial_answer","partial","review"])
        self.assertEqual(sum(len(g["items"]) for g in result["groups"]),6)
        self.assertIn("no global absence conclusions",result["scope"])
        self.assertIn("Sources: SYN-P, page:1",checklist_text(result))
        self.assertTrue(production_gaps("Unstructured findings")["unparsed"])
        self.assertEqual(checklist_text(production_gaps("Unstructured findings")),[])
    def test_illustrative_report_has_all_visuals_and_text_in_both_formats(self):
        import io,unicodedata,fitz
        from docx import Document
        from demo.report_preview import main
        with tempfile.TemporaryDirectory() as folder:
            main(folder)
            root=Path(folder)
            word=Document(root/"ProRec_Illustrative_Investigation.docx")
            self.assertEqual(len(word.inline_shapes),4)
            self.assertTrue(any("Production gaps and follow-up checklist" in p.text for p in word.paragraphs))
            self.assertGreaterEqual(len(word.tables),8)
            with fitz.open(root/"ProRec_Illustrative_Investigation.pdf") as pdf:
                text=" ".join(unicodedata.normalize("NFKC"," ".join(page.get_text() for page in pdf)).split())
                self.assertEqual(sum(len(p.get_images()) for p in pdf),4)
                for phrase in ("Additional evidence discovery leads","Other records mentioning the identifier","Incomplete fields and additional record references","People and roles to verify","Recommended Follow-Up","Visual summary","Illustrative example"):
                    self.assertIn(phrase,text)
                # Multi-table Story regression: the source register and all
                # later sections must survive PDF pagination.
                appendix=text.split("Evidence Coverage",1)[-1]
                for record in ("SYN-CONTRACT","SYN-REGISTER","SYN-ESTIMATE","Citation Locator Review"):
                    self.assertIn(record,appendix)
            ledger=__import__("json").loads((root/"fictional_ledger.json").read_text())
            self.assertEqual(ledger["citation_review"]["unresolved"],0)
            self.assertTrue(ledger["illustrative_preview"])
            self.assertEqual(ledger["request_item_review"]["mapped_item_candidates"],14)
            self.assertEqual(len(ledger["manifest"]["documents"]),26)
            self.assertEqual(ledger["demo_metrics"]["remaining_variance"],300)
            self.assertEqual(ledger["demo_metrics"]["second_difference"],150)
            self.assertEqual(ledger["demo_metrics"]["reversal"],-19800)
            self.assertEqual(ledger["demo_metrics"]["net_register"],19800)
            self.assertEqual(ledger["procurement_review"]["findings"][0]["calendar_days"],8)
            self.assertEqual(ledger["procurement_review"]["findings"][0]["earlier_or_same_day_approvals"][0]["record_id"],"AP-518")
            from guided_ui import static_demo_html
            self.assertEqual(Path("index.html").read_text(),static_demo_html())
    def test_batch_comparison_keeps_positive_citation_leads_and_unknown_statuses(self):
        from batch_comparison import compare,summary_text
        def report(rows):
            return "| Request item | Requested records | Status | Supporting evidence |\n|---|---|---|---|\n"+rows
        ledger={"manifest":{"documents":[{"id":"SYN-P","path":"fictional.pdf"},{"id":"SYN-R","path":"request.txt"}],"request_sources":[{"source_id":"SYN-R","locator":"line:1"}]},
            "batches":[{"status":"reported","sources":[{"source_id":"SYN-P","locator":"page:3"}],"report":report("| 1 | Invoices | PARTIALLY PRODUCED | SYN-P, page:3 |\n| 2 | Logs | NOT PRODUCED | SYN-R, line:1 |")},
                       {"status":"reported","sources":[{"source_id":"SYN-P","locator":"page:4"}],"report":report("| 1 | Invoices | NOT PRODUCED | SYN-R, line:1 |\n| 2 | Logs | NOT PRODUCED | SYN-R, line:1 |\n| 3 | Contract | FULLY PRODUCED | SYN-P, page:99 |")}]}
        c=compare(ledger);g={x["item"]:x for x in c["groups"]}
        self.assertEqual(g["1"]["candidate_batches"],[1]);self.assertIn("potential matches",g["1"]["outcome"])
        self.assertIn("No positive match reported",g["2"]["outcome"])
        self.assertIn("without verified production locator",g["3"]["outcome"])
        text=summary_text(c)
        self.assertIn("[Source: SYN-P | Locator: page:3]",text)
        self.assertNotIn("page:99",text)
        self.assertIn("not a synthesized investigative conclusion",text)
        from evidence_workbook import evidence_workbook
        from openpyxl import load_workbook
        import io
        ledger["batch_comparison_review"]=c
        b=load_workbook(io.BytesIO(evidence_workbook(ledger)),read_only=True)
        self.assertEqual(len(list(b["Cross-batch comparison"].values)),4)
        self.assertEqual(len(list(b["Cross-batch candidate rows"].values)),6)
        b.close()

    def test_all_batches_without_synthesis_consumes_exact_approved_calls(self):
        from guarded_investigation import execute
        from execution_guard import ExecutionGuard
        from browser_preflight import preflight
        from ai_report_export import report_text
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/"test.sqlite";output=Path(td)/"ledger.json"
            with sqlite3.connect(path) as c:
                c.executescript("CREATE TABLE documents(id TEXT,path TEXT,status TEXT,present INTEGER); CREATE TABLE units(id INTEGER,doc_id TEXT,locator TEXT,text TEXT,status TEXT,method TEXT);")
                c.execute("INSERT INTO documents VALUES('SYN-R','request.txt','complete',1)")
                c.execute("INSERT INTO units VALUES(1,'SYN-R','line:1','1. Provide fictional contract records.','ok','native')")
                c.execute("INSERT INTO documents VALUES('SYN-P','production.txt','complete',1)")
                for i in range(1,35):
                    c.execute("INSERT INTO units VALUES(?,?,?,?,?,?)",(i+1,"SYN-P",f"page:{i}","Fictional evidence "+("word "*1200),"ok","native"))
            preview=preflight(path,["SYN-R"],["SYN-P"]);calls=preview["batch_only_workflow_calls"]
            self.assertGreater(calls,1)
            guard=ExecutionGuard(calls)
            env={"PROREC_OPERATOR_SECRET":"x"*32,"DIFY_API_URL":"https://api.dify.ai/v1","DIFY_API_KEY":"mock-only"}
            with patch.dict("os.environ",env),patch.object(DifyClient,"reconcile",return_value={"report":"| Request item | Requested records | Status | Supporting evidence |\n|---|---|---|---|\n| 1 | Fictional contracts | PARTIALLY PRODUCED | SYN-P, page:1 |"}) as model,patch("hybrid_investigation.SynthesisClient",side_effect=AssertionError("No synthesis")):
                with self.assertRaises(ValueError):execute(path,["SYN-R"],["SYN-P"],output,guard=guard,secret="x"*32,consent=True,approved_calls=calls-1,mode="batch_only")
                self.assertFalse(model.called)
                ledger=execute(path,["SYN-R"],["SYN-P"],output,guard=guard,secret="x"*32,consent=True,approved_calls=calls,mode="batch_only")
                self.assertEqual(model.call_count,calls)
            self.assertEqual(ledger["batch_only_review"]["reported_units"],34)
            self.assertEqual(ledger["batch_only_review"]["reported_batches"],calls)
            self.assertIsNone(ledger["global_report_candidate"])
            self.assertIn("NO CONSOLIDATED FINDINGS",ledger["global_status"])
            self.assertIn("34 of 34 usable production units",report_text(ledger))
            self.assertIn("Executive assessment",report_text(ledger))
            self.assertIn("Cross-batch request comparison",ledger["batch_comparison_display"])
            self.assertIn("No final AI synthesis",report_text(ledger))
            self.assertIn("[Source: SYN-P | Locator: page:1]",ledger["batch_comparison_display"])
            self.assertEqual(guard.remaining,0)

    def test_markdown_escaped_citation_delimiter_and_saved_ledger_recovery(self):
        from dify_backend import Evidence
        from source_verification import verify_report_references
        from request_item_review import numbered_request_review
        from recover_batch_report import recheck
        req=[Evidence("SYN-R","line:2","1. Provide invoice."),Evidence("SYN-R","line:3","2. Provide authorization.")]
        prod=[Evidence("SYN-P","page:7","fictional invoice")]
        draft=r"""## Executive Summary
The fictional invoice lists a stated price. [Source: SYN-P \| Locator: page:7]
| Request item | Requested records | Status | Supporting evidence |
|---|---|---|---|
| 1 | Invoice | PARTIALLY PRODUCED | [Source: SYN-R \| Locator: line:2]; [Source: SYN-P \| Locator: page:7] |
| 2 | Authorization | NOT PRODUCED | [Source: SYN-R \| Locator: line:3]; [Source: SYN-P \| Locator: page:99] |"""
        checks=verify_report_references(draft,req+prod)
        self.assertEqual(checks["count"],5)
        self.assertEqual(checks["unresolved"],1)
        self.assertEqual(checks["references"][-1]["missing_locators"],["page:99"])
        self.assertEqual(verify_report_references(r"[Source: SYN-P-UNKNOWN \| Locator: page:7]",prod)["unresolved"],1)
        l={"manifest":{"documents":[{"id":"SYN-R","path":"request.txt","role":"request"},{"id":"SYN-P","path":"invoice.pdf","role":"production"}],
            "request_sources":[{"source_id":e.source_id,"locator":e.locator} for e in req]},
            "batch_only_review":{"planned_batches":2,"reported_batches":1,"production_units":2,"reported_units":1,"scope":"batch only"},
            "batches":[{"status":"reported","report":draft,"sources":[{"source_id":"SYN-P","locator":"page:7"}],"citation_review":{"unresolved":5}}],
            "request_item_review":numbered_request_review(req,None,prod),
            "global_report_candidate":None,"fallback_report":draft}
        repaired=recheck(l)
        self.assertEqual(repaired["recovery_notes"]["rechecked_unresolved_locator_checks"],1)
        self.assertEqual(repaired["recovery_notes"]["rechecked_mapped_request_candidates"],2)
        self.assertEqual(l["request_item_review"]["mapped_item_candidates"],0)
        self.assertEqual(repaired["batches"][0]["report"],draft)
        self.assertEqual(repaired["batch_comparison_review"]["model_rows"],2)
        from batch_review_report import build
        matrix=build(repaired,include_gap_inventory=True)["request_matrix"]
        self.assertIn("candidate evidence",matrix[0]["review_outcome"])
        self.assertIn("overall status unknown",matrix[1]["review_outcome"])
        self.assertEqual(matrix[1]["linked_rows"][0]["qualified_label"],"Not identified in this batch")
        self.assertFalse(matrix[1]["checked_production_locators"])

        self.assertIn("Substantive factual and discrepancy review",repaired["focused_display_draft"])
        self.assertNotIn("page:99",repaired["batch_review_package"]["draft"])

    def test_large_all_batch_report_restores_substantive_structure_without_global_findings(self):
        from dify_backend import Evidence
        from batch_comparison import compare,summary_text
        from batch_review_report import build
        from request_item_review import numbered_request_review
        from ai_report_export import report_text,export
        from portable_report import display_ledger
        from docx import Document
        import io,fitz,unicodedata
        requests=[Evidence("SYN-R","line:1","1. Provide the contract authorization."),
                  Evidence("SYN-R","line:2","2. Provide the invoice register.")]
        sources=[{"id":"SYN-R","path":"request.txt","role":"request","status":"complete"}]
        batches=[];all_prod=[]
        for n in range(1,11):
            sid=f"SYN-P-{n}";sources.append({"id":sid,"path":f"record-{n}.txt","role":"production","status":"complete"})
            all_prod.append(Evidence(sid,"line:1",f"Fictional transaction {n}."))
            ref=f"[Source: {sid} | Locator: line:1]"
            wrong=f"[Source: SYN-P-{(n%10)+1} | Locator: line:1]"
            rowlist=[f"| {i} | Fictional differently worded request {i}, version {n} | PARTIALLY PRODUCED | Candidate authorization {n} | Further documentation requires review. | Verify authority. | {ref} |" for i in range(1,41)]
            draft=f"""## 1. Executive Summary
- The fictional transaction {n} contains a stated authorization worth {n*100} dollars. {ref}
- This wrong-batch assertion must not appear in the principal report. {wrong}
## 2. Key Financial Discrepancies
- The fictional register in batch {n} describes a different amount; confirm the signed entries. {ref}
## 3. Document Inventory
| Document or record | Classification and relevance |
|---|---|
| {sid} | Detailed fictional source summary: authorization history and invoice references. {ref} |
## 4. Reconciliation
| Request identifier | Requested records | Status | Responsive documents | Established deficiencies | Review requirements | Supporting evidence |
|---|---|---|---|---|---|---|"""
            draft+="\n"+"\n".join(rowlist)+f"\n## 5. Recommended Follow-Up\n- Ask for the referenced authorization and determine whether a later register entry resolves this issue. {ref}"
            batches.append({"status":"reported","sources":[{"source_id":sid,"locator":"line:1"}],"report":draft})
        ledger={"global_status":"ALL PLANNED BATCHES REPORTED — NO CONSOLIDATED FINDINGS","global_report_candidate":None,
                "strict_extraction_coverage_gate":True,"all_planned_batches_reported":True,
                "batch_only_review":{"planned_batches":10,"reported_batches":10,"production_units":10,"reported_units":10,"scope":"All-batch, no synthesis"},
                "manifest":{"documents":sources,"request_sources":[{"source_id":e.source_id,"locator":e.locator} for e in requests],"production_units":435},
                "batches":batches,"fallback_report":"\n".join(b["report"] for b in batches)}
        ledger["batch_comparison_review"]=compare(ledger);ledger["batch_comparison_display"]=summary_text(ledger["batch_comparison_review"])
        ledger["request_item_review"]=numbered_request_review(requests,None,all_prod,{d["id"]:d["path"] for d in sources},[(f"Batch {i}",b["report"]) for i,b in enumerate(batches,1)])
        ledger["focused_display_draft"]=ledger["batch_comparison_display"] # old saved session; export must reconstruct
        package=build(ledger);text=package["draft"]
        self.assertEqual(len(ledger["batch_comparison_review"]["groups"]),400)
        self.assertIn("## 1. Executive assessment",text);self.assertIn("fictional transaction",text)
        self.assertIn("Substantive factual and discrepancy review",text)
        self.assertIn("Document inventory and substantive source summaries",text)
        self.assertIn("Detailed fictional source summary",text)
        self.assertIn("Request-by-request source review",text);self.assertIn("Unmapped",text)
        self.assertIn("These are not distinct requested items",text)
        self.assertNotIn("wrong-batch assertion",text)
        self.assertIn("No cross-batch AI synthesis",text)
        report=report_text(ledger)
        self.assertLess(report.index("Executive assessment"),report.index("REQUEST ITEM COVERAGE CHECK"))
        self.assertIn("Production gaps and follow-up checklist",report)
        self.assertNotIn("## Cross-batch request comparison",report)
        self.assertIn("No final AI synthesis",report)
        self.assertIn("Model-described possible gap",report)
        self.assertIn("Executive assessment",display_ledger(ledger)["focused_display_draft"])
        doc=Document(io.BytesIO(export(ledger,"docx")))
        word=" ".join(p.text for p in doc.paragraphs)
        self.assertIn("Executive assessment",word);self.assertIn("Request citation and coverage diagnostics",word)
        with fitz.open(stream=export(ledger,"pdf"),filetype="pdf") as pdf:
            extracted=" ".join(unicodedata.normalize("NFKC"," ".join(p.get_text() for p in pdf)).split())
            for title in ("Executive assessment","Substantive factual and discrepancy review","Document inventory and substantive source summaries","Request-by-request source review","Recommended follow-up","Request citation and coverage diagnostics"):
                self.assertIn(title,extracted)
        self.assertEqual(ledger["focused_display_draft"],ledger["batch_comparison_display"])
        self.assertEqual(len(ledger["batches"]),10)
        from openpyxl import load_workbook
        book=load_workbook(io.BytesIO(export(ledger,"xlsx")),read_only=True)
        self.assertEqual(len(list(book["Original request reconciliation"].values)),3)
        self.assertEqual(len(list(book["Batch follow-up inventory"].values)),401)
        self.assertEqual(len(list(book["Substantive summaries"].values)),11)
        self.assertEqual(len(list(book["Cross-batch comparison"].values)),401)
        book.close()

    def test_over_limit_22_record_preflight_offers_one_call_focused_review(self):
        from guarded_investigation import execute
        from execution_guard import ExecutionGuard
        from browser_preflight import preflight
        from dify_backend import DifyClient
        from ai_report_export import report_text
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/"test.db"
            ids=[f"SYN-P-{i:02}" for i in range(22)]
            with sqlite3.connect(path) as db:
                db.executescript("CREATE TABLE documents(id TEXT,path TEXT,status TEXT,present INTEGER); CREATE TABLE units(id INTEGER,doc_id TEXT,locator TEXT,text TEXT,status TEXT,method TEXT);")
                db.execute("INSERT INTO documents VALUES('SYN-R','request.txt','complete',1)")
                db.execute("INSERT INTO units VALUES(1,'SYN-R','line:1','Produce the executed contract CN-123 and payment support.','ok','native')")
                for i,sid in enumerate(ids):
                    db.execute("INSERT INTO documents VALUES(?,?,?,1)",(sid,sid+".txt","complete"))
                    for page in range(1,16):
                        text=("CN-123 authorized amount 18000. " if i==21 and page==15 else "Unrelated fictional reading. ")+("supporting record "*650)
                        db.execute("INSERT INTO units(doc_id,locator,text,status,method) VALUES(?,?,?,?,?)",(sid,f"page:{page}",text,"ok","native"))
            preview=preflight(path,["SYN-R"],ids)
            self.assertGreater(preview["batch_workflow_calls"],29);self.assertFalse(preview["within_batch_call_limit"])
            focused=preview["focused_review"];self.assertEqual(focused["approved_calls"],1)
            self.assertLess(focused["selected_units"],focused["total_units"])
            report="Prioritized fictional finding [Source: SYN-P-21 | Locator: page:15]"
            guard=ExecutionGuard(1)
            with patch.dict("os.environ",{"DIFY_API_URL":"https://api.dify.ai/v1","DIFY_API_KEY":"mock-only","PROREC_OPERATOR_SECRET":"x"*32}),patch.object(DifyClient,"reconcile",return_value={"report":report}) as model:
                with self.assertRaises(ValueError):execute(path,["SYN-R"],ids,Path(folder)/"full.json",guard=guard,secret="x"*32,consent=True,approved_calls=1)
                l=execute(path,["SYN-R"],ids,Path(folder)/"focused.json",guard=guard,secret="x"*32,consent=True,approved_calls=1,mode="focused")
                model.assert_called_once()
            self.assertIsNone(l["global_report_candidate"]);self.assertFalse(l["strict_extraction_coverage_gate"])
            self.assertTrue(l["limited_cross_group_draft"]["focused_initial_review"])
            self.assertEqual(l["limited_cross_group_draft"]["citation_review"]["unresolved"],0)
            self.assertEqual(len(l["manifest"]["focused_selection"]["omitted_sources"]),focused["omitted_units"])
            self.assertIn("FOCUSED INITIAL REVIEW",report_text(l))
            self.assertIn("NOT GLOBAL FINDINGS",report_text(l))
            self.assertEqual(guard.remaining,0)
    def test_large_full_review_reads_every_batch_once_then_one_limited_synthesis(self):
        from guarded_investigation import execute
        from execution_guard import ExecutionGuard
        from browser_preflight import preflight
        from dify_backend import DifyClient
        from dify_synthesis import SynthesisClient
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/"test.db";ids=[f"SYN-P-{i:02}" for i in range(22)]
            with sqlite3.connect(path) as db:
                db.executescript("CREATE TABLE documents(id TEXT,path TEXT,status TEXT,present INTEGER); CREATE TABLE units(id INTEGER,doc_id TEXT,locator TEXT,text TEXT,status TEXT,method TEXT);")
                db.execute("INSERT INTO documents VALUES('SYN-R','request.txt','complete',1)")
                db.execute("INSERT INTO units VALUES(1,'SYN-R','line:1','Produce contract CN-123 and supporting invoice.','ok','native')")
                for i,sid in enumerate(ids):
                    db.execute("INSERT INTO documents VALUES(?,?,?,1)",(sid,sid+".txt","complete"))
                    for page in range(1,8):
                        text=("CN-123 invoice reference. " if i==21 and page==7 else "Fictional context. ")+("supporting record "*650)
                        db.execute("INSERT INTO units(doc_id,locator,text,status,method) VALUES(?,?,?,?,?)",(sid,f"page:{page}",text,"ok","native"))
            preview=preflight(path,["SYN-R"],ids)
            n=preview["batch_workflow_calls"]
            self.assertGreater(n,10);self.assertLessEqual(n,29);self.assertTrue(preview["large_full_review"]);self.assertEqual(preview["maximum_planned_workflow_calls"],n+1)
            guard=ExecutionGuard(n+1)
            def report(requests,production):return {"report":f"Batch-local fictional lead [Source: {production[0].source_id} | Locator: {production[0].locator}]"}
            with patch.dict("os.environ",{"DIFY_API_URL":"https://api.dify.ai/v1","DIFY_API_KEY":"mock-only","DIFY_SYNTHESIS_API_KEY":"mock-synthesis","PROREC_OPERATOR_SECRET":"x"*32}),patch.object(DifyClient,"reconcile",side_effect=report) as batch,patch.object(SynthesisClient,"synthesize",return_value={"report":"Limited synthesis [Source: SYN-P-21 | Locator: page:7]"}) as synthesis:
                l=execute(path,["SYN-R"],ids,Path(folder)/"full.json",guard=guard,secret="x"*32,consent=True,approved_calls=n+1)
                self.assertEqual(batch.call_count,n);synthesis.assert_called_once()
            self.assertTrue(l["all_planned_batches_reported"]);self.assertEqual(l["manifest"]["production_units"],l["manifest"]["planned_units"])
            self.assertIsNone(l["global_report_candidate"])
            self.assertIn("FINAL SYNTHESIS LIMITED",l["global_status"])
            self.assertEqual(l["limited_cross_group_draft"]["citation_review"]["unresolved"],0)
            self.assertEqual(guard.remaining,0)
    def test_large_source_report_preserves_material_sources_and_full_workbook(self):
        import io
        from openpyxl import load_workbook
        from report_focus import focus_draft
        from ai_report_export import report_text,export
        docs=[{"id":f"SYN-D-{i:04}","path":f"record_{i:04}.txt","status":"complete","role":"production"} for i in range(500)]
        inventory=["## 2. Supplied record inventory","| Source ID | Classification | Contents and relevance |","|---|---|---|"]+[f"| {d['id']} | Fictional record | Source summary {i:04}: distinctive supporting detail |" for i,d in enumerate(docs)]
        draft="## 1. Executive Summary\nMaterial discrepancy across [Source: SYN-D-0499 | Locator: line:7] and [Source: SYN-D-0300 | Locator: line:3].\n"+"\n".join(inventory)+"\n## 3. Recommended Follow-Up\nObtain the missing authorization."
        ledger={"global_report_candidate":draft,"manifest":{"documents":docs},"strict_extraction_coverage_gate":True}
        focused=focus_draft(draft,docs)
        self.assertEqual(focused["omitted_inventory"],480)
        self.assertIn("Source summary 0499",focused["draft"])
        self.assertIn("Source summary 0300",focused["draft"])
        self.assertIn("Showing 20 of 500",focused["draft"])
        self.assertIn("Obtain the missing authorization",focused["draft"])
        text=report_text(ledger)
        self.assertIn("FOCUSED REPORT",text);self.assertLess(len(text),12000)
        self.assertIn("Showing 25 of 500",text)
        book=load_workbook(io.BytesIO(export(ledger,"xlsx")),read_only=True,data_only=False)
        self.assertEqual(sum(1 for _ in book["Source register"].values),501)
        self.assertEqual(sum(1 for _ in book["Substantive summaries"].values),501)
        self.assertIn("Source summary 0499",list(book["Substantive summaries"].values)[-1][-1])
        self.assertEqual(ledger["global_report_candidate"],draft)
        self.assertTrue(all(c.data_type=="s" for c in next(book["Original draft text"].iter_rows(min_row=2,max_row=2))))
    def test_offline_html_report_captures_cited_page_and_verified_quote_with_no_network(self):
        import fitz,ingest
        from portable_report import create_html
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);records=root/"records";records.mkdir()
            with fitz.open() as doc:
                doc.new_page().insert_text((60,72),"Fictional contract maximum compensation: $18,000.")
                doc.save(records/"contract.pdf")
            (records/"request.txt").write_text("Fictional request for contract.\nLiteral </script> is text only.")
            with ingest.connect(root/"index.sqlite") as db:
                ingest.ingest(db,records,False,"eng")
                docs=[dict(id=i,path=f,role="request" if f=="request.txt" else "production",status="complete") for i,f in db.execute("SELECT id,path FROM documents")]
            ids={d["path"]:d["id"] for d in docs}
            ledger={"global_report_candidate":f'## Executive Summary\n“Fictional contract maximum compensation: $18,000.” ([Source: {ids["contract.pdf"]} | Locator: page:1])\n[Source: {ids["request.txt"]} | Locator: line:2]',
                    "manifest":{"documents":docs},"global_status":"Illustrative"}
            content=create_html(ledger,root/"index.sqlite",records).decode()
            self.assertIn("Captured 2 of 2 cited source units",content)
            self.assertIn('"highlight_method":"native"',content)
            self.assertIn(r"Literal \u003c/script> is text only.",content)
            self.assertNotIn("Literal </script> is text only.",content)
            self.assertIn("does not connect to ProRec or an AI service",content)
            self.assertNotIn("X-LexAudit-Token",content)
            bounded=create_html(ledger,root/"index.sqlite",records,max_units=1).decode()
            self.assertIn("Captured 1 of 2 cited source units",bounded)
    def test_canonical_locator_range_and_split_page_are_verified(self):
        from source_verification import verify_report_references
        from dify_backend import Evidence
        evidence=[Evidence("SYN-A","page:1","first"),Evidence("SYN-A","page:2/part:1","second part"),Evidence("SYN-A","page:3","third")]
        result=verify_report_references("[Source: SYN-A | Locator: page:1–page:3]",evidence)
        self.assertEqual(result["count"],1)
        self.assertEqual(result["unresolved"],0)
        result=verify_report_references("[Source: SYN-A | Locator: page:1–page:4]",evidence)
        self.assertEqual(result["unresolved"],1)
        self.assertEqual(result["references"][0]["missing_locators"],["page:4"])
    def test_visual_layout_leads_and_redaction_safe_text_extraction(self):
        import fitz,hashlib,ingest
        from pdf_layout_review import layout_review_from_db
        from source_view import inspect_source
        from dify_backend import packet
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);records=root/"records";records.mkdir();p=records/"fictional_contract.pdf"
            with fitz.open() as doc:
                page=doc.new_page(width=612,height=792)
                page.insert_text((60,70),"Visible fictional contract terms for a maintenance agreement.")
                page.insert_text((72,150),"FICTIONAL CONCEALED SAMPLE")
                page.draw_rect(fitz.Rect(70,132,275,154),color=None,fill=(0,0,0))
                page.insert_text((72,290),"Signature:",fontsize=12)
                page.draw_line((72,275),(240,275),width=1)
                page.add_redact_annot(fitz.Rect(75,320,180,340))
                page.draw_rect(fitz.Rect(60,390,270,413),color=None,fill=(0,0,0))
                page.insert_text((72,407),"VISIBLE WHITE TABLE HEADER",color=(1,1,1),fontsize=11)
                doc.save(p)
            (records/"request.txt").write_text("Fictional public request for the contract.")
            digest=hashlib.sha256(p.read_bytes()).hexdigest()
            with ingest.connect(root/"index.sqlite") as db:
                ingest.ingest(db,records,False,"eng")
                ids=dict(db.execute("SELECT path,id FROM documents"))
                metadata=db.execute("SELECT text FROM units WHERE locator='page:1/layout'").fetchone()[0]
                self.assertNotIn("CONCEALED",metadata)
            pplan=plan(root/"index.sqlite",[ids["request.txt"]],[ids["fictional_contract.pdf"]])
            original_packet=packet([e for batch in pplan["batches"] for e in batch])
            self.assertIn(b"Visible fictional contract terms",original_packet)
            self.assertIn(b"VISIBLE WHITE TABLE HEADER",original_packet)
            self.assertNotIn(b"FICTIONAL CONCEALED SAMPLE",original_packet)
            self.assertNotIn(b"Machine-generated PDF layout leads",original_packet)
            self.assertTrue(any(x["status"]=="review" for x in pplan["manifest"]["extraction_issues"]))
            review=layout_review_from_db(root/"index.sqlite",pplan["manifest"]["documents"])
            kinds={r["kind"] for r in review["observations"]}
            self.assertTrue({"dark rectangular region","apparent signature line needing review","redaction annotation"}<=kinds)
            image=inspect_source(root/"index.sqlite",records,ids["fictional_contract.pdf"],"page:1/layout")
            self.assertEqual(image["kind"],"pdf_page")
            self.assertGreaterEqual(image["visual_marker_count"],3)
            self.assertIn("machine-suggested",image["highlight_status"])
            denied=inspect_source(root/"index.sqlite",records,ids["fictional_contract.pdf"],"page:1","FICTIONAL CONCEALED SAMPLE")
            self.assertEqual(denied["highlight_count"],0);self.assertFalse(denied["quote_matches_extracted_text"])
            self.assertNotIn("text",denied)
            self.assertEqual(hashlib.sha256(p.read_bytes()).hexdigest(),digest)
    def test_source_view_opens_exact_pdf_page_and_only_verified_highlight(self):
        import hashlib,fitz
        from source_view import inspect_source
        import ingest
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);records=root/"records";records.mkdir();p=records/"fictional_contract.pdf"
            with fitz.open() as doc:
                doc.new_page().insert_text((72,72),"Fictional contract cover page. The requested amount is not shown here.")
                doc.new_page().insert_text((72,72),"Maximum compensation: $18,000. Written approval required for additional work.")
                doc.save(p)
            before=hashlib.sha256(p.read_bytes()).hexdigest()
            with ingest.connect(root/"index.sqlite") as db:
                ingest.ingest(db,records,False,"eng")
                sid=db.execute("SELECT id FROM documents WHERE path=?",(p.name,)).fetchone()[0]
            hit=inspect_source(root/"index.sqlite",records,sid,"page:2","Maximum compensation: $18,000.")
            self.assertEqual(hit["page"],2);self.assertEqual(hit["page_count"],2)
            self.assertTrue(hit["quote_matches_extracted_text"]);self.assertGreater(hit["highlight_count"],0)
            self.assertNotIn("text",hit)
            absent=inspect_source(root/"index.sqlite",records,sid,"page:2","The agency definitely paid $18,000.")
            self.assertEqual(absent["highlight_count"],0);self.assertFalse(absent["quote_matches_extracted_text"])
            self.assertNotEqual(hit["image_base64"],absent["image_base64"])
            self.assertEqual(hashlib.sha256(p.read_bytes()).hexdigest(),before)
            with self.assertRaises(ValueError):inspect_source(root/"index.sqlite",records,sid,"page:99")
            with self.assertRaises(ValueError):inspect_source(root/"index.sqlite",records,"../secret","page:2")
    def test_screening_reuses_searchable_layers_and_flags_mixed_images(self):
        import fitz,ingest,tempfile,os
        from pathlib import Path
        from unittest.mock import patch
        from benchmark_searchable_ocr import fixture
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/"fictional.pdf";fixture(p,searchable=2)
            with patch.dict(os.environ,{"PROREC_OCR_MODE":"screening"}),patch.object(ingest,"ocr",return_value="Fictional scanned text") as engine:
                rows=[x for x in ingest.pdf_units(p,True,"eng") if not x[0].endswith("/layout")]
            self.assertEqual([r[1] for r in rows],["existing-ocr-text-layer","existing-ocr-text-layer","ocr","native-image-ocr-deferred"])
            self.assertEqual(engine.call_count,1)
            self.assertTrue(all(r[2]=="review" for r in rows))
            self.assertIn("SXR-101",rows[0][3]);self.assertIn("Visible cover label",rows[-1][3])
            with patch.dict(os.environ,{"PROREC_OCR_MODE":"comprehensive"}),patch.object(ingest,"ocr",return_value="Fictional scanned text") as engine:
                rows=list(ingest.pdf_units(p,True,"eng"))
            self.assertEqual(engine.call_count,4)
            self.assertFalse(any(r[1]=="existing-ocr-text-layer" for r in rows))

    def test_ocr_source_highlight_requires_exact_visible_word_sequence(self):
        import fitz
        from types import SimpleNamespace
        from unittest.mock import Mock,patch
        from source_view import mark_ocr_image
        with fitz.open() as d:
            d.new_page(width=400,height=200)
            pix=d[0].get_pixmap()
            ocr=SimpleNamespace(Output=SimpleNamespace(DICT="dict"),image_to_data=Mock(return_value={"text":["Fictional","voucher","approved"],"left":[10,70,125],"top":[20,20,20],"width":[55,50,70],"height":[18,18,18],"conf":["95","92","96"]}))
            with patch.dict("sys.modules",{"pytesseract":ocr}):
                image,n=mark_ocr_image(pix,"voucher approved")
                self.assertEqual(n,2);self.assertTrue(image.startswith(b"\x89PNG"))
                no_match,n=mark_ocr_image(pix,"voucher paid")
                self.assertEqual(n,0);self.assertIsNone(no_match)
                ocr.image_to_data.return_value["conf"][1]="20"
                no_match,n=mark_ocr_image(pix,"voucher approved")
                self.assertEqual(n,0)
    def test_extracted_source_inspector_returns_exact_line(self):
        import ingest
        from source_view import inspect_source
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);records=root/"records";records.mkdir()
            (records/"fictional.txt").write_text("Original line one\nRequested exact line two")
            with ingest.connect(root/"index.sqlite") as db:
                ingest.ingest(db,records,False,"eng")
                sid=db.execute("SELECT id FROM documents").fetchone()[0]
            r=inspect_source(root/"index.sqlite",records,sid,"line:2","exact line")
            self.assertEqual(r["text"],"Requested exact line two")
            self.assertTrue(r["quote_matches_extracted_text"])
            self.assertEqual(r["kind"],"extracted_unit")
    def test_supplemental_status_comparison_is_exact_and_not_closure(self):
        from revision_review import revision_review
        header="| Request identifier | Requested records | Primary production status | Supporting evidence |\n|---|---|---|---|\n"
        old={"global_report_candidate":header+"| 1 | Executed contract | NOT PRODUCED | SYN-A, page:1 |\n| 2 | Old scope | NOT PRODUCED | SYN-B, page:2 |"}
        current={"global_report_candidate":header+"| 7 | Executed contract | FULLY PRODUCED | SYN-C, page:2 |\n| 2 | Expanded scope | PARTIALLY PRODUCED | SYN-D, page:3 |","manifest":{"documents":[{"path":"old.pdf"},{"path":"new.pdf"}]}}
        result=revision_review({"parent_id":"SYN-PRIOR","inherited_files":{"old.pdf":"production"}},old,current)
        self.assertEqual(result["exact_request_matches"],1)
        self.assertEqual(result["unmatched_current_requests"],1)
        self.assertEqual(result["changes"][0]["requested"],"Executed contract")
        self.assertEqual(result["added_files"],["new.pdf"])
        self.assertIn("does not prove fulfillment",result["scope"])
    def test_supplemental_batch_revision_anchor_log_preserves_prior_evidence(self):
        from revision_review import compare_anchors
        from evidence_workbook import evidence_workbook
        from openpyxl import load_workbook
        import io
        def item(sid,marker="1",text="Executed agreement"):
            return {"source_id":sid,"locator":"paragraph:2","marker":marker,"text":text,
                    "item_role_hint":"request item candidate","model_mapping_status":"Mapped"}
        a,b,c=item("SYN-A"),item("SYN-B"),item("SYN-C")
        def ledger(items,labels):
            return {"request_item_review":{"items":items},"batch_review_package":{"request_matrix":[dict(i,linked_rows=[{"qualified_label":label}],checked_production_locators=refs) for i,(label,refs) in zip(items,labels)]}}
        old=ledger([a,b],[("Not identified in this batch",[]),("Not identified in this batch",[])])
        new=ledger([a,b,c],[("Possible responsive evidence (batch label)",[{"source_id":"SYN-NEW","locator":"page:2"}]),("Not identified in this batch",[]),("Review required",[])])
        log=compare_anchors(old,new)
        by_id={r["source_id"]:r for r in log["items"]}
        self.assertEqual(by_id["SYN-A"]["comparison"],"Changed mapped observations; review required")
        self.assertEqual(by_id["SYN-A"]["prior"]["labels"],["Not identified in this batch"])
        self.assertEqual(by_id["SYN-A"]["current"]["checked_candidates"],[{"source_id":"SYN-NEW","locator":"page:2"}])
        self.assertEqual(by_id["SYN-B"]["comparison"],"Same mapped observations; not reverified")
        self.assertEqual(by_id["SYN-C"]["comparison"],"Newly indexed anchor")
        self.assertIn("timely fulfillment",log["scope"])
        self.assertIn("Prior baseline unavailable",compare_anchors(None,new)["counts"])
        book=load_workbook(io.BytesIO(evidence_workbook({"revision_review":{"anchor_comparison":log,"scope":"Synthetic review","changes":[],"added_files":[]}})),read_only=True)
        self.assertEqual(len(list(book["Revision anchor log"].values)),4)

    def test_relationships_are_cross_document_candidates_not_causal_findings(self):
        from dify_backend import Evidence
        from evidence_relationships import relationships
        r=relationships([Evidence("SYN-R","line:1","request AB-240")],[Evidence("SYN-A","line:2","AB-240 and self-only-7"),Evidence("SYN-A","line:3","self-only-7"),Evidence("SYN-B","line:7","AB-240")])
        self.assertEqual([g["identifier"] for g in r["groups"]],["ab-240"])
        self.assertEqual([x["source_id"] for x in r["groups"][0]["records"]],["SYN-A","SYN-B"])
        self.assertIn("not proof",r["scope"])
    def test_louisiana_screen(self):
        from louisiana_compliance import screen
        from dify_backend import Evidence
        r=screen([Evidence("SYN-R-1","page:1","Synthetic request")],
                 [Evidence("SYN-A-1","page:2","Synthetic custodian: not in our custody; redacted copies provided.")])
        checks={x["id"]:x for x in r["checks"]}
        self.assertEqual(checks["LA-34"]["candidate_locations"],[{"source_id":"SYN-A-1","locator":"page:2"}])
        self.assertEqual(checks["LA-32-D"]["status"],"CANDIDATES FOR HUMAN REVIEW")
        self.assertEqual(checks["LA-35"]["status"],"NO KEYWORD CANDIDATE - NOT ASSESSED")
        self.assertIn("No compliance or violation determination",r["limitations"])
    def test_louisiana_conditional_dates(self):
        from datetime import date
        from louisiana_deadlines import calculate
        # Entirely synthetic calendar fixture; no claim about actual legal holidays.
        start=date(2026,1,5)
        holidays=[date(2026,1,7)]
        with self.assertRaises(ValueError):
            calculate("44:32(D)",start,holidays)
        r=calculate("44:32(D)",start,holidays,calendar_verified=True,trigger_verified=True)
        self.assertEqual(r["calculated_date"],"2026-01-13")
        self.assertEqual(r["excluded_days"],["2026-01-07","2026-01-10","2026-01-11"])
        self.assertIn("CONDITIONAL",r["status"])
        r=calculate("44:33(B)(1)",start,holidays,calendar_verified=True,trigger_verified=True)
        self.assertEqual(r["calculated_date"],"2026-01-09")
    def test_ai_report_exports(self):
        import io
        import fitz
        from docx import Document
        from ai_report_export import export
        from louisiana_compliance import screen
        from dify_backend import Evidence
        ledger={"global_status":"GROUPS REVIEWED - EXHAUSTIVE GLOBAL SYNTHESIS NOT ESTABLISHED",
                "global_report_candidate":None,
                "limited_cross_group_draft":{"report":"Synthetic draft. [Source: SYN-A-1 | Locator: page:2]\n"+"Synthetic evidence line.\n"*180+"END SYNTHETIC DRAFT",
                  "coverage":{"selected_units":1,"total_units":2}},
                "manifest":{"documents":[{"id":"SYN-A-1","path":"fictional-record.txt","role":"production","status":"complete"}],"planned_units":2,"production_units":2},
                "louisiana_statutory_screen":screen([], [Evidence("SYN-A-1","page:2","Synthetic redacted record")])}
        for kind in ("md","docx","pdf"):
            data=export(ledger,kind)
            if kind=="md":text=data.decode()
            elif kind=="docx":text="\n".join(p.text for p in Document(io.BytesIO(data)).paragraphs)
            else:
                with fitz.open(stream=data,filetype="pdf") as doc:
                    self.assertGreater(len(doc),1)
                    text="\n".join(p.get_text() for p in doc)
            for expected in ("NOT GLOBAL FINDINGS","SYN-A-1","END SYNTHETIC DRAFT","44:32"):
                self.assertIn(expected,text)
        with self.assertRaises(ValueError):export({},"pdf")
    def test_extraction_issues_block_strict_preflight(self):
        from browser_preflight import preflight
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"synthetic.db"
            with sqlite3.connect(path) as db:
                db.executescript("CREATE TABLE documents(id TEXT,path TEXT,status TEXT,present INTEGER); CREATE TABLE units(id INTEGER,doc_id TEXT,locator TEXT,text TEXT,status TEXT,method TEXT);")
                db.executemany("INSERT INTO documents VALUES(?,?,?,1)",[("SYN-R","request.txt","complete"),("SYN-P","production.pdf","complete")])
                db.executemany("INSERT INTO units VALUES(?,?,?,?,?,?)",[(1,"SYN-R","page:1","Synthetic request","ok","native"),(2,"SYN-P","page:1","Synthetic contract","ok","native"),(3,"SYN-P","page:2","","error","error")])
            preview=preflight(path,["SYN-R"],["SYN-P"])
            self.assertFalse(preview["strict_extraction_preflight"])
            self.assertEqual(preview["manifest"]["extraction_issues"][0]["locator"],"page:2")
            self.assertEqual(preview["manifest"]["planned_units"],1)
            self.assertEqual(preview["external_calls_made"],0)
    def test_partial_extraction_still_reports(self):
        from browser_preflight import preflight
        from guarded_investigation import execute
        from execution_guard import ExecutionGuard
        from ai_report_export import report_text
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"synthetic.db"
            with sqlite3.connect(path) as db:
                db.executescript("CREATE TABLE documents(id TEXT,path TEXT,status TEXT,present INTEGER); CREATE TABLE units(id INTEGER,doc_id TEXT,locator TEXT,text TEXT,status TEXT,method TEXT);")
                db.executemany("INSERT INTO documents VALUES(?,?,?,1)",[("SYN-R","request.txt","complete"),("SYN-P","partial.pdf","partial"),("SYN-F","failed.pdf","failed")])
                db.executemany("INSERT INTO units VALUES(?,?,?,?,?,?)",[(1,"SYN-R","page:1","Synthetic request","ok","native"),(2,"SYN-P","page:1","Synthetic contract","review","ocr"),(3,"SYN-P","page:2","","error","error")])
            names=["request.txt","partial.pdf","failed.pdf","unindexed.pdf"]
            preview=preflight(path,["SYN-R"],["SYN-P","SYN-F"],uploaded_names=names)
            self.assertFalse(preview["strict_extraction_preflight"])
            self.assertTrue(preview["usable_evidence_preflight"])
            with patch.dict("os.environ",{"DIFY_API_URL":"https://api.dify.ai/v1","DIFY_API_KEY":"mock-only","PROREC_OPERATOR_SECRET":"x"*32}),patch.object(DifyClient,"reconcile",return_value={"report":"Synthetic contract finding."}) as model:
                ledger=execute(path,["SYN-R"],["SYN-P","SYN-F"],Path(tmp)/"ledger.json",guard=ExecutionGuard(1),secret="x"*32,consent=True,approved_calls=1,uploaded_names=names)
                model.assert_called_once()
            self.assertEqual(ledger["global_report_candidate"],"Synthetic contract finding.")
            self.assertIn("EXTRACTION INCOMPLETE",ledger["global_status"])
            self.assertEqual(ledger["report_coverage"]["not_considered_files"],2)
            rows={r["file"]:r for r in ledger["report_coverage"]["documents"]}
            self.assertEqual(rows["partial.pdf"]["excluded_or_unprocessed_locators"],["page:2"])
            self.assertTrue(rows["partial.pdf"]["review_flags"][0]["text_in_completed_batch"])
            for item in ("Synthetic contract finding.","partial.pdf","page:2","failed.pdf","unindexed.pdf"):
                self.assertIn(item,report_text(ledger))
    def test_partial_batch_recovery_and_citation_scope(self):
        from hybrid_investigation import investigate
        from dify_backend import BatchValidationError, WorkflowError
        from ai_report_export import report_text
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"synthetic.db"
            with sqlite3.connect(path) as db:
                db.executescript("CREATE TABLE documents(id TEXT,path TEXT,status TEXT,present INTEGER); CREATE TABLE units(id INTEGER,doc_id TEXT,locator TEXT,text TEXT,status TEXT,method TEXT);")
                for n,(i,t) in enumerate([("SYN-R","Provide records"),("SYN-A","alpha "*680),("SYN-B","bravo "*680),("SYN-C","charlie "*530)],1):
                    db.execute("INSERT INTO documents VALUES(?,?,?,1)",(i,i+".txt","complete"))
                    db.execute("INSERT INTO units VALUES(?,?,?,?,?,?)",(n,i,"page:1",t,"ok","native"))
            ids=["SYN-A","SYN-B","SYN-C"]
            env={"DIFY_API_URL":"https://api.dify.ai/v1","DIFY_API_KEY":"mock-only"}
            first={"report":"[Source: SYN-A | Locator: page:1] [Source: SYN-C | Locator: page:1]"}
            last={"report":"[Source: SYN-C | Locator: page:1]"}
            self.assertEqual(len(plan(path,["SYN-R"],ids,budget=6000)["batches"]),3)
            with patch.dict("os.environ",env),patch.object(DifyClient,"reconcile",side_effect=[first,BatchValidationError("invalid"),last]) as batch:
                ledger=investigate(path,["SYN-R"],ids,Path(tmp)/"partial.json",authorized=True,max_runs=3,budget=6000)
                self.assertEqual(batch.call_count,3)
            self.assertFalse(ledger["all_planned_batches_reported"])
            self.assertIn("SYN-C",ledger["fallback_report"])
            self.assertEqual(ledger["fallback_citation_review"]["unresolved"],1)
            refs=ledger["fallback_citation_review"]["references"]
            self.assertEqual([(r["batch"],r["status"]) for r in refs],[(1,"LOCATOR FOUND"),(1,"REVIEW REQUIRED"),(3,"LOCATOR FOUND")])
            rows={r["file"]:r for r in ledger["report_coverage"]["documents"]}
            self.assertEqual(rows["SYN-B.txt"]["excluded_or_unprocessed_locators"],["page:1"])
            self.assertIn("structural validation",rows["SYN-B.txt"]["batch_issues"][0]["reason"])
            text=report_text(ledger)
            self.assertIn("BATCH-LOCAL DRAFTS ONLY",text)
            self.assertNotIn("LIMITED CROSS-GROUP DRAFT",text)
            self.assertIn("Batch 1 | SYN-C | page:1 | REVIEW REQUIRED",text)
            with patch.dict("os.environ",env),patch.object(DifyClient,"reconcile",side_effect=[first,WorkflowError("unknown"),last]) as batch:
                stopped=investigate(path,["SYN-R"],ids,Path(tmp)/"stopped.json",authorized=True,max_runs=3,budget=6000)
                self.assertEqual(batch.call_count,2)
            self.assertEqual(stopped["report_coverage"]["not_considered_files"],2)
            self.assertIn("not attempted",stopped["batches"][2]["failure_reason"])
    def test_dify_distinguishes_confirmed_invalid_report_from_unknown_failure(self):
        from dify_backend import BatchValidationError, WorkflowError, Evidence
        with patch.dict("os.environ",{"DIFY_API_URL":"https://api.dify.ai/v1","DIFY_API_KEY":"mock-only"}):
            client=DifyClient(authorized=True,max_runs=2)
            evidence=[Evidence("SYN","page:1","synthetic")]
            with patch.object(client,"_call",side_effect=[{"id":"a"},{"id":"b"},{"data":{"status":"succeeded","outputs":{"validation_warning":"bad format"}}}]):
                with self.assertRaises(BatchValidationError):client.reconcile(evidence,evidence)
            with patch.object(client,"_call",side_effect=[{"id":"a"},{"id":"b"},{"data":{"status":"failed"}}]):
                with self.assertRaises(WorkflowError) as err:client.reconcile(evidence,evidence)
            self.assertNotIsInstance(err.exception,BatchValidationError)
            self.assertEqual(client.remaining,0)
    def test_pipeline(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"test.db"
            with sqlite3.connect(path) as db:
                db.executescript("CREATE TABLE documents(id TEXT,path TEXT,status TEXT,present INTEGER); CREATE TABLE units(id INTEGER,doc_id TEXT,locator TEXT,text TEXT,status TEXT,method TEXT);")
                for i,t in [("SYN-R","Provide SYN-C and SYN-I"),("SYN-C","Synthetic contract "+ "contract "*450),("SYN-I","Synthetic invoice "+ "invoice "*480)]:
                    db.execute("INSERT INTO documents VALUES(?,?,?,1)",(i,i+".txt","complete"))
                    db.execute("INSERT INTO units VALUES(?,?,?,?,?,?)",(len(i)+len(t),i,"page 1",t,"complete","native"))
            from browser_preflight import inventory, preflight
            self.assertEqual(len(inventory(path)),3)
            with patch.object(DifyClient,"_call") as external:
                preview=preflight(path,["SYN-R"],["SYN-C","SYN-I"])
                self.assertEqual(preview["external_calls_made"],0)
                self.assertEqual(preview["batch_workflow_calls"],1)
                external.assert_not_called()
                with self.assertRaises(ValueError): preflight(path,["SYN-R"],["SYN-R"])
            from guarded_investigation import execute
            from execution_guard import ExecutionGuard
            guard=ExecutionGuard(2)
            with patch.dict("os.environ",{"PROREC_OPERATOR_SECRET":"x"*32}), patch("guarded_investigation.investigate") as runner:
                args=(path,["SYN-R"],["SYN-C","SYN-I"],Path(tmp)/"ledger.json")
                with self.assertRaises(ValueError): execute(*args,guard=guard,secret="x"*32,consent=True,approved_calls=2)
                runner.assert_not_called()
                execute(*args,guard=guard,secret="x"*32,consent=True,approved_calls=1)
                runner.assert_called_once()
                self.assertEqual(guard.remaining,1)
            p=plan(path,["SYN-R"],["SYN-C","SYN-I"],budget=6000)
            self.assertEqual(len(p["batches"]),2)
            self.assertEqual(p["manifest"]["planned_units"],2)
            with patch.dict("os.environ",{"DIFY_API_URL":"https://api.dify.ai/v1","DIFY_API_KEY":"mock-only"}):
                client=DifyClient(authorized=True,max_runs=2)
                response={"data":{"status":"succeeded","outputs":{"compliance_report":"Synthetic mock report"},"total_tokens":100}}
                results=[]
                with patch.object(client,"_call",side_effect=[{"id":"r"},{"id":"p"},response]*2) as call:
                    for b in p["batches"]:
                        results.append(dict(client.reconcile(p["requests"],b),batch_id=fingerprint(b),status="succeeded"))
                    self.assertEqual(call.call_count,6)
                    with self.assertRaises(RuntimeError): client.reconcile(p["requests"],p["batches"][0])
                partial=reconcile_ledger(p,results[:1])
                self.assertFalse(partial["strict_extraction_coverage_gate"])
                full=reconcile_ledger(p,results)
                self.assertTrue(full["strict_extraction_coverage_gate"])
                self.assertIsNone(full["global_findings"])
                self.assertEqual(full["global_status"],"NOT ASSESSED")
    def test_source_verification(self):
        from dify_backend import Evidence
        from source_verification import verify_claims
        evidence=[Evidence("SYN-C","page 1","Synthetic contract amount 1200.")]
        claims=[{"claim":"Contract amount 1200","citations":[{"source_id":"SYN-C","locator":"page 1","quote":"amount 1200"}]},
                {"claim":"Invented amount","citations":[{"source_id":"SYN-C","locator":"page 1","quote":"amount 9000"}]},
                {"claim":"Invented page","citations":[{"source_id":"SYN-C","locator":"page 2","quote":"amount 1200"}]},
                {"claim":"Uncited assertion","citations":[]}]
        self.assertEqual([x["status"] for x in verify_claims(claims,evidence)],["EXCERPTS VERIFIED","REVIEW REQUIRED","REVIEW REQUIRED","REVIEW REQUIRED"])
    def test_hierarchical_and_retrieval(self):
        from dify_backend import Evidence
        from hierarchical_planning import plan_groups
        from targeted_evidence import retrieve
        from source_verification import verify_report_references
        batches=[[Evidence("SYN-C","page 1","contract "*85)],[Evidence("SYN-I","page 1","invoice "*85)]]
        results=[{"batch_id":fingerprint(b),"status":"succeeded","report":"Synthetic finding"} for b in batches]
        groups=plan_groups(batches,results,budget=1000)
        self.assertEqual(groups["group_count"],2)
        self.assertEqual([e for g in groups["groups"] for e in g["evidence"]],batches[0]+batches[1])
        with self.assertRaises(ValueError): plan_groups(batches,results[:1])
        found=retrieve("invoice",batches[0]+batches[1],budget=1000)
        self.assertEqual(found["evidence"],batches[1])
        self.assertEqual(found["manifest"]["omitted_units"],1)
        self.assertFalse(found["manifest"]["exhaustive"])
        review=verify_report_references("[Source: SYN-C | Locator: page 1] [Source: SYN-I | Locator: page 9]",batches[0]+batches[1])
        self.assertEqual(review["unresolved"],1)
        self.assertEqual(review["status"],"REVIEW REQUIRED")
    def test_group_execution(self):
        from dify_backend import Evidence
        from hierarchical_execution import execute_groups
        from unittest.mock import Mock
        req=[Evidence("SYN-R","page 1","Synthetic request for contract and invoice")]
        batches=[[Evidence("SYN-C","page 1","contract "*85)],[Evidence("SYN-I","page 1","invoice "*85)]]
        results=[{"batch_id":fingerprint(b),"status":"succeeded","report":"Synthetic finding"} for b in batches]
        factory=Mock()
        factory.return_value.synthesize.return_value={"report":"Synthetic draft"}
        with self.assertRaises(ValueError):
            execute_groups(req,batches,results,authorized=True,max_group_runs=1,budget=1000,client_factory=factory)
        factory.assert_not_called()
        result=execute_groups(req,batches,results,authorized=True,max_group_runs=2,budget=1000,client_factory=factory)
        self.assertTrue(result["all_groups_reported"])
        self.assertIsNone(result["global_report_candidate"])
        self.assertEqual(factory.call_count,2)
        from dify_backend import WorkflowError
        factory.return_value.synthesize.side_effect=WorkflowError("mock failure")
        result=execute_groups(req,batches,results,authorized=True,max_group_runs=2,budget=1000,client_factory=factory)
        self.assertFalse(result["all_groups_reported"])
        self.assertIsNone(result["global_report_candidate"])
    def test_global_index(self):
        from dify_backend import Evidence
        from global_evidence_index import build_index
        req=[Evidence("SYN-R-1","page 1","Provide SYN-C-1 and SYN-I-1 and SYN-M-1")]
        batches=[[Evidence("SYN-C-1","page 1","Contract SYN-C-1")],[Evidence("SYN-I-1","page 1","Invoice SYN-I-1 references SYN-C-1")]]
        result=build_index(req,batches)
        self.assertEqual(result["production_units_indexed"],2)
        self.assertEqual(result["cross_batch_identifiers"][0]["identifier"],"syn-c-1")
        self.assertEqual(result["requested_identifiers"][-1]["status"],"NO EXACT MATCH - REVIEW REQUIRED")
if __name__=="__main__": unittest.main()
