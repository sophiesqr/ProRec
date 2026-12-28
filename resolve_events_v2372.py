"""LexAudit 2.3.7.2-alpha: source-local event and relationship candidates.
Offline synthetic development only. No canonical event merges, sums or semantic approvals.
Requires normalize_candidates_v237.py, resolve_identity_v2371.py, batch_analyze_v211.py.
"""
import argparse, hashlib, json, re, tempfile, unittest, copy
from pathlib import Path
from collections import Counter, defaultdict
import normalize_candidates_v237 as n
import resolve_identity_v2371 as identity

VERSION='2.3.7.2-alpha-event-review'

def phrase(s): return re.sub(r'[_-]+',' ',s).casefold()
def has(s,p): return bool(re.search(p,s,re.I))

def classify(a):
    # Nonexclusive hypotheses. Read subject, predicate and value, not identifier prefixes.
    s,p,v=(phrase(a[k]) for k in ('subject','predicate','value'))
    t=' '.join((s,p,v)); q=phrase(a['evidence']['quote']); both=t+' '+q
    if has(p,r'\b(requested|asks?|asked|seeks?)\b') and not has(t,r'\bhold\b') or has(s,r'\b(public records request|requester correspondence)\b'):
        return ['request_scope'],'request_or_scope'
    if has(both,r'\b(?:hold (?:the )?(?:payment|release)|hold (?:the )?\$|obtain (?:a )?written exception|exception instructions)\b'):
        return ['hold_or_exception_request'],'request_or_scope'
    kinds=[]
    for kind,pattern in [
        ('credit_adjustment',r'\b(?:credit\w*|refund\w*|adjustment\w*)\b'),
        ('bank_return',r'\b(?:returned|reversal\w*|reversed)\b'),
        ('bank_settlement',r'\b(?:settle\w*|clearing)\b'),
        ('payment_release',r'\b(?:payment|release\w*|disburse\w*|transfer\w*|voucher)\b'),
        ('invoice_or_bill',r'\b(?:invoice|bill|billed|billing)\b'),
        ('authorization',r'\b(?:approv\w*|authoriz\w*|certif\w*)\b'),
        ('execution',r'\b(?:execut\w*|sign\w*)\b'),
        ('work_activity',r'\b(?:commenc\w*|work (?:start\w*|begin\w*|performed)|service date|performed|serviced)\b'),
        ('acceptance_or_inspection',r'\b(?:accept\w*|inspect\w*|functional test)\b'),
        ('production_or_custody',r'\b(?:withh\w*|disclos\w*|retain\w*|furnish\w*|enclos\w*|locat\w*|creat\w*|transmi\w*|dispatch\w*|produc\w*|clos\w*)\b'),
        ('contract_ceiling',r'\b(?:ceiling|maximum compensation|(?:prior|previous|revised|proposed|authorized|original) maximum)\b')]:
        if has(t,pattern): kinds.append(kind)
    # Qualifiers are deliberately conservative; a negative/conditional claim is not a positive event.
    if has(both,r'\b(?:not|never|no|unable|cannot|could not|unverified|pending|not entered)\b'):
        stance='qualified_or_negative'
    elif has(both,r'\b(?:subject to|proposed|to be executed|would|if|unless|draft)\b'):
        stance='conditional_or_future'
    elif has(p,r'\b(?:requires?|must|shall|conditions?|prohibits?|limited|requirements?)\b'):
        stance='rule_or_condition'
    elif has(p,r'\b(?:reports?|reported|recorded|relays?)\b'):
        stance='reported_or_recorded'
    else: stance='assertion_unreviewed'
    return kinds,stance

