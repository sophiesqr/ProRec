"""LexAudit V2.5.4: offline, layout-specific synthetic scan reconciliation.
Run reads OCR and source PDF hashes, not the answer manifest. Score is separate.
No model calls, settlement claims, legal conclusions or automatic approvals.
"""
import argparse
import collections
import hashlib
import json
import re
import sqlite3
import tempfile
import unittest
from pathlib import Path
from decimal import Decimal
import anchor_extraction_v253 as anchor
import local_extraction_pilot_v252 as old

VERSION = '2.5.4-alpha-scan-reconciliation'
KINDS = tuple(anchor.SCHEMAS)
STATUS = {'Payment release': ('Release status', 'Released'),
          'Acceptance record': ('Acceptance status', 'Accepted'),
          'Transaction register': ('Register status', 'Posted')}

def sha_file(p):
    h = hashlib.sha256()
    with p.open('rb') as f:
        for block in iter(lambda: f.read(1024*1024), b''): h.update(block)
    return h.hexdigest()

def value(row, field):
    item = row['fields'].get(field)
    return item['value'] if item else None

def field(text, label, pattern):
    hits = anchor.matches(text, label, pattern)
    if len(hits) != 1: return None
    m = hits[0]
    return {'value': m.group(2), 'quote': m.group(0), 'start': m.start(), 'end': m.end()}

def read_pages(db):
    old.require(db.is_file(), 'OCR database not found')
    with sqlite3.connect(db.resolve().as_uri()+'?mode=ro', uri=True) as conn:
        conn.row_factory = sqlite3.Row
        rootrow = conn.execute("SELECT value FROM meta WHERE key='root'").fetchone()
        old.require(rootrow is not None, 'Ingestion root missing')
        root = Path(rootrow[0]).resolve()
        docs = [dict(r) for r in conn.execute('SELECT id,path,sha256 FROM documents WHERE present=1 ORDER BY path')]
        rows = [dict(r) for r in conn.execute('SELECT d.path,d.sha256,d.id AS document_id,u.locator,u.method,u.status,u.text FROM documents d JOIN units u ON d.id=u.doc_id WHERE d.present=1 ORDER BY d.path,u.locator')]
    old.require(docs and rows, 'No present documents or units')
    old.require(len({(r['path'],r['locator']) for r in rows}) == len(rows), 'Duplicate source locator')
    old.require({d['id'] for d in docs} == {r['document_id'] for r in rows}, 'Document with no extraction units')
    for d in docs:
        p = (root/d['path']).resolve()
        old.require(root in p.parents and p.suffix.lower()=='.pdf' and p.is_file(), 'Unexpected source path')
        old.require(sha_file(p)==d['sha256'], 'Source hash mismatch: '+d['path'])
    return rows

def extract_row(r):
    text = r['text'] or ''
    base = {k:r[k] for k in ('path','locator','document_id','sha256')}
    base['text_sha256'] = old.sha(text)
    old.require('SYNTHETIC' in text.upper() and 'LEXAUDIT' in text.upper(), 'Synthetic markers missing: '+r['path']+' '+r['locator'])
    old.require(not re.search(r'ground[ _-]*truth|answer[ _-]*key|expected[ _-]*findings|evaluation[ _-]*rubric',text,re.I), 'Potential evaluation leakage')
    parsed,warnings=anchor.extract(text)
    checked=old.inspect_result(parsed,text)
    base.update(fields={f:checked[f] if checked[f]['status']=='source_backed_candidate' else None for f in old.FIELDS},
                references=checked['reference_ids'], candidates=parsed, warnings=list(warnings), labeled_references={}, controls={})
    if r['method']!='ocr' or r['status']=='error': base['warnings'].append('Usable OCR status not established')
    kind=next((k for k in KINDS if k.casefold()==(value(base,'record_type') or '').casefold()),None)
    base['kind']=kind
    for label,pat in [('Document ID',r'LX-SCAN-\d+-\d+'),('Page record ID',r'LX-SCAN-\d+-\d+-P\d+'),('Service provider',r'[^\n\r]+?')]:
        base['controls'][label]=field(text,label,pat)
        if not base['controls'][label]: base['warnings'].append('Unresolved '+label)
    if kind:
        for label in anchor.SCHEMAS[kind][2]:
            base['labeled_references'][label]=field(text,label,anchor.ID)
            if not base['labeled_references'][label]: base['warnings'].append('Unresolved '+label)
        label,expected=STATUS.get(kind,('Currency','USD'))
        base['controls'][label]=field(text,label,r'[^\n\r]+?')
        if not base['controls'][label] or base['controls'][label]['value'].strip().casefold()!=expected.casefold():
            base['warnings'].append('Unresolved or unexpected '+label)
    return base

