"""Chromium regression of the real AI preparation script, with synthetic mocked HTTP responses."""
import json,os,unittest
from playwright.sync_api import sync_playwright,expect
from prorec_cloud import AI_PREPARATION

class BrowserUI(unittest.TestCase):
    def test_full_served_workbench_ai_controls_stay_inside_main_column(self):
        import threading,shutil
        from unittest.mock import patch
        import prorec_cloud as cloud
        server=cloud.ThreadingHTTPServer(("127.0.0.1",0),cloud.Gateway)
        host=f"127.0.0.1:{server.server_port}"
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        try:
            with patch.object(cloud,"HOST",host),patch.object(cloud,"ORIGIN","http://"+host),sync_playwright() as p:
                browser=p.chromium.launch(headless=True,executable_path=os.environ.get("PROREC_TEST_CHROMIUM"))
                page=browser.new_page(viewport={"width":1280,"height":850})
                page.goto("http://"+host+"/")
                expect(page.locator("main #ai-preparation")).to_have_count(1)
                expect(page.get_by_role("link",name="Open guided ProRec")).to_be_visible()
                position=page.locator("#ai-preparation").evaluate("(e)=>({width:e.getBoundingClientRect().width,left:e.getBoundingClientRect().left,main:e.closest('main').getBoundingClientRect().left})")
                self.assertGreater(position["width"],600)
                self.assertGreaterEqual(position["left"],position["main"])
                page.get_by_role("button",name="Refresh investigations").click()
                expect(page.locator("#ai-job option")).to_have_count(1)
                browser.close()
        finally:
            server.shutdown();server.server_close();thread.join(timeout=5)
            for session in list(cloud.sessions.values()):shutil.rmtree(session["workspace"].root,ignore_errors=True)
            cloud.sessions.clear()


        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,executable_path=os.environ.get("PROREC_TEST_CHROMIUM"))
            page=browser.new_page()
            errors=[]
            page.on("pageerror",lambda e:errors.append(str(e)))
            pending=[]
            def reply(route):
                path=route.request.url.split("test.invalid")[-1]
                if path=="/":
                    route.fulfill(content_type="text/html; charset=utf-8",body="<!doctype html>"+AI_PREPARATION.replace("__AI_TOKEN__",json.dumps("synthetic-token")))
                elif path=="/ai/jobs":
                    route.fulfill(json=[{"id":"SYN-JOB-A","files":2},{"id":"SYN-JOB-B","files":2}])
                elif path=="/ai/inventory":
                    job=route.request.post_data_json["job_id"]
                    route.fulfill(json=[{"id":job+"-R","path":"synthetic-request.txt","status":"complete","eligible_units":1,"suggested_role":"request"},{"id":job+"-P","path":"synthetic-production.txt","status":"complete","eligible_units":1,"suggested_role":"production"}])
                elif path=="/ai/preflight":
                    pending.append(route)
                else:
                    route.abort()
            page.route("https://test.invalid/**",reply)
            page.goto("https://test.invalid/")
            page.locator("#ai-refresh").click()
            expect(page.locator("#ai-job option")).to_have_count(3)
            page.locator("#ai-job").select_option("SYN-JOB-A")
            page.locator("#ai-load").click()
            roles=page.locator("#ai-docs select")
            expect(roles).to_have_count(2)
            expect(roles.nth(0)).to_have_value("request")
            expect(roles.nth(1)).to_have_value("production")
            roles.nth(0).select_option("request")
            roles.nth(1).select_option("production")
            page.locator("#ai-plan").click()
            expect(page.locator("#ai-plan")).to_be_disabled()
            page.locator("#ai-job").select_option("SYN-JOB-B")
            page.locator("#ai-load").click()
            expect(roles).to_have_count(2)
            self.assertEqual(len(pending),1)
            preview={"maximum_planned_workflow_calls":1,"strict_extraction_preflight":True,"within_batch_call_limit":True}
            pending.pop().fulfill(json=preview)
            roles.nth(0).select_option("request")
            roles.nth(1).select_option("production")
            expect(page.locator("#ai-run")).to_be_disabled()
            page.locator("#ai-plan").click()
            expect(page.locator("#ai-plan")).to_be_disabled()
            page.wait_for_timeout(100)
            self.assertEqual(len(pending),1)
            self.assertEqual(pending[0].request.post_data_json["request_ids"],["SYN-JOB-B-R"])
            pending.pop().fulfill(json=preview)
            expect(page.locator("#ai-run")).to_be_enabled()
            roles.nth(0).select_option("production")
            expect(page.locator("#ai-run")).to_be_disabled()
            self.assertEqual(errors,[])
            browser.close()

    def test_partial_report_and_citation_review(self):
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,executable_path=os.environ.get("PROREC_TEST_CHROMIUM"))
            page=browser.new_page()
            errors=[]
            page.on("pageerror",lambda e:errors.append(str(e)))
            ledger={"global_status":"BATCH-LOCAL DRAFTS ONLY - NO CONSOLIDATED FINDINGS",
                    "fallback_report":"SYNTHETIC finding: readable contract was produced.",
                    "report_coverage":{"not_considered_files":1,"partial_or_flagged_files":1,"scope_note":"Synthetic coverage only.",
                        "documents":[{"file":"scanned.pdf","status":"PARTIAL OR FLAGGED EXTRACTION","reason_if_not_considered":"",
                                      "excluded_or_unprocessed_locators":["page:7"],"review_flags":[],"batch_issues":[{"locator":"page:7","reason":"OCR failed"}],"not_in_final_selected_original_evidence":[]},
                                     {"file":"unindexed.pdf","status":"NOT CONSIDERED IN COMPLETED AI BATCHES","reason_if_not_considered":"Uploaded file absent from extraction index; pages unknown",
                                      "excluded_or_unprocessed_locators":[],"review_flags":[],"batch_issues":[],"not_in_final_selected_original_evidence":[]}]},
                    "fallback_citation_review":{"status":"REVIEW REQUIRED","count":1,"unresolved":1,"references":[{"batch":1,"source_id":"SYN-C","locator":"page:9","status":"REVIEW REQUIRED"}]}}
            def reply(route):
                path=route.request.url.split("test.invalid")[-1]
                if path=="/": route.fulfill(content_type="text/html; charset=utf-8",body="<!doctype html>"+AI_PREPARATION.replace("__AI_TOKEN__",json.dumps("synthetic-token")))
                elif path=="/ai/jobs": route.fulfill(json=[{"id":"SYN-JOB","files":3}])
                elif path=="/ai/result": route.fulfill(json=ledger)
                else: route.abort()
            page.route("https://test.invalid/**",reply)
            page.goto("https://test.invalid/")
            page.locator("#ai-refresh").click()
            expect(page.locator("#ai-job option")).to_have_count(2)
            page.locator("#ai-job").select_option("SYN-JOB")
            page.locator("#ai-view").click()
            report=page.locator("#ai-report")
            for expected in ("readable contract was produced","scanned.pdf","page:7","OCR failed","unindexed.pdf","pages unknown","Batch 1 | SYN-C · page:9 | REVIEW REQUIRED"):
                expect(report).to_contain_text(expected)
            for button in ("#ai-report-download","#ai-word","#ai-pdf"):expect(page.locator(button)).to_be_enabled()
            ledger["global_status"]="LIMITED CROSS-GROUP DRAFT - NOT GLOBAL FINDINGS"
            ledger["event_timelines"]={"scope":"Supplied dates only","underlying_events":[{"date":"2026-12-01","event":"Contract effective date","context":"Effective date 2026-12-01","source_id":"SYN-C","locator":"page:1"}],
                "records_investigation":[{"date":"2026-12-08","event":"Correspondence document date","context":"Response dated 2026-12-08","source_id":"SYN-R","locator":"line:1"}],"dates_for_review":[]}
            ledger["discovery_inventory"]={"scope":"Textual candidates only","signals":[{"kind":"blank signature field","quote":"Signature: ____","source_id":"SYN-C","locator":"page:2","qualification":"Verify original"}],"people_candidates":[]}
            ledger["temporal_obligations_screen"]={"scope":"Supplied text only","as_of":"2026-12-28","findings":[
                {"contract_identifier":"CN-100","kind":"expiration","date":"2025-12-31","status":"PAST DATE; NO IDENTIFIABLE RENEWAL",
                 "qualification":"Review both explanations.","clause":{"quote":"Contract expires on December 31, 2025","source_id":"SYN-C","locator":"page:2"},
                 "renewal_candidates":[],"followup":"Request renewal or extension and clarification."}]}
            ledger["limited_cross_group_draft"]={"report":"SYNTHETIC targeted draft\n| Request | Status |\n|---|---|\n| CN-100 | Review |", "coverage":{"selected_units":3,"total_units":5},
                "citation_review":{"status":"LOCATORS FOUND","count":1,"unresolved":0,"references":[{"source_id":"SYN-P","locator":"page:3","status":"LOCATOR FOUND"}]},
                "selection_provenance":[{"source":{"source_id":"SYN-P","locator":"page:3"},"linked_from":{"source_id":"SYN-I","locator":"page:6"},"shared_identifier":"pv-400","hops":3}],
                "group_draft_coverage":[{"group":1,"mode":"EXCERPTS ONLY","included_lines":2,"total_lines":4,"omitted_lines":2}],
                "request_identifier_coverage":[{"identifier":"cn-100","status":"CANDIDATES OMITTED","selected_units":0,"candidate_units":8},{"identifier":"cn-200","status":"CANDIDATES INCLUDED","selected_units":1,"candidate_units":1}]}
            page.locator("#ai-view").click()
            expect(report).to_contain_text("SYNTHETIC targeted draft")
            expect(report).to_contain_text("Timeline: underlying events (1)")
            expect(report).to_contain_text("Timeline: public records investigation (1)")
            expect(report).to_contain_text("blank signature field")
            expect(report.locator("table").last).to_contain_text("CN-100")
            expect(report).to_contain_text("CN-100 | expiration 2025-12-31")
            expect(report).to_contain_text("Request renewal or extension and clarification.")
            expect(report).to_contain_text("Candidate relationships in targeted synthesis (1)")
            expect(report).to_contain_text("Requested identifier coverage (1 require review of 2)")
            expect(report).to_contain_text("Group draft context coverage (excerpted)")
            expect(report).to_contain_text("Group 1 | 2 of 4 lines included; 2 omitted")
            expect(report).to_contain_text("cn-100 | CANDIDATES OMITTED | 0 of 8 exact candidate units selected")
            expect(report).to_contain_text("SYN-I · page:6 → SYN-P · page:3 | pv-400 | hop 3")
            self.assertEqual(errors,[])
            browser.close()

    def test_advanced_citation_opens_exact_source(self):
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,executable_path=os.environ.get("PROREC_TEST_CHROMIUM"))
            page=browser.new_page();errors=[];page.on("pageerror",lambda e:errors.append(str(e)))
            def reply(route):
                path=route.request.url.split("test.invalid")[-1]
                if path=="/":route.fulfill(content_type="text/html; charset=utf-8",body=AI_PREPARATION.replace("__AI_TOKEN__",json.dumps("test")))
                elif path=="/ai/jobs":route.fulfill(json=[{"id":"SYN-JOB","files":1}])
                elif path=="/ai/result":route.fulfill(json={"global_status":"Review","global_report_candidate":"Exact quoted source. [Source: SYN-A | Locator: line:2]","manifest":{"documents":[{"id":"SYN-A","path":"fictional.txt"}]}})
                elif path=="/ai/source":
                    self.assertEqual(route.request.post_data_json["source_id"],"SYN-A")
                    self.assertEqual(route.request.post_data_json["locator"],"line:2")
                    route.fulfill(json={"kind":"extracted_unit","text":"Exact quoted source.","quote_matches_extracted_text":True})
                else:route.abort()
            page.route("https://test.invalid/**",reply);page.goto("https://test.invalid/")
            page.locator("#ai-refresh").click();page.locator("#ai-job").select_option("SYN-JOB");page.locator("#ai-view").click()
            page.get_by_role("button",name="fictional.txt · line:2",exact=True).click()
            expect(page.locator("#prorec-source-dialog pre")).to_have_text("Exact quoted source.")
            self.assertEqual(errors,[]);browser.close()

    def test_session_cleanup_requires_explicit_confirmation(self):
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,executable_path=os.environ.get("PROREC_TEST_CHROMIUM"))
            page=browser.new_page()
            deleted=[]
            def reply(route):
                path=route.request.url.split("test.invalid")[-1]
                if path=="/":route.fulfill(content_type="text/html; charset=utf-8",body="<!doctype html>"+AI_PREPARATION.replace("__AI_TOKEN__",json.dumps("synthetic-token")))
                elif path=="/session/delete":
                    deleted.append(route.request.post_data_json)
                    route.fulfill(json={"deleted":True,"scope":"Local only"})
                else:route.abort()
            page.route("https://test.invalid/**",reply)
            page.goto("https://test.invalid/")
            page.once("dialog",lambda dialog:dialog.dismiss())
            page.locator("#session-delete").click()
            self.assertEqual(deleted,[])
            page.once("dialog",lambda dialog:dialog.accept())
            with page.expect_response("https://test.invalid/session/delete"):
                page.locator("#session-delete").click()
            self.assertEqual(deleted,[{"confirm_delete":True}])
            browser.close()

    def test_busy_cloud_keeps_staged_uploads_for_retry(self):
        from prorec_cloud import cloud_ui,prorec
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,executable_path=os.environ.get("PROREC_TEST_CHROMIUM"))
            page=browser.new_page()
            counts={"new":0,"upload":0,"start":0,"discard":0,"categories":0}
            page.on("pageerror",lambda e:self.fail(str(e)))
            def reply(route):
                path=route.request.url.split("test.invalid")[-1]
                if path=="/":
                    html=cloud_ui(prorec.base.upload_page("synthetic-token"))
                    extra=AI_PREPARATION.replace("__AI_TOKEN__",json.dumps("synthetic-token"))
                    html=html.replace("</body>",extra+"</body>") if "</body>" in html else html+extra
                    route.fulfill(content_type="text/html; charset=utf-8",body=html)
                elif path=="/new":counts["new"]+=1;route.fulfill(json={"id":"SYN-JOB"})
                elif path.startswith("/upload/"):counts["upload"]+=1;route.fulfill(json={"ok":True})
                elif path.startswith("/categories/"):counts["categories"]+=1;route.fulfill(json={"ok":True})
                elif path.startswith("/start/"):
                    counts["start"]+=1
                    if counts["start"]==1:route.fulfill(status=400,json={"error":"Another cloud analysis is running. Please retry shortly."})
                    else:route.fulfill(json={"ok":True})
                elif path.startswith("/status/"):route.fulfill(json={"state":"complete","message":"Complete","folder":"synthetic","summary":{}})
                elif path.startswith("/report/"):route.fulfill(content_type="text/plain",body="Synthetic report")
                elif path.startswith("/discard/"):counts["discard"]+=1;route.fulfill(json={"ok":True})
                else:route.abort()
            page.route("https://test.invalid/**",reply)
            page.goto("https://test.invalid/")
            page.locator('input[name="route"][value="mixed"]').check()
            page.locator("#requestFiles").set_input_files({"name":"request.txt","mimeType":"text/plain","buffer":b"fictional request"})
            page.locator("#files").set_input_files({"name":"production.txt","mimeType":"text/plain","buffer":b"fictional record"})
            page.locator("#confirm").check()
            page.locator("#start").click()
            expect(page.locator("#start")).to_have_text("Retry analysis")
            expect(page.locator("#error")).to_contain_text("no re-upload is needed")
            expect(page.locator("#files")).to_be_disabled()
            expect(page.locator("#ai-secret")).to_be_enabled()
            expect(page.locator("#ai-consent")).to_be_enabled()
            self.assertEqual(counts,{"new":1,"upload":2,"start":1,"discard":0,"categories":1})
            page.locator("#start").click()
            expect(page.locator("#preview")).to_contain_text("Synthetic report")
            expect(page.locator("#ai-secret")).to_be_enabled()
            page.locator("#ai-secret").fill("synthetic-only-operator-token")
            expect(page.locator("#ai-secret")).to_have_value("synthetic-only-operator-token")
            expect(page.locator("#ai-consent")).to_be_enabled()
            self.assertEqual(counts,{"new":1,"upload":2,"start":2,"discard":0,"categories":1})
            browser.close()

    def test_portable_verification_html_source_click_works_offline(self):
        import tempfile,ingest
        from pathlib import Path
        from portable_report import create_html
        from dify_backend import Evidence
        from request_item_review import numbered_request_review
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);r=root/"records";r.mkdir();(r/"fictional.txt").write_text("Fictional amount is $18,000.")
            (r/"request.txt").write_text("1. Provide fictional invoice.")
            with ingest.connect(root/"index.sqlite") as db:
                ingest.ingest(db,r,False,"eng")
                sid=db.execute("SELECT id FROM documents WHERE path='fictional.txt'").fetchone()[0]
                rid=db.execute("SELECT id FROM documents WHERE path='request.txt'").fetchone()[0]
            draft=f"## Executive Summary\n[Source: {sid} \\| Locator: line:1]"
            req=numbered_request_review([Evidence(rid,"line:1","1. Provide fictional invoice.")],draft)
            html=create_html({"global_report_candidate":draft,"manifest":{"documents":[{"id":sid,"path":"fictional.txt","status":"complete","role":"production"},{"id":rid,"path":"request.txt","status":"complete","role":"request"}]},"request_item_review":req},root/"index.sqlite",r).decode()
            with sync_playwright() as p:
                browser=p.chromium.launch(headless=True,executable_path=os.environ.get("PROREC_TEST_CHROMIUM"))
                page=browser.new_page();calls=[];errors=[]
                page.on("request",lambda req:calls.append(req.url));page.on("pageerror",lambda e:errors.append(str(e)))
                page.set_content(html)
                page.get_by_role("button",name="fictional.txt · line:1").click()
                expect(page.locator("#prorec-source-dialog pre")).to_have_text("Fictional amount is $18,000.")
                page.get_by_label("Exact text to highlight").fill("$18,000")
                page.get_by_role("button",name="Highlight exact text").click()
                expect(page.locator("#prorec-source-dialog mark")).to_have_text("$18,000")
                page.get_by_role("button",name="Close source").click()
                expect(page.locator(".request-source-checklist")).to_contain_text("No unique row cites")
                page.get_by_role("button",name="Inspect original request · line:1",exact=True).click()
                expect(page.locator("#prorec-source-dialog pre")).to_contain_text("1. Provide fictional invoice.")
                expect(page.locator("#prorec-source-dialog mark")).to_have_text("Provide fictional invoice.")
                self.assertEqual(calls,[]);self.assertEqual(errors,[])
                browser.close()

    def test_public_static_demo(self):
        from guided_ui import static_demo_html
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,executable_path=os.environ.get("PROREC_TEST_CHROMIUM"))
            page=browser.new_page();errors=[];page.on("pageerror",lambda e:errors.append(str(e)))
            page.set_content(static_demo_html())
            expect(page.locator("#demo-report")).to_contain_text("$19,800")
            expect(page.locator("#demo-metrics")).to_contain_text("242")
            expect(page.locator("#demo-insights")).to_contain_text("$300")
            expect(page.locator("#demo-insights")).to_contain_text("Nov 17")
            page.get_by_role("button",name="Inspect 14_payment_register.csv · row:4",exact=True).click()
            expect(page.locator("#prorec-source-dialog pre")).to_contain_text("Reversal of PV-411")
            expect(page.locator("#prorec-source-dialog mark")).to_have_text("Reversal of PV-411")
            page.get_by_role("button",name="Close source").click()
            expect(page.locator("#demo-gaps")).to_contain_text("Incomplete requested records")
            page.locator(".request-source-checklist summary").click()
            expect(page.locator(".request-source-checklist .record-node")).to_have_count(14)
            page.get_by_role("button",name="Inspect original request · line:2",exact=True).first.click()
            expect(page.locator("#prorec-source-dialog mark")).to_contain_text("Executed waterfront maintenance contract")
            page.get_by_role("button",name="Close source").click()

            expect(page.locator("#demo-sources details")).to_have_count(26)
            expect(page.get_by_role("link",name="Save clickable report")).to_have_attribute("href","demo/ProRec_Illustrative_Verification.html")
            expect(page.locator("#demo-details .relationship").first).to_be_visible()
            page.get_by_role("button",name="02_maintenance_contract.txt · line:3",exact=True).first.click()
            expect(page.locator("#prorec-source-dialog")).to_be_visible()
            expect(page.locator("#prorec-source-dialog pre")).to_contain_text("Maximum compensation: $18,000.")
            page.get_by_label("Exact text to highlight").fill("Maximum compensation: $18,000.")
            page.get_by_role("button",name="Highlight exact text").click()
            expect(page.locator("#prorec-source-dialog mark")).to_have_text("Maximum compensation: $18,000.")
            page.get_by_label("Exact text to highlight").fill("fictional nonmatching phrase")
            page.get_by_role("button",name="Highlight exact text").click()
            expect(page.locator("#prorec-source-dialog mark")).to_have_count(0)
            page.get_by_role("button",name="Close source").click()
            self.assertEqual(errors,[])
            browser.close()

    def test_guided_real_mixed_upload_and_mock_analysis(self):
        """Real browser, gateway, OCR and upload; only the external model is mocked."""
        import shutil,tempfile,threading
        from pathlib import Path
        from unittest.mock import patch
        import prorec_cloud as cloud
        from dify_backend import DifyClient
        from execution_guard import ExecutionGuard
        from benchmark_mixed_investigation import create_fixture
        server=cloud.ThreadingHTTPServer(("127.0.0.1",0),cloud.Gateway)
        host=f"127.0.0.1:{server.server_port}";origin="http://"+host
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        def synthetic_result(client,requests,production):
            scanned=next(e for e in production if "AL-D-061" in e.text)
            return {"report":"## Fictional test draft\nDelivery record identified. [Source: "+scanned.source_id+" | Locator: "+scanned.locator+"]"}
        try:
            with tempfile.TemporaryDirectory() as td,patch.object(cloud,"HOST",host),patch.object(cloud,"ORIGIN",origin),patch.object(cloud,"ai_guard",ExecutionGuard(1)),patch.dict(os.environ,{"DIFY_API_URL":"https://api.dify.ai/v1","DIFY_API_KEY":"mock-only","PROREC_OPERATOR_SECRET":"x"*32}),patch.object(DifyClient,"_call",side_effect=AssertionError("External network forbidden")),patch.object(DifyClient,"reconcile",autospec=True,side_effect=synthetic_result) as model,sync_playwright() as p:
                records=create_fixture(Path(td))
                browser=p.chromium.launch(headless=True,executable_path=os.environ.get("PROREC_TEST_CHROMIUM"))
                context=browser.new_context();page=context.new_page();errors=[];page.on("pageerror",lambda e:errors.append(str(e)))
                page.goto(origin+"/guided")
                page.locator("#request-files").set_input_files(str(records/"01-request.txt"))
                mislabeled=Path(td)/"23-wrong-format.pdf";mislabeled.write_bytes(b"Not actually a PDF")
                page.locator("#production-files").set_input_files([str(f) for f in sorted(records.iterdir()) if f.name!="01-request.txt"]+[str(mislabeled)])
                page.locator("#delivery-input summary").click()
                page.locator("#delivery-add").click()
                page.locator("#delivery-groups select[data-field=paths]").select_option("20-scan.pdf")
                page.locator("#delivery-groups select[data-field=kind]").select_option("requester or independent copy")
                page.locator("#delivery-groups input[data-field=custodian]").fill("SYN-A")
                page.locator("#delivery-groups textarea[data-field=basis]").fill("Requester copy; no custodian delivery verified")
                page.locator("#matter-details summary").click()
                page.locator("#matter-matter_id").fill("SYN-MATTER-UI")
                page.locator("#matter-deliveries").fill("Previously delivered copy, no new receipt")
                page.locator("#matter-share").check()
                page.locator("#public-only").check()
                page.locator("#start").click()
                expect(page.locator("#start")).to_have_text("Continue without 1 rejected file",timeout=60000)
                expect(page.locator("#upload-status")).to_contain_text("23-wrong-format.pdf")
                self.assertFalse(model.called)
                # Close the original tab before acknowledging excluded upload.
                # A new tab in the same cookie session enumerates the staged run.
                second=page.context.new_page();second.on("pageerror",lambda e:errors.append(str(e)))
                page.close();page=second;page.goto(origin+"/guided")
                page.locator("#resume-load").click()
                expect(page.locator("#resume-jobs option")).to_have_count(1)
                expect(page.locator("#resume-jobs option")).to_contain_text("Uploads ready for extraction")
                page.locator("#resume-use").click()
                expect(page.locator("#start")).to_have_text("Continue without 1 rejected file")
                expect(page.locator("#upload-status")).to_contain_text("23-wrong-format.pdf")
                self.assertFalse(model.called)
                page.locator("#start").click()
                expect(page.locator("#plan-summary")).to_contain_text("Ready for AI: up to 1 workflow call",timeout=90000)
                expect(page.locator("#plan-summary")).to_contain_text("23-wrong-format.pdf")
                expect(page.locator("#matter-plan-preview")).to_contain_text("SYN-MATTER-UI")
                expect(page.locator("#matter-plan-scope")).to_contain_text("only with authorized AI processing")
                expect(page.locator("#role-review select")).to_have_count(22)
                expect(page.locator("#role-review")).to_contain_text("22-unreadable.pdf")
                self.assertFalse(model.called)
                expect(page.locator("#run")).to_be_disabled()
                page.locator("#secret").fill("x"*32);page.locator("#consent").check()
                expect(page.locator("#run")).to_be_enabled()
                page.once("dialog",lambda dialog:dialog.accept())
                page.locator("#run").click()
                expect(page.locator("#report")).to_contain_text("Delivery record identified",timeout=90000)
                expect(page.locator("#report-card")).to_contain_text("22-unreadable.pdf")
                expect(page.locator("#report-card")).to_contain_text("23-wrong-format.pdf")
                page.locator("#report").get_by_role("button",name="20-scan.pdf · page:1",exact=True).first.click()
                expect(page.locator("#prorec-source-dialog .source-image")).to_be_visible(timeout=15000)
                from dify_backend import packet
                self.assertIn(b"SYN-MATTER-UI",packet(model.call_args.args[1],request=True))
                page.locator("#prorec-source-dialog").get_by_role("button",name="Close source").click()
                with page.expect_download() as info:page.locator("#save-index").click()
                index_path=Path(td)/"saved-index.json";info.value.save_as(index_path)
                import json
                saved=json.loads(index_path.read_text())
                self.assertEqual(saved["deliveries"][0]["kind"],"requester or independent copy")
                self.assertNotIn(b"Requester copy; no custodian delivery verified",packet(model.call_args.args[1],request=True))
                fresh=browser.new_context();resumed=fresh.new_page();resumed.on("pageerror",lambda e:errors.append(str(e)))
                resumed.goto(origin+"/guided")
                resumed.locator("#continuation-input summary").click()
                resumed.locator("#matter-index-file").set_input_files(str(index_path))
                expect(resumed.locator("#matter-index-summary")).to_contain_text(saved["matter_key"])
                resumed.locator("#matter-index-key").fill(saved["matter_key"])
                resumed.locator("#request-files").set_input_files(str(records/"01-request.txt"))
                addition=Path(td)/"new-copy.txt";addition.write_text("Fictional previous delivery copy, source unverified")
                resumed.locator("#production-files").set_input_files(str(addition))
                resumed.locator("#public-only").check()
                resumed.locator("#start").click()
                expect(resumed.locator("#continuation-plan-summary")).to_contain_text("Identical indexed bytes",timeout=90000)
                expect(resumed.locator("#continuation-plan-summary")).to_contain_text("Prior source missing")
                expect(resumed.locator("#matter-plan-scope")).to_contain_text("will not be sent to AI")
                resumed.locator("#local-review-open").click()
                expect(resumed.locator("#local-details")).to_contain_text("Saved matter continuation",timeout=30000)
                fresh.close()
                self.assertEqual(model.call_count,1);self.assertEqual(errors,[])
                browser.close()
        finally:
            server.shutdown();server.server_close();thread.join(timeout=5)
            for session in list(cloud.sessions.values()):shutil.rmtree(session["workspace"].root,ignore_errors=True)
            cloud.sessions.clear()

    def test_reopened_browser_resumes_active_extraction_and_ai_without_new_calls(self):
        from guided_ui import guided_html
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,executable_path=os.environ.get("PROREC_TEST_CHROMIUM"))
            page=browser.new_page();calls=[];phase={"state":"ingesting"}
            def reply(route):
                path=route.request.url.split("test.invalid")[-1];calls.append(path)
                if path=="/guided":route.fulfill(content_type="text/html",body=guided_html("test"))
                elif path=="/guided/jobs":route.fulfill(json=[{"id":"SYN-RESUME","files":2,"state":"ingesting","ai_state":"idle"}])
                elif path=="/status/SYN-RESUME":route.fulfill(json={"state":phase["state"],"files":["r.txt","p.pdf"],"progress":{"files_finished":1,"stored_units":4}})
                elif path=="/ai/status":route.fulfill(json={"state":"running","stage":"batch analysis","completed_batches":1,"total_batches":3})
                else:route.abort()
            page.route("https://test.invalid/**",reply);page.goto("https://test.invalid/guided");page.locator("#resume-load").click()
            expect(page.locator("#resume-jobs option")).to_contain_text("Extracting records")
            page.locator("#resume-use").click();expect(page.locator("#review-summary")).to_contain_text("1 of 2 files processed")
            self.assertNotIn("/ai/execute",calls);self.assertNotIn("/new",calls)
            phase["state"]="complete"
            # New tab/reload auto-resumes the saved ID; status says AI is already active.
            page.reload();expect(page.locator("#analysis-status")).to_contain_text("Reviewing the provided records")
            expect(page.locator("#progress")).to_have_attribute("max","3")
            self.assertNotIn("/ai/execute",calls);self.assertNotIn("/new",calls)
            browser.close()

    def test_guided_shows_real_extraction_counts(self):
        from guided_ui import guided_html
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,executable_path=os.environ.get("PROREC_TEST_CHROMIUM"))
            page=browser.new_page()
            def reply(route):
                path=route.request.url.split("test.invalid")[-1]
                if path=="/guided":route.fulfill(content_type="text/html",body=guided_html("test"))
                elif path=="/new":route.fulfill(json={"id":"SYN-PROGRESS"})
                elif path.startswith(("/upload/","/categories/","/start/")):route.fulfill(json={"ok":True})
                elif path.startswith("/status/"):route.fulfill(json={"state":"ingesting","files":["request.txt","production.pdf"],"progress":{"files_finished":1,"stored_units":18,"reused_image_text_units":12,"current_file":"production.pdf"}})
                else:route.abort()
            page.route("https://test.invalid/**",reply);page.goto("https://test.invalid/guided")
            page.locator("#request-files").set_input_files({"name":"request.txt","mimeType":"text/plain","buffer":b"fictional request"})
            page.locator("#production-files").set_input_files({"name":"production.pdf","mimeType":"application/pdf","buffer":b"fictional record"})
            page.locator("#public-only").check();page.locator("#start").click()
            expect(page.locator("#review-summary")).to_contain_text("1 of 2 files processed")
            expect(page.locator("#review-summary")).to_contain_text("12 image-page text units reused")
            expect(page.locator("#review-summary")).to_contain_text("Currently processing: production.pdf")
            expect(page.locator("#progress")).to_have_attribute("value","1")
            expect(page.locator("#progress")).to_have_attribute("max","2")
            browser.close()

    def test_guided_clicks_wrapped_paragraph_citation_range(self):
        from source_ui import SOURCE_UI_JS
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,executable_path=os.environ.get("PROREC_TEST_CHROMIUM"))
            page=browser.new_page();seen=[]
            sid="DOC-aaaaaaaaaaaaaaaaaaaaaaaa"
            page.set_content("<div id='target'></div><script>"+SOURCE_UI_JS+"</script>")
            page.evaluate("""(sid)=>{window.seen=[];const names={[sid]:"Fictional contract.docx"};const s=sourceHelper(names,async(id,loc)=>{seen.push(loc);return {kind:"extracted_unit",text:"Fictional excerpt",highlight_status:"Source available"}});s.append(document.getElementById("target"),"**"+sid+"**, paragraphs 1–2 and 4.");}""",sid)
            page.locator("#target .source-link").click()
            expect(page.locator("#prorec-source-dialog h3")).to_contain_text("paragraph:1")
            page.get_by_role("button",name="Next citation").click();expect(page.locator("#prorec-source-dialog h3")).to_contain_text("paragraph:2")
            page.get_by_role("button",name="Next citation").click();expect(page.locator("#prorec-source-dialog h3")).to_contain_text("paragraph:4")
            self.assertEqual(page.evaluate("seen"),["paragraph:1","paragraph:2","paragraph:4"])
            browser.close()

    def test_guided_local_review_and_workbook_without_ai_key(self):
        from guided_ui import guided_html
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,executable_path=os.environ.get("PROREC_TEST_CHROMIUM"))
            page=browser.new_page(accept_downloads=True);calls=[]
            def reply(route):
                path=route.request.url.split("test.invalid")[-1];calls.append(path)
                if path=="/guided":route.fulfill(content_type="text/html",body=guided_html("test"))
                elif path=="/new":route.fulfill(json={"id":"SYN-LOCAL"})
                elif path.startswith(("/upload/","/categories/","/start/")):route.fulfill(json={"ok":True})
                elif path.startswith("/status/"):route.fulfill(json={"state":"complete","message":"Extraction complete"})
                elif path=="/ai/inventory":route.fulfill(json=[{"id":"SYN-R","path":"request.txt","status":"complete","suggested_role":"request"},{"id":"SYN-P","path":"production.txt","status":"review","suggested_role":"production"}])
                elif path=="/ai/preflight":route.fulfill(json={"usable_evidence_preflight":True,"strict_extraction_preflight":False,"within_batch_call_limit":True,"maximum_planned_workflow_calls":1,"batch_workflow_calls":1,"workflow_configured":False})
                elif path=="/guided/local-review":route.fulfill(json={"local_only_review":True,"global_report_candidate":"## Local evidence review — no AI\nCandidate [Source: SYN-P | Locator: line:1]","manifest":{"documents":[{"id":"SYN-P","path":"production.txt"}]},"report_coverage":{"scope_note":"No AI call"},"request_item_review":{"candidate_count":1}})
                elif path=="/guided/local-review-export":route.fulfill(content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",body=b"PK synthetic")
                elif path=="/ai/source":route.fulfill(json={"kind":"extracted_unit","text":"Fictional original record","highlight_status":"Source available"})
                else:route.abort()
            page.route("https://test.invalid/**",reply);page.goto("https://test.invalid/guided")
            page.locator("#request-files").set_input_files({"name":"request.txt","mimeType":"text/plain","buffer":b"request"})
            page.locator("#production-files").set_input_files({"name":"production.txt","mimeType":"text/plain","buffer":b"production"})
            page.locator("#public-only").check();page.locator("#start").click()
            expect(page.locator("#plan-summary")).to_contain_text("Live AI is not configured")
            expect(page.locator("#run")).to_be_disabled()
            page.locator("#local-review-open").click();expect(page.locator("#local-report")).to_contain_text("Local evidence review — no AI")
            page.locator("#local-report .source-link").click();expect(page.locator("#prorec-source-dialog pre")).to_contain_text("Fictional original record")
            page.get_by_role("button",name="Close source").click()
            with page.expect_download():page.locator("#local-xlsx").click()
            self.assertNotIn("/ai/execute",calls)
            browser.close()

    def test_guided_all_batch_option_without_synthesis_credential(self):
        from guided_ui import guided_html
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,executable_path=os.environ.get("PROREC_TEST_CHROMIUM"))
            page=browser.new_page();runs=[]
            def reply(route):
                path=route.request.url.split("test.invalid")[-1]
                if path=="/guided":route.fulfill(content_type="text/html",body=guided_html("test"))
                elif path=="/new":route.fulfill(json={"id":"SYN-BATCH-ONLY"})
                elif path.startswith(("/upload/","/categories/","/start/")):route.fulfill(json={"ok":True})
                elif path.startswith("/status/"):route.fulfill(json={"state":"complete","message":"Extraction complete"})
                elif path=="/ai/inventory":route.fulfill(json=[{"id":"SYN-R","path":"request.txt","status":"complete","suggested_role":"request"},{"id":"SYN-P","path":"production.txt","status":"review","suggested_role":"production"}])
                elif path=="/ai/preflight":route.fulfill(json={"usable_evidence_preflight":True,"strict_extraction_preflight":False,"within_batch_call_limit":True,"maximum_planned_workflow_calls":7,"batch_workflow_calls":3,"batch_only_workflow_calls":3,"workflow_configured":True,"synthesis_configured":False,"focused_review":{"selected_units":36,"total_units":466,"selected_files":1,"total_production_files":1}})
                elif path=="/ai/execute":runs.append(route.request.post_data_json);route.fulfill(status=202,json={"state":"running"})
                elif path=="/ai/status":route.fulfill(json={"state":"failed"})
                else:route.abort()
            page.route("https://test.invalid/**",reply);page.goto("https://test.invalid/guided")
            page.locator("#request-files").set_input_files({"name":"request.txt","mimeType":"text/plain","buffer":b"request"})
            page.locator("#production-files").set_input_files({"name":"production.txt","mimeType":"text/plain","buffer":b"production"})
            page.locator("#public-only").check();page.locator("#start").click()
            expect(page.locator("#plan-summary")).to_contain_text("Ready for all-batch AI reading: 3 workflow calls")
            expect(page.locator("#run")).to_be_disabled();expect(page.locator("#focus-option")).to_be_visible()
            page.locator("#secret").fill("fixture-code");page.locator("#consent").check()
            page.once("dialog",lambda d:d.accept())
            with page.expect_response(lambda res:res.url.endswith("/ai/execute")):page.locator("#run").click()
            self.assertEqual(runs[0]["mode"],"batch_only");self.assertEqual(runs[0]["approved_calls"],3)
            browser.close()

    def test_guided_allowance_check_and_known_rejection_preserve_records(self):
        from guided_ui import guided_html
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,executable_path=os.environ.get("PROREC_TEST_CHROMIUM"))
            page=browser.new_page();calls=[];runs=[];checks=[]
            def reply(route):
                path=route.request.url.split("test.invalid")[-1];calls.append(path)
                if path=="/guided":route.fulfill(content_type="text/html",body=guided_html("test"))
                elif path=="/new":route.fulfill(json={"id":"SYN-ALLOWANCE"})
                elif path.startswith(("/upload/","/categories/","/start/")):route.fulfill(json={"ok":True})
                elif path.startswith("/status/"):route.fulfill(json={"state":"complete","message":"Extraction complete"})
                elif path=="/ai/inventory":route.fulfill(json=[{"id":"SYN-R","path":"request.txt","status":"complete","suggested_role":"request"},{"id":"SYN-P","path":"production.txt","status":"review","suggested_role":"production"}])
                elif path=="/ai/preflight":route.fulfill(json={"usable_evidence_preflight":True,"strict_extraction_preflight":False,"within_batch_call_limit":True,"maximum_planned_workflow_calls":7,"batch_workflow_calls":3,"batch_only_workflow_calls":3,"workflow_configured":True,"synthesis_configured":False,"focused_review":{"selected_units":36,"total_units":466,"selected_files":1,"total_production_files":1}})
                elif path=="/ai/allowance":
                    req=route.request.post_data_json;checks.append(req)
                    n=req["approved_calls"];route.fulfill(json={"requested_calls":n,"remaining_calls":1,"fits":n==1,"external_calls_made":0})
                elif path=="/ai/execute":
                    req=route.request.post_data_json;runs.append(req)
                    route.fulfill(status=403,json={"error":"Insufficient allowance","code":"allowance_exhausted","requested_calls":req["approved_calls"],"remaining_calls":0,"external_calls_made":0})
                else:route.abort()
            page.route("https://test.invalid/**",reply);page.goto("https://test.invalid/guided")
            page.locator("#request-files").set_input_files({"name":"request.txt","mimeType":"text/plain","buffer":b"request"})
            page.locator("#production-files").set_input_files({"name":"production.txt","mimeType":"text/plain","buffer":b"production"})
            page.locator("#public-only").check();page.locator("#start").click()
            expect(page.locator("#plan-summary")).to_contain_text("3 workflow calls")
            expect(page.locator("#allowance-check")).to_be_disabled()
            page.locator("#secret").fill("fixture-code");page.locator("#consent").check()
            expect(page.locator("#allowance-check")).to_be_enabled()
            page.locator("#allowance-check").click()
            expect(page.locator("#allowance-status")).to_contain_text("1 remaining")
            expect(page.locator("#allowance-status")).to_contain_text("limited one-call focused")
            expect(page.locator("#run")).to_be_disabled();self.assertEqual(runs,[])
            self.assertEqual(checks[0]["approved_calls"],3);self.assertTrue(checks[0]["consent"])
            page.locator("#focus-option").click();expect(page.locator("#plan-summary")).to_contain_text("1 workflow call")
            page.locator("#allowance-check").click()
            expect(page.locator("#allowance-status")).to_contain_text("fits")
            expect(page.locator("#run")).to_be_enabled()
            page.once("dialog",lambda d:d.accept())
            page.locator("#run").click()
            expect(page.locator("#allowance-status")).to_contain_text("0 remaining")
            expect(page.locator("#allowance-status")).to_contain_text("No live AI calls remain")
            expect(page.locator("#analysis-status")).to_contain_text("did not start")
            expect(page.locator("#plan-summary")).to_contain_text("1 workflow call")
            expect(page.locator("#local-review-open")).to_be_visible()
            expect(page.locator("#check-status")).to_be_hidden()
            expect(page.locator("#run")).to_be_disabled()
            self.assertEqual(len(runs),1);self.assertEqual(runs[0]["mode"],"focused")
            self.assertNotIn("/ai/status",calls);self.assertEqual(calls.count("/new"),1)
            browser.close()

    def test_guided_large_production_offers_explicit_focused_initial_review(self):
        from guided_ui import guided_html
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,executable_path=os.environ.get("PROREC_TEST_CHROMIUM"))
            page=browser.new_page();runs=[]
            def reply(route):
                path=route.request.url.split("test.invalid")[-1]
                if path=="/guided":route.fulfill(content_type="text/html",body=guided_html("test"))
                elif path=="/new":route.fulfill(json={"id":"SYN-LARGE"})
                elif path.startswith("/upload/") or path.startswith("/categories/") or path.startswith("/start/"):route.fulfill(json={"ok":True})
                elif path.startswith("/status/"):route.fulfill(json={"state":"complete","message":"Extraction complete"})
                elif path=="/ai/inventory":route.fulfill(json=[{"id":"SYN-R","path":"request.txt","status":"complete","suggested_role":"request"},{"id":"SYN-P","path":"production.txt","status":"review","suggested_role":"production"}])
                elif path=="/ai/preflight":route.fulfill(json={"usable_evidence_preflight":True,"strict_extraction_preflight":False,"within_batch_call_limit":False,"batch_workflow_calls":34,"maximum_planned_workflow_calls":69,"focused_review":{"selected_units":10,"total_units":150,"selected_files":2,"total_production_files":22,"approved_calls":1}})
                elif path=="/ai/execute":runs.append(route.request.post_data_json);route.fulfill(status=202,json={"state":"running"})
                elif path=="/ai/status":route.fulfill(json={"state":"failed"})
                else:route.abort()
            page.route("https://test.invalid/**",reply);page.goto("https://test.invalid/guided")
            page.locator("#request-files").set_input_files({"name":"request.txt","mimeType":"text/plain","buffer":b"request"})
            page.locator("#production-files").set_input_files({"name":"production.txt","mimeType":"text/plain","buffer":b"production"})
            page.locator("#public-only").check();page.locator("#start").click()
            expect(page.locator("#upload-status")).to_contain_text("Extraction complete")
            expect(page.locator("#plan-summary")).to_contain_text("34 production batches")
            expect(page.locator("#focus-summary")).to_contain_text("10 of 150 evidence units")
            self.assertEqual(runs,[])
            page.locator("#focus-option").click()
            expect(page.locator("#plan-summary")).to_contain_text("1 workflow call")
            expect(page.locator("#run")).to_be_disabled()
            page.locator("#secret").fill("fixture-code");page.locator("#consent").check()
            expect(page.locator("#run")).to_be_enabled()
            page.once("dialog",lambda dialog:dialog.accept())
            with page.expect_response(lambda res:res.url.endswith("/ai/execute")):page.locator("#run").click()
            self.assertEqual(runs[0]["mode"],"focused");self.assertEqual(runs[0]["approved_calls"],1)
            browser.close()

    def test_guided_workflow_demo_then_authorized_run(self):
        from guided_ui import guided_html
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,executable_path=os.environ.get("PROREC_TEST_CHROMIUM"))
            page=browser.new_page()
            calls=[];executions=[];errors=[];category_payloads=[]
            page.on("pageerror",lambda e:errors.append(str(e)))
            def reply(route):
                path=route.request.url.split("test.invalid")[-1];calls.append(path)
                if path=="/guided":route.fulfill(content_type="text/html; charset=utf-8",body=guided_html("synthetic-token"))
                elif path=="/new":route.fulfill(json={"id":"SYN-GUIDED"})
                elif path.startswith("/upload/"):route.fulfill(json={"ok":True})
                elif path=="/ai/extend":route.fulfill(json={"id":"SYN-GUIDED-REV","parent_id":"SYN-GUIDED","inherited_roles":{"request.txt":"request","production.txt":"production"},"carried_files":2})
                elif path.startswith("/categories/"):category_payloads.append(route.request.post_data_json);route.fulfill(json={"ok":True})
                elif path.startswith("/start/"):route.fulfill(json={"ok":True})
                elif path.startswith("/status/"):route.fulfill(json={"state":"complete","message":"Synthetic extraction complete"})
                elif path=="/ai/inventory":route.fulfill(json=[
                    {"id":"SYN-R","path":"request.txt","status":"complete","suggested_role":"request"},
                    {"id":"SYN-P","path":"production.txt","status":"complete","suggested_role":"production"}])
                elif path=="/ai/preflight":route.fulfill(json={"usable_evidence_preflight":True,"strict_extraction_preflight":True,"within_batch_call_limit":True,"maximum_planned_workflow_calls":1})
                elif path=="/ai/execute":executions.append(route.request.post_data_json);route.fulfill(status=202,json={"state":"running"})
                elif path=="/ai/status":route.fulfill(json={"state":"complete"})
                elif path=="/ai/source":
                    if route.request.post_data_json["locator"].endswith("/layout"):
                        route.fulfill(json={"kind":"pdf_page","page":1,"image_base64":"iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/i2sAAAAASUVORK5CYII=","highlight_status":"Orange layout candidate marker"})
                    else:route.fulfill(json={"kind":"extracted_unit","text":"Synthetic exact source text","quote_matches_extracted_text":True,"highlight_status":"Source available"})
                elif path=="/ai/result":route.fulfill(json={"global_report_candidate":"## Executive Summary\nSynthetic guided finding [Source: SYN-P | Locator: line:1]\n| Item | Status |\n|---|---|\n| CN-100 | Review |",
                    "global_status":"SINGLE BATCH DRAFT","manifest":{"documents":[{"id":"SYN-P","path":"production.txt"}]},
                    "report_coverage":{"not_considered_files":0,"partial_or_flagged_files":0},
                    "pdf_layout_review":{"scope":"Machine candidates only","observations":[{"kind":"Apparent signature line","source_id":"SYN-P","locator":"page:1","layout_locator":"page:1/layout","observation":"Signing line has no extractable text.","qualification":"Inspect handwriting or image."}]},
                    "production_gap_review":{"scope":"Fictional verification required","groups":[{"level":"missing","title":"Requested records not identified","items":[{"item":"3","requested":"Voucher","gap":"No voucher identified","question":"Verify original","citations":"SYN-P, line:1"}]}]},
                    "event_timelines":{"scope":"Fictional chronology","underlying_events":[{"date":"2026-01-01","event":"Contract","context":"Source context","source_id":"SYN-P","locator":"line:1"}]},"evidence_relationships":{"scope":"Candidate links only","groups":[{"identifier":"cn-100","records":[{"source_id":"SYN-P","locators":["line:1"]},{"source_id":"SYN-X","locators":["line:3"]}]}]}})
                else:route.abort()
            page.route("https://test.invalid/**",reply)
            page.goto("https://test.invalid/guided")
            page.locator("#demo-open").click()
            expect(page.locator("#demo")).to_be_visible()
            expect(page.locator("#demo")).to_contain_text("$1,800")
            expect(page.locator("#demo-gaps")).to_contain_text("Requested records not identified")
            expect(page.locator("#demo-details .relationship").first).to_contain_text("AB-240")
            expect(page.locator("#demo-details .chronology").first).to_be_visible()
            expect(page.locator("#demo-sources details")).to_have_count(26)
            expect(page.locator("#demo-report table")).to_have_count(4)
            expect(page.locator("#demo-report")).to_contain_text("Independent request-source status matrix")
            expect(page.locator("#demo-report")).to_contain_text("7. Targeted follow-up")
            self.assertFalse(any(path.startswith("/ai/") or path=="/new" for path in calls))
            page.locator("#demo-close").click()
            page.locator("#request-files").set_input_files({"name":"request.txt","mimeType":"text/plain","buffer":b"fictional request"})
            page.locator("#production-files").set_input_files({"name":"production.txt","mimeType":"text/plain","buffer":b"fictional records"})
            page.locator("#public-only").check()
            page.locator("#start").click()
            expect(page.locator("#plan-summary")).to_contain_text("up to 1 workflow call")
            expect(page.locator("#prepare")).to_be_hidden()
            self.assertEqual(calls.count("/new"),1)
            self.assertEqual(len([c for c in calls if c.startswith("/upload/")]),2)
            self.assertEqual(executions,[])
            expect(page.locator("#access-details")).to_have_attribute("open","")
            expect(page.locator("#run")).to_be_disabled()
            page.locator("#secret").fill("synthetic-only-private-code")
            expect(page.locator("#run")).to_be_disabled()
            page.locator("#consent").check()
            expect(page.locator("#run")).to_be_enabled()
            page.once("dialog",lambda dialog:dialog.accept())
            page.locator("#run").click()
            expect(page.locator("#report-card")).to_be_visible()
            expect(page.locator("#report")).to_contain_text("Synthetic guided finding")
            page.locator("#report").get_by_role("button",name="production.txt · line:1").click()
            expect(page.locator("#prorec-source-dialog pre")).to_have_text("Synthetic exact source text")
            page.get_by_role("button",name="Close source").click()
            expect(page.locator("#gaps")).to_contain_text("Requested records not identified")
            expect(page.locator("#gaps").get_by_role("button",name="production.txt · line:1")).to_be_visible()
            page.locator("#details").get_by_text("Underlying events (1)",exact=True).click()
            expect(page.locator("#details .chronology")).to_contain_text("2026-01-01")
            page.get_by_text("Evidence relationship map (1 shared identifiers)",exact=True).click()
            expect(page.locator("#details .relationship")).to_contain_text("CN-100")
            expect(page.locator("#details .relationship")).to_contain_text("production.txt")
            expect(page.locator("#details")).to_contain_text("Visual-page review candidates (1)")
            page.get_by_role("button",name="production.txt · page:1 (view marked regions)",exact=True).click()
            expect(page.locator("#prorec-source-dialog .source-image")).to_be_visible()
            expect(page.locator("#prorec-source-dialog")).to_contain_text("Orange layout candidate marker")
            page.get_by_role("button",name="Close source").click()
            expect(page.locator("#report table")).to_have_count(1)
            expect(page.locator("#word")).to_be_enabled()
            expect(page.locator("#xlsx")).to_be_enabled()
            self.assertEqual(len(executions),1)
            self.assertEqual(executions[0]["approved_calls"],1)
            page.locator("#add-more").click()
            expect(page.locator("#supplement-note")).to_be_visible()
            page.locator("#production-files").set_input_files({"name":"additional.txt","mimeType":"text/plain","buffer":b"new fictional supplement"})
            page.locator("#public-only").check()
            with page.expect_response(lambda response:response.url.endswith("/ai/preflight")):
                page.locator("#start").click()
            expect(page.locator("#plan-summary")).to_be_visible()
            expect(page.locator("#plan-summary")).to_contain_text("up to 1 workflow call")
            self.assertIn("/ai/extend",calls)
            self.assertEqual(calls.count("/new"),1)
            self.assertEqual(len([c for c in calls if c.startswith("/upload/")]),3)
            self.assertEqual(category_payloads[-1],{"request.txt":"request","production.txt":"production","additional.txt":"production"})
            self.assertEqual(len(executions),1) # Supplemental extraction does not initiate another model call.
            self.assertEqual(executions[0]["request_ids"],["SYN-R"])
            self.assertTrue(executions[0]["consent"])
            self.assertEqual(errors,[])
            browser.close()
