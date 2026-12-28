"""LexAudit 2.3.7.6-alpha: request scope and production review supplement.
Offline, synthetic only. Conservative candidate matching; never certifies completeness.
"""
import argparse, json, re, unittest, tempfile, hashlib
from pathlib import Path
from collections import Counter
from datetime import date
import normalize_candidates_v237 as n
import reconcile_procedure_v2374 as p
import report_integrated_v2375 as report

VERSION='2.3.7.6-alpha-scope-review'
MONTH='(?:'+n.MONTH+')'
# Explicit closed ranges only. A shared terminal year is supported, not guessed across New Year.
RANGES=[rf'({MONTH}\s+\d{{1,2}})(?:,?\s+(\d{{4}}))?\s+through\s+({MONTH}\s+\d{{1,2}}),?\s+(\d{{4}})',rf'(\d{{1,2}}\s+{MONTH})(?:\s+(\d{{4}}))?\s+through\s+(\d{{1,2}}\s+{MONTH})\s+(\d{{4}})']
def window(text):
    found=[]
    for pat in RANGES:
        for m in re.finditer(pat,text,re.I):
            a=n.date_value(m[1]+' '+(m[2] or m[4]));b=n.date_value(m[3]+' '+m[4])
            if a and b and a<=b:found.append((a,b))
    return found[0] if len(found)==1 else None

def date_status(d,w):
    if not d or not w:return 'date_scope_unresolved'
    return 'within_stated_window' if w[0]<=d<=w[1] else 'outside_stated_window'

def ids(t):return {m.group().casefold() for m in n.ID.finditer(t)}
def has(t,pattern):return bool(re.search(pattern,t,re.I))
def whole(ch):return p.source_ref(ch,0,len(ch['source_text']))
def short_ref(ch,pattern):
    m=re.search(pattern,ch['source_text'],re.I|re.M)
    return p.source_ref(ch,m.start(),m.end()) if m else None