def cv(row,label):
    item=row['controls'].get(label) or row['labeled_references'].get(label)
    return item['value'].strip().upper() if item else None

def reconcile(records):
    groups=collections.defaultdict(list); unassigned=[]
    for row in records:
        tx=value(row,'transaction_id')
        if not tx: unassigned.append(row['path']+' '+row['locator'])
        else: groups[tx.upper()].append(row)
    # Identifiers used as primary references must not belong to multiple transactions.
    primary={'Invoice':'Invoice reference','Payment release':'Payment reference','Acceptance record':'Acceptance reference'}
    owners=collections.defaultdict(set); page_owners=collections.defaultdict(list)
    for tx,rs in groups.items():
        for r in rs:
            if r['kind'] in primary and cv(r,primary[r['kind']]): owners[cv(r,primary[r['kind']])].add(tx)
    for r in records:
        if cv(r,'Page record ID'): page_owners[cv(r,'Page record ID')].append(r)
    results=[]
    for tx,rs in sorted(groups.items()):
        kinds=collections.defaultdict(list)
        for r in rs: kinds[r['kind']].append(r)
        issues=[]
        for r in rs:
            issues.extend(f"{r['path']} {r['locator']}: {w}" for w in r['warnings'])
            if cv(r,'Page record ID') and len(page_owners[cv(r,'Page record ID')])>1: issues.append('Repeated page record identifier; no automatic deduplication')
            if r['kind'] in primary and len(owners.get(cv(r,primary[r['kind']]),()))>1: issues.append('Primary reference shared across transaction IDs')
        for k in KINDS:
            if len(kinds[k])!=1: issues.append(f'{k}: {len(kinds[k])} occurrences; expected one for this benchmark layout')
        if kinds.get(None): issues.append('Unclassified record in transaction')
        amounts={}; dates={}; difference=None
        if all(len(kinds[k])==1 for k in KINDS):
            inv,pay,acc,reg=[kinds[k][0] for k in KINDS]
            for label,participants in [('Invoice reference',(inv,pay,acc,reg)),('Payment reference',(pay,reg)),('Acceptance reference',(acc,reg)),('Service provider',(inv,pay,acc,reg))]:
                vals=[cv(r,label) for r in participants]
                if None in vals or len(set(vals))!=1: issues.append(label+' unresolved or inconsistent')
            for k in KINDS:
                r=kinds[k][0]; a=value(r,'amount'); d=value(r,'date')
                amounts[k]=old.amount(a) if a else None; dates[k]=d
                if amounts[k] is None or d is None: issues.append(k+' amount or date unresolved')
            if all(v is not None for v in amounts.values()):
                if len(set(amounts.values()))!=1: issues.append('Recorded amounts differ across document roles')
            if all(dates.values()):
                if dates['Payment release']<max(dates['Invoice'],dates['Acceptance record']): issues.append('Release precedes invoice or acceptance date')
                if dates['Transaction register']<dates['Payment release']: issues.append('Register predates release')
            if not issues and not unassigned: difference=str(Decimal(amounts['Payment release'])-Decimal(amounts['Invoice']))
        if unassigned: issues.append('Corpus contains unassigned pages; complete reconciliation blocked')
        results.append({'transaction_id':tx,'status':'consistent_recorded_values' if not issues else 'review_required',
            'recorded_amounts':amounts,'event_dates':dates,'release_minus_invoice':difference,
            'settlement_verified':False,'issues':sorted(set(issues)),
            'sources':[{k:r[k] for k in ('path','locator','document_id','text_sha256')} for r in rs]})
    return results,unassigned