def event_rows(c,i):
    chunks={x['chunk_id']:x for x in c['chunks']}
    ambiguous={x['vendor_reference'] for x in i['identity_review_queue']}
    out=[]; untyped=[]; by_group=defaultdict(list)
    for a in c['assertions']:
        kinds,stance=classify(a)
        if not kinds:
            untyped.append(a['assertion_id']);continue
        ch=chunks[a['chunk_id']]; ev=a['evidence']; assert ch['source_text'][ev['start']:ev['end']]==ev['quote']
        # Preserve every typed occurrence with original field and source support.
        # The upstream parser discards monetary signs; preserve raw spelling, forbid arithmetic.
        literals=copy.deepcopy(a['typed_literals'])
        # Include literal occurrences present in the quote but omitted by the claim (e.g., return date).
        quote_literals=[x for x in ch['source_literals'] if ev['start']<=x['start'] and x['end']<=ev['end']]
        keys=sorted({x['value'].casefold() for x in literals if x['kind']=='identifier' and x['support']!='literal_not_located'})
        row=dict(event_candidate_id='EVT-'+n.digest([a['assertion_id'],kinds])[:32],assertion_id=a['assertion_id'],chunk_id=a['chunk_id'],document_id=a['document_id'],source_locator=a['source_locator'],subject=a['subject'],predicate=a['predicate'],value=a['value'],event_kind_hints=kinds,stance_hint=stance,claim_literals=literals,quote_literals=quote_literals,source_backed_identifier_keys=keys,ambiguous_identifier_keys=sorted(set(keys)&ambiguous),source_text_sha256=ch['source_text_sha256'],evidence=ev,semantic_status='not_reviewed',eligible_for_reconciliation=False)
        out.append(row);by_group[(a['chunk_id'],a['subject'])].append(row['event_candidate_id'])
    # Candidate links only across release/clearing claims, never coalesce amounts or identities.
    release=[r for r in out if 'payment_release' in r['event_kind_hints'] and r['stance_hint'] not in ('request_or_scope','rule_or_condition','qualified_or_negative','conditional_or_future')]
    clearing=[r for r in out if set(r['event_kind_hints'])&{'bank_return','bank_settlement'} and r['stance_hint'] not in ('request_or_scope','rule_or_condition','conditional_or_future') and has(phrase(r['predicate']),r'\b(?:was settled|was returned|settled on|returned in full)\b')]
    links=[]
    for a in release:
        for b in clearing:
            if a['chunk_id']==b['chunk_id']:continue
            shared=sorted((set(a['source_backed_identifier_keys']) & set(b['source_backed_identifier_keys']))-ambiguous)
            if not shared: continue
            links.append(dict(link_id='LINK-'+n.digest([a['event_candidate_id'],b['event_candidate_id'],shared])[:32],release_candidate_id=a['event_candidate_id'],clearing_candidate_id=b['event_candidate_id'],shared_identifier_keys=shared,status='unresolved_shared_identifier_only',eligible_for_reconciliation=False))
    groups=[dict(group_id='EVGROUP-'+n.digest([cid,s])[:32],chunk_id=cid,subject=s,event_candidate_ids=ids,status='exact_local_subject_not_resolved_event') for (cid,s),ids in by_group.items()]
    return dict(version=VERSION,synthetic_only=True,input_content_sha256=c['input_content_sha256'],counts=dict(assertions_processed=len(c['assertions']),event_candidates=len(out),assertions_without_event_hints=len(untyped),local_event_groups=len(groups),kind_hint_counts=dict(Counter(k for r in out for k in r['event_kind_hints'])),stance_hint_counts=dict(Counter(r['stance_hint'] for r in out)),release_clearing_link_candidates=len(links),canonical_events_resolved=0,semantic_verdicts_completed=0,reconciliations_completed=0),event_candidates=out,untyped_assertion_ids=untyped,local_event_groups=groups,release_clearing_link_candidates=links,identity_review_queue=i['identity_review_queue'],identical_source_text_groups=i['identical_source_text_groups'],limitations=['Each candidate is an assertion, not a distinct real-world event; multiple kinds and duplicate source copies may coexist. Never count or sum these as transactions.','Kind and stance hints are heuristic; a qualified claim can describe a positive event with a separate limitation. No positive semantic verdicts.','Shared identifier links are review candidates only, not resolved trace matches; vendor-reference collisions are excluded from links.','Amounts retain upstream unsigned lexical values and raw source spellings; no arithmetic or accounting sign inference is permitted.','Local groups use exact subject strings only. Full source text remains in the candidate artifact. No external data or evaluation keys used.'])

def build(source,candidate,identity_path):
    cb=Path(candidate).read_bytes(); ib=Path(identity_path).read_bytes()
    expected=identity.build(source,candidate); actual=json.loads(ib)
    if expected!=actual: raise ValueError('Identity artifact differs from recomputed source and candidates')
    out=event_rows(json.loads(cb),actual)
    out['candidate_file_sha256']=hashlib.sha256(cb).hexdigest();out['identity_file_sha256']=hashlib.sha256(ib).hexdigest();return out

