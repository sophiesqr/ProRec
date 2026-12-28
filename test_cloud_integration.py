"""Loopback HTTP integration using only synthetic records and mocked external AI."""
import http.client,json,os,re,shutil,threading,time,unittest
from unittest.mock import patch
import prorec_cloud as cloud
from execution_guard import ExecutionGuard
from dify_backend import DifyClient

class CloudIntegration(unittest.TestCase):
    def test_synthetic_http_workflow(self):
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
                self.assertEqual(call("/ai/jobs",{},cookie=cookie,token=token,extra={"Origin":"https://other.invalid"})[0],403)
                jid=json.loads(post("/new",{"mode":"mixed","confirmed":True}))["id"]
                for name,data in [("request.txt",b"SYNTHETIC ONLY. Fictional Alder Lantern Records Bureau. Request SYN-R-1: provide contract SYN-C-1."),("contract.txt",b"SYNTHETIC ONLY. Fictional Violet Compass Works contract SYN-C-1 for 1200 fictional dollars.")]:
                    s,h,b=call("/upload/"+jid,data,cookie=cookie,token=token,raw=True,extra={"X-File-Name":name})
                    self.assertEqual(s,200,b)
                post("/categories/"+jid,{"request.txt":"request","contract.txt":"production"})
                post("/start/"+jid,{})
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
                self.assertEqual(result["state"],"complete",result)
                self.assertEqual(json.loads(post("/ai/jobs",{}))[0]["id"],jid)
                inventory=json.loads(post("/ai/inventory",{"job_id":jid}))
                self.assertEqual(len(inventory),2)
                req=[d["id"] for d in inventory if d["path"].endswith("request.txt")]
                prod=[d["id"] for d in inventory if d["path"].endswith("contract.txt")]
                args={"job_id":jid,"request_ids":req,"production_ids":prod}
                preview=json.loads(post("/ai/preflight",args))
                self.assertTrue(preview["strict_extraction_preflight"],preview)
                self.assertEqual(preview["maximum_planned_workflow_calls"],1)
                status,other_headers,_=call("/")
                other=other_headers["Set-Cookie"].split(";")[0]
                self.assertEqual(call("/ai/inventory",args,cookie=other,token=token)[0],403)
                model.assert_not_called()
                post("/ai/execute",dict(args,operator_secret="bad",consent=True,approved_calls=1),202)
                result=wait(lambda:json.loads(post("/ai/status",{"job_id":jid})),{"complete","failed"})
                self.assertEqual(result["state"],"failed")
                model.assert_not_called()
                post("/ai/execute",dict(args,operator_secret="x"*32,consent=True,approved_calls=1),202)
                result=wait(lambda:json.loads(post("/ai/status",{"job_id":jid})),{"complete","failed"})
                self.assertEqual(result["state"],"complete",result)
                model.assert_called_once()
                ledger=json.loads(post("/ai/result",{"job_id":jid}))
                self.assertIn("SYNTHETIC ONLY",ledger["global_report_candidate"])
                for kind,signature in [("pdf",b"%PDF"),("docx",b"PK"),("md",b"PROREC")]:
                    self.assertTrue(post("/ai/export",{"job_id":jid,"format":kind}).startswith(signature))
                post("/ai/execute",dict(args,operator_secret="x"*32,consent=True,approved_calls=1),409)
                self.assertEqual(cloud.ai_guard.remaining,0)
            finally:
                server.shutdown();server.server_close();thread.join(timeout=5)
                for session in list(cloud.sessions.values()):
                    shutil.rmtree(session["workspace"].root,ignore_errors=True)
                cloud.sessions.clear()