def analyze(c,fin,pr):
    chunks={ch['chunk_id']:ch for ch in c['chunks']}; obs=pr['observations']; bykind=lambda k:[o for o in obs if o['kind']==k]
    layout={r['chunk_id']:r['layout'] for r in pr['coverage']}
    def srcs(o):return [chunks[k] for k in dict.fromkeys(r['chunk_id'] for r in o['evidence'])]
    def linked(o,keys):return any(ids(ch['source_text']) & keys for ch in srcs(o))
    items=[]; outside=[]; policies=[]
    requests=bykind('request_item_text')
    # Do not conflate numbered items from multiple requests.
    request_chunks={o['evidence'][0]['chunk_id'] for o in requests}
    if len(request_chunks)>1:raise ValueError('Multiple request chunks require separate scope review')
    for req in requests:
        t=req['requested_text']; keys=ids(t); w=window(t); matches=[]; gaps=[]
        def add(role,status,refs,**fields):
            if not refs:raise ValueError('Missing source evidence')
            matches.append(dict(role=role,status=status,evidence=refs,**fields))
        def gap(role,reason):gaps.append(dict(role=role,reason=reason))
        def dated(role,refs,d,**fields):add(role,date_status(d,w),refs,date=d,**fields)
        if has(t,r'\b(?:policy|directive|instruction)\b'):
            ps=[ch for ch in chunks.values() if layout.get(ch['chunk_id'])=='policy' and ids(ch['source_text']) & keys]
            for ch in ps:
                m=re.search(r'(?:Date / effective date|Effective)\s+('+n.DATE.pattern+r')',ch['source_text'],re.I)
                d=n.date_value(m[1]) if m else None
                issue=re.search(r'\bIssue\s+(\d+)\b',ch['source_text'],re.I)
                add('policy_version','version_supplied_history_unverified',[whole(ch)],effective_date=d,issue=int(issue[1]) if issue else None)
                policies.append(dict(item=req['item'],effective_date=d,issue=int(issue[1]) if issue else None))
                if d and w and d>w[0]:gap('policy_history','Supplied version takes effect after window begins; earlier coverage not established.')
                if issue and int(issue[1])>1:gap('policy_history','Earlier numbered issue not established by this supplied version.')
            if not ps:gap('policy_version','No matching recognized policy source.')
            gap('policy_history','Complete revision history not independently established.')
        if has(t,r'\boriginal executed\b'):
            # Match only agreement identity anchors, not a mere reference in another agreement.
            ags=[o for o in bykind('agreement_identity') if o['agreement'].casefold() in keys]
            for a in ags:
                k=a['agreement']; dated('original_agreement',a['evidence'],a['agreement_date'],record=k)
                for o in bykind('printed_page_inventory'):
                    if o['agreement']==k:
                        add('printed_pages','missing_printed_pages' if o['missing'] else 'recognized_pages_present',o['evidence'],record=k,present=o['present'],missing=o['missing'])
                        if o['missing']:gap('signature_pages','Printed pages absent; execution not established by supplied pages.')
                signs=[o for o in bykind('signature_markers_present') if o['agreement']==k]
                for o in signs:add('signature_markers','markers_present_not_authenticated',o['evidence'],record=k)
                if not signs:gap('execution','No recognized signature markers for requested original agreement.')
                attachments=[o for o in bykind('agreement_attachment_present') if o['agreement']==k]
                for o in attachments:add('attachment','attachment_candidate',o['evidence'],record=k,title=o['title'])
                wanted=re.findall(r'\b(?:Exhibit|Schedule)\s+[A-Z]\b',t,re.I)
                for label in wanted:
                    if not any(o['title'].casefold().startswith(label.casefold()) for o in attachments):gap('attachment','Requested '+label+' not recognized.')
            if not ags:gap('original_agreement','No matching original agreement identity recognized.')
            for a in bykind('agreement_identity'):
                if a['agreement'].casefold() not in keys and date_status(a['agreement_date'],w)=='outside_stated_window':
                    outside.append(dict(item=req['item'],record=a['agreement'],agreement_date=a['agreement_date'],status='different_agreement_identifier_and_date_outside_window',evidence=req['evidence']+a['evidence']))
        if has(t,r'\b(?:amendment|variations?)\b') and not (has(t,r'Exclude later amendments') and not has(t,r'\bProvide the executed\b')):
            auth=[o for o in bykind('authorization_chronology') if o['record'].casefold() in keys]
            for o in auth:
                dated('authorization',o['evidence'],o['authorization_date'],record=o['record'])
                if o['execution_date']:
                    # Explicit execution date plus signature markers in same recognized source only.
                    signrefs=[]
                    for ch in srcs(o):
                        if len(re.findall(r'/s/',ch['source_text']))>=2:signrefs.append(whole(ch))
                    if signrefs and o['execution_status']=='execution_date_recorded':dated('signed_variation_candidate',o['evidence']+signrefs,o['execution_date'],record=o['record'])
                    else:gap('execution','Recorded execution does not establish supplied signed instrument: '+o['record'])
                else:gap('execution','Signed instrument not established by authorization: '+o['record'])
                for g in bykind('variation_execution_evidence_gap'):
                    if g['record']==o['record']:add('variation_signature_gap','signature_sheet_absent_from_export',g['evidence'],record=g['record'])
            if not auth:gap('authorization','No explicitly requested approval or variation anchor recognized.')
            # Explicit request for executed instrument with no matching signed candidate.
            if not any(m['role']=='signed_variation_candidate' for m in matches):gap('signed_instrument','No signed amendment or variation recognized for this item.')
            for o in bykind('instrument_not_furnished')+bykind('reported_not_located'):
                if ids(' '.join(r['quote'] for r in o['evidence'])) & keys:add('custody_statement',o['kind'],o['evidence'])
        if has(t,r'\b(?:invoice|bill)\b'):
            groups=[g for g in fin['groups'] if g['bill_key'] in keys]
            for g in groups:
                k=g['bill_key']; b=g['original_bill']
                if b:dated('original_bill',b['evidence'],b['date'],record=b['bill'])
                else:gap('original_bill','Original bill not recognized: '+k)
                for role,rows in [('payment_record',g['releases']),('credit_record',g['credits']),('clearing_record',g['clearing_matches'])]:
                    for r in rows:dated(role,r['evidence'],r['date'],record=r.get('release') or r.get('credit') or r.get('trace'),record_status=r.get('status'))
                if not g['releases']:gap('payment_record','No recognized payment records for '+k)
                if has(t,r'\b(?:credits|adjustments)\b') and not g['credits']:gap('adjustment_history','No recognized credit records; absence does not establish no adjustments.')
                if has(t,r'\b(?:bank reversal|settlement)\b') and not g['clearing_matches']:gap('clearing_history','No recognized matched clearing records.')
                for o in bykind('whole_record_withholding'):
                    if k in {x.casefold() for x in o['source_identifiers']}:
                        add('disclosure_register','whole_record_withholding_reported',o['evidence'],bill=k,partial_not_prepared=o['partial_not_prepared'],field_basis_missing=o['field_basis_missing'])
                        gap('disclosure','Original bill not supplied by a register; review basis and releasable portions.')
                if has(t,r'\b(?:acceptance|inspection|correspondence)\b'):
                    for o in bykind('hold_or_exception_requested'):
                        if o['bill'].casefold()==k:
                            dated('acceptance_correspondence',o['evidence'],o['warning_date'],bill=k)
                            for ch in srcs(o):
                                ref=short_ref(ch,r'(?:cannot\s+locate a signed inspection or acceptance record|Final acceptance has not been located)')
                                if ref:add('acceptance_search_statement','reported_not_located',[ref],bill=k)
                    for o in bykind('interim_not_final_acceptance'):
                        if linked(o,{k}):add('inspection_record','interim_not_final',o['evidence'],bill=k)
                    for o in bykind('reported_noncreation'):
                        if k in ids(' '.join(r['quote'] for r in o['evidence'])):add('custody_statement','reported_noncreation',o['evidence'],bill=k)
                        elif linked(o,{k}):add('custody_context','noncreation_statement_in_response_mentioning_bill_review_association',o['evidence']+[whole(ch) for ch in srcs(o)],bill=k)
                    gap('final_acceptance','No recognized signed final acceptance linked to this bill; verify creation/search and exceptions.')
                gap('transaction_history','Completeness of requested payment/adjustment history not established by supplied records.')
            if not groups:gap('bill_matching','No recognized bill group for explicit requested identifiers.')
        for m in matches:
            if m['status']=='outside_stated_window':gap(m['role'],'Recognized source date lies outside stated request window.')
            if m['status']=='date_scope_unresolved':gap(m['role'],'Date or request range unresolved.')
        if not w:gap('date_scope','No single supported explicit date range recognized.')
        items.append(dict(item=req['item'],text=t,window=list(w) if w else None,requested_identifiers=sorted(keys),matches=matches,gaps=gaps,status='documented_candidates_with_unresolved_requirements' if matches and gaps else 'candidate_matches_completeness_unverified' if matches else 'review_required_no_recognized_matches',request_evidence=req['evidence']))
    return dict(items=items,outside_agreements=outside,policy_versions=policies,closure_statements=bykind('reported_closure'),counts=dict(request_items=len(items),parsed_date_windows=sum(x['window'] is not None for x in items),items_with_matches=sum(bool(x['matches']) for x in items),items_with_gaps=sum(bool(x['gaps']) for x in items),source_match_rows=sum(len(x['matches']) for x in items),different_agreements_outside_date_window=len(outside),completeness_certifications=0,semantic_approvals=0))

