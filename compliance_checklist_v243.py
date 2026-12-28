"""LexAudit 2.4.3: offline, synthetic-only Louisiana production checklist.
Current-source research template, not historical legal applicability or legal advice.
Requires normalize_candidates_v237.py and investigative_gaps_v241.py.
"""
import argparse, hashlib, json, re, tempfile, unittest
from collections import Counter
from pathlib import Path
import normalize_candidates_v237 as n
import investigative_gaps_v241 as gaps

VERSION='2.4.3-alpha-production-checklist'
CHECKED='2026-12-26'
RULES={
 '44:34':dict(url='https://www.legis.la.gov/legis/Law.aspx?d=99702',title='Absence of records',trigger='Requested public record outside the recipient’s custody or control; authorized applicant.',fields=[('written_certification','Written certification to applicant'),('reason','Detailed reason for absence'),('location','Location of record'),('custodian','Person currently holding record'),('removal_method','Manner and method of removal'),('removal_time','Exact time of removal'),('inquiries','Detailed answers to relevant applicant inquiries'),('promptness','Promptness of written certification')],note='Details are qualified by the certifying person’s knowledge and belief. Review explicit unknowns and whether inquiries or removal circumstances apply. Failed search, noncreation and withholding are not equivalent to this trigger.'),
 '44:32(D)':dict(url='https://www.legis.la.gov/legis/Law.aspx?d=99691&p=y',title='Written determination',trigger='Custodian questions public-record status after receipt of written request.',fields=[('written_determination','Written determination to requester'),('reason','Reasons for determination'),('legal_basis','Reference to legal basis for exemption'),('timing','Five-day notification timing, excluding Saturdays, Sundays and legal public holidays')],note='Not a general five-day production deadline. A withholding register is not necessarily a notice sent to requester; a cited exemption is not necessarily valid.'),
 '44:33(B)(1)':dict(url='https://legis.la.gov/legis/LawPrint.aspx?d=99701',title='Active-use availability',trigger='Requested public record not immediately available because in active use when requested.',fields=[('written_certification','Written active-use certification to applicant'),('availability','Specified day and hour of availability'),('timing','Three-day availability window, excluding Saturdays, Sundays and legal public holidays'),('promptness','Promptness of certification')],note='Do not infer active use from delay or audit alone.'),
 '44:35(A)':dict(url='https://legis.la.gov/Legis/Law.aspx?d=99703',title='Response documentation',trigger='Review of written determination or reasonable time estimate following request.',fields=[('written_determination','Written custodian determination or reasonable time estimate'),('timing','Five-day interval, excluding Saturdays, Sundays and legal public holidays')],note='Enforcement provision, not a universal production deadline or automatic finding of violation. No remedy or deadline conclusion is made.')}
# Labeled fields are evidence leads only, never certified satisfaction.
LABELS={
 'reason':r'(?:reason(?: for (?:absence|determination|withholding))?|explanation)',
 'location':r'(?:record location|location of (?:the )?record|location)',
 'custodian':r'(?:current custodian|person (?:now )?(?:having|holding) custody|current record holder)',
 'removal_method':r'(?:manner and method of removal|removal method|method of removal)',
 'removal_time':r'(?:exact time of removal|removal date and time|time of removal)',
 'inquiries':r'(?:answers to (?:applicant )?inquiries|applicant inquiries and answers)',
 'legal_basis':r'(?:legal basis|statutory basis|exemption citation|basis under law)',
 'availability':r'(?:availability day and hour|available for inspection|scheduled availability)',
 'written_determination':r'(?:written determination|reasonable time estimate|estimated completion)',
}
CERT=re.compile(r'(?im)^\s*(?:(?:written )?(?:absence|custody|active[- ]use) certification|certification (?:of absence|of active use|under (?:La\.\s*)?R\.S\.\s*44:34))\s*$')
OUTSIDE=re.compile(r'\b(?:not (?:in|within) (?:our|my|the recipient.s|this office.s) custody or control|outside (?:our|my|this office.s) custody or control|no longer in (?:our|my) custody or control)\b',re.I)
ACTIVE=re.compile(r'\b(?:unavailable|not immediately available)\s+(?:because (?:it is |of )?|due to )?(?:being )?in active use\b',re.I)
REQUEST=re.compile(r'(?im)^\s*(?:Public Records Request|Request for electronic records)\s*$')
UNKNOWN=re.compile(r'(?i)^(?:unknown|not known|not determined|unavailable|not (?:entered|recorded|prepared|provided)|none|n/a)(?:[. ]|$)')
CITE=re.compile(r'(?i)\b(?:R\.?\s*S\.?\s*\d+\s*:\s*\d+|\d+\s+U\.?\s*S\.?\s*C\.?\s*(?:§\s*)?\d+)')

