"""LexAudit 3.1.1 alpha: conservative title-based document classification.
Offline, synthetic-only. No filename/identifier-based role assignment, no answer keys,
no payment status, identity, legal or reconciliation determinations.
"""
import argparse, collections, json, re, sqlite3, unittest, tempfile
from pathlib import Path
import evidence_inventory_v310 as inv
VERSION='3.1.1-alpha-document-type-candidates'
# Generic document-title families. A classification is a hint, not a verified role.
RULES={
 'request':r'(?:(?:public|electronic|information)\s+)?records?\s+request|request\s+for\s+(?:(?:public|electronic|existing|administrative)\s+)*records?',
 'production_response':r'(?:dispatch|production|disclosure|response|release|records)\s+(?:memorandum|letter|notice|transmittal|response)',
 'policy':r'(?:(?:public\s+)?(?:procurement|purchasing|acquisition|administrative))\s+(?:policy|manual|instruction|guidelines?|directive|procedures?)',
 'agreement':r'(?:(?:executed|expired|draft|municipal|maintenance|services?|works|construction|supply|professional|framework)\s+)*(?:agreement|contract|commission)',
 'attachment':r'(?:exhibit|schedule|appendix|annex)\s+[A-Z0-9]{1,6}(?:\s*[-–—:]\s*[A-Za-z][A-Za-z /,()-]{1,70})?|statement of work|service specifications',
 'change_or_approval':r'(?:(?:contract|board|council|committee|management)\s+)*(?:amendment|variation|change order|approval|authorization|resolution|minute|action\s+record)(?:\s+(?:record|memorandum|form|notice|sheet|extract|minutes))?(?:\s+[A-Z0-9]{1,5})?(?:\s*[-–—:]\s*[A-Za-z][A-Za-z /,()-]{1,75})?',
 'invoice_or_bill':r'(?:(?:supplier|vendor|commercial|service|tax|sales|progress|final)\s+)*(?:invoice|bill)(?:\s+(?:statement|record))?(?:\s+for\s+[A-Za-z][A-Za-z /,()-]{1,60})?',
 'credit':r'credit\s+(?:note|memo|memorandum|advice)(?:\s+register)?',
 'payment':r'(?:(?:treasury|electronic|funds|ACH|wire|cash|municipal)\s+)*(?:payment|transfer|disbursement|release)\s+(?:release|register|ledger|journal|advice|record|instruction|notice|confirmation|voucher)(?:\s+extract)?|payment',
 'bank_record':r'(?:(?:bank|clearing|settlement)\s+)+(?:reconciliation\s+)?(?:statement|register|journal|advice|record|ledger|confirmation)(?:\s+extract)?',
 'inspection_or_acceptance':r'(?:(?:final|interim|preliminary|site|field)\s+)*(?:acceptance|inspection|completion|field)\s+(?:record|certificate|report|memorandum|notice|note|log)',
 'register':r'(?:transaction|document|contract|invoice)\s+(?:register|ledger)(?:\s+extract)?',
 'disclosure_log':r'(?:disclosure|withholding|restricted records?)\s+(?:decision\s+)?(?:register|index|log)(?:\s+entry)?',
 'correspondence':r'(?:(?:internal|external|official)\s+)?(?:correspondence|email|e-mail|memorandum|message\s+export|letter)'
}
RULES={k:re.compile(v,re.I) for k,v in RULES.items()}

def title_candidates(text):
    if inv.LEAK.search(text): raise ValueError('Potential evaluation leakage')
    # First eight nonblank lines only. Preserve the exact source span, including spaces.
    lines=[m for m in re.finditer(r'[^\r\n]+',text) if m.group().strip()][:8]
    out=[]
    for m in lines:
        title=' '.join(m.group().split())
        if len(title)>110: continue
        for kind,rule in RULES.items():
            if rule.fullmatch(title):
                out.append({'kind':kind,'quote':m.group(),'start':m.start(),'end':m.end()})
    return out

def classify(text):
    hints=title_candidates(text); kinds=sorted({h['kind'] for h in hints})
    return (kinds[0] if len(kinds)==1 else 'unresolved'),hints

TEXT_HEADINGS={
    "request":r"(?i)^\s*(?:public\s+)?records?\s+request\s+(?:dated|date:)\b",
    "production_response":r"(?i)^\s*(?:custodian\s+)?response\s+(?:dated|date:)\b",
    "agreement":r"(?i)^\s*(?:executed\s+)?contract\s+[A-Z][A-Z0-9]*(?:-[A-Z0-9]+)+\b",
    "invoice_or_bill":r"(?i)^\s*invoice\s+[A-Z][A-Z0-9]*(?:-[A-Z0-9]+)+\b",
    "payment":r"(?i)^\s*payment voucher\s+[A-Z][A-Z0-9]*(?:-[A-Z0-9]+)+\b"}
def line_heading_candidates(text):
    """Conservative opening-line title hints for plain text; not factual classification."""
    hints=title_candidates(text)
    if hints:return hints
    if "\n" in text or not text.strip() or len(text)>250:return []
    for kind,pat in TEXT_HEADINGS.items():
        if re.match(pat,text):
            # Do not turn body references or requests into a document type.
            if re.search(r"(?i)\b(?:referenced in|requested by|not attached|not provided|not included|not supplied|was not)\b",text):continue
            return [{"kind":kind,"quote":text,"start":0,"end":len(text)}]
    return []

