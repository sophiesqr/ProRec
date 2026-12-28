"""LexAudit synthetic eight-page pilot: deterministic OCR anchoring, no model calls.
Only the separate evaluation function reads the benchmark answer manifest.
"""
import argparse
import collections
import json
import re
import unittest
from pathlib import Path
from datetime import date
import local_extraction_pilot_v252 as old

VERSION = '2.5.3-alpha-source-anchor-pilot'
# Explicit adapters for the four synthetic scan layouts, never inferred from filenames.
SCHEMAS = {
    'Invoice': ('Amount invoiced','Invoice date',('Invoice reference','Agreement reference')),
    'Payment release': ('Amount released','Release date',('Payment reference','Invoice reference')),
    'Acceptance record': ('Accepted value','Acceptance date',('Acceptance reference','Invoice reference')),
    'Transaction register': ('Recorded amount','Register date',('Invoice reference','Payment reference','Acceptance reference')),
}
ID = r'LX-[A-Z]+-\d+'
MONEY = r'\$?\d+(?:,\d{3})*\.\d{2}'
DATE = r'\d{4}-\d{2}-\d{2}'

def matches(text, label, pattern):
    # A single complete line, with optional colon and horizontal whitespace.
    return list(re.finditer(r'^[ \t]*('+re.escape(label)+r')[ \t]*:?[ \t]+('+pattern+r')[ \t]*$',text,re.M|re.I))

def extract(text):
    result={f:None for f in old.FIELDS}; result['reference_ids']=[]; warnings=[]
    headings=[(k,m) for k in SCHEMAS for m in re.finditer(r'^[ \t]*('+re.escape(k)+r')[ \t]*$',text,re.M|re.I)]
    def one(label,pattern):
        hits=matches(text,label,pattern)
        if len(hits)!=1:
            warnings.append(f'{label}: {len(hits)} matching lines; unresolved');return None
        return hits[0]
    def item(m,group):
        return {'value':m.group(group),'quote':m.group(0).strip()}
    tx=one('Transaction ID',r'LX-TX-\d+')
    if tx: result['transaction_id']=item(tx,2)
    if len(headings)!=1:
        warnings.append(f'Document heading: {len(headings)} matching lines; unresolved');return result,warnings
    kind,h=headings[0]; result['record_type']=item(h,1)
    amount_label,date_label,ref_labels=SCHEMAS[kind]
    am=one(amount_label,MONEY); dt=one(date_label,DATE)
    if am and old.amount(am.group(2)) is not None:
        result['amount']=item(am,2); result['amount_role']=item(am,1)
    if dt:
        try: date.fromisoformat(dt.group(2))
        except ValueError: warnings.append('Invalid calendar date')
        else: result['date']=item(dt,2); result['date_role']=item(dt,1)
    for label in ref_labels:
        m=one(label,ID)
        if m: result['reference_ids'].append(item(m,2))
    # Reuse strict source check, not a relaxed validation rule.
    checked=old.inspect_result(result,text)
    for field in old.FIELDS:
        if result[field] is not None and checked[field]['status']!='source_backed_candidate':
            raise ValueError('Internal anchor failure: '+field)
    if any(r['status']!='source_backed_candidate' for r in checked['reference_ids']): raise ValueError('Internal reference anchor failure')
    return result,warnings

def raw_value(item):
    return item.get('value') if isinstance(item,dict) else item if isinstance(item,str) else None

def agreement(raw,parsed):
    agreed=[]; disagree=[]; recovered=[]
    for f in old.FIELDS:
        v=raw_value(raw[f]); d=raw_value(parsed[f]);
        if d is None: continue
        if not isinstance(v,str): recovered.append(f)
        elif old.canonical(f,v)==old.canonical(f,d): agreed.append(f)
        else: disagree.append(f)
    raw_refs={old.normalized(v) for i in raw['reference_ids'] if isinstance((v:=raw_value(i)),str)}
    parsed_refs={old.normalized(i['value']) for i in parsed['reference_ids']}
    return {'model_values_reanchored':agreed,'model_values_disagree':disagree,'fields_supplied_by_rules_only':recovered,'references_reanchored':sorted(raw_refs&parsed_refs),'references_supplied_by_rules_only':sorted(parsed_refs-raw_refs),'model_references_not_supported_by_adapter':sorted(raw_refs-parsed_refs)}

def build(db,pilot):
    pages={(r['path'],r['locator']):r for r in old.pages(db)}
    lines=[json.loads(l) for l in pilot.read_text().splitlines() if l.strip()]
    old.require(lines and lines[0]=={'version':old.VERSION,'model':old.MODEL,'planned_pages':8,'synthetic':True},'Wrong pilot header')
    seen=set(); records=[]
    for row in lines[1:]:
        key=(row['path'],row['locator']);old.require(key in pages and key not in seen,'Unknown or duplicate source');seen.add(key);r=pages[key]
        old.require(row['status']=='screened' and row['text_sha256']==old.sha(r['text']) and row['sha256']==r['sha256'] and row['document_id']==r['document_id'],'Original pilot source binding failed')
        old.inspect_result(row['raw'],r['text'])
        parsed,warnings=extract(r['text']); records.append({'path':key[0],'locator':key[1],'document_id':r['document_id'],'sha256':r['sha256'],'text_sha256':row['text_sha256'],'rule_candidates':parsed,'source_checks':old.inspect_result(parsed,r['text']),'warnings':warnings,'model_comparison':agreement(row['raw'],parsed)})
    old.require(seen==set(pages),'Incomplete original pilot')
    return {'version':VERSION,'synthetic':True,'scope':'Eight pages; layout-specific source candidates, not approved financial findings','records':records},pages