def assess(c, hypothetical=False):
    by={x['chunk_id']:x for x in c['chunks']}; cases=[]; seen=set()
    def field_hits(ch, key):
        if key not in LABELS:return []
        pat=r'(?im)^[ \t]*'+LABELS[key]+r'(?:[ \t]*:[ \t]*|[ \t]{2,})([^\n]+)'
        return [(gaps.ref(ch,m.start(),m.end()),m[1].strip()) for m in re.finditer(pat,ch['source_text'])]
    def add(rule,kind,refs,scope=None):
        k=(rule,kind,tuple((x['chunk_id'],x['start'],x['end']) for x in refs))
        if k in seen:return
        seen.add(k); fields=[]
        for key,label in RULES[rule]['fields']:
            hits=field_hits(scope,key) if scope else []
            status='not_identified_in_screened_excerpt'; ev=[]
            if key in ('timing','promptness'):status='manual_timing_review_required'
            elif key=='written_certification' and kind=='certification_document_candidate':status='candidate_document_heading';ev=refs[:1]
            elif hits:
                ev=[h[0] for h in hits]
                if len(hits)>1:status='multiple_field_candidates_review_required'
                elif UNKNOWN.search(hits[0][1]):status='explicit_unknown_or_unavailable_statement'
                elif key=='legal_basis' and not CITE.search(hits[0][1]):status='basis_text_without_recognized_citation_review'
                else:status='candidate_text_identified'
            elif key=='reason' and kind=='failed_search_trigger_unresolved':status='search_status_only_reason_for_absence_unresolved';ev=refs
            elif kind=='request_response_history_review':status='response_history_review_required'
            elif key=='inquiries':status='applicant_inquiries_and_answers_require_review'
            fields.append(dict(key=key,label=label,status=status,evidence=ev))
        cases.append(dict(case_id='CHK-'+n.digest(k)[:20],rule=rule,kind=kind,trigger_status='unresolved_manual_review',evidence=refs,fields=fields,record_identifiers=list(dict.fromkeys(t['raw'] for r in refs for t in n.tokens(r['quote']) if t['kind']=='identifier')),followup=followup(rule,kind),legal_status='not_determined'))
    def followup(rule,kind):
        if rule=='44:34':return 'Clarify whether the specific record exists and is outside the recipient’s custody or control. If the statutory trigger applies, request a written certification addressing the listed elements to the extent known, including applicable applicant inquiries.'
        if rule=='44:32(D)':return 'Request the written determination sent to the applicant, its reasons and specific legal basis, along with receipt and transmission dates. Review any separate notice before assessing the checklist.'
        if rule=='44:33(B)(1)':return 'Clarify whether the record was in active use when requested; if applicable, obtain the written certification and scheduled day and hour, and verify timing.'
        return 'Obtain the complete request/response history, receipt evidence, written determinations and reasonable time estimates, including dates and applicable holiday calendar.'
    for lead in gaps.analyze(c)['leads']:
        kind=lead['kind']; refs=lead['evidence']
        if kind=='reported_search_failure':add('44:34','failed_search_trigger_unresolved',refs)
        if kind=='reported_whole_record_withholding':add('44:32(D)','withholding_notice_review',refs,by[refs[0]['chunk_id']])
    # No cross-record field merging; candidate document scope is one chunk only.
    for ch in c['chunks']:
        t=ch['source_text']
        if REQUEST.search(t):
            m=REQUEST.search(t);add('44:35(A)','request_response_history_review',[gaps.ref(ch,m.start(),m.end())]);continue
        for a,z,para in gaps.source_paragraphs(t):
            if re.match(r'(?i)\s*(?:please|request|if|when|example|the statute)\b',para):continue
            if OUTSIDE.search(para) and not re.search(r'(?i)\b(?:not|never)\s+outside\b',para):add('44:34','outside_custody_statement_candidate',[gaps.ref(ch,a,z)])
            if ACTIVE.search(para):add('44:33(B)(1)','active_use_statement_candidate',[gaps.ref(ch,a,z)])
        m=CERT.search(t)
        if m:
            rule='44:33(B)(1)' if re.search('active[- ]use',m.group(),re.I) else '44:34'
            add(rule,'certification_document_candidate',[gaps.ref(ch,m.start(),m.end())],ch)
    # Evidence spans independently checked against normalized source.
    refs=[e for case in cases for e in case['evidence']+[x for f in case['fields'] for x in f['evidence']]]
    for e in refs:
        if e!=gaps.ref(by[e['chunk_id']],e['start'],e['end']) or not e['quote']:raise ValueError('Source evidence mismatch')
    return dict(version=VERSION,synthetic_only=True,jurisdiction_context='hypothetical_Louisiana_screening_only' if hypothetical else 'unassigned_research_template_only',source_checked_on=CHECKED,historical_versions_verified=False,input_content_sha256=c['input_content_sha256'],rules=RULES,counts=dict(chunks_screened=len(by),checklist_cases=len(cases),case_types=dict(Counter(x['kind'] for x in cases)),rule_cases=dict(Counter(x['rule'] for x in cases)),field_statuses=dict(Counter(f['status'] for x in cases for f in x['fields'])),evidence_instances=len(refs),unique_evidence_spans=len({(e['chunk_id'],e['start'],e['end']) for e in refs}),applicability_determined=0,certifications_validated=0,legal_violations_found=0,completeness_certifications=0),cases=cases,coverage=[dict(chunk_id=x['chunk_id'],document_id=x['document_id'],source_locator=x['source_locator'],source_text_sha256=x['source_text_sha256'],extraction_status=x['extraction_status']) for x in c['chunks']])

