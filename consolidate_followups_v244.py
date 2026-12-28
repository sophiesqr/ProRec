"""LexAudit 2.4.4: offline synthetic-only follow-up review queue.
Recomputes three upstream screens. Bundles overlapping evidence by topic, never resolves identity.
"""
import argparse, json, hashlib, re, tempfile, unittest
from pathlib import Path
from collections import Counter, defaultdict
import normalize_candidates_v237 as n
import investigative_gaps_v241 as gaps
import investigative_patterns_v242 as patterns
import compliance_checklist_v243 as checklist

VERSION='2.4.4-alpha-followup-queue'
TOPICS={
 'execution':'Complete agreements, variations and execution evidence',
 'acceptance_release':'Acceptance, inspection and payment exception records',
 'withholding':'Withholding decisions and releasable copies',
 'closure':'Item-by-item production disposition',
 'response_history':'Request and response history',
 'attachment':'Referenced attachments and originals',
 'custody':'Record location, search and creation history',
 'authorization':'Authorization chronology and earlier approvals',
 'creation_conflict':'Clarification of opposing creation statements',
 'active_use':'Active-use certification and availability',
}
HIGH={'work_before_recorded_authorization','release_after_documented_hold_request','whole_withholding_with_review_gap','opposing_explicit_creation_statements','printed_agreement_page_gap','variation_signature_sheet_gap','closure_with_reported_unresolved_items'}

def topic(kind,rule,refs):
    text=' '.join(e['quote'] for e in refs).casefold()
    if kind=='work_before_recorded_authorization':return 'authorization'
    if kind=='opposing_explicit_creation_statements':return 'creation_conflict'
    if kind in ('reported_closure','closure_with_reported_unresolved_items'):return 'closure'
    if kind=='attachment_reference':return 'attachment'
    if rule=='44:35(A)':return 'response_history'
    if rule=='44:33(B)(1)':return 'active_use'
    if rule=='44:32(D)' or kind in ('reported_whole_record_withholding','partial_release_or_basis_not_documented','whole_withholding_with_review_gap'):return 'withholding'
    if kind in ('release_after_documented_hold_request','acceptance_search_and_noncreation_statements'):return 'acceptance_release'
    if kind in ('printed_agreement_page_gap','variation_signature_sheet_gap','existence_or_execution_unresolved'):return 'execution'
    if re.search(r'\b(?:signature sheet|signature page|signed instrument|execution date)\b',text):return 'execution'
    if re.search(r'\b(?:acceptance|inspection certificate)\b',text):return 'acceptance_release'
    return 'custody'

