"""Offline integration tests. Run python -m unittest test_hybrid."""
import sqlite3,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from evidence_batching import plan
from cross_batch import fingerprint,reconcile_ledger
from dify_backend import DifyClient

class HybridTest(unittest.TestCase):
    def test_pipeline(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"test.db"
            with sqlite3.connect(path) as db:
                db.executescript("CREATE TABLE documents(id TEXT,path TEXT,status TEXT,present INTEGER); CREATE TABLE units(id INTEGER,doc_id TEXT,locator TEXT,text TEXT,status TEXT,method TEXT);")
                for i,t in [("SYN-R","Provide SYN-C and SYN-I"),("SYN-C","Synthetic contract "+ "contract "*85),("SYN-I","Synthetic invoice "+ "invoice "*85)]:
                    db.execute("INSERT INTO documents VALUES(?,?,?,1)",(i,i+".txt","complete"))
                    db.execute("INSERT INTO units VALUES(?,?,?,?,?,?)",(len(i)+len(t),i,"page 1",t,"complete","native"))
            p=plan(path,["SYN-R"],["SYN-C","SYN-I"],budget=1000)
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
if __name__=="__main__": unittest.main()