def build(rows):
    records=[extract_row(r) for r in rows]; txs,unassigned=reconcile(records)
    good=[t for t in txs if t['status']=='consistent_recorded_values']
    totals=None
    if txs and len(good)==len(txs) and not unassigned:
        totals={k:str(sum((Decimal(t['recorded_amounts'][k]) for t in good),Decimal('0.00'))) for k in KINDS}
    summary={'pages':len(records),'documents':len({r['path'] for r in records}),'transaction_groups':len(txs),
             'consistent_transaction_groups':len(good),'review_transaction_groups':len(txs)-len(good),
             'unassigned_pages':len(unassigned),'pages_with_warnings':sum(bool(r['warnings']) for r in records),
             'recorded_amount_totals_by_role':totals,'verified_bank_settlements':0,'approved_reconciliations':0,'model_calls':0}
    return {'version':VERSION,'synthetic':True,'scope':'Four recognized layouts; recorded value consistency only; no bank settlement or completeness certification',
            'summary':summary,'records':records,'transactions':txs,'unassigned_pages':unassigned}

def score(report,rows,manifest):
    truth=json.loads(manifest.read_text()); old.require(truth.get('version')=='2.5.1-synthetic-scan-benchmark' and truth.get('synthetic') is True,'Wrong manifest')
    expected={(f['file'],f'page:{p["page"]}'):(f['sha256'],p) for f in truth['files'] for p in f['pages']}
    sources={(r['path'],r['locator']):r for r in rows}
    old.require(set(expected)==set(sources),'Manifest inventory differs from source inventory')
    fields=collections.Counter({f:0 for f in old.FIELDS}); hits=den=extras=perfect=0; issues=[]
    for r in report['records']:
        key=(r['path'],r['locator']); h,e=expected[key]; src=sources[key]
        old.require(h==src['sha256'],'Manifest source hash mismatch')
        matches,n,d,x=old.compare(r['candidates'],src['text'],old.expected_fields(key[0],e),e['reference_ids'])
        fields.update({k:int(v) for k,v in matches.items()});hits+=n;den+=d;extras+=x
        ok=all(matches.values()) and n==d and x==0
        perfect+=ok
        if not ok: issues.append({'page':key,'fields':[k for k,v in matches.items() if not v],'reference_hits':n,'reference_expected':d,'extras':x})
    # The generator is a clean control: every expected transaction has exactly one record of each kind.
    exp_tx=collections.defaultdict(dict)
    for (file,_),(_,e) in expected.items():
        kind=old.expected_fields(file,e)['record_type']; tx=e['transaction_id']
        old.require(kind not in exp_tx[tx],'Unexpected duplicate in clean-control manifest')
        exp_tx[tx][kind]=old.amount(e['amount'])
    matched_tx=0
    for t in report['transactions']:
        if t['status']=='consistent_recorded_values' and exp_tx.get(t['transaction_id'])==t['recorded_amounts']: matched_tx+=1
    return {'field_matches':dict(fields),'reference_matches':hits,'reference_expected':den,'extra_references':extras,
            'total_matches':sum(fields.values())+hits,'expected_checks':len(expected)*len(old.FIELDS)+den,
            'perfect_pages':perfect,'expected_pages':len(expected),'consistent_transaction_matches':matched_tx,
            'expected_transactions':len(exp_tx),'unexpected_transaction_groups':len(set(t['transaction_id'] for t in report['transactions'])-set(exp_tx)),
            'first_20_page_issues':issues[:20],'scope':'Clean synthetic control; no anomaly recall, bank settlement or generalization claim'}

