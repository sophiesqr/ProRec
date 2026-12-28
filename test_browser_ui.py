"""Chromium regression of the real AI preparation script, with synthetic mocked HTTP responses."""
import json,unittest
from playwright.sync_api import sync_playwright,expect
from prorec_cloud import AI_PREPARATION

class BrowserUI(unittest.TestCase):
    def test_selection_and_preview(self):
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True)
            page=browser.new_page()
            errors=[]
            page.on("pageerror",lambda e:errors.append(str(e)))
            pending=[]
            def reply(route):
                path=route.request.url.split("test.invalid")[-1]
                if path=="/":
                    route.fulfill(content_type="text/html",body="<!doctype html>"+AI_PREPARATION.replace("__AI_TOKEN__",json.dumps("synthetic-token")))
                elif path=="/ai/jobs":
                    route.fulfill(json=[{"id":"SYN-JOB-A","files":2},{"id":"SYN-JOB-B","files":2}])
                elif path=="/ai/inventory":
                    job=route.request.post_data_json["job_id"]
                    route.fulfill(json=[{"id":job+"-R","path":"synthetic-request.txt","status":"complete","eligible_units":1},{"id":job+"-P","path":"synthetic-production.txt","status":"complete","eligible_units":1}])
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
