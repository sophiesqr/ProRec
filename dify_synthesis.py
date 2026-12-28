"""Global synthesis adapter and explicit synthetic cross-batch smoke test."""
import os,json,sys
from dify_backend import DifyClient,Evidence,packet,WorkflowError

class SynthesisClient(DifyClient):
    def __init__(self,*,authorized=False):
        # Parent checks the approved endpoint and authorization.
        super().__init__(authorized=authorized,max_runs=1)
        self._key=os.environ.get("DIFY_SYNTHESIS_API_KEY")
        if not self._key: raise ValueError("Missing DIFY_SYNTHESIS_API_KEY")
    def synthesize(self,requests,production,ledger):
        req,prod=packet(requests,request=True),packet(production)
        findings=json.dumps(ledger,ensure_ascii=False)
        if len(findings)>100000: raise ValueError("Batch findings exceed provisional input limit")
        if self.remaining<=0: raise WorkflowError("Synthesis allowance exhausted")
        self.remaining-=1
        inputs={"records_request":[self._upload("requests.txt",req)],"document_production":[self._upload("production.txt",prod)],"batch_findings":findings}
        result=self._call("/workflows/run",json.dumps({"inputs":inputs,"response_mode":"blocking","user":self.user}).encode(),"application/json")
        data=result.get("data") or {}; outputs=data.get("outputs") or {}
        report=outputs.get("compliance_report")
        if data.get("status")!="succeeded" or outputs.get("validation_warning") or not isinstance(report,str) or not report.strip(): raise WorkflowError("Synthesis failed or report validation failed")
        return {"report":report,"run_id":data.get("id"),"elapsed_time":data.get("elapsed_time"),"total_tokens":data.get("total_tokens"),"validation":"structural only; independent factual review required"}

def main():
    if sys.argv[1:]!=["--confirm-one-synthetic-run"]: raise SystemExit("Explicit confirmation required; one potentially billable synthesis run")
    req=[Evidence("SYN-R-002","page 1","SYNTHETIC ONLY. Fictional Alder Lantern Records Bureau. Provide contract SYN-C-002 and invoice SYN-I-002.")]
    prod=[Evidence("SYN-C-002","page 1","SYNTHETIC ONLY. Contract SYN-C-002, fictional vendor Violet Compass Works, amount 1200 fictional dollars."),Evidence("SYN-I-002","page 1","SYNTHETIC ONLY. Invoice SYN-I-002 references contract SYN-C-002, amount 1200 fictional dollars.")]
    ledger={"synthetic":True,"coverage":{"production_units":2,"planned_units":2,"all_batches_reported":True,"scope":"all supplied synthetic records only"},"batches":[{"batch":1,"sources":["SYN-C-002"],"report":"Contract produced; invoice not identified in this batch."},{"batch":2,"sources":["SYN-I-002"],"report":"Invoice produced; contract not identified in this batch."}]}
    print("Submitting one synthetic synthesis run; waiting for Dify...",flush=True)
    result=SynthesisClient(authorized=True).synthesize(req,prod,ledger)
    print(json.dumps({k:v for k,v in result.items() if k!="report"},indent=2),flush=True)
    print(result["report"])
if __name__=="__main__":main()