class Tests(unittest.TestCase):
    def rows(self):
        return make_rows(1,1)
    def test_clean(self):
        r=build(self.rows()); self.assertEqual(r['summary']['consistent_transaction_groups'],1); self.assertEqual(r['summary']['recorded_amount_totals_by_role']['Invoice'],'2237.00')
    def test_missing(self): self.assertEqual(build(self.rows()[:-1])['summary']['review_transaction_groups'],1)
    def test_duplicate(self): self.assertEqual(build(self.rows()+self.rows()[:1])['summary']['review_transaction_groups'],1)
    def test_amount(self):
        r=self.rows();r[1]['text']=r[1]['text'].replace('$2,237.00','$9,000.00');self.assertIsNone(build(r)['transactions'][0]['release_minus_invoice'])
    def test_reference(self):
        r=self.rows();r[1]['text']=r[1]['text'].replace('LX-INV-0001','LX-INV-9999');self.assertEqual(build(r)['summary']['review_transaction_groups'],1)
    def test_status(self):
        r=self.rows();r[1]['text']=r[1]['text'].replace('Release status Released','Release status Pending');self.assertEqual(build(r)['summary']['review_transaction_groups'],1)
    def test_date(self):
        r=self.rows();r[1]['text']=r[1]['text'].replace('2026-05-01','2026-03-01');self.assertEqual(build(r)['summary']['review_transaction_groups'],1)
    def test_unassigned(self):
        r=self.rows();r[1]['text']=r[1]['text'].replace('Transaction ID','Unknown ID');self.assertIsNone(build(r)['summary']['recorded_amount_totals_by_role'])
    def test_no_settlement(self): self.assertFalse(build(self.rows())['transactions'][0]['settlement_verified'])
    def test_no_leakage(self):
        r=self.rows();r[0]['text']+='\nANSWER KEY';self.assertRaises(ValueError,build,r)
    def test_cross_transaction_collision(self):
        r=make_rows(1,2);r[4]['text']=r[4]['text'].replace('LX-INV-0002','LX-INV-0001');self.assertEqual(build(r)['summary']['review_transaction_groups'],2)
    def test_scale(self):
        r=build(make_rows(8,10));self.assertEqual(r['summary']['consistent_transaction_groups'],80);self.assertEqual(r['summary']['pages'],320)

def make_rows(groups,pages):
    # Tests only: generator-derived text fixtures, NOT actual OCR and NOT run inputs.
    from generate_scan_benchmark_v251 import page_data
    out=[]
    for g in range(1,groups+1):
        for n in range(1,pages+1):
            for k,kind in enumerate(KINDS):
                doc,pid,tx,details,_,_=page_data(g,n,k,pages)
                text='SYNTHETIC LEXAUDIT\n'+kind.upper()+'\nDocument ID: '+doc+'\nPage record ID: '+pid+'\nTransaction ID: '+tx+'\nService provider: Synthetic Tervaxi Relay Services LLC\n'+'\n'.join(a+' '+b for a,b in details)
                out.append(dict(path=doc+'.pdf',locator='page:'+str(n),document_id=doc,sha256=old.sha(doc),method='ocr',status='review',text=text))
    return out

def main():
    p=argparse.ArgumentParser(description=__doc__); s=p.add_subparsers(dest='cmd',required=True);s.add_parser('self-test')
    for cmd in ('run','score'):
        a=s.add_parser(cmd);a.add_argument('--db',type=Path,required=True);a.add_argument('--output',type=Path,default=Path('scan_reconciliation_v254.json'));a.add_argument('--confirm-synthetic',action='store_true',required=True)
        if cmd=='score':a.add_argument('--manifest',type=Path,default=Path('scan_v251_evaluation.json'))
    a=p.parse_args()
    if a.cmd=='self-test': return 0 if unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests)).wasSuccessful() else 1
    if a.cmd=='run': old.require(not a.output.exists(),'Output exists; refusing overwrite')
    rows=read_pages(a.db);report=build(rows)
    if a.cmd=='run':
        with a.output.open('x',encoding='utf-8') as f: json.dump(report,f,indent=2,ensure_ascii=False)
        print(json.dumps(report['summary'],indent=2)); print('Saved:',a.output)
    else:
        old.require(json.loads(a.output.read_text())==report,'Saved report differs from source-recomputed report')
        print(json.dumps(score(report,rows,a.manifest),indent=2))
    return 0
if __name__=='__main__': raise SystemExit(main())
