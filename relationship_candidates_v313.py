"""LexAudit 3.1.3 alpha: source-backed identifier relationships, synthetic only.
Shared literals and row contexts are review leads, never resolved identities.
No model calls, answer manifest, arithmetic, or legal conclusions.
"""
import argparse, collections, json, re, sqlite3, tempfile, unittest
from pathlib import Path
import evidence_inventory_v310 as inv
import classify_records_v311 as clf
VERSION='3.1.3-alpha-relationship-candidates'
VENDOR_LABEL=re.compile(r'\b(?:vendor|supplier)\s+(?:bill|invoice|reference|ref)(?:\s+(?:number|no\.?|reference|ref))?\s*[:#]?\s*$',re.I)

def line_bounds(text,a,b):
    lo=text.rfind('\n',0,a)+1; hi=text.find('\n',b)
    return lo,len(text) if hi==-1 else hi

def span(text,a,b):
    return {'start':a,'end':b,'quote':text[a:b]}

def occurrence(d,u,text,m,kind):
    a,b=m['start'],m['end']; lo,hi=line_bounds(text,a,b)
    if text[a:b]!=m['quote']: raise ValueError('Identifier span mismatch')
    return {'document_id':d['id'],'path':d['path'],'source_sha256':d['sha256'],'locator':u['locator'],'text_sha256':u['text_sha256'],'classification_hint':kind,'identifier':m['value'],'evidence':span(text,a,b),'line_context':span(text,lo,hi),'vendor_label_candidate':kind=='invoice_or_bill' and bool(VENDOR_LABEL.search(text[lo:a])),'review_required':True}

def classify_shared(items):
    # Distinct byte identities are a necessary, not sufficient, condition for cross-document leads.
    hashes={x['source_sha256'] for x in items}
    if len(hashes)<2:return None
    vendor_docs={x['source_sha256'] for x in items if x['vendor_label_candidate']}
    kinds={x['classification_hint'] for x in items}
    if len(vendor_docs)>1:return 'possible_vendor_reference_collision'
    if {'payment','bank_record'}<=kinds:return 'payment_bank_shared_identifier'
    if 'request' in kinds:return 'request_related_identifier'
    return 'cross_document_shared_identifier'

def build(db):
    base=inv.build(db); types=clf.build(db)
    with sqlite3.connect(db.resolve().as_uri()+'?mode=ro',uri=True) as c:
        rows=c.execute('SELECT u.doc_id,u.locator,u.text FROM units u JOIN documents d ON d.id=u.doc_id WHERE d.present=1').fetchall()
    texts={(d,l):t for d,l,t in rows}
    expected={(d['id'],u['locator']) for d in base['documents'] for u in d['units']}
    if len(texts)!=len(rows) or set(texts)!=expected:raise ValueError('Source unit inventory changed')
    by_id={d['document_id']:d for d in types['documents']}
    if set(by_id)!={d['id'] for d in base['documents']}:raise ValueError('Classification inventory changed')
    index=collections.defaultdict(list); local=[]; occurrences=0
    for d in base['documents']:
        cls=by_id[d['id']]
        if cls['sha256']!=d['sha256']:raise ValueError('Classification source mismatch')
        kind=cls['classification_hint']
        for u in d['units']:
            text=texts[d['id'],u['locator']]
            if inv.sha(text)!=u['text_sha256']:raise ValueError('Source text changed')
            lines=collections.defaultdict(list)
            for m in u['mentions']:
                if m['kind']!='identifier':continue
                x=occurrence(d,u,text,m,kind); index[x['identifier']].append(x);occurrences+=1
                lines[(x['line_context']['start'],x['line_context']['end'])].append(x)
            for (a,b),items in sorted(lines.items()):
                ids=sorted({x['identifier'] for x in items})
                if len(ids)<2:continue
                local.append({'document_id':d['id'],'path':d['path'],'source_sha256':d['sha256'],'locator':u['locator'],'text_sha256':u['text_sha256'],'classification_hint':kind,'identifiers':ids,'evidence':span(text,a,b),'identifier_occurrences':[{'identifier':x['identifier'],**x['evidence']} for x in items],'status':'same_line_cooccurrence_only','review_required':True})
    shared=[]
    for id_,items in sorted(index.items()):
        label=classify_shared(items)
        if label is None:continue
        shared.append({'identifier':id_,'candidate_type':label,'distinct_source_hashes':len({x['source_sha256'] for x in items}),'occurrences':items,'review_required':True,'status':'unresolved_identity'})
    # Preserve duplicate-file occurrences, count unique line contexts separately.
    unique_lines={(x['source_sha256'],x['locator'],x['evidence']['start'],x['evidence']['end']) for x in local}
    counts=collections.Counter(x['candidate_type'] for x in shared)
    return {'version':VERSION,'synthetic_operator_attestation':True,'scope':'Exact identifier and same-line cooccurrence candidates. Classification is provisional. Shared vendor reference is a collision lead, not proof of different entities. No identity merging, missing-record finding, settlement, arithmetic, compliance or intent determination.','summary':{'documents':len(base['documents']),'units':len(rows),'identifier_occurrences':occurrences,'shared_identifier_groups':len(shared),'candidate_types':dict(counts),'same_line_context_occurrences':len(local),'distinct_same_line_contexts':len(unique_lines),'byte_duplicate_groups':base['summary']['byte_duplicate_groups'],'model_calls':0,'approved_relationships':0,'approved_reconciliations':0},'shared_identifier_candidates':shared,'same_line_context_candidates':local,'byte_duplicate_groups':base['byte_duplicate_groups']}

