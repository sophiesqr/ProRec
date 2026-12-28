"""LexAudit V2.3.7.5-alpha: integrated synthetic candidate report.
Recomputes upstream artifacts; never reads evaluation keys, calls models, or approves semantics.
"""
import argparse, hashlib, json, unittest, tempfile
from pathlib import Path
from collections import Counter
from decimal import Decimal
import normalize_candidates_v237 as n
import reconcile_procedure_v2374 as p

VERSION='2.3.7.5-alpha'

def load(path): return json.loads(Path(path).read_bytes())
def label(k): return k.replace('_',' ').capitalize()
def text(x):
    if x is None:return 'Unknown / not established'
    if isinstance(x,bool):return 'Yes' if x else 'No'
    if isinstance(x,list):return ', '.join(text(y) for y in x) if x else 'None identified'
    return str(x).replace('\n',' ').replace('\r',' ').replace('`','\\`').replace('<','&lt;').replace('>','&gt;').replace('|','\\|')
def money(x):return 'Unknown / not established' if x is None else f'${Decimal(x):,.2f}'

class Evidence:
    def __init__(self,c):
        self.chunks={x['chunk_id']:x for x in c['chunks']}; self.rows={}; self.instances=0
    def cite(self,refs):
        keys=[]
        for r in refs:
            ch=self.chunks[r['chunk_id']]; a,z=r['start'],r['end']; t=ch['source_text']; h=hashlib.sha256(t.encode()).hexdigest()
            if not (type(a) is int and type(z) is int and 0<=a<z<=len(t) and t[a:z]==r['quote'] and r['document_id']==ch['document_id'] and r['source_locator']==ch['source_locator'] and r.get('source_text_sha256',h)==h==ch['source_text_sha256']):raise ValueError('Evidence offset, locator or hash mismatch')
            key=(r['chunk_id'],a,z)
            if key not in self.rows:self.rows[key]=(f'E{len(self.rows)+1:03}',r)
            keys.append(self.rows[key][0]);self.instances+=1
        if not keys:raise ValueError('Observation lacks evidence')
        return ' ['+', '.join(dict.fromkeys(keys))+']'
    def whole(self,member):
        ch=self.chunks[member['chunk_id']]
        if any(member[k]!=ch[k] for k in ('document_id','source_locator')):raise ValueError('Duplicate locator mismatch')
        return p.source_ref(ch,0,len(ch['source_text']))
    def alias(self,a):
        return dict(a['evidence'],**{k:a[k] for k in ('chunk_id','document_id','source_locator')})

