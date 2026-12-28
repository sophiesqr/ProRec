"""LexAudit 3.1.0 alpha: offline lexical evidence inventory, not semantic reconciliation.
Read only a synthetic ingestion database and verify source bytes. No answer keys or model calls.
"""
import argparse, collections, hashlib, json, re, sqlite3, tempfile, unittest
from pathlib import Path
VERSION='3.1.0-alpha-evidence-inventory'
LEAK=re.compile(r'ground[ _-]*truth|answer[ _-]*key|expected[ _-]*findings|evaluation[ _-]*rubric|master[ _-]*factual[ _-]*record',re.I)
PATTERNS={
 'identifier':re.compile(r'(?<![\w-])[A-Z][A-Z0-9]{0,15}(?:-[A-Z0-9]{1,16})*-[0-9][A-Z0-9]*(?:-[A-Z0-9]+)*(?![\w-])'),
 'money':re.compile(r'(?<!\w)(?:USD\s+|\$\s*)[0-9]+(?:,[0-9]{3})*(?:\.[0-9]{2})?(?![\d,.]\d)',re.I),
 'date':re.compile(r'(?<!\w)(?:\d{4}-\d{2}-\d{2}|\d{1,2}\s+(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\s+\d{4}|(?:January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{1,2},?\s+\d{4})(?!\w)',re.I)}
HEADINGS={
 'request':r'(?:(?:public|electronic|information)\s+)?(?:records?\s+request|request\s+for\s+.*records?)',
 'production_response':r'(?:dispatch|production|disclosure|response|release)\s+(?:memorandum|letter|notice|register|log|response)|(?:public records|records|request)\s+response',
 'policy':r'(?:procurement|purchasing|acquisition)\s+(?:policy|manual|instruction|guidelines?|directive)',
 'agreement':r'(?:executed\s+)?(?:service\s+)?(?:agreement|contract|commission)(?:\s+instrument)?',
 'change_or_approval':r'(?:contract\s+)?(?:amendment|variation|change order|approval|authorization)(?:\s+(?:record|memorandum|form|notice|sheet))?',
 'invoice_or_bill':r'(?:supplier\s+|vendor\s+|commercial\s+)?(?:invoice|bill)(?:\s+(?:statement|record))?',
 'credit':r'credit\s+(?:note|memo|memorandum|advice)(?:\s+register)?',
 'payment':r'(?:payment|transfer|disbursement|release)\s+(?:release|register|ledger|journal|advice|record|instruction|notice)|payment',
 'bank_record':r'(?:bank|clearing|settlement)\s+(?:statement|register|journal|advice|record|ledger)',
 'acceptance':r'(?:final\s+|interim\s+)?(?:acceptance|inspection|completion)\s+(?:record|certificate|report|memorandum|notice)',
 'register':r'(?:transaction|document|contract|invoice)\s+(?:register|ledger)',
 'correspondence':r'(?:internal\s+)?(?:correspondence|email|e-mail|memorandum)'}

def sha(s): return hashlib.sha256(s.encode()).hexdigest()
def file_sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(1024*1024),b''): h.update(b)
 return h.hexdigest()
def span(text,m,kind):
 return {'kind':kind,'value':m.group(),'start':m.start(),'end':m.end(),'quote':m.group()}
def extract(text):
 if LEAK.search(text): raise ValueError('Potential evaluation leakage in source')
 mentions=[span(text,m,k) for k,p in PATTERNS.items() for m in p.finditer(text)]
 # Ignore a date-shaped token when inventorying reference IDs; identifiers are lexical candidates only.
 dates={(m['start'],m['end']) for m in mentions if m['kind']=='date'}
 mentions=[m for m in mentions if not (m['kind']=='identifier' and (m['start'],m['end']) in dates)]
 hints=[]
 lines=list(re.finditer(r'(?m)^[^\r\n]*\S[^\r\n]*$',text))
 for l in lines[:6]:
  for kind,p in HEADINGS.items():
   if re.fullmatch(p,l.group().strip(),re.I): hints.append(span(text,l,kind))
 return sorted(mentions,key=lambda m:(m['start'],m['end'],m['kind'])),hints