def key(e):return (e['chunk_id'],e['start'],e['end'])
def unique_refs(refs):return list({key(e):e for e in refs}.values())
def overlaps(a,b):return a['chunk_id']==b['chunk_id'] and max(a['start'],b['start'])<min(a['end'],b['end'])
def combine(c, g, p, h):
    if any(x['input_content_sha256']!=c['input_content_sha256'] for x in (g,p,h)):raise ValueError('Upstream content fingerprint mismatch')
    by={ch['chunk_id']:ch for ch in c['chunks']}; rows=[]; used=set()
    for layer, items, idkey in [('gap',g['leads'],'lead_id'),('pattern',p['patterns'],'pattern_id'),('checklist',h['cases'],'case_id')]:
        for x in items:
            ident=x[idkey]; rule=x.get('rule'); primary=x['evidence']; fields=x.get('fields',[])
            if ident in used or not primary or not x['followup'].strip():raise ValueError('Duplicate or empty upstream lead')
            used.add(ident)
            extra=x.get('other_literal_mentions',[])+[e for f in fields for e in f['evidence']]
            for e in primary+extra:
                ch=by[e['chunk_id']]
                if not (0<=e['start']<e['end']<=len(ch['source_text'])) or e!=gaps.ref(ch,e['start'],e['end']):raise ValueError('Evidence mismatch')
            rows.append(dict(id=ident,layer=layer,kind=x['kind'],topic=topic(x['kind'],rule,primary),rule=rule,followup=x['followup'],qualification=x.get('summary',x.get('qualification','Statutory trigger and field status require review.')),primary=primary,extra=extra,fields=fields,priority=1 if x['kind'] in HIGH else 2))
    # Union only compatible topics with overlapping primary source spans. Never merge based on a shared ID or same page alone.
    parents=list(range(len(rows)))
    def root(i):
        while parents[i]!=i:
            parents[i]=parents[parents[i]];i=parents[i]
        return i
    buckets=defaultdict(list)
    for i,x in enumerate(rows):
        for e in x['primary']:buckets[(x['topic'],e['chunk_id'])].append((e['start'],e['end'],i))
    for spans in buckets.values():
        # Sorted interval components; overlap is strict (adjacency is insufficient).
        stop=-1; leader=None
        for start,end,i in sorted(spans):
            if leader is None or start>=stop:leader=i;stop=end
            else:parents[root(i)]=root(leader);stop=max(stop,end)
    groups=defaultdict(list)
    for i,x in enumerate(rows):groups[root(i)].append(x)
    queue=[]
    for members in groups.values():
        actions=defaultdict(list)
        for x in members:actions[x['followup']].append(x['id'])
        ev=unique_refs([e for x in members for e in x['primary']+x['extra']]); ident=members[0]['topic']
        queue.append(dict(bundle_id='REQ-'+n.digest(sorted(x['id'] for x in members))[:20],topic=ident,title=TOPICS[ident],priority=min(x['priority'] for x in members),status='review_before_request',actions=[dict(text=t,lead_ids=ids) for t,ids in actions.items()],leads=members,evidence=ev))
    queue.sort(key=lambda x:(x['priority'],x['topic'],x['bundle_id']))
    if Counter(x['id'] for b in queue for x in b['leads'])!=Counter(x['id'] for x in rows):raise ValueError('Lead preservation failure')
    allrefs=unique_refs([e for b in queue for e in b['evidence']])
    return dict(version=VERSION,synthetic_only=True,input_content_sha256=c['input_content_sha256'],jurisdiction_context=h['jurisdiction_context'],authority_source_checked_on=h['source_checked_on'],authority_rules=h['rules'],counts=dict(chunks_screened=len(by),upstream_leads=len(rows),gap_leads=len(g['leads']),pattern_leads=len(p['patterns']),checklist_cases=len(h['cases']),request_bundles=len(queue),priority_review_bundles=sum(b['priority']==1 for b in queue),routine_review_bundles=sum(b['priority']==2 for b in queue),distinct_action_lines=sum(len(b['actions']) for b in queue),repeated_action_lines_consolidated=len(rows)-sum(len(b['actions']) for b in queue),evidence_instances=sum(len(b['evidence']) for b in queue),unique_evidence_spans=len(allrefs),confirmed_concealment_findings=0,legal_violations_found=0,completeness_certifications=0,requests_sent=0),bundles=queue)

def analyze(c,hypothetical=False):return combine(c,gaps.analyze(c),patterns.analyze(c),checklist.assess(c,hypothetical))