def render(r):
    lines=['# LexAudit — Louisiana public records documentation checklist','SYNTHETIC DEVELOPMENT ONLY | '+VERSION,'','**Context:** '+r['jurisdiction_context']+'. No real jurisdiction assigned to fictional entities.','',f'Official statutory research checked {CHECKED}; historical versions, legal applicability and exceptions not verified. No legal conclusions, deadlines or completeness certifications.','', 'Pattern-based screening only. Fields not identified in a screened excerpt may be elsewhere in the production. Candidate labels are not findings of compliance. Never infer custody absence from failed search, noncreation or withholding alone.','',f"Chunks screened: {r['counts']['chunks_screened']} | Checklist cases: {r['counts']['checklist_cases']} | Input SHA-256: `{r['input_content_sha256']}`",'','## Checklist authority references','']
    for rule,v in RULES.items():lines += [f"- [La. R.S. {rule}]({v['url']}) — {v['title']}. {v['trigger']} {v['note']}"]
    def show(e):return [f"Source `{e['document_id']}` · `{e['source_locator']}` · `{e['chunk_id']}` · offsets {e['start']}–{e['end']}",'']+['> '+s for s in e['quote'].splitlines()]+['']
    for case in r['cases']:
        lines += ['',f"## La. R.S. {case['rule']} — {case['kind'].replace('_',' ')}",'',f"Case `{case['case_id']}` — trigger unresolved; no legal determination.",'','**Suggested follow-up:** '+case['followup'],'']
        for e in case['evidence']:lines+=show(e)
        for f in case['fields']:
            lines += ['- **'+f['label']+'** — '+f['status'].replace('_',' '),'']
            for e in f['evidence']:lines+=show(e)
    lines += ['', '## Coverage and limitations','', 'The scanner does not certify all responsive records were supplied. It recognizes limited phrases and labeled fields; unlabeled letters, multi-page certifications, differently worded statements and cross-document relationships require manual review. No match does not establish absence or compliance. Timing requires verified receipt, service, applicable holiday calendar and statutory version. Explicit unknowns are not automatically deficiencies. No actual legal determination is made.','', '## Source inventory','']+[f"- `{x['chunk_id']}` · `{x['document_id']}` · `{x['source_locator']}` · {x['extraction_status']}" for x in r['coverage']]
    return '\n'.join(lines)+'\n'

def save(path,text):
    with Path(path).open('x',encoding='utf-8') as f:f.write(text)

