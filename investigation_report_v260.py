"""LexAudit 2.6.0: consolidated offline synthetic investigative report.
Two separate input routes; never merge matters or read scoring manifests.
"""
import argparse
import hashlib
import json
import re
import tempfile
import unittest
from pathlib import Path
import reconcile_scans_v254 as scan
import normalize_candidates_v237 as norm
import resolve_identity_v2371 as ident
import reconcile_finance_v2373 as finance
import reconcile_procedure_v2374 as procedure
import report_integrated_v2375 as integrated
import reconcile_scope_v2376 as scope
import reconcile_controls_v2377 as controls
import consolidate_followups_v244 as followups

VERSION = '2.6.0-alpha-investigation-report'
LEAK = re.compile(r'ground[ _-]*truth|answer[ _-]*key|expected[ _-]*findings|evaluation[ _-]*rubric',re.I)

def safe(s):
    return str(s).replace('&','&amp;').replace('<','&lt;').replace('>','&gt;').replace('|','\\|').replace('\n',' ').replace('\r',' ').replace('`','\\`')

def actions(issue):
    if '0 occurrences' in issue:
        return 'Request the '+issue.split(':',1)[0].lower()+' for this transaction, or a documented explanation of its absence.'
    if 'occurrences; expected one' in issue or 'Repeated page record' in issue:
        return 'Request the complete original record series, distinct transfer references, corrections and bank clearing or reversal records; distinguish copies from separate events.'
    if 'amounts differ' in issue:
        return 'Request the original invoice, adjustments, release authorization and independent clearing or return records; reconcile the difference.'
    if 'precedes' in issue or 'predates' in issue:
        return 'Request original dated approvals, acceptance records, payment instructions and any documented exception; verify chronology.'
    if 'shared across transaction' in issue or 'reference unresolved or inconsistent' in issue:
        return 'Request original reference-linked records and a register explaining the identifier conflict; do not merge transactions.'
    if 'Release status' in issue:
        return 'Request the final disposition, authorization, clearing evidence and any cancellation or return; do not treat pending as paid.'
    return 'Inspect the cited source pages and request clarification or a complete, legible original as needed.'

def scan_report(rows):
    r=scan.build(rows); s=r['summary']; idx={(x['path'],x['locator']):x for x in rows}
    lines=['# LexAudit — consolidated investigative report', '', 'SYNTHETIC DEVELOPMENT ONLY | '+VERSION,'', '## Executive summary','',
           f"- {s['documents']} documents; {s['pages']} pages; {s['transaction_groups']} transaction groups.",
           f"- {s['consistent_transaction_groups']} consistent recorded-value groups; {s['review_transaction_groups']} groups requiring review.",
           f"- {s['unassigned_pages']} unassigned pages; {s['pages_with_warnings']} pages with extraction warnings.",
           '- No confirmed bank settlement, concealment, statutory violation or formal approval. Consistency is not proof of completeness.','', '## Financial totals','']
    if s['recorded_amount_totals_by_role'] is None:
        lines+=['Aggregate totals withheld because unresolved discrepancies prevent reliable combined figures.','']
    else:
        for k,v in s['recorded_amount_totals_by_role'].items():lines.append('- '+safe(k)+': '+integrated.money(v))
        lines+=['','Amounts by role are alternative records of transactions, not additive payments.','']
    lines+=['## Priority transaction review','']; count=0; refs=0
    for t in r['transactions']:
        if t['status']!='review_required':continue
        count+=1;lines+=['### '+safe(t['transaction_id']),'','Recorded discrepancies (candidate observations):','']
        for issue in t['issues']:lines.append('- '+safe(issue))
        lines+=['','Recorded amounts by role (not settled totals):','']
        for k,v in t['recorded_amounts'].items():lines.append('- '+safe(k)+': '+integrated.money(v))
        if not t['recorded_amounts']:lines.append('- Not established: incomplete or multiple record roles.')
        lines+=['','Suggested follow-up requests (review before sending):','']
        for a in dict.fromkeys(actions(i) for i in t['issues']):lines.append('- '+a)
        lines+=['','Source pages — exact stored OCR text, JSON-escaped:','']
        for e in t['sources']:
            row=idx[e['path'],e['locator']]; text=row['text'] or ''
            if scan.old.sha(text)!=e['text_sha256'] or row['document_id']!=e['document_id']:raise ValueError('Source mismatch')
            refs+=1;lines.extend([safe(e['path'])+' / '+safe(e['locator'])+' — text SHA-256: `'+e['text_sha256']+'`','','    '+json.dumps(text,ensure_ascii=False),''])
    if not count:lines+=['No review groups identified by these layout-specific checks. This does not certify completeness.','']
    lines+=['## Unassigned source pages','']+[ '- '+safe(x) for x in r['unassigned_pages']]+(['None identified.'] if not r['unassigned_pages'] else [])
    lines+=['','## All transaction groups','','| Transaction | Status | Source pages |','|---|---|---|']
    for t in r['transactions']:
        lines.append('| '+safe(t['transaction_id'])+' | '+safe(t['status'].replace('_',' '))+' | '+safe('; '.join(e['path']+' '+e['locator'] for e in t['sources']))+' |')
    lines+=['','## Production and statutory checklist','', 'Not assessed on this scan route: no request/response evidence export supplied. Do not infer compliance or noncompliance.','', '## Scope and limitations','', 'Known scan layouts only. Page citations refer to stored OCR, not an independent reading of the page image. In the CLI, source PDF bytes are rehashed against the ingestion database; authenticity, complete custody and accuracy of OCR are not certified. No model calls, evaluation manifest access, requests sent or automatic approvals.','']
    return '\n'.join(lines),dict(s,review_groups_reported=count,review_source_page_references=refs,requests_sent=0)