def esc(s):return str(s).replace('&','&amp;').replace('<','&lt;').replace('>','&gt;')
def render(r):
    counts=r['counts']; lines=['# LexAudit — Consolidated follow-up review queue','SYNTHETIC DEVELOPMENT ONLY | '+VERSION,'','**Review before sending.** These are candidate requests, not findings of missing records, wrongdoing, statutory violation or concealment. Nothing has been sent.','',f"Context: {r['jurisdiction_context']}. Statutory research snapshot checked {r['authority_source_checked_on']}; historical applicability not verified. Checklist requests remain conditional.",'',f"Input content SHA-256: `{r['input_content_sha256']}`",'',f"{counts['upstream_leads']} upstream leads grouped into {counts['request_bundles']} review bundles; {counts['distinct_action_lines']} distinct action lines within bundles.",'','Priority 1 = potentially material documented pattern or execution gap; Priority 2 = other clarification. Priority is not a probability of concealment. Bundles may include separate records; overlapping text is not proof of identity. No matches does not certify completeness.','']
    for b in r['bundles']:
        lines += [f"## Priority {b['priority']} — {b['title']}",f"Bundle `{b['bundle_id']}` | {len(b['leads'])} upstream leads",'']
        for a in b['actions']:lines+=['- '+esc(a['text'])+' ('+', '.join(a['lead_ids'])+')']
        lines+=['','**Lead-specific qualifications and checklist fields**','']
        for x in b['leads']:
            lines+=['- `'+x['id']+'` — '+esc(x['kind'].replace('_',' '))+': '+esc(x['qualification'])]
            if x['rule']:
                rule=x['rule'];lines+=['  - [La. R.S. '+rule+']('+r['authority_rules'][rule]['url']+') — '+esc(r['authority_rules'][rule]['note'])]
                for f in x['fields']:lines+=['  - '+esc(f['label'])+': '+esc(f['status'].replace('_',' '))]
            lines+=['  - Evidence: '+', '.join('`'+e['chunk_id']+':'+str(e['start'])+'–'+str(e['end'])+'`' for e in unique_refs(x['primary']+x['extra']))]
        lines+=['','**Source evidence**','']
        for e in b['evidence']:
            lines += [f"Source `{e['document_id']}` · `{e['source_locator']}` · `{e['chunk_id']}` · offsets {e['start']}–{e['end']}",'']+['> '+esc(s) for s in e['quote'].splitlines()]+['']
    lines+=['## Limitations','', 'Uses existing pattern-based screens and layout adapters. Unsupported layouts, unrecognized references, cross-document links and unknown extraction coverage may be missed. Distinct source spans or different topics are intentionally not consolidated automatically. Literal attachment mentions are not proof of production. Review the original request and all source files before sending. No legal conclusions or certified completeness.','']
    return '\n'.join(lines)

def save(path,text):
    with Path(path).open('x',encoding='utf-8') as f:f.write(text)