def build(db):
 if not db.is_file(): raise ValueError('Ingestion database not found')
 with sqlite3.connect(db.resolve().as_uri()+'?mode=ro',uri=True) as c:
  c.row_factory=sqlite3.Row
  r=c.execute("SELECT value FROM meta WHERE key='root'").fetchone()
  if not r: raise ValueError('Ingestion root missing')
  root=Path(r[0]).resolve()
  docs=[dict(x) for x in c.execute('SELECT id,path,sha256,status,error FROM documents WHERE present=1 ORDER BY path')]
  units=[dict(x) for x in c.execute('SELECT u.doc_id,u.locator,u.method,u.status,u.text FROM units u JOIN documents d ON d.id=u.doc_id WHERE d.present=1 ORDER BY d.path,u.locator')]
 if not docs: raise ValueError('No present documents')
 grouped=collections.defaultdict(list); ids=collections.defaultdict(list); counts=collections.Counter(); hashes=collections.defaultdict(list)
 for u in units: grouped[u['doc_id']].append(u)
 result=[]
 for d in docs:
  p=(root/d['path']).resolve()
  if root not in p.parents or not p.is_file() or file_sha(p)!=d['sha256']: raise ValueError('Source integrity mismatch: '+d['path'])
  if LEAK.search(d['path']): raise ValueError('Potential evaluation leakage in filename')
  hashes[d['sha256']].append(d['id']); hints=[]; records=[]; warnings=[]
  if d['status']!='complete': warnings.append('Ingestion status: '+d['status'])
  if not grouped[d['id']]: warnings.append('No extraction units')
  for u in grouped[d['id']]:
   text=u['text']; m,h=([],[]) if u['method'] in ('error','metadata','none') or u['status']=='error' else extract(text)
   if not text.strip() or u['status']!='ok' or u['method'] in ('error','metadata','none'): warnings.append('Review extraction coverage: '+u['locator'])
   for x in m+h:
    if text[x['start']:x['end']]!=x['quote']: raise ValueError('Internal span mismatch')
   for x in m:
    counts[x['kind']]+=1
    if x['kind']=='identifier': ids[x['value']].append({'document_id':d['id'],'locator':u['locator'],'start':x['start'],'end':x['end']})
   hints.extend(dict(x,locator=u['locator']) for x in h)
   records.append({'locator':u['locator'],'method':u['method'],'status':u['status'],'text_sha256':sha(text),'mentions':m})
  kinds=sorted({h['kind'] for h in hints}); classification=kinds[0] if len(kinds)==1 else 'unresolved'
  if classification=='unresolved': warnings.append('No unique recognized heading; classification requires review')
  result.append(dict(d,classification_hint=classification,heading_evidence=hints,units=records,warnings=warnings))
 shared=[]
 hash_by_doc={d['id']:d['sha256'] for d in docs}
 for k,v in sorted(ids.items()):
  if len({hash_by_doc[x['document_id']] for x in v})>1: shared.append({'identifier':k,'occurrences':v,'status':'shared_text_only_not_identity_resolution'})
 summary={'documents':len(docs),'units':len(units),'classification_hints':dict(collections.Counter(d['classification_hint'] for d in result)),'mention_counts':dict(counts),'cross_document_identifier_candidates':len(shared),'byte_duplicate_groups':sum(len(v)>1 for v in hashes.values()),'documents_with_warnings':sum(bool(d['warnings']) for d in result),'model_calls':0,'approved_relationships':0,'approved_reconciliations':0}
 return {'version':VERSION,'synthetic_operator_attestation':True,'scope':'Lexical inventory only. Heading hints and literal mentions do not establish semantic roles, identity, record completeness, settlement or concealment. Not a blind accuracy evaluation.','summary':summary,'documents':result,'shared_identifier_candidates':shared,'byte_duplicate_groups':[v for v in hashes.values() if len(v)>1]}

class Tests(unittest.TestCase):
 def test_spans(self):
  t='Invoice\nINV-7 $1,250.00 14 April 2025'; m,h=extract(t);self.assertEqual(len(m),3);self.assertEqual(h[0]['kind'],'invoice_or_bill');self.assertTrue(all(t[x['start']:x['end']]==x['quote'] for x in m+h))
 def test_unknown(self): self.assertEqual(extract('Miscellaneous observations\nPay $50')[1],[])
 def test_ambiguous(self): self.assertEqual(len(extract('Invoice\nPayment release')[1]),2)
 def test_leak(self): self.assertRaises(ValueError,extract,'ANSWER KEY')
 def test_literal_not_role(self): self.assertEqual(extract('Payment was not released: $50')[0][0]['kind'],'money')
 def test_heading_only(self): self.assertFalse(extract('This letter refers to an invoice.')[1])
 def test_no_overwrite(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'x.json';p.write_text('original');self.assertRaises(FileExistsError,save,p,{});self.assertEqual(p.read_text(),'original')
 def test_missing_db(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'missing.sqlite';self.assertRaises(ValueError,build,p);self.assertFalse(p.exists())
def save(p,data):
 with p.open('x',encoding='utf-8') as f: json.dump(data,f,ensure_ascii=False,indent=2)
def main():
 ap=argparse.ArgumentParser(description=__doc__);s=ap.add_subparsers(dest='cmd',required=True);s.add_parser('self-test');r=s.add_parser('run');r.add_argument('--db',type=Path,required=True);r.add_argument('--output',type=Path,required=True);r.add_argument('--confirm-synthetic',action='store_true',required=True);a=ap.parse_args()
 if a.cmd=='self-test':return 0 if unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests)).wasSuccessful() else 1
 if a.output.exists():raise FileExistsError('Output already exists')
 data=build(a.db);save(a.output,data);print(json.dumps(data['summary'],indent=2));print('Saved:',a.output);return 0
if __name__=='__main__':raise SystemExit(main())