def evaluate(report,pages,manifest):
    # This function is downstream of extraction; expected answers never construct candidates.
    truth=json.loads(manifest.read_text());old.require(truth.get('version')=='2.5.1-synthetic-scan-benchmark' and truth.get('synthetic') is True,'Wrong evaluation manifest')
    expected={(f['file'],f'page:{p["page"]}'):(f['sha256'],p) for f in truth['files'] for p in f['pages']}
    fields=collections.Counter({f:0 for f in old.FIELDS}); ref_hits=ref_total=extras=perfect=reanchored=rules_only=disagree=0;issues=[]
    for row in report['records']:
        key=(row['path'],row['locator']);r=pages[key];old.require(expected[key][0]==r['sha256'],'Manifest binding failed');e=expected[key][1]
        hit,n,den,extra=old.compare(row['rule_candidates'],r['text'],old.expected_fields(key[0],e),e['reference_ids'])
        fields.update({f:int(v) for f,v in hit.items()});ref_hits+=n;ref_total+=den;extras+=extra;perfect+=int(all(hit.values()) and n==den and extra==0)
        a=row['model_comparison'];reanchored+=len(a['model_values_reanchored'])+len(a['references_reanchored']);rules_only+=len(a['fields_supplied_by_rules_only'])+len(a['references_supplied_by_rules_only']);disagree+=len(a['model_values_disagree'])
        if not all(hit.values()) or n!=den or extra or row['warnings']:issues.append({'page':key,'incorrect_or_missing':[f for f,v in hit.items() if not v],'warnings':row['warnings'],'reference_hits':n,'reference_expected':den,'extra_references':extra})
    return {'pages':len(report['records']),'rule_field_matches':dict(fields),'rule_reference_matches':ref_hits,'rule_reference_expected':ref_total,'rule_extra_references':extras,'rule_total_matches':sum(fields.values())+ref_hits,'expected_checks':len(report['records'])*len(old.FIELDS)+ref_total,'perfect_rule_pages':perfect,'model_answers_reanchored':reanchored,'missing_model_answers_supplied_by_rules':rules_only,'model_fields_disagreeing_with_rules':disagree,'issues':issues,'model_calls':0,'approved_reconciliations':0}

class Tests(unittest.TestCase):
    def text(self,k='Invoice'):
        a,d,refs=SCHEMAS[k];return '\n'.join([k.upper(),'Transaction ID: LX-TX-0001',a+' $2,237.00',d+' 2026-04-01']+[f'{r} LX-REF-{i}' for i,r in enumerate(refs)])
    def test_layouts(self):
        for k in SCHEMAS:
            x,w=extract(self.text(k));self.assertFalse(w);self.assertEqual(x['record_type']['value'].casefold(),k.casefold());self.assertEqual(x['amount_role']['value'],SCHEMAS[k][0]);self.assertEqual(len(x['reference_ids']),len(SCHEMAS[k][2]))
    def test_colon(self): self.assertEqual(extract(self.text().replace('Amount invoiced ','Amount invoiced: '))[0]['amount']['value'],'$2,237.00')
    def test_duplicate(self): self.assertIsNone(extract(self.text()+'\nAmount invoiced $9,000.00')[0]['amount'])
    def test_wrong_role(self): self.assertIsNone(extract(self.text().replace('Amount invoiced','Amount released'))[0]['amount'])
    def test_ambiguous_heading(self): self.assertIsNone(extract(self.text()+'\nPAYMENT RELEASE')[0]['record_type'])
    def test_invalid_date(self): self.assertIsNone(extract(self.text().replace('2026-04-01','2026-02-30'))[0]['date'])
    def test_quoted_reference(self): self.assertIsNone(extract(self.text().replace('Transaction ID:', 'Quoted Transaction ID:'))[0]['transaction_id'])
    def test_missing_ref(self): self.assertEqual(len(extract(self.text().replace('Invoice reference','Other reference'))[0]['reference_ids']),1)
    def test_disagreement(self):
        x,_=extract(self.text()); raw=dict(x);raw['amount_role']={'value':'Amount released','quote':'invented'};self.assertIn('amount_role',agreement(raw,x)['model_values_disagree'])
    def test_bare_value(self):
        x,_=extract(self.text());raw=dict(x);raw['date_role']='Invoice date';self.assertIn('date_role',agreement(raw,x)['model_values_reanchored'])

def main():
    ap=argparse.ArgumentParser(description=__doc__);s=ap.add_subparsers(dest='cmd',required=True);s.add_parser('self-test');r=s.add_parser('run');r.add_argument('--db',type=Path,required=True);r.add_argument('--pilot',type=Path,default=Path('scan_local_pilot_v252.jsonl'));r.add_argument('--manifest',type=Path,default=Path('scan_v251_evaluation.json'));r.add_argument('--output',type=Path,default=Path('scan_anchor_pilot_v253.json'));r.add_argument('--confirm-synthetic',action='store_true',required=True);a=ap.parse_args()
    if a.cmd=='self-test':return 0 if unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests)).wasSuccessful() else 1
    old.require(not a.output.exists(),'Output exists; refusing overwrite');report,pages=build(a.db,a.pilot);report['evaluation']=evaluate(report,pages,a.manifest)
    with a.output.open('x') as f:json.dump(report,f,indent=2)
    print(json.dumps(report['evaluation'],indent=2));print('Saved:',a.output);return 0
if __name__=='__main__':raise SystemExit(main())