class Tests(unittest.TestCase):
    def pack(self, entries, text='Signature sheet could not be located. Another record could not be located.'):
        c=gaps.fake(text); ch=c['chunks'][0]; ls=[]; ps=[]; hs=[]
        for i,(layer,kind,a,z,action,rule) in enumerate(entries):
            d=dict(kind=kind,followup=action,evidence=[gaps.ref(ch,a,z)],fields=[],rule=rule)
            if layer=='gap':d['lead_id']='GAP-'+str(i);ls.append(d)
            elif layer=='pattern':d['pattern_id']='PAT-'+str(i);ps.append(d)
            else:d['case_id']='CHK-'+str(i);hs.append(d)
        return c,dict(input_content_sha256='test',leads=ls),dict(input_content_sha256='test',patterns=ps),dict(input_content_sha256='test',cases=hs,jurisdiction_context='hypothetical_Louisiana_screening_only',source_checked_on=checklist.CHECKED,rules=checklist.RULES)
    def test_overlap(self):
        r=combine(*self.pack([('gap','reported_search_failure',0,37,'a',None),('checklist','failed_search_trigger_unresolved',0,37,'b','44:34')]))
        self.assertEqual(r['counts']['request_bundles'],1);self.assertEqual(r['counts']['upstream_leads'],2)
    def test_different_topics(self):
        r=combine(*self.pack([('gap','reported_search_failure',0,37,'a',None),('gap','reported_closure',0,37,'b',None)]));self.assertEqual(r['counts']['request_bundles'],2)
    def test_disjoint(self):
        r=combine(*self.pack([('gap','reported_search_failure',0,37,'a',None),('gap','reported_search_failure',38,70,'a',None)],'Record could not be located.          Record could not be located.     '));self.assertEqual(r['counts']['request_bundles'],2)
    def test_adjacent(self):
        r=combine(*self.pack([('gap','reported_search_failure',0,5,'a',None),('gap','reported_search_failure',5,10,'b',None)],'abcdefghijklmnop'));self.assertEqual(r['counts']['request_bundles'],2)
    def test_action_dedup(self):
        r=combine(*self.pack([('gap','reported_search_failure',0,37,'a',None),('gap','reported_search_failure',0,37,'a',None)]));self.assertEqual(r['counts']['distinct_action_lines'],1);self.assertEqual(len(r['bundles'][0]['actions'][0]['lead_ids']),2)
    def test_no_implicit_identity(self):
        r=analyze(gaps.fake('Record X-1 could not be located.','Record X-1 could not be located.'));self.assertEqual(r['counts']['request_bundles'],2)
    def test_priority(self):
        r=combine(*self.pack([('pattern','work_before_recorded_authorization',0,37,'a',None)]));self.assertEqual(r['counts']['priority_review_bundles'],1)
    def test_hash(self):
        c,g,p,h=self.pack([]);g['input_content_sha256']='bad';self.assertRaises(ValueError,combine,c,g,p,h)
    def test_bad_span(self):
        c,g,p,h=self.pack([('gap','reported_search_failure',0,37,'a',None)]);g['leads'][0]['evidence'][0]['quote']='bad';self.assertRaises(ValueError,combine,c,g,p,h)
    def test_field_evidence(self):
        c,g,p,h=self.pack([('checklist','failed_search_trigger_unresolved',0,37,'b','44:34')]);e=gaps.ref(c['chunks'][0],38,50);h['cases'][0]['fields']=[dict(label='Test',status='candidate',evidence=[e])];r=combine(c,g,p,h);self.assertEqual(r['counts']['unique_evidence_spans'],2)
    def test_empty(self):self.assertEqual(analyze(gaps.fake('No supported patterns'))['counts']['request_bundles'],0)
    def test_no_conclusions(self):
        r=analyze(gaps.fake('Record could not be located.'));self.assertEqual(r['counts']['legal_violations_found'],0);self.assertEqual(r['counts']['requests_sent'],0);self.assertIn('unassigned',r['jurisdiction_context'])
    def test_no_overwrite(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'a';save(p,'x');self.assertRaises(FileExistsError,save,p,'y')
    def test_render(self):
        r=analyze(gaps.fake('Signature sheet could not be located.'),True);s=render(r);self.assertIn('44:34',s);self.assertIn('Review before sending',s);self.assertIn('conditional',s)

def main():
    p=argparse.ArgumentParser(description=__doc__);s=p.add_subparsers(dest='cmd',required=True);s.add_parser('self-test');q=s.add_parser('run');q.add_argument('--input',required=True);q.add_argument('--output',required=True);q.add_argument('--hypothetical-louisiana',action='store_true');q.add_argument('--confirm-synthetic',action='store_true');a=p.parse_args()
    if a.cmd=='self-test':unittest.main(argv=['self-test'],verbosity=2);return
    if not a.confirm_synthetic:p.error('--confirm-synthetic required')
    try:
        raw=Path(a.input).read_bytes();r=analyze(n.build(json.loads(raw)),a.hypothetical_louisiana);r['input_file_sha256']=hashlib.sha256(raw).hexdigest();save(a.output,render(r) if a.output.lower().endswith('.md') else json.dumps(r,indent=2,ensure_ascii=False)+'\n');print(VERSION+' | no model calls');print(json.dumps(r['counts'],indent=2));print('Saved:',a.output)
    except (ValueError,OSError,KeyError,TypeError,AssertionError) as e:p.exit(1,f'STOPPED: {e}\n')
if __name__=='__main__':main()