def render(c,i,f,pr):
    ev=Evidence(c); lines=['# LexAudit integrated candidate report — '+VERSION,'','**SYNTHETIC FICTIONAL RECORDS ONLY — NOT SEMANTICALLY APPROVED.**','','## Coverage and limitations','',f"- {len(c['chunks'])} source chunks; {len(c['assertions'])} extracted assertions retained upstream.",f"- Financial layouts: {text(json.dumps(f['counts']['layout_coverage'],sort_keys=True))}.",f"- Procedural layouts: {text(json.dumps(pr['counts']['layout_coverage'],sort_keys=True))}.",f"- Recognized financial parse failures: {f['counts']['parse_failures']}; conflicting keys: {f['counts']['conflicting_keys']}.",'- Source offsets verified against the extraction export, not physical PDFs. Layout recognition is incomplete; unknown is not zero. No request completeness, general scope filtering, legal compliance or full bank-history certification. No semantic approval.','- Source evidence appears in the appendix; E numbers refer to exact stored quotations. Unrecognized layouts require review.','','## Financial reconciliation — provisional recognized-source arithmetic','']
    def emit(s): lines.append(s)
    def row(r):
        fields=[f'{label(k)}: {money(v) if k in ("amount","original","revised","net") else text(v)}' for k,v in r.items() if k not in ('kind','evidence')]
        emit('- '+text(r['kind']).capitalize()+': '+'; '.join(fields)+ev.cite(r['evidence']))
    for g in f['groups']:
        emit('### '+text(g['bill_key'].upper())); emit('')
        rs=([g['original_bill']] if g['original_bill'] else [])+g['credits']+g['releases']+g['clearing_matches']
        refs=[r for x in rs for r in x['evidence']]
        emit('Status: '+text(g['status'])+ev.cite(refs));emit('')
        for k in ('original_amount','adjusted_amount_due','gross_recorded_releases','pending_excluded','gross_release_minus_adjusted_due','net_settled_for_matched_releases','net_settlement_minus_adjusted_due'):
            emit('- '+label(k)+': '+money(g[k]))
        for b in g['blockers']+g['settlement_limitations']:emit('- Review limitation: '+text(b))
        emit('');emit('Recognized records:')
        for r in rs:row(r)
        # Explicit bill key cross-link only; do not substitute a register amount for an original bill.
        matches=[o for o in pr['observations'] if o['kind']=='whole_record_withholding' and g['bill_key'] in [k.casefold() for k in o['source_identifiers']]]
        for o in matches:
            emit('- Disclosure cross-reference: the register records whole-record withholding for this explicit bill key. Register amount '+money(o['amount'])+'; original bill is not supplied by this register. No inferred balance or excess.'+ev.cite(o['evidence']))
        emit('')
    if not f['groups']:emit('No recognized financial groups; not a clean financial finding.');emit('')
    emit('## Identity and repeated-record controls');emit('')
    emit(f"Repeated release rows excluded by financial adapter: {f['counts']['duplicate_release_rows_excluded']}. Identical source-text groups below are not proof of byte-identical PDFs.")
    for g in i['identical_source_text_groups']:
        refs=[ev.whole(m) for m in g['members']]
        if len(refs)<2 or any(hashlib.sha256(r['quote'].encode()).hexdigest()!=g['source_text_sha256'] for r in refs):raise ValueError('Repeated text mismatch')
        emit('- Identical extracted text: '+', '.join(text(m['document_id']+' / '+m['source_locator']) for m in g['members'])+ev.cite(refs))
    for g in i['identity_review_queue']:
        emit('- Ambiguous vendor reference '+text(g['vendor_reference'])+'; competing record anchors '+text(g['competing_record_anchors'])+'. Do not merge; candidate identity only.'+ev.cite([ev.alias(a) for a in g['alias_candidates']]))
    emit('');emit('## Contractual and procedural observations');emit('')
    requests=[]; follow=[]
    prompts={'printed_page_inventory':'Obtain missing printed pages and verify execution if a gap is recorded.','variation_execution_evidence_gap':'Request the missing signature sheet and execution history.','instrument_not_furnished':'Request the signed instrument or documented custody disposition.','reported_not_located':'Request search details and any subsequently located record.','reported_noncreation':'Confirm the reported noncreation with the responsible unit; distinguish it from a search failure.','reported_closure':'Reconcile each request item and unresolved record before treating production as complete.','whole_record_withholding':'Request the specific withholding basis and assessment of releasable portions.','recorded_release_after_hold_request':'Seek acceptance, written exception and complete transfer history; chronology alone does not establish a violation.','internal_policy_thresholds':'Confirm the policy version history and applicable date coverage.'}
    for o in pr['observations']:
        if o['kind']=='request_item_text':requests.append(o);continue
        r=ev.cite(o['evidence']);fields=[f'{label(k)}: {money(v) if k in ("amount","prior","increase","stated_revised") else text(v)}' for k,v in o.items() if k not in ('kind','evidence','semantic_status')]
        if o['kind'] in ('reported_noncreation','reported_not_located','reported_closure','instrument_not_furnished'):
            fields.insert(0,'Source statement: '+text(o['evidence'][0]['quote']))
        emit('- **'+label(o['kind'])+'** — '+('; '.join(fields) if fields else 'Recorded source statement')+r)
        if o['kind'] in prompts and (o['kind']!='printed_page_inventory' or o['missing']):follow.append((prompts[o['kind']],r))
    emit('');emit('## Request inventory — not assessed for completeness');emit('')
    for o in sorted(requests,key=lambda o:o['item']):emit(f"- Item {o['item']}: {text(o['requested_text'])} — not assessed."+ev.cite(o['evidence']))
    if not requests:emit('No request items recognized; scope remains unresolved.')
    emit('');emit('## Suggested human follow-up — not findings');emit('')
    for s,r in follow:emit('- '+s+r)
    emit('- Review all unsupported layouts and check whether additional records change the provisional calculations. Verify original files and all extracted assertions before reliance.');emit('')
    emit('## Evidence appendix');emit('')
    for eid,r in ev.rows.values():
        emit(f"### {eid} — {text(r['document_id'])} / {text(r['source_locator'])}")
        emit(f"Chunk {text(r['chunk_id'])}; character offsets {r['start']}–{r['end']} (end exclusive).")
        emit('');emit('Source quotation (JSON string, escaped for safe display):');emit('')
        # Indented code avoids interpreting untrusted document text as report markup.
        emit('    '+json.dumps(r['quote'],ensure_ascii=False));emit('')
    counts=dict(chunks=len(c['chunks']),assertions=len(c['assertions']),financial_groups=len(f['groups']),procedural_observations=len(pr['observations']),request_items=len(requests),identity_ambiguities=len(i['identity_review_queue']),identical_text_groups=len(i['identical_source_text_groups']),evidence_instances=ev.instances,unique_evidence_spans=len(ev.rows),semantically_approved=0)
    return '\n'.join(lines)+'\n',counts