def build(db):
    # Reuse existing source integrity and lexical inventory validation. All sources rehashed.
    base=inv.build(db)
    with sqlite3.connect(db.resolve().as_uri()+'?mode=ro',uri=True) as c:
        rows=c.execute('SELECT u.doc_id,u.locator,u.text FROM units u JOIN documents d ON d.id=u.doc_id WHERE d.present=1').fetchall()
    texts={(d,l):t for d,l,t in rows}
    expected={(d['id'],u['locator']) for d in base['documents'] for u in d['units']}
    if set(texts)!=expected: raise ValueError('Source unit inventory changed')
    results=[]
    for d in base['documents']:
        units=d['units']; hints=[]
        for u in units:
            if inv.sha(texts[d['id'],u['locator']])!=u['text_sha256']: raise ValueError('Source text changed')
        # First-page PDFs and explicitly labeled first text lines only. Do not classify arbitrary spreadsheet rows as headings.
        first=[u for u in units if u['locator']=='page:1' and u['method'] not in ('error','metadata','none') and u['status']!='error']
        if Path(d['path']).suffix.lower()=='.pdf' and len(first)==1:
            u=first[0]; text=texts[d['id'],u['locator']]; kind,hints=classify(text)
            hints=[dict(h,locator=u['locator'],text_sha256=u['text_sha256']) for h in hints]
        elif Path(d['path']).suffix.lower()=='.txt':
            for u in units:
                if not re.fullmatch(r'line:[1-8]',u['locator']) or u['method'] in ('error','metadata','none') or u['status']=='error':continue
                hints.extend(dict(h,locator=u['locator'],text_sha256=u['text_sha256']) for h in line_heading_candidates(texts[d['id'],u['locator']]))
            kinds={h['kind'] for h in hints};kind=next(iter(kinds)) if len(kinds)==1 else 'unresolved'
        else: kind='unresolved'
        results.append({'document_id':d['id'],'path':d['path'],'sha256':d['sha256'],'previous_hint':d['classification_hint'],'classification_hint':kind,'heading_evidence':hints,'review_required':True,'status':'candidate_only','ingestion_status':d['status']})
    return {'version':VERSION,'synthetic_operator_attestation':True,'scope':'PDF first-page and plain-text opening-line title candidates only. No approval of type, record identity, payment status, settlement, compliance or completeness. Known development vocabulary; not blind accuracy.','summary':{'documents':len(results),'previous_unresolved':sum(d['previous_hint']=='unresolved' for d in results),'unresolved':sum(d['classification_hint']=='unresolved' for d in results),'classification_hints':dict(collections.Counter(d['classification_hint'] for d in results)),'newly_resolved_heading_candidates':sum(d['previous_hint']=='unresolved' and d['classification_hint']!='unresolved' for d in results),'source_heading_references':sum(len(d['heading_evidence']) for d in results),'model_calls':0,'approved_classifications':0,'approved_reconciliations':0},'documents':results}

class Tests(unittest.TestCase):
    def test_variants(self):
        for text,kind in [('Construction agreement','agreement'),('Production transmittal','production_response'),('Wire transfer voucher','payment'),('Tax invoice','invoice_or_bill'),('Bank reconciliation advice','bank_record'),('Interim field note','inspection_or_acceptance'),('Appendix A - technical specifications','attachment'),('Council resolution extract','change_or_approval'),('Disclosure decision log','disclosure_log')]:
            self.assertEqual(classify(text)[0],kind)
    def test_ambiguous(self): self.assertEqual(classify('Invoice\nPayment release')[0],'unresolved')
    def test_body(self): self.assertEqual(classify('We have received an invoice.')[0],'unresolved')
    def test_late(self): self.assertEqual(classify('Unknown\n'*8+'Invoice')[0],'unresolved')
    def test_unknown(self): self.assertEqual(classify('Miscellaneous material')[0],'unresolved')
    def test_no_filename_role(self): self.assertEqual(classify('INV-123\nThis is a miscellaneous document.')[0],'unresolved')
    def test_negation(self): self.assertEqual(classify('No invoice was created')[0],'unresolved')
    def test_status_not_heading(self): self.assertEqual(classify('Action: Approved')[0],'unresolved')
    def test_spans(self):
        t='\n  Treasury release ledger extract  \nNote'; k,h=classify(t);self.assertEqual(k,'payment');self.assertTrue(all(t[x['start']:x['end']]==x['quote'] for x in h))
    def test_duplicate_heading(self): self.assertEqual(classify('Disbursement journal\nDisbursement journal')[0],'payment')
    def test_leak(self): self.assertRaises(ValueError,classify,'ANSWER KEY')
    def test_no_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'existing.json';p.write_text('old');self.assertRaises(FileExistsError,inv.save,p,{});self.assertEqual(p.read_text(),'old')
    def test_missing_db(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'missing.sqlite';self.assertRaises(ValueError,build,p);self.assertFalse(p.exists())

def main():
    ap=argparse.ArgumentParser(description=__doc__); sub=ap.add_subparsers(dest='cmd',required=True);sub.add_parser('self-test'); r=sub.add_parser('run');r.add_argument('--db',type=Path,required=True);r.add_argument('--output',type=Path,required=True);r.add_argument('--confirm-synthetic',action='store_true',required=True); a=ap.parse_args()
    if a.cmd=='self-test': return 0 if unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests)).wasSuccessful() else 1
    if a.output.exists(): raise FileExistsError('Output already exists')
    result=build(a.db);inv.save(a.output,result);print(json.dumps(result['summary'],indent=2));print('Saved:',a.output);return 0
if __name__=='__main__': raise SystemExit(main())