class Tests(unittest.TestCase):
    def run_case(self,*t):return assess(gaps.fake(*t),True)
    def test_failed_search(self):
        r=self.run_case('The signature sheet could not be located.');self.assertEqual(r['cases'][0]['kind'],'failed_search_trigger_unresolved');self.assertEqual(r['cases'][0]['trigger_status'],'unresolved_manual_review')
    def test_noncreation(self):self.assertEqual(self.run_case('No final inspection certificate was created.')['cases'],[])
    def test_withheld_not_absent(self):self.assertEqual([x['rule'] for x in self.run_case('Invoice withheld in full.')['cases']],['44:32(D)'])
    def test_outside(self):self.assertEqual(self.run_case('The record is outside our custody or control.')['cases'][0]['rule'],'44:34')
    def test_request_not_certification(self):self.assertEqual([x['rule'] for x in self.run_case('Public Records Request\n\nPlease certify that the record is outside our custody or control.')['cases']],['44:35(A)'])
    def test_active_use(self):self.assertEqual(self.run_case('The record is unavailable because it is in active use.')['cases'][0]['rule'],'44:33(B)(1)')
    def test_no_active_use_from_delay(self):self.assertEqual(self.run_case('The record is delayed because of audit.')['cases'],[])
    def test_cert_fields(self):
        r=self.run_case('Absence certification\nRecord location: Fictional annex\nCurrent custodian: Fictional registrar\nExact time of removal: Unknown.');f={f['key']:f for f in r['cases'][0]['fields']};self.assertEqual(f['location']['status'],'candidate_text_identified');self.assertEqual(f['removal_time']['status'],'explicit_unknown_or_unavailable_statement');self.assertEqual(f['promptness']['status'],'manual_timing_review_required')
    def test_full_certification_candidate(self):
        r=self.run_case('Absence certification\nReason for absence: Transferred to fictional archive.\nRecord location: Fictional archive shelf 3\nCurrent custodian: Fictional registrar\nManner and method of removal: Courier delivery\nExact time of removal: 2026-01-02 09:00\nAnswers to applicant inquiries: File can be requested from the archive.');f=r['cases'][0]['fields'];self.assertEqual(sum(x['status']=='candidate_text_identified' for x in f),6);self.assertEqual(r['counts']['certifications_validated'],0)
    def test_negated_outside(self):self.assertEqual(self.run_case('The record is not outside our custody or control.')['cases'],[])
    def test_response_history(self):
        r=self.run_case('Public Records Request');self.assertEqual(r['cases'][0]['fields'][0]['status'],'response_history_review_required')
    def test_no_cross_document(self):
        r=self.run_case('Absence certification','Record location: Fictional annex');self.assertEqual(next(f for f in r['cases'][0]['fields'] if f['key']=='location')['status'],'not_identified_in_screened_excerpt')
    def test_reason_not_legal_basis(self):
        r=self.run_case('Bill withheld in full.\nReason: Contains banking identifiers\nLegal basis: privacy');f={f['key']:f for f in r['cases'][0]['fields']};self.assertEqual(f['legal_basis']['status'],'basis_text_without_recognized_citation_review')
    def test_legal_citation_not_validated(self):
        r=self.run_case('Bill withheld in full.\nLegal basis: R.S. 99:999');self.assertEqual(r['counts']['legal_violations_found'],0);self.assertEqual(r['counts']['applicability_determined'],0)
    def test_no_jurisdiction_assumption(self):self.assertEqual(assess(gaps.fake('Nothing'))['jurisdiction_context'],'unassigned_research_template_only')
    def test_no_certification(self):self.assertEqual(self.run_case('Absence certification')['counts']['certifications_validated'],0)
    def test_no_match(self):self.assertEqual(self.run_case('Unknown format')['counts']['completeness_certifications'],0)
    def test_no_overwrite(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'a';save(p,'a');self.assertRaises(FileExistsError,save,p,'b')
    def test_offsets(self):
        t='Header\n\nThe record could not be located.';r=self.run_case(t);e=r['cases'][0]['evidence'][0];self.assertEqual(e['quote'],t[e['start']:e['end']])

def main():
    p=argparse.ArgumentParser(description=__doc__);s=p.add_subparsers(dest='cmd',required=True);s.add_parser('self-test');r=s.add_parser('run');r.add_argument('--input',required=True);r.add_argument('--output',required=True);r.add_argument('--hypothetical-louisiana',action='store_true');r.add_argument('--confirm-synthetic',action='store_true');a=p.parse_args()
    if a.cmd=='self-test':unittest.main(argv=['self-test'],verbosity=2);return
    if not a.confirm_synthetic:p.error('--confirm-synthetic required')
    try:
        raw=Path(a.input).read_bytes();out=assess(n.build(json.loads(raw)),a.hypothetical_louisiana);out['input_file_sha256']=hashlib.sha256(raw).hexdigest();save(a.output,render(out) if a.output.lower().endswith('.md') else json.dumps(out,indent=2,ensure_ascii=False)+'\n');print(VERSION+' | no model calls');print(json.dumps(out['counts'],indent=2));print('Saved:',a.output)
    except (ValueError,OSError,KeyError,TypeError,AssertionError) as e:p.exit(1,f'STOPPED: {e}\n')
if __name__=='__main__':main()