def build(source,candidates,identity,events,finance,procedure):
    expected=p.build(source,candidates,identity,events,finance)
    if expected!=load(procedure):raise ValueError('Procedural artifact differs from recomputed upstream evidence')
    return render(load(candidates),load(identity),load(finance),expected)

def save(path,report):
    with Path(path).open('x',encoding='utf-8') as stream:stream.write(report)

class Tests(unittest.TestCase):
    def setUp(self):
        t='Example source text';self.ch=dict(chunk_id='c',document_id='d',source_locator='page:1',source_text=t,source_text_sha256=hashlib.sha256(t.encode()).hexdigest());self.c=dict(chunks=[self.ch],assertions=[]);self.r=p.source_ref(self.ch,0,7)
        self.i=dict(identical_source_text_groups=[],identity_review_queue=[]);self.f=dict(groups=[],counts=dict(layout_coverage={},parse_failures=0,conflicting_keys=0,duplicate_release_rows_excluded=0));self.pr=dict(observations=[],counts=dict(layout_coverage={}))
    def test_offset(self):self.assertEqual(Evidence(self.c).cite([self.r]),' [E001]')
    def test_bad_offset(self):
        with self.assertRaises(ValueError):Evidence(self.c).cite([dict(self.r,start=1)])
    def test_bad_locator(self):
        with self.assertRaises(ValueError):Evidence(self.c).cite([dict(self.r,source_locator='page:2')])
    def test_bad_hash(self):
        with self.assertRaises(ValueError):Evidence(self.c).cite([dict(self.r,source_text_sha256='bad')])
    def test_empty_ref(self):
        with self.assertRaises(ValueError):Evidence(self.c).cite([])
    def test_dedup(self):
        e=Evidence(self.c);e.cite([self.r,self.r]);self.assertEqual((len(e.rows),e.instances),(1,2))
    def test_unknown_money(self):self.assertEqual(money(None),'Unknown / not established')
    def test_scope(self):
        self.pr['observations']=[dict(kind='request_item_text',item=1,requested_text='A',evidence=[self.r])];r,k=render(self.c,self.i,self.f,self.pr);self.assertIn('not assessed',r);self.assertEqual(k['request_items'],1)
    def test_no_approval(self):self.assertEqual(render(self.c,self.i,self.f,self.pr)[1]['semantically_approved'],0)
    def test_empty_finance(self):self.assertIn('not a clean financial finding',render(self.c,self.i,self.f,self.pr)[0])
    def test_no_overwrite(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'report.md';save(path,'original')
            with self.assertRaises(FileExistsError):save(path,'new')
            self.assertEqual(path.read_text(),'original')

def main():
    parser=argparse.ArgumentParser(description=__doc__);sub=parser.add_subparsers(dest='cmd',required=True);sub.add_parser('self-test');r=sub.add_parser('run')
    for k in ('input','candidates','identity','events','finance','procedure','output'):r.add_argument('--'+k,required=True)
    r.add_argument('--confirm-synthetic',action='store_true');a=parser.parse_args()
    if a.cmd=='self-test':unittest.main(argv=['self-test'],verbosity=2);return
    if not a.confirm_synthetic:parser.error('--confirm-synthetic required')
    try:
        report,counts=build(a.input,a.candidates,a.identity,a.events,a.finance,a.procedure);save(a.output,report);print('LexAudit '+VERSION+' integrated candidate report | no model calls');print(json.dumps(counts,indent=2));print('Saved:',a.output)
    except (ValueError,OSError,KeyError,TypeError,AssertionError) as e:parser.exit(1,f'STOPPED: {e}\n')
if __name__=='__main__':main()
