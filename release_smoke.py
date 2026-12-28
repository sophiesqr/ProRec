"""Exercise a running Docker/Render-like ProRec server without external AI calls."""
import argparse,hashlib,http.client,io,json,re,time,zipfile
from xml.etree import ElementTree as ET
from pathlib import Path

def smoke(port,host):
    origin="https://"+host
    def call(path,body=None,*,cookie="",token="",raw=False,extra=None):
        headers={"Host":host}
        if cookie:headers["Cookie"]=cookie
        if token:headers["X-LexAudit-Token"]=token
        if body is not None:
            headers["Origin"]=origin
            headers["Content-Type"]="application/octet-stream" if raw else "application/json"
            body=body if raw else json.dumps(body).encode()
        headers.update(extra or {})
        conn=http.client.HTTPConnection("127.0.0.1",port,timeout=15)
        try:
            conn.request("GET" if body is None else "POST",path,body,headers)
            response=conn.getresponse()
            return response.status,dict(response.getheaders()),response.read()
        finally:conn.close()
    end=time.monotonic()+90
    while time.monotonic()<end:
        try:
            if call("/health")[0]==200:break
        except (OSError,http.client.HTTPException):pass
        time.sleep(1)
    else:raise AssertionError("Service health check never passed")
    status,headers,body=call("/")
    assert status==200,status
    assert b"ai-preparation" in body and b"Delete all local session files" in body
    cookie=headers["Set-Cookie"].split(";")[0]
    assert "Secure" in headers["Set-Cookie"] and "HttpOnly" in headers["Set-Cookie"]
    token=re.search(rb'const token="([^"]+)";',body).group(1).decode()
    guided_status,guided_headers,guided_body=call("/guided",cookie=cookie)
    assert guided_status==200 and b"Guided investigation" in guided_body
    assert b"fictional example" in guided_body and b"AI access code" in guided_body
    def post(path,payload,expected=200,**kwargs):
        s,h,b=call(path,payload,cookie=cookie,token=token,**kwargs)
        assert s==expected,(path,s,b[:1000])
        return json.loads(b)
    assert call("/ai/jobs",{},cookie=cookie)[0]==403
    jid=post("/new",{"mode":"mixed","confirmed":True})["id"]
    fixtures=Path(__file__).parent/"demo"/"smoke"
    roles={"request.txt":"request","contract.txt":"production","invoice.txt":"production","correspondence.txt":"correspondence"}
    for name in roles:
        s,h,b=call("/upload/"+jid,(fixtures/name).read_bytes(),cookie=cookie,token=token,raw=True,extra={"X-File-Name":name})
        assert s==200,(name,s,b[:1000])
    post("/categories/"+jid,roles)
    post("/start/"+jid,{})
    end=time.monotonic()+90
    while time.monotonic()<end:
        s,h,b=call("/status/"+jid,cookie=cookie,token=token)
        assert s==200,(s,b[:1000])
        result=json.loads(b)
        if result["state"] in ("complete","failed"):break
        time.sleep(.2)
    else:raise AssertionError("Synthetic extraction did not finish")
    assert result["state"]=="complete",result
    # Test the actual exported rule-based report, not just extraction success.
    status,_,visual=call("/api/visual-report/"+jid+"?louisiana=1",cookie=cookie,token=token)
    assert status==200,(status,visual[:1000])
    for expected in (b"Of 3 numbered request items",b"$150.00",b"No production reference was identified for PV-400",b"Preliminary rule-based review (no AI analysis)",b"States an authorized amount of $1,200.00",b"States an invoiced amount of $1,350.00"):
        assert expected in visual,expected
    digest=hashlib.sha256(visual).hexdigest()
    status,_,docx=call("/api/full-report/"+jid+"?louisiana=1&format=docx&sha256="+digest,cookie=cookie,token=token)
    assert status==200,(status,docx[:1000])
    with zipfile.ZipFile(io.BytesIO(docx)) as archive:
        text=" ".join(ET.fromstring(archive.read("word/document.xml")).itertext())
    for expected in ("Of 3 numbered request items","$150.00","PV-400","Preliminary rule-based review (no AI analysis)"):
        assert expected in text,expected
    inventory=post("/ai/inventory",{"job_id":jid})
    assert len(inventory)==4,inventory
    request=[d["id"] for d in inventory if d["path"]=="request.txt"]
    production=[d["id"] for d in inventory if d["path"]!="request.txt"]
    args={"job_id":jid,"request_ids":request,"production_ids":production}
    plan=post("/ai/preflight",args)
    assert plan["usable_evidence_preflight"] and plan["strict_extraction_preflight"]
    assert plan["external_calls_made"]==0 and plan["maximum_planned_workflow_calls"]==1
    # No API keys or authorized operator allowance are set for the container.
    post("/ai/execute",dict(args,operator_secret="not-a-real-operator",consent=True,approved_calls=1),403)
    assert post("/ai/status",{"job_id":jid})["state"]=="idle"
    post("/session/delete",{"confirm_delete":False},400)
    s,h,b=call("/session/delete",{"confirm_delete":True},cookie=cookie,token=token)
    assert s==200 and json.loads(b)["deleted"] and "Max-Age=0" in h["Set-Cookie"]
    assert call("/ai/jobs",{},cookie=cookie,token=token)[0]==403
    print("PASS: server startup, health, synthetic upload/extraction, zero-cost AI preflight, unauthorized AI rejection, local cleanup.")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--port",type=int,default=18080)
    p.add_argument("--host",default="prorec-release.invalid")
    a=p.parse_args()
    smoke(a.port,a.host)
