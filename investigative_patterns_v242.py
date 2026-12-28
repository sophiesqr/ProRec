"""LexAudit investigative patterns pilot. Synthetic-only, offline, no intent or legal determinations."""
import argparse, json, hashlib, re, tempfile, unittest
from pathlib import Path
from collections import Counter, defaultdict
import normalize_candidates_v237 as n
import investigative_gaps_v241 as gaps
import reconcile_procedure_v2374 as proc
import reconcile_finance_v2373 as fin

VERSION='2.4.2-alpha-investigative-patterns'
UNRESOLVED={'reported_search_failure','reported_noncreation','existence_or_execution_unresolved','reported_not_supplied','reported_whole_record_withholding'}

def analyze(c):
    g=gaps.analyze(c); f=fin.reconcile(c); p=proc.analyze(c,f)
    by={ch['chunk_id']:ch for ch in c['chunks']}; findings=[]; seen=set()
    def emit(kind, refs, summary, followup, **details):
        refs=list({(r['chunk_id'],r['start'],r['end']):r for r in refs}.values())
        if not refs:raise ValueError('Pattern without evidence')
        for r in refs:
            if r!=proc.source_ref(by[r['chunk_id']],r['start'],r['end']) or not r['quote']:raise ValueError('Evidence mismatch')
        k=(kind,tuple(sorted((r['chunk_id'],r['start'],r['end']) for r in refs)))
        if k in seen:return
        seen.add(k);findings.append(dict(pattern_id='PAT-'+n.digest(k)[:20],kind=kind,status='investigative_review_required',summary=summary,followup=followup,evidence=refs,**details))
    # Closure linked only to dispositions in the same source chunk, not an arbitrary corpus-wide join.
    bychunk=defaultdict(list)
    for x in g['leads']:
        for cid in {r['chunk_id'] for r in x['evidence']}:bychunk[cid].append(x)
    for cid,ls in bychunk.items():
        closed=[x for x in ls if x['kind']=='reported_closure']; unresolved=[x for x in ls if x['kind'] in UNRESOLVED]
        if closed and unresolved:
            emit('closure_with_reported_unresolved_items',[r for x in closed+unresolved for r in x['evidence']], 'Closure is announced in the same source as one or more unresolved dispositions. Closure may concern only releasable records; it does not establish production completeness.', 'Request an item-by-item disposition, any supplemental production, and clarification of whether unresolved items remain open.', disposition_types=sorted({x['kind'] for x in unresolved}))
    obs=p['observations']; variation={x['record'].casefold():x for x in obs if x['kind']=='variation_execution_evidence_gap'}
    for x in obs:
        k=x['kind']
        if k=='authorization_chronology' and x['days_work_after_authorization']<0:
            v=variation.get(x['record'].casefold()); refs=x['evidence']+(v['evidence'] if v else [])
            emit('work_before_recorded_authorization',refs,f"{x['record']}: work commenced {-x['days_work_after_authorization']} days before recorded authorization. Execution status: {x['execution_status']}."+(' The recognized variation also has an execution-evidence gap.' if v else ''),'Request earlier approvals, executed changes, work orders, start-date records and any documented exception; compare with the recorded authorization.',record=x['record'],authorization_date=x['authorization_date'],work_start=x['work_start'],execution_status=x['execution_status'])
        elif k=='recorded_release_after_hold_request':
            emit('release_after_documented_hold_request',x['evidence'],f"{x['bill']}: release {x['release']} ({x['amount']}) recorded {x['days_after']} days after a hold or exception request. An intervening exception or acceptance may exist.",'Request written exception authorization, final acceptance, release approval and intervening communications.',bill=x['bill'],release=x['release'],warning_date=x['warning_date'],release_date=x['release_date'])
        elif k=='whole_record_withholding' and (x['partial_not_prepared'] or x['field_basis_missing']):
            emit('whole_withholding_with_review_gap',x['evidence'],'Whole-record withholding is recorded with partial release not prepared and/or field-specific rationale not recorded. This is a documentation question, not a finding that disclosure is required.','Request the withholding decision, identified fields and rationale, any partial-disclosure review and a releasable copy if available.',source_identifiers=x['source_identifiers'],partial_not_prepared=x['partial_not_prepared'],field_basis_missing=x['field_basis_missing'])
    # Different status wording is not a contradiction. Require the same explicit bill key and acceptance subject.
    for h in [x for x in obs if x['kind']=='hold_or_exception_requested']:
        bill=h['bill']; boundary=r'(?<![\w-])'+re.escape(bill)+r'(?![\w-])'
        for x in g['leads']:
            if x['kind']!='reported_noncreation':continue
            if not any(re.search(boundary,r['quote'],re.I) and re.search(r'(?i)\b(?:acceptance|inspection)\b',r['quote']) for r in x['evidence']):continue
            if {r['chunk_id'] for r in x['evidence']} & {r['chunk_id'] for r in h['evidence']}:continue
            emit('acceptance_search_and_noncreation_statements',h['evidence']+x['evidence'],f"{bill}: a hold or exception request and a reported noncreation statement both concern acceptance or inspection documentation. A failed search and noncreation can be consistent; reconcile the exact document type and chronology.",'Request the basis for the noncreation statement, search details, alternative inspection evidence and any exception approval.',bill=bill)
    # Narrow explicit existence-claim comparison. No alias resolution or assertion entailment.
    statements=defaultdict(lambda:defaultdict(list))
    pat=re.compile(r'(?im)^[ \t]*(?:the[ \t]+)?(record|document|certificate|invoice|agreement)[ \t]+([A-Za-z][A-Za-z0-9]*[-_][A-Za-z0-9_-]+)[ \t]+(was[ \t]+(?:never[ \t]+created|not[ \t]+created|created))[ \t]*\.[ \t]*$')
    for ch in c['chunks']:
        if gaps.REQUEST_TITLE.search(ch['source_text']):continue
        for m in pat.finditer(ch['source_text']):
            status='affirmative' if m[3].casefold().split()==['was','created'] else 'negative'
            statements[(m[1].casefold(),m[2].casefold())][status].append(proc.source_ref(ch,m.start(),m.end()))
    for (typ,ident),states in statements.items():
        if not states['affirmative'] or not states['negative']:continue
        refs=states['affirmative']+states['negative']
        if len({r['document_id'] for r in refs})<2:continue
        emit('opposing_explicit_creation_statements',refs,f"Supplied sources contain opposing explicit creation statements for {typ} {ident}. Identity, dates and context require confirmation.",'Request the original record, creation history, custody evidence and clarification of the conflicting statements.',record=ident)
    return dict(version=VERSION,synthetic_only=True,input_content_sha256=c['input_content_sha256'],counts=dict(chunks_screened=len(c['chunks']),patterns=len(findings),pattern_types=dict(Counter(x['kind'] for x in findings)),evidence_instances=sum(len(x['evidence']) for x in findings),unique_evidence_spans=len({(r['chunk_id'],r['start'],r['end']) for x in findings for r in x['evidence']}),confirmed_concealment_findings=0,legal_conclusions=0,completeness_certifications=0),patterns=findings,limitations=['Pattern-based candidate screening; no absence of flags implies completeness.','Closure linking is restricted to a single chunk. Financial and contractual links reuse supported-layout adapters; unfamiliar records can be missed.','Exact-key status comparison does not resolve aliases or establish identical document types. Creation-statement comparison supports only narrow explicit wording.','No inference of intent, semantic approval, statutory compliance assessment or physical file verification.'])