def fixture():
    d=n.fixture();c=d[0]['input'][0];r=d[0]['output']['chunk_results'][0]
    rows=[('Release Q-1 trace T-1','was recorded as released on','20 Mar 2025; $10.00','Q-1 T-1 20 Mar 2025 $10.00'),('Release Q-2 trace T-2','was recorded as released on','21 Mar 2025; $10.00','Q-2 T-2 21 Mar 2025 $10.00'),('Release ledger','total','$20.00','Release ledger total $20.00'),('Voucher Q-3','does not certify','Bank settlement','Voucher Q-3 does not certify bank settlement'),('Credit C-1','credits overbilled material','$5.00','Credit C-1 $5.00'),('Variation A-1','approved subject to execution','$8.00','Variation A-1 approved subject to execution $8.00'),('RQ-1','requested payment records','Q-1','RQ-1 requested payment records Q-1')]
    c['text']='\n'.join(x[3] for x in rows);r['facts']=[dict(category='financial',subject=s,predicate=p,value=v,evidence_quote=q) for s,p,v,q in rows]
    c2=dict(chunk_id='c2',document_id='d2',source_locator='page:1',text='T-1 Returned in full 22 Mar 2025; no net settlement $0.00');r2=dict(chunk_id='c2',document_id='d2',source_locator='page:1',status='extracted',notes=[],facts=[dict(category='financial',subject='Trace T-1',predicate='was returned in full',value='No net settlement; $0.00',evidence_quote=c2['text'])]);d[0]['input'].append(c2);d[0]['output']['chunk_results'].append(r2);return d
class Tests(unittest.TestCase):
    def result(self):
        c=n.build(fixture());return event_rows(c,identity.analyze(c,'test'))
    def test_coverage(self):
        r=self.result();self.assertEqual(r['counts']['event_candidates']+r['counts']['assertions_without_event_hints'],8)
    def test_separate_rows(self):
        r=self.result();self.assertEqual(len({x['event_candidate_id'] for x in r['event_candidates']}),8)
    def test_qualifier(self):self.assertEqual(self.result()['event_candidates'][3]['stance_hint'],'qualified_or_negative')
    def test_conditional(self):self.assertEqual(self.result()['event_candidates'][5]['stance_hint'],'conditional_or_future')
    def test_request(self):self.assertEqual(self.result()['event_candidates'][6]['event_kind_hints'],['request_scope'])
    def test_credit(self):self.assertIn('credit_adjustment',self.result()['event_candidates'][4]['event_kind_hints'])
    def test_return_date(self):self.assertIn('2025-03-22',[x['value'] for x in self.result()['event_candidates'][-1]['quote_literals']])
    def test_link(self):self.assertEqual([x['shared_identifier_keys'] for x in self.result()['release_clearing_link_candidates']],[['t-1']])
    def test_no_approval(self):self.assertTrue(all(not x['eligible_for_reconciliation'] for x in self.result()['event_candidates']))
    def test_tamper(self):
        with tempfile.TemporaryDirectory() as td:
            s,c,i=[Path(td)/x for x in ('s','c','i')];s.write_text(json.dumps(fixture())); d=n.build(fixture());d['input_file_sha256']=hashlib.sha256(s.read_bytes()).hexdigest();n.save(c,d);e=identity.build(s,c);e['counts']['canonical_entities_resolved']=1;n.save(i,e);self.assertRaises(ValueError,build,s,c,i)
    def test_no_overwrite(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'o';n.save(p,{});self.assertRaises(FileExistsError,n.save,p,{})

def main():
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='cmd',required=True);sub.add_parser('self-test');r=sub.add_parser('run')
    for k in ('input','candidates','identity','output'):r.add_argument('--'+k,required=True)
    r.add_argument('--confirm-synthetic',action='store_true');a=p.parse_args()
    if a.cmd=='self-test':unittest.main(argv=['self-test'],verbosity=2);return
    if not a.confirm_synthetic:p.error('--confirm-synthetic required')
    try:
        out=build(a.input,a.candidates,a.identity);n.save(a.output,out);print('V2.3.7.2-alpha event review | no model calls');print(json.dumps(out['counts'],indent=2));print('Saved:',a.output)
    except (ValueError,OSError,KeyError,TypeError,AssertionError) as e:p.exit(1,f'STOPPED: {e}\n')
if __name__=='__main__':main()