def render(c,result):
    ev=report.Evidence(c); lines=['# LexAudit '+VERSION+' — scope supplement','', '**SYNTHETIC / FICTIONAL — CANDIDATE REVIEW ONLY**','','This is a supplement to the integrated report, not a replacement. Matches are layout-dependent and do not establish completeness, responsiveness under law, authenticity or semantic approval. Dates refer to the recorded event type, not a general determination of legal scope. Unknown and absent from recognized sources are not equivalent to nonexistent.','']
    for x in result['items']:
        lines.extend([f"## Request item {x['item']}",'',report.text(x['text'])+ev.cite(x['request_evidence']),'','Stated date window: '+report.text(x['window'])+'. Assessment: '+report.text(x['status']), ''])
        for m in x['matches']:
            lines.append('- '+report.text(m['role'])+' — '+report.text(m['status'])+'; '+'; '.join(report.label(k)+': '+report.text(v) for k,v in m.items() if k not in ('role','status','evidence'))+ev.cite(m['evidence']))
        for g in x['gaps']:lines.append('- Review required: '+report.text(g['role'])+' — '+report.text(g['reason']))
        lines.append('')
    lines.extend(['## Other agreements — date and identity controls',''])
    for a in result['outside_agreements']:lines.append(f"- {report.text(a['record'])}: agreement date {a['agreement_date']}; different identifier and outside the date window of item {a['item']}. Do not substitute for requested agreement. Service-period scope not adjudicated."+ev.cite(a['evidence']))
    lines.extend(['','## Custodian closure statements',''])
    for o in result['closure_statements']:lines.append('- Reported closure, not verified completeness: '+report.text(o['evidence'][0]['quote'])+ev.cite(o['evidence']))
    lines.extend(['','## Evidence appendix',''])
    for eid,r in ev.rows.values():lines.extend([f"### {eid} — {report.text(r['document_id'])} / {report.text(r['source_locator'])}",f"Chunk {r['chunk_id']}; offsets {r['start']}–{r['end']} (end exclusive).",'', '    '+json.dumps(r['quote'],ensure_ascii=False),''])
    return '\n'.join(lines)+'\n',dict(result['counts'],evidence_instances=ev.instances,unique_evidence_spans=len(ev.rows))

