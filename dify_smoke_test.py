"""Explicit, synthetic-only Dify connectivity test. No automatic execution."""
import os, json, uuid, urllib.request, urllib.error, sys

BASE="https://api.dify.ai/v1"
def call(path,body,content_type,key):
    req=urllib.request.Request(BASE+path,data=body,headers={"Authorization":"Bearer "+key,"Content-Type":content_type},method="POST")
    try:
        with urllib.request.urlopen(req,timeout=300) as response:
            return json.loads(response.read(8*1024*1024))
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"Dify {path}: HTTP {e.code}") from None

def upload(name,text,user,key):
    boundary=uuid.uuid4().hex
    body=(f'--{boundary}\r\nContent-Disposition: form-data; name="user"\r\n\r\n{user}\r\n--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{name}"\r\nContent-Type: text/plain\r\n\r\n{text}\r\n--{boundary}--\r\n').encode()
    r=call("/files/upload",body,"multipart/form-data; boundary="+boundary,key)
    return {"type":"document","transfer_method":"local_file","upload_file_id":r["id"]}

def main():
    if sys.argv[1:]!=["--confirm-one-synthetic-run"]:
        raise SystemExit("Explicit confirmation required: --confirm-one-synthetic-run (may incur Dify/model charges)")
    if os.environ.get("DIFY_API_URL","").rstrip("/")!=BASE:
        raise SystemExit("Unexpected DIFY_API_URL")
    key=os.environ.get("DIFY_API_KEY")
    if not key: raise SystemExit("DIFY_API_KEY missing")
    user="prorec-synthetic-"+uuid.uuid4().hex
    req=upload("SYN-REQ-001.txt","SYNTHETIC TEST ONLY. Fictional Alder Lantern Records Bureau. Request SYN-REQ-001: Provide contract SYN-C-001 and invoice SYN-I-001.",user,key)
    prod=upload("SYN-C-001.txt","SYNTHETIC TEST ONLY. Fictional Alder Lantern Records Bureau. Contract SYN-C-001. Fictional vendor Violet Compass Works. Contract amount 1200 fictional dollars.",user,key)
    payload={"inputs":{"records_request":[req],"document_production":[prod]},"response_mode":"blocking","user":user}
    r=call("/workflows/run",json.dumps(payload).encode(),"application/json",key)
    data=r.get("data") or {}; outputs=data.get("outputs") or {}
    report=outputs.get("compliance_report")
    print(json.dumps({"status":data.get("status"),"output_keys":list(outputs),"report_present":bool(report),"validation_warning_present":bool(outputs.get("validation_warning")),"elapsed_time":data.get("elapsed_time"),"total_tokens":data.get("total_tokens")},indent=2))
    if data.get("status")!="succeeded" or not isinstance(report,str) or not report.strip() or outputs.get("validation_warning"): return 1
    print(report)
    return 0
if __name__=="__main__":raise SystemExit(main())