def semantic_report(raw,hypothetical=False):
    data=json.loads(raw);c=norm.build(data)
    if any(LEAK.search(ch['source_text']) for ch in c['chunks']):raise ValueError('Potential evaluation leakage')
    i=ident.analyze(c,norm.digest(c)); f=finance.reconcile(c); p=procedure.analyze(c,f)
    q=followups.analyze(c,hypothetical)
    main,m=integrated.render(c,i,f,p); sc,sm=scope.render(c,scope.analyze(c,f,p)); co,cm=controls.render(c,p,None)
    text='\n'.join(['# LexAudit — consolidated investigative report','', 'SYNTHETIC DEVELOPMENT ONLY | '+VERSION,'', '## Executive summary','',f"- {m['chunks']} source chunks; {m['assertions']} extracted assertions; {m['financial_groups']} recognized financial groups.",f"- {m['request_items']} recognized request items; {q['counts']['request_bundles']} follow-up bundles.",'- Financial arithmetic is provisional and layout-dependent. Read the limitations before relying on any figure. No physical file rehash on this route. No approved reconciliation or established violation.','', 'Source export SHA-256: `'+hashlib.sha256(raw).hexdigest()+'`','', 'Each component has its own evidence appendix; E identifiers are local to that section. Do not equate them across sections.','', '---','',main,'---','',sc,'---','',co,'---','',followups.render(q)])
    return text,dict(chunks=m['chunks'],assertions=m['assertions'],financial_groups=m['financial_groups'],request_items=m['request_items'],agreement_candidates=cm['agreement_candidates'],upstream_leads=q['counts']['upstream_leads'],request_bundles=q['counts']['request_bundles'],priority_review_bundles=q['counts']['priority_review_bundles'],semantic_approvals=0,legal_violations_found=0,requests_sent=0,model_calls=0)

def save(path,text):
    with Path(path).open('x',encoding='utf-8') as f:f.write(text)

class Tests(unittest.TestCase):
    def test_clean(self):
        t,s=scan_report(scan.make_rows(1,1));self.assertEqual(s['review_groups_reported'],0);self.assertIn('$2,237.00',t)
    def test_missing(self):
        t,s=scan_report(scan.make_rows(1,1)[1:]);self.assertIn('Request the invoice',t);self.assertIn('Aggregate totals withheld',t);self.assertEqual(s['review_source_page_references'],3)
    def test_duplicate(self):
        r=scan.make_rows(1,1);t,s=scan_report(r+[dict(r[1],path='other.pdf')]);self.assertIn('distinguish copies from separate events',t)
    def test_no_settlement(self):
        t,s=scan_report(scan.make_rows(1,1));self.assertEqual(s['verified_bank_settlements'],0);self.assertIn('Not assessed on this scan route',t)
    def test_scale(self):
        t,s=scan_report(scan.make_rows(8,10));self.assertEqual(s['transaction_groups'],80)
    def test_semantic(self):
        t,s=semantic_report(json.dumps(norm.fixture()).encode());self.assertEqual(s['assertions'],2);self.assertEqual(s['requests_sent'],0);self.assertIn('scope supplement',t)
    def test_leakage(self):
        d=norm.fixture();d[0]['input'][0]['text']+='\nANSWER KEY';self.assertRaises(ValueError,semantic_report,json.dumps(d).encode())
    def test_no_overwrite(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'report.md';save(p,'first');self.assertRaises(FileExistsError,save,p,'second');self.assertEqual(p.read_text(),'first')
    def test_qualification(self):
        t,s=semantic_report(json.dumps(norm.fixture()).encode(),True);self.assertIn('hypothetical',t);self.assertEqual(s['legal_violations_found'],0)

def main():
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='cmd',required=True);sub.add_parser('self-test')
    for cmd in ('scan','semantic'):
        a=sub.add_parser(cmd);a.add_argument('--output',type=Path,required=True);a.add_argument('--confirm-synthetic',action='store_true',required=True)
        if cmd=='scan':a.add_argument('--db',type=Path,required=True)
        else:a.add_argument('--input',type=Path,required=True);a.add_argument('--hypothetical-louisiana',action='store_true')
    a=p.parse_args()
    if a.cmd=='self-test':return 0 if unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests)).wasSuccessful() else 1
    try:
        if a.output.exists():raise FileExistsError('Output already exists')
        t,s=scan_report(scan.read_pages(a.db)) if a.cmd=='scan' else semantic_report(a.input.read_bytes(),a.hypothetical_louisiana)
        save(a.output,t);print(VERSION+' | no model calls');print(json.dumps(s,indent=2));print('Saved:',a.output)
    except (ValueError,OSError,KeyError,TypeError,AssertionError) as e:p.exit(1,'STOPPED: '+str(e)+'\n')
    return 0
if __name__=='__main__':raise SystemExit(main())