def build(a):
    pr=p.build(a.input,a.candidates,a.identity,a.events,a.finance)
    if pr!=json.loads(Path(a.procedure).read_bytes()):raise ValueError('Procedural artifact differs from recomputed upstream evidence')
    c=json.loads(Path(a.candidates).read_bytes());fin=json.loads(Path(a.finance).read_bytes())
    return render(c,analyze(c,fin,pr))

class Tests(unittest.TestCase):
    def test_month_first(self):self.assertEqual(window('June 1 through July 31, 2025'),('2025-06-01','2025-07-31'))
    def test_day_first(self):self.assertEqual(window('1 January 2024 through 31 January 2026'),('2024-01-01','2026-01-31'))
    def test_month_first_year(self):self.assertEqual(window('January 1, 2024 through August 31, 2026'),('2024-01-01','2026-08-31'))
    def test_invalid_range(self):self.assertIsNone(window('December 1 through January 31, 2025'))
    def test_boundary(self):self.assertEqual(date_status('2025-01-01',('2025-01-01','2025-01-31')),'within_stated_window')
    def test_outside(self):self.assertEqual(date_status('2024-12-31',('2025-01-01','2025-01-31')),'outside_stated_window')
    def test_unknown(self):self.assertEqual(date_status(None,('2025-01-01','2025-01-31')),'date_scope_unresolved')
    def test_identifier_collision(self):self.assertFalse(ids('AB-1') & ids('AB-1X'))
    def test_no_certification(self):self.assertEqual(analyze(dict(chunks=[]),dict(groups=[]),dict(observations=[],coverage=[]))['counts']['completeness_certifications'],0)
    def test_no_overwrite(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'a.md';report.save(path,'original')
            with self.assertRaises(FileExistsError):report.save(path,'changed')
            self.assertEqual(path.read_text(),'original')
    def test_register_not_bill(self):
        t='Bill B-1 dated 1 March through 30 June 2025'; ch=dict(chunk_id='c',document_id='d',source_locator='page:1',source_text=t,source_text_sha256=hashlib.sha256(t.encode()).hexdigest());ref=whole(ch)
        g=dict(bill_key='b-1',original_bill=None,releases=[],credits=[],clearing_matches=[])
        pr=dict(coverage=[],observations=[dict(kind='request_item_text',item=1,requested_text=t,evidence=[ref]),dict(kind='whole_record_withholding',source_identifiers=['B-1'],partial_not_prepared=True,field_basis_missing=True,evidence=[ref])]);r=analyze(dict(chunks=[ch]),dict(groups=[g]),pr)['items'][0];self.assertNotIn('original_bill',[m['role'] for m in r['matches']]);self.assertIn('original_bill',[m['role'] for m in r['gaps']])

def main():
    parser=argparse.ArgumentParser(description=__doc__);sub=parser.add_subparsers(dest='cmd',required=True);sub.add_parser('self-test');r=sub.add_parser('run')
    for k in ('input','candidates','identity','events','finance','procedure','output'):r.add_argument('--'+k,required=True)
    r.add_argument('--confirm-synthetic',action='store_true');a=parser.parse_args()
    if a.cmd=='self-test':unittest.main(argv=['self-test'],verbosity=2);return
    if not a.confirm_synthetic:parser.error('--confirm-synthetic required')
    try:
        md,counts=build(a);report.save(a.output,md);print(VERSION+' | no model calls');print(json.dumps(counts,indent=2));print('Saved:',a.output)
    except (ValueError,OSError,KeyError,TypeError,AssertionError) as e:parser.exit(1,f'STOPPED: {e}\n')
if __name__=='__main__':main()