class Tests(unittest.TestCase):
    def item(self,h,k='payment',v=False):return {'source_sha256':h,'classification_hint':k,'vendor_label_candidate':v}
    def occ(self,t,k='invoice_or_bill'):
        d={'id':1,'path':'not-evidence.pdf','sha256':'x'};u={'locator':'page:1','text_sha256':inv.sha(t)}
        return [occurrence(d,u,t,m,k) for m in inv.extract(t)[0] if m['kind']=='identifier']
    def test_duplicates(self):self.assertIsNone(classify_shared([self.item('a'),self.item('a')]))
    def test_trace(self):self.assertEqual(classify_shared([self.item('a'),self.item('b','bank_record')]),'payment_bank_shared_identifier')
    def test_collision(self):self.assertEqual(classify_shared([self.item('a','invoice_or_bill',True),self.item('b','invoice_or_bill',True)]),'possible_vendor_reference_collision')
    def test_no_collision_duplicate(self):self.assertIsNone(classify_shared([self.item('a','invoice_or_bill',True)]*2))
    def test_single_vendor_label(self):self.assertEqual(classify_shared([self.item('a','invoice_or_bill',True),self.item('b','credit')]),'cross_document_shared_identifier')
    def test_request(self):self.assertEqual(classify_shared([self.item('a','request'),self.item('b','invoice_or_bill')]),'request_related_identifier')
    def test_explicit_vendor_label(self):
        x=self.occ('B-900 | Vendor bill VG-200 | 1 April 2025');self.assertEqual([y['vendor_label_candidate'] for y in x],[False,True])
    def test_vendor_type_guard(self):self.assertFalse(self.occ('Vendor bill VG-200','request')[0]['vendor_label_candidate'])
    def test_offsets(self):
        t='Heading\n  RL-900 / FT-900 | B-900\nOther';x=self.occ(t,'payment');self.assertEqual(len(x),3)
        for y in x:
            for s in (y['evidence'],y['line_context']):self.assertEqual(t[s['start']:s['end']],s['quote'])
    def test_missing_db(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'missing.sqlite';self.assertRaises(ValueError,build,p);self.assertFalse(p.exists())
    def test_no_overwrite(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'existing.json';p.write_text('old');self.assertRaises(FileExistsError,inv.save,p,{});self.assertEqual(p.read_text(),'old')

def main():
    p=argparse.ArgumentParser(description=__doc__);s=p.add_subparsers(dest='cmd',required=True);s.add_parser('self-test');r=s.add_parser('run');r.add_argument('--db',type=Path,required=True);r.add_argument('--output',type=Path,required=True);r.add_argument('--confirm-synthetic',action='store_true',required=True);a=p.parse_args()
    if a.cmd=='self-test':return 0 if unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests)).wasSuccessful() else 1
    if a.output.exists():raise FileExistsError('Output already exists')
    result=build(a.db);inv.save(a.output,result);print(json.dumps(result['summary'],indent=2));print('Saved:',a.output);return 0
if __name__=='__main__':raise SystemExit(main())