def render(r):
    lines=['# LexAudit — Investigative pattern review','SYNTHETIC DEVELOPMENT ONLY | '+VERSION,'','Candidate patterns only. No finding of concealment, wrongdoing or legal violation.','',f"Patterns: {r['counts']['patterns']} | Input content SHA-256: `{r['input_content_sha256']}`",'']
    for x in r['patterns']:
        lines+=['## '+x['kind'].replace('_',' ').title()+' — '+x['pattern_id'],'',x['summary'],'','**Suggested follow-up:** '+x['followup'],'']
        for e in x['evidence']:
            lines += [f"Source `{e['document_id']}` · `{e['source_locator']}` · `{e['chunk_id']}` · offsets {e['start']}–{e['end']}",'']+['> '+s for s in e['quote'].splitlines()]+['']
    lines+=['## Limitations','']+['- '+s for s in r['limitations']]
    return '\n'.join(lines)+'\n'

class Tests(unittest.TestCase):
    def kinds(self,*texts):return [x['kind'] for x in analyze(gaps.fake(*texts))['patterns']]
    def test_closure(self):self.assertIn('closure_with_reported_unresolved_items',self.kinds('The record could not be located.\n\nThe request is marked closed.'))
    def test_separate_closure(self):self.assertEqual(self.kinds('The record could not be located.','The request is marked closed.'),[])
    def test_clean_closure(self):self.assertEqual(self.kinds('The request is marked closed.'),[])
    def test_request_excluded(self):self.assertEqual(self.kinds('Public Records Request\n\nThe record could not be located.\n\nThe request is marked closed.'),[])
    def test_opposition(self):self.assertIn('opposing_explicit_creation_statements',self.kinds('Record ZZ-1 was created.','Record ZZ-1 was never created.'))
    def test_other_identifier(self):self.assertEqual(self.kinds('Record ZZ-1 was created.','Record ZZ-10 was never created.'),[])
    def test_other_type(self):self.assertEqual(self.kinds('Invoice ZZ-1 was created.','Certificate ZZ-1 was never created.'),[])
    def test_search_not_conflict(self):self.assertEqual(self.kinds('Record ZZ-1 was not located.','Record ZZ-1 was never created.'),[])
    def test_same_document(self):self.assertEqual(self.kinds('Record ZZ-1 was created.\nRecord ZZ-1 was never created.'),[])
    def test_early_work(self):
        t='Council Action Record\nAP-1 | REC-1\nAction date: July 14, 2025\nAdditional work commenced June 23, 2025.\namendment instrument is to be executed following this action'
        self.assertIn('work_before_recorded_authorization',self.kinds(t))
        self.assertNotIn('work_before_recorded_authorization',self.kinds(t.replace('June 23','July 23')))
    def test_withholding_gap(self):
        t='Disclosure register entry\nSource B-1 / VG-1\nEntire bill retained; no electronic release\nPartial release Not prepared'
        self.assertIn('whole_withholding_with_review_gap',self.kinds(t))
        self.assertNotIn('whole_withholding_with_review_gap',self.kinds(t.replace('Not prepared','Prepared')))
    def test_release_chronology(self):
        warning='Internal message export\nCOR-1 | 11 August 2025 | X\nSubject: B-1 / WO-1\nPlease hold the release or obtain a written exception before dispatch.'
        voucher='Release voucher\nRL-1 | 13 August 2025 | Trace FT-1\nBeneficiary Fictional Vendor LLC\nBill / agreement B-1 / AG-1\nAmount $10.00\nDisposition Released'
        self.assertIn('release_after_documented_hold_request',self.kinds(warning,voucher))
        self.assertNotIn('release_after_documented_hold_request',self.kinds(warning,voucher.replace('Released','Pending')))
        self.assertNotIn('release_after_documented_hold_request',self.kinds(warning,voucher.replace('B-1 /','B-10 /')))
    def test_no_intent(self):self.assertEqual(analyze(gaps.fake('The request is marked closed.'))['counts']['confirmed_concealment_findings'],0)
    def test_offsets(self):
        t='Header\n\nThe record could not be located.\n\nThe request is marked closed.';r=analyze(gaps.fake(t));self.assertTrue(r['patterns']);self.assertTrue(all(t[e['start']:e['end']]==e['quote'] for x in r['patterns'] for e in x['evidence']))
    def test_no_overwrite(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'out';gaps.save(p,'x');self.assertRaises(FileExistsError,gaps.save,p,'y')

def main():
    p=argparse.ArgumentParser(description=__doc__);s=p.add_subparsers(dest='cmd',required=True);s.add_parser('self-test');r=s.add_parser('run');r.add_argument('--input',required=True);r.add_argument('--output',required=True);r.add_argument('--confirm-synthetic',action='store_true');a=p.parse_args()
    if a.cmd=='self-test':unittest.main(argv=['self-test'],verbosity=2);return
    if not a.confirm_synthetic:p.error('--confirm-synthetic required')
    try:
        raw=Path(a.input).read_bytes();out=analyze(n.build(json.loads(raw)));out['input_file_sha256']=hashlib.sha256(raw).hexdigest();gaps.save(a.output,render(out) if a.output.lower().endswith('.md') else json.dumps(out,indent=2,ensure_ascii=False)+'\n');print(VERSION+' | no model calls');print(json.dumps(out['counts'],indent=2));print('Saved:',a.output)
    except (ValueError,OSError,KeyError,TypeError,AssertionError) as e:p.exit(1,f'STOPPED: {e}\n')
if __name__=='__main__':main()
