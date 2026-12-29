"""Loopback HTTP integration using only synthetic records and mocked external AI."""
import http.client,io,json,os,re,shutil,threading,time,unittest
from unittest.mock import patch
import prorec_cloud as cloud
from execution_guard import ExecutionGuard
from dify_backend import DifyClient

class CloudIntegration(unittest.TestCase):
    def test_synthetic_http_workflow(self):
        self._workflow(False)

    def test_partial_scan_http_workflow(self):
        self._workflow(True)

    def test_rejected_upload_is_not_stored_and_is_disclosed(self):
        import tempfile
        from pathlib import Path
        from browser_preflight import preflight,inventory
        from guarded_investigation import execute
        with tempfile.TemporaryDirectory() as td:
            w=cloud.CloudWorkspace(Path(td));jid=w.new("mixed",True)
            for name,data in {"request.txt":b"Fictional request for CN-100.","contract.txt":b"Fictional contract CN-100 is approved."}.items():w.upload(jid,name,len(data),io.BytesIO(data))
            bad=b"not actually a PDF"
            with self.assertRaisesRegex(ValueError,"PDF header"):
                w.upload(jid,"mislabeled.pdf",len(bad),io.BytesIO(bad))
            j=w.get(jid);self.assertFalse((j["folder"]/"records"/"mislabeled.pdf").exists())
            self.assertEqual(j["rejected_uploads"],{"mislabeled.pdf":"File does not have a PDF header"})
            w.categorize(jid,{"request.txt":"request","contract.txt":"production"});w.start(jid)
            for _ in range(200):
                if w.status(jid)["state"] in ("complete","failed"):break
                time.sleep(.05)
            self.assertEqual(w.status(jid)["state"],"complete")
            docs={d["path"]:d["id"] for d in inventory(j["db"])}
            req=[docs["request.txt"]];prod=[docs["contract.txt"]]
            preview=preflight(j["db"],req,prod,uploaded_names=j["files"],rejected_uploads=j["rejected_uploads"])
            self.assertTrue(preview["usable_evidence_preflight"]);self.assertFalse(preview["strict_extraction_preflight"])
            self.assertEqual(preview["manifest"]["unindexed_uploads"],["mislabeled.pdf"])
            with patch.dict(os.environ,{"DIFY_API_URL":"https://api.dify.ai/v1","DIFY_API_KEY":"mock-only","PROREC_OPERATOR_SECRET":"x"*32}),patch.object(DifyClient,"_call",side_effect=AssertionError("Forbidden network")),patch.object(DifyClient,"reconcile",return_value={"report":"Fictional draft"}):
                ledger=execute(j["db"],req,prod,j["folder"]/"ai-ledger.json",guard=ExecutionGuard(1),secret="x"*32,consent=True,approved_calls=1,uploaded_names=j["files"],rejected_uploads=j["rejected_uploads"])
            row=next(r for r in ledger["report_coverage"]["documents"] if r["file"]=="mislabeled.pdf")
            self.assertEqual(row["extraction_status"],"rejected before extraction")
            self.assertIn("not stored or sent to AI",row["reason_if_not_considered"])
            self.assertFalse(ledger["strict_extraction_coverage_gate"])
            revision=w.extend_revision(jid,True)
            self.assertEqual(w.get(revision["id"])["rejected_uploads"],j["rejected_uploads"])

    def test_supplemental_revision_carries_forward_and_reuses_extraction(self):
        import tempfile,sqlite3,hashlib
        from pathlib import Path
        with tempfile.TemporaryDirectory() as folder:
            w=cloud.CloudWorkspace(Path(folder))
            def finish(jid):
                w.start(jid)
                for _ in range(200):
                    state=w.status(jid)["state"]
                    if state in ("complete","failed"):break
                    time.sleep(.05)
                self.assertEqual(w.status(jid)["state"],"complete",w.status(jid).get("message"))
            old=w.new("mixed",True)
            originals={"request.txt":b"Fictional request for CN-100.","contract.txt":b"Fictional contract CN-100 approved."}
            for name,b in originals.items():w.upload(old,name,len(b),io.BytesIO(b))
            roles={"request.txt":"request","contract.txt":"production"}
            w.categorize(old,roles);finish(old)
            original=w.get(old);original["matter_context"]={"matter_id":"SYN-M1","parties":"Custodian A"};original["share_context"]=True;report=w.report(old);old_bytes=w.stored_source_bytes()
            with sqlite3.connect(original["db"]) as db:
                prior_ids=dict(db.execute("SELECT path,id FROM documents"))
            original["ai_status"]={"state":"running"}
            with self.assertRaisesRegex(ValueError,"Wait for active AI"):
                w.extend_revision(old,True)
            original["ai_status"]={"state":"complete"}
            with self.assertRaises(ValueError):w.extend_revision(old,False)
            clone=w.extend_revision(old,True)
            self.assertEqual(clone["ai_calls_made"],0);new=clone["id"]
            self.assertEqual(clone["inherited_roles"],roles);self.assertEqual(w.stored_source_bytes(),old_bytes)
            self.assertNotEqual(new,old);self.assertTrue(w.get(new)["reuse_extraction"])
            self.assertEqual(w.get(new)["matter_context"],original["matter_context"]);self.assertFalse(w.get(new)["share_context"])
            supplemental=b"Fictional invoice INV-200 references CN-100."
            w.upload(new,"invoice.txt",len(supplemental),io.BytesIO(supplemental))
            w.categorize(new,{**roles,"invoice.txt":"production"})
            finish(new)
            self.assertEqual(w.report(old),report)
            self.assertEqual(w.stored_source_bytes(),old_bytes+len(supplemental))
            with sqlite3.connect(w.get(new)["db"]) as db:
                ids=dict(db.execute("SELECT path,id FROM documents WHERE present=1"))
                self.assertEqual(len(ids),3)
                self.assertEqual(db.execute("SELECT value FROM meta WHERE key='root'").fetchone()[0],str((w.get(new)["folder"]/"records").resolve()))
            for name,value in originals.items():
                self.assertEqual(ids[name],prior_ids[name]);self.assertEqual((original["folder"]/"records"/name).read_bytes(),value)
                self.assertEqual((w.get(new)["folder"]/"records"/name).read_bytes(),value)
            self.assertEqual(w.get(new)["parent_revision"],old)
            self.assertEqual(w.get(new).get("ai_status",{}).get("state"),None)
    def _workflow(self,partial):
        host="prorec-test.invalid"
        origin="https://"+host
        with patch.object(cloud,"HOST",host),patch.object(cloud,"ORIGIN",origin),patch.object(cloud,"ai_guard",ExecutionGuard(1)),patch.dict(os.environ,{"DIFY_API_URL":"https://api.dify.ai/v1","DIFY_API_KEY":"mock-only","PROREC_OPERATOR_SECRET":"x"*32}),patch.object(DifyClient,"_call",side_effect=AssertionError("External network forbidden")),patch.object(DifyClient,"reconcile",return_value={"report":"SYNTHETIC ONLY: fictional records draft"}) as model:
            server=cloud.ThreadingHTTPServer(("127.0.0.1",0),cloud.Gateway)
            thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            def call(path,body=None,*,cookie="",token="",raw=False,extra=None):
                headers={"Host":host}
                if cookie:headers["Cookie"]=cookie
                if token:headers["X-LexAudit-Token"]=token
                if body is not None:
                    headers["Origin"]=origin
                    headers["Content-Type"]="application/octet-stream" if raw else "application/json"
                    body=body if raw else json.dumps(body).encode()
                headers.update(extra or {})
                conn=http.client.HTTPConnection("127.0.0.1",server.server_port,timeout=20)
                try:
                    conn.request("GET" if body is None else "POST",path,body,headers)
                    response=conn.getresponse()
                    return response.status,dict(response.getheaders()),response.read()
                finally:conn.close()
            try:
                # Public sample is immutable, works without workspace cookie, and does not call AI.
                before=len(cloud.sessions)
                with patch.dict(os.environ,{"RENDER_GIT_COMMIT":"a"*40}):
                    version_status,h,body=call("/version")
                    self.assertEqual(version_status,200)
                    self.assertEqual(json.loads(body)["commit"],"a"*40)
                    self.assertEqual(len(cloud.sessions),before)
                status,h,body=call("/demo/export/docx")
                self.assertEqual(status,200);self.assertTrue(body.startswith(b"PK"))
                self.assertEqual(len(cloud.sessions),before)
                self.assertFalse(model.called)
                status,h,body=call("/demo/export/pdf",extra={"Sec-Fetch-Site":"cross-site"})
                self.assertEqual(status,200);self.assertTrue(body.startswith(b"%PDF"))
                self.assertEqual(len(cloud.sessions),before)
                status,h,body=call("/demo/export/xlsx")
                self.assertEqual(status,200);self.assertTrue(body.startswith(b"PK"))
                self.assertEqual(len(cloud.sessions),before)
                status,h,body=call("/demo/export/html")
                self.assertEqual(status,200)
                self.assertIn(b"Captured 115 of 115 cited source units",body)
                self.assertEqual(len(cloud.sessions),before)
                fresh_status,fresh_headers,fresh_page=call("/guided")
                self.assertEqual(fresh_status,200)
                self.assertIn("Set-Cookie",fresh_headers)
                self.assertIn(b"Investigate your records.",fresh_page)
                status,headers,body=call("/")
                self.assertEqual(status,200)
                cookie=headers["Set-Cookie"].split(";")[0]
                token=re.search(rb'const token="([^"]+)";',body).group(1).decode()
                self.assertIn(b"ai-preparation",body)
                def post(path,obj,expected=200,**kw):
                    s,h,b=call(path,obj,cookie=cookie,token=token,**kw)
                    self.assertEqual(s,expected,b[:2000])
                    return b
                self.assertEqual(call("/ai/jobs",{},cookie=cookie)[0],403)
                self.assertEqual(call("/guided/jobs",{},cookie=cookie)[0],403)
                self.assertEqual(call("/guided/jobs",{},cookie=cookie,token=token,extra={"Origin":"https://other.invalid"})[0],403)

                self.assertEqual(call("/ai/jobs",{},cookie=cookie,token=token,extra={"Origin":"https://other.invalid"})[0],403)
                # Abandoned staging attempts must not consume the five-job quota.
                for _ in range(7):
                    abandoned=json.loads(post("/new",{"mode":"mixed","confirmed":True}))["id"]
                    abandoned_job=cloud.sessions[cookie.split("=",1)[1]]["workspace"].get(abandoned)
                    abandoned_root=abandoned_job["folder"]
                    post("/discard/"+abandoned,{})
                    self.assertFalse(abandoned_root.exists())
                jid=json.loads(post("/new",{"mode":"mixed","confirmed":True}))["id"]
                context={"job_id":jid,"confirmed":True,"fields":{"matter_id":"SYN-CONTEXT","deliveries":"An old copy, not a new delivery"},"share_context":partial}
                self.assertEqual(call("/guided/matter-context",context,cookie=cookie)[0],403)
                self.assertEqual(json.loads(post("/guided/matter-context",context))["external_calls_made"],0)
                post("/guided/matter-context",context,400)
                initial=json.loads(post("/guided/jobs",{}))
                self.assertEqual([j["id"] for j in initial],[jid]);self.assertEqual(initial[0]["state"],"uploading");self.assertFalse(initial[0]["staged_ready"])
                self.assertEqual(json.loads(post("/ai/jobs",{})),[])

                uploads=[("request.txt",b"SYNTHETIC ONLY. Fictional Alder Lantern Records Bureau. Request SYN-R-1: provide contract SYN-C-1."),("contract.txt",b"SYNTHETIC ONLY. Fictional Violet Compass Works contract SYN-C-1 for 1200 fictional dollars.")]
                if partial:
                    import fitz
                    with fitz.open() as pdf:
                        pdf.new_page().insert_text((60,72),"SYNTHETIC ONLY: accessible contract appendix with sufficient native text.")
                        pdf.new_page() # Blank scan: no usable OCR text, even when OCR is installed.
                        uploads.append(("mixed.pdf",pdf.tobytes()))
                    uploads.extend([("corrupt.pdf",b"%PDF-1.7 fictional invalid PDF"),("missing.txt",b"SYNTHETIC ONLY unindexed record")])
                for name,data in uploads:
                    s,h,b=call("/upload/"+jid,data,cookie=cookie,token=token,raw=True,extra={"X-File-Name":name})
                    self.assertEqual(s,200,b)
                post("/categories/"+jid,{name:"request" if name=="request.txt" else "production" for name,_ in uploads})
                group={"paths":["contract.txt"],"kind":"requester or independent copy","custodian":"SYN-A","request_ref":"SYN-R","date":"2026-12-01","timezone":"CT","basis":"User reported requester copy"}
                post("/guided/delivery-register",{"job_id":jid,"groups":[group],"confirmed":True})
                post("/guided/delivery-register",{"job_id":jid,"groups":[group],"confirmed":True},400)

                staged=json.loads(post("/guided/jobs",{}))[0]
                self.assertTrue(staged["staged_ready"]);self.assertEqual(staged["files"],len(uploads));self.assertFalse(model.called)

                # A busy slot leaves the exact staged job and category manifest intact.
                self.assertTrue(cloud.analysis_slot.acquire(blocking=False))
                try:
                    for _ in range(6):
                        reply=post("/start/"+jid,{},400)
                        self.assertIn(b"Another cloud analysis is running",reply)
                    job=cloud.sessions[cookie.split("=",1)[1]]["workspace"].get(jid)
                    self.assertEqual(job["state"],"uploading")
                    self.assertEqual(len(job["files"]),len(uploads))
                finally:cloud.analysis_slot.release()
                if partial:
                    # Simulate loss after inventory validation and before the extraction worker reads inputs.
                    original_run=cloud.CloudWorkspace.run
                    def run_with_missing(workspace,job_id):
                        (workspace.get(job_id)["folder"]/"records"/"missing.txt").unlink()
                        return original_run(workspace,job_id)
                    with patch.object(cloud.CloudWorkspace,"run",run_with_missing):
                        post("/start/"+jid,{})
                else:post("/start/"+jid,{})
                def wait(check,terminal):
                    end=time.monotonic()+90
                    while time.monotonic()<end:
                        result=check()
                        if result["state"] in terminal:return result
                        time.sleep(.1)
                    self.fail("Synthetic job timed out")
                def extraction():
                    s,h,b=call("/status/"+jid,cookie=cookie,token=token)
                    self.assertEqual(s,200,b)
                    return json.loads(b)
                result=wait(extraction,{"complete","failed"})
                self.assertEqual(result["state"],"failed" if partial else "complete",result)
                self.assertEqual(json.loads(post("/ai/jobs",{}))[0]["id"],jid)
                inventory=json.loads(post("/ai/inventory",{"job_id":jid}))
                self.assertEqual(len(inventory),4 if partial else 2)
                self.assertTrue(all(d["suggested_role"]==("request" if d["path"]=="request.txt" else "production") for d in inventory))
                req=[d["id"] for d in inventory if d["path"].endswith("request.txt")]
                prod=[d["id"] for d in inventory if not d["path"].endswith("request.txt")]
                args={"job_id":jid,"request_ids":req,"production_ids":prod}
                local=json.loads(post("/guided/local-review",args))
                self.assertTrue(local["local_only_review"])
                self.assertEqual(local["matter_context"]["fields"]["matter_id"],"SYN-CONTEXT")
                self.assertIn("Local evidence review",local["global_report_candidate"])
                self.assertIn("ZERO AI CALLS",local["global_status"])
                self.assertEqual(local["report_coverage"]["not_considered_files"],2 if partial else 0)
                self.assertEqual(call("/guided/local-review",args,cookie=cookie)[0],403)
                local_xlsx=post("/guided/local-review-export",args)
                self.assertTrue(local_xlsx.startswith(b"PK"))
                from openpyxl import load_workbook
                wb=load_workbook(io.BytesIO(local_xlsx),read_only=True)
                self.assertTrue(any("no model analysis" in str(row).lower() for row in wb["Read me"].values))
                wb.close()
                model.assert_not_called()
                preview=json.loads(post("/ai/preflight",args))
                self.assertEqual(preview["strict_extraction_preflight"],not partial,preview)
                self.assertTrue(preview["usable_evidence_preflight"],preview)
                self.assertEqual(preview["maximum_planned_workflow_calls"],1)
                self.assertEqual(preview["matter_context_included_in_ai_plan"],partial)
                status,other_headers,_=call("/")
                other=other_headers["Set-Cookie"].split(";")[0]
                self.assertEqual(call("/ai/inventory",args,cookie=other,token=token)[0],403)
                model.assert_not_called()
                self.assertNotIn("remaining_calls",preview)
                auth=dict(args,operator_secret="x"*32,consent=True,approved_calls=1)
                self.assertEqual(call("/ai/allowance",auth,cookie=other,token=token)[0],403)
                self.assertEqual(call("/ai/allowance",auth,cookie=cookie)[0],403)
                for invalid in (dict(auth,operator_secret="bad"),dict(auth,consent=False)):
                    denied=json.loads(post("/ai/allowance",invalid,403))
                    self.assertNotIn("remaining_calls",denied)
                    denied=json.loads(post("/ai/execute",invalid,403))
                    self.assertNotIn("remaining_calls",denied)
                result=json.loads(post("/ai/allowance",dict(auth,approved_calls=2)))
                self.assertEqual(result,{"requested_calls":2,"remaining_calls":1,"fits":False,"external_calls_made":0})
                denied=json.loads(post("/ai/execute",dict(auth,approved_calls=2),403))
                self.assertEqual(denied["code"],"allowance_exhausted")
                self.assertEqual((denied["requested_calls"],denied["remaining_calls"],denied["external_calls_made"]),(2,1,0))
                self.assertEqual(json.loads(post("/ai/status",{"job_id":jid})),{"state":"idle"})
                self.assertEqual(cloud.ai_guard.remaining,1);model.assert_not_called()
                with patch.object(cloud,"ai_guard",ExecutionGuard(0)):
                    denied=json.loads(post("/ai/execute",auth,403))
                    self.assertEqual(denied["remaining_calls"],0)
                    self.assertEqual(denied["external_calls_made"],0)
                    self.assertEqual(json.loads(post("/ai/status",{"job_id":jid})),{"state":"idle"})
                    model.assert_not_called()
                self.assertEqual(json.loads(post("/ai/allowance",auth)),{"requested_calls":1,"remaining_calls":1,"fits":True,"external_calls_made":0})
                self.assertEqual(cloud.ai_guard.remaining,1)
                post("/ai/execute",dict(args,operator_secret="bad",consent=True,approved_calls=1),403)
                self.assertEqual(json.loads(post("/ai/status",{"job_id":jid}))["state"],"idle")
                model.assert_not_called()
                post("/ai/execute",dict(args,operator_secret="x"*32,consent=True,approved_calls=1),202)
                result=wait(lambda:json.loads(post("/ai/status",{"job_id":jid})),{"complete","failed"})
                self.assertEqual(result["state"],"complete",result)
                model.assert_called_once()
                ledger=json.loads(post("/ai/result",{"job_id":jid}))
                from dify_backend import packet
                self.assertEqual(b"SYN-CONTEXT" in packet(model.call_args.args[0],request=True),partial)
                self.assertEqual(ledger["matter_context"]["fields"]["matter_id"],"SYN-CONTEXT")
                self.assertEqual(ledger["matter_context"]["included_in_authorized_ai_context"],partial)
                index=json.loads(post("/guided/matter-index",{"job_id":jid}))
                self.assertEqual(index["version"],1)
                self.assertEqual(index["deliveries"][0]["kind"],"requester or independent copy")
                self.assertEqual(ledger["delivery_register"]["receipt_lead_count"],0)
                self.assertEqual(index["context"]["matter_id"],"SYN-CONTEXT")
                self.assertTrue(all("sha256" in r for r in index["sources"]))
                self.assertNotIn(token,json.dumps(index))
                self.assertEqual(call("/guided/matter-index",{"job_id":jid},cookie=other,token=token)[0],403)
                # Fresh cookie and token, same matter explicitly confirmed. No AI
                # calls: imported baseline is historical, never an evidence upload.
                other_token=re.search(rb'const token="([^"]+)";',call("/",cookie=other)[2]).group(1).decode()
                def other_post(path,value,expected=200):
                    status,_,body=call(path,value,cookie=other,token=other_token)
                    self.assertEqual(status,expected,body[:1000])
                    return json.loads(body)
                j2=other_post("/new",{"mode":"mixed","confirmed":True})["id"]
                imp={"job_id":j2,"index":index,"same_matter":True,"public_only":True,"matter_key":index["matter_key"]}
                other_post("/guided/matter-import",dict(imp,matter_key="WRONG"),400)
                other_post("/guided/matter-import",imp)
                other_post("/guided/matter-import",imp,400)
                other_post("/guided/matter-context",{"job_id":j2,"confirmed":True,"fields":{"matter_id":"WRONG"},"share_context":False},400)
                for name,data in (uploads[0],("new-copy.txt",b"SYNTHETIC COPY from independent source")):
                    status,_,body=call("/upload/"+j2,data,cookie=other,token=other_token,raw=True,extra={"X-File-Name":name})
                    self.assertEqual(status,200,body)
                other_post("/categories/"+j2,{"request.txt":"request","new-copy.txt":"production"})
                other_post("/guided/delivery-register",{"job_id":j2,"confirmed":True,"groups":[dict(group,paths=["new-copy.txt"],kind="new custodian delivery",date="2026-12-15",basis="User-reported later delivery")]})
                other_post("/start/"+j2,{})
                def other_status():
                    status,_,body=call("/status/"+j2,cookie=other,token=other_token)
                    self.assertEqual(status,200,body)
                    return json.loads(body)
                self.assertEqual(wait(other_status,{"complete","failed"})["state"],"complete")
                inv2=other_post("/ai/inventory",{"job_id":j2})
                sel2={"job_id":j2,"request_ids":[x["id"] for x in inv2 if x["path"]=="request.txt"],"production_ids":[x["id"] for x in inv2 if x["path"]!="request.txt"]}
                prev2=other_post("/ai/preflight",sel2)
                self.assertFalse(prev2["matter_context_included_in_ai_plan"])
                self.assertEqual(prev2["portable_baseline_review"]["counts"]["Identical indexed bytes"],1)
                self.assertIn("Prior source missing",prev2["portable_baseline_review"]["counts"])
                local2=other_post("/guided/local-review",sel2)
                self.assertEqual(local2["portable_continuation"]["prior_version"],1)
                self.assertEqual(local2["delivery_register"]["receipt_lead_count"],1)
                self.assertEqual(len(local2["delivery_register"]["rows"]),2)
                next_index=other_post("/guided/matter-index",{"job_id":j2})
                self.assertEqual(next_index["matter_key"],index["matter_key"])
                self.assertEqual(next_index["version"],2)
                self.assertEqual(next_index["history"][0]["sources"],index["sources"])
                model.assert_called_once()
                other_post("/session/delete",{"confirm_delete":True})

                post("/guided/matter-context",context,400)

                source_id=next(d["id"] for d in ledger["manifest"]["documents"] if d["path"]=="contract.txt")
                viewed=json.loads(post("/ai/source",{"job_id":jid,"source_id":source_id,"locator":"line:1","quote":"SYNTHETIC ONLY"}))
                self.assertIn("SYNTHETIC ONLY",viewed["text"]);self.assertTrue(viewed["quote_matches_extracted_text"])
                self.assertEqual(call("/ai/source",{"job_id":jid,"source_id":source_id,"locator":"line:1"},cookie=cookie)[0],403)
                exported_html=post("/ai/export",{"job_id":jid,"format":"html"})
                self.assertTrue(exported_html.startswith(b"<!doctype html>"))
                self.assertIn(b"does not connect to ProRec or an AI service",exported_html)
                self.assertNotIn(token.encode(),exported_html)
                post("/ai/source",{"job_id":jid,"source_id":source_id,"locator":"line:999"},400)
                self.assertIn("SYNTHETIC ONLY",ledger["global_report_candidate"])
                if partial:
                    rows={r["file"]:r for r in ledger["report_coverage"]["documents"]}
                    self.assertEqual(ledger["report_coverage"]["not_considered_files"],2)
                    self.assertIn("page:2",rows["mixed.pdf"]["excluded_or_unprocessed_locators"])
                    self.assertEqual(rows["corrupt.pdf"]["included_unit_count"],0)
                    self.assertIn("absent from extraction index",rows["missing.txt"]["reason_if_not_considered"])
                    self.assertIn("EXTRACTION INCOMPLETE",ledger["global_status"])
                for kind,signature in [("pdf",b"%PDF"),("docx",b"PK"),("md",b"PROREC"),("xlsx",b"PK")]:
                    exported=post("/ai/export",{"job_id":jid,"format":kind})
                    self.assertTrue(exported.startswith(signature))
                    if partial:
                        if kind=="xlsx":
                            from openpyxl import load_workbook
                            workbook=load_workbook(io.BytesIO(exported),read_only=True)
                            self.assertIn("Coverage exceptions",workbook.sheetnames)
                            self.assertTrue(any("mixed.pdf" in str(row) for row in workbook["Coverage exceptions"].values))
                            continue
                        if kind=="pdf":
                            import fitz
                            with fitz.open(stream=exported,filetype="pdf") as pdf:
                                import unicodedata
                                text=unicodedata.normalize("NFKC"," ".join(p.get_text() for p in pdf))
                        elif kind=="docx":
                            from docx import Document
                            text="\n".join(p.text for p in Document(io.BytesIO(exported)).paragraphs)
                        else:text=exported.decode()
                        for expected in ("SYNTHETIC ONLY: fictional records draft","mixed.pdf","page:2","corrupt.pdf","missing.txt"):
                            self.assertIn(expected,text)
                post("/ai/execute",dict(args,operator_secret="x"*32,consent=True,approved_calls=1),409)
                self.assertEqual(cloud.ai_guard.remaining,0)
                self.assertEqual(json.loads(post("/ai/allowance",auth))["remaining_calls"],0)
                model.assert_called_once()
                # Deletion is scoped to this cookie + token, explicitly confirmed, and clears the cookie.
                session_id=cookie.split("=",1)[1]
                session_root=cloud.sessions[session_id]["workspace"].root
                self.assertTrue(session_root.exists())
                self.assertEqual(call("/session/delete",{"confirm_delete":True},cookie=other,token=token)[0],403)
                post("/session/delete",{"confirm_delete":False},400)
                post("/session/delete",[],400)
                self.assertTrue(session_root.exists())
                # A pending job/worker must not be removed.
                job=cloud.sessions[session_id]["workspace"].get(jid)
                previous=job["ai_status"]
                job["ai_status"]={"state":"running"}
                post("/session/delete",{"confirm_delete":True},409)
                job["ai_status"]=previous
                with patch.object(cloud.shutil,"rmtree",side_effect=OSError("synthetic deletion failure")):
                    post("/session/delete",{"confirm_delete":True},503)
                self.assertIn(session_id,cloud.sessions)
                self.assertTrue(session_root.exists())
                status,headers,response=call("/session/delete",{"confirm_delete":True},cookie=cookie,token=token)
                self.assertEqual(status,200,response)
                self.assertTrue(json.loads(response)["deleted"])
                self.assertIn("Max-Age=0",headers["Set-Cookie"])
                self.assertFalse(session_root.exists())
                self.assertNotIn(session_id,cloud.sessions)
                self.assertEqual(call("/ai/jobs",{},cookie=cookie,token=token)[0],403)
                self.assertEqual(call("/ai/result",{"job_id":jid},cookie=cookie,token=token)[0],403)
            finally:
                server.shutdown();server.server_close();thread.join(timeout=5)
                for session in list(cloud.sessions.values()):
                    shutil.rmtree(session["workspace"].root,ignore_errors=True)
                cloud.sessions.clear()
