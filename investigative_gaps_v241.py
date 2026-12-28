"""LexAudit investigative V2.4.1: offline record-gap leads, not legal findings.
Reads validated extraction export; uses exact source spans, not answer keys.
"""
import argparse, hashlib, json, re, tempfile, unittest
from pathlib import Path
from collections import Counter, defaultdict
import normalize_candidates_v237 as n
import reconcile_procedure_v2374 as procedure

VERSION='2.4.1-alpha-investigative-gaps'
# Each match is a lead only. Conditions and negation require review.
RULES={
 'reported_search_failure':(r'\b(?:could not (?:be )?locat(?:e|ed)|cannot\s+locate|(?:was|were|has been|have been)\s+not\s+located|(?:has|have)\s+not\s+been\s+located|unable to locate)\b','Request the specific record, a description of the searches performed, locations searched and any known alternate custodian.'),
 'reported_noncreation':(r'\b(?:never\s+(?:created|prepared)|(?:was|were)\s+(?:never|not)\s+(?:created|prepared)|no\s+[^.\n]{1,100}\s+(?:was|were)\s+created)\b','Request confirmation of whether the specific record was ever created, the basis for that statement and any alternative documentation.'),
 'existence_or_execution_unresolved':(r'\b(?:cannot determine whether|has not determined whether|have not determined whether|does not record the date of signature|execution\s*date\s*:\s*not entered)\b','Request the signed instrument or other direct execution evidence and clarification of its creation, execution and custody status.'),
 'reported_not_supplied':(r'\b(?:not furnished|not (?:included|enclosed|supplied) in (?:this|the)\s+(?:transmission|export|production|dispatch)|not in this export|not part of this message export|signed instrument itself is not\s+enclosed)\b','Request the specific omitted record, complete instrument or original message with attachments, or clarification of its disposition.'),
 'reported_whole_record_withholding':(r'\b(?:withheld in full|withhold entire|entire (?:bill|invoice|record) retained;\s*no electronic release)\b','Request a releasable copy, an explanation of the basis for withholding and whether partial disclosure is possible.'),
 'partial_release_or_basis_not_documented':(r'\b(?:partial release|field[- ](?:level|specific)\s+(?:rationale|explanation|basis))\s*:?\s*not\s+(?:prepared|entered|recorded)\b','Request the review decision, field-specific rationale and any prepared redacted copy; clarify whether partial disclosure was considered.'),
 'attachment_reference':(r'(?im)^\s*attachments?\s*(?:reference|listed)?\s*:?\s+(?=[^\n]*\b[A-Za-z][A-Za-z0-9]*[-_]\d)[^\n]+','Request or cross-check the referenced attachment against the supplied originals; a mention alone does not establish nonproduction.'),
 'reported_closure':(r'\b(?:request (?:is marked|is considered|closed)\s*closed|considers this request closed|is closing this request)\b','Ask the records office to reconcile any unresolved items with its stated closure and confirm the disposition of each item.'),
}
REQUEST_TITLE=re.compile(r'(?im)^\s*(?:Public Records Request|Request for electronic records)\s*$')

def ref(ch,a,z):return procedure.source_ref(ch,a,z)

def source_paragraphs(text):
    for m in re.finditer(r'\S(?:[\s\S]*?\S)?(?=\n[ \t]*\n|\s*\Z)',text):
        yield m.start(),m.end(),m.group()

def analyze(c):
    leads=[]; inventory=[]; seen=set()
    def emit(kind,refs,followup,**extra):
        # Deduplicate only the same source spans, never distinct physical records.
        k=(kind,tuple((r['chunk_id'],r['start'],r['end']) for r in refs))
        if k in seen:return
        seen.add(k)
        ids=list(dict.fromkeys(t['raw'] for r in refs for t in n.tokens(r['quote']) if t['kind']=='identifier'))
        leads.append(dict(lead_id='GAP-'+n.digest(k)[:20],kind=kind,status='review_required',references_in_evidence=ids,evidence=refs,followup=followup,**extra))
    for ch in c['chunks']:
        t=ch['source_text']; skip=bool(REQUEST_TITLE.search(t)); count=len(leads)
        if not skip:
            for a,z,para in source_paragraphs(t):
                # Wrapped text is matched in place, preserving offsets. Exclude explicit requests.
                if re.match(r'(?i)\s*(?:please identify|please provide|request (?:the|all)|provide the)\b',para):continue
                for kind,(pat,followup) in RULES.items():
                    if re.search(pat,para,re.I):
                        # Avoid interpreting explicit non-withholding or hypothetical statements as disposition.
                        if kind=='reported_whole_record_withholding' and re.search(r'(?i)\b(?:not|never)\s+withheld in full\b',para):continue
                        emit(kind,[ref(ch,a,z)],followup,qualification='Source wording indicates a candidate lead; meaning, record identity and complete production history require review.')
        inventory.append(dict(chunk_id=ch['chunk_id'],document_id=ch['document_id'],source_locator=ch['source_locator'],source_text_sha256=ch['source_text_sha256'],extraction_status=ch['extraction_status'],screening_status='request_text_excluded_from_disposition_scan' if skip else 'lead_detected' if len(leads)>count else 'no_supported_pattern_detected'))
    # Reuse frozen page inventory adapter for explicitly numbered agreement pages.
    p=procedure.analyze(c,{'groups':[]})
    for o in p['observations']:
        if o['kind']=='printed_page_inventory' and o['missing']:
            emit('printed_agreement_page_gap',o['evidence'],f"Request the complete agreement {o['agreement']}, including printed page(s) {', '.join(map(str,o['missing']))}, and verify the supplied copy against the original.",agreement=o['agreement'],missing_printed_pages=o['missing'],qualification='Printed-page gap in recognized agreement sources; not proof of nonexecution or intentional omission.')
        if o['kind']=='variation_execution_evidence_gap':
            emit('variation_signature_sheet_gap',o['evidence'],f"Request the complete variation {o['record']}, including its signature sheet and evidence of execution.",record=o['record'],qualification='Source explicitly describes signature sheet absent from export; execution remains unresolved.')
    by={ch['chunk_id']:ch for ch in c['chunks']}
    # Exact lexical cross-reference lookup for attachment leads, not original-file identification.
    # Build once to avoid a full corpus scan for each reference.
    index=defaultdict(list)
    filename=re.compile(r'(?i)\b[A-Za-z0-9][A-Za-z0-9_.-]*\.(?:pdf|docx?|xlsx?|csv|eml|msg)\b')
    def reference_tokens(t):
        return list(n.ID.finditer(t))+list(filename.finditer(t))
    for ch in c['chunks']:
        for m in reference_tokens(ch['source_text']):
            index[m.group().casefold()].append(ref(ch,m.start(),m.end()))
    for lead in leads:
        if lead['kind']!='attachment_reference':continue
        origin=lead['evidence'][0]; keys=list(dict.fromkeys(m.group().casefold() for m in reference_tokens(origin['quote'])))
        others=[]; visited=set(); total=0
        for key in keys:
            for ev in index[key]:
                if ev['chunk_id']==origin['chunk_id']:continue
                sig=(ev['chunk_id'],ev['start'],ev['end'])
                if sig in visited:continue
                visited.add(sig);total+=1
                if len(others)<20:others.append(ev)
        lead['attachment_reference_keys']=keys
        lead['other_literal_mentions']=others
        lead['other_literal_mention_count']=total
        lead['attachment_production_status']='unresolved_not_inferred_from_mentions'
    for lead in leads:
        for r in lead['evidence']+lead.get('other_literal_mentions',[]):
            ch=by[r['chunk_id']]
            if r!=ref(ch,r['start'],r['end']) or not r['quote']:raise ValueError('Evidence span failed verification')
    return dict(version=VERSION,synthetic_only=True,input_content_sha256=c['input_content_sha256'],counts=dict(chunks_screened=len(inventory),assertions_preserved_in_input=len(c['assertions']),review_leads=len(leads),lead_types=dict(Counter(x['kind'] for x in leads)),evidence_instances=sum(len(x['evidence']) for x in leads),distinct_evidence_spans=len({(r['chunk_id'],r['start'],r['end']) for x in leads for r in x['evidence']}),attachment_cross_reference_mentions=sum(x.get('other_literal_mention_count',0) for x in leads),confirmed_missing_records=0,concealment_findings=0,completeness_certifications=0,legal_conclusions=0),leads=leads,coverage=inventory,limitations=['Pattern-based triage, not exhaustive record classification or a complete record inventory. No match is not proof of completeness.','Reported noncreation, failed search, withholding, omission and closure are distinct source statements, not independently established facts.','Attachment references are not proof of absence; no global absence inference or automatic deduplication of physical files.','Printed page gaps use the previous supported-layout adapter; unfamiliar layouts may be missed.','No intent inference, legal applicability determination, model calls or answer-key access.'])

def render(r):
    lines=['# LexAudit — Record-gap review leads','SYNTHETIC DEVELOPMENT ONLY | '+VERSION,'','These are candidate investigative leads, not confirmed missing records or findings of concealment. A clean scan does not certify completeness.','',f"Source chunks screened: {r['counts']['chunks_screened']} | Leads: {r['counts']['review_leads']} | Input content SHA-256: `{r['input_content_sha256']}`",'']
    for x in r['leads']:
        lines += ['## '+x['kind'].replace('_',' ').title()+' — '+x['lead_id'],'',x['qualification'],'','**Suggested follow-up:** '+x['followup'],'']
        if x['references_in_evidence']:lines += ['Identifiers mentioned (not resolved identities): '+', '.join(x['references_in_evidence']),'']
        for e in x['evidence']:
            lines += [f"Source `{e['document_id']}` · `{e['source_locator']}` · `{e['chunk_id']}` · offsets {e['start']}–{e['end']}",'']+['> '+s for s in e['quote'].splitlines()]+['']
        if x['kind']=='attachment_reference':
            lines += [f"Other exact lexical mentions: {x['other_literal_mention_count']}. These do not establish that the original attachment was produced.",'']
            for e in x['other_literal_mentions']:
                lines += [f"- `{e['document_id']}` · `{e['source_locator']}` · `{e['chunk_id']}` · offsets {e['start']}–{e['end']}: `{e['quote']}`"]
            lines += ['']
    lines += ['## Limitations','']+['- '+s for s in r['limitations']]+['','## Source coverage','']+[f"- `{x['chunk_id']}` — {x['screening_status']} ({x['extraction_status']})" for x in r['coverage']]
    return '\n'.join(lines)+'\n'

def save(path,text):
    with Path(path).open('x',encoding='utf-8') as f:f.write(text)

def fake(*texts):
    chunks=[dict(chunk_id='c'+str(i),document_id='d'+str(i),source_locator='page:1',source_text=t,source_text_sha256=hashlib.sha256(t.encode()).hexdigest(),extraction_status='extracted') for i,t in enumerate(texts)]
    return dict(chunks=chunks,assertions=[],input_content_sha256='test')

class Tests(unittest.TestCase):
    def kinds(self,*t):return [x['kind'] for x in analyze(fake(*t))['leads']]
    def test_search(self):self.assertIn('reported_search_failure',self.kinds('The signature sheet could not be located.'))
    def test_noncreation(self):self.assertIn('reported_noncreation',self.kinds('Operations reports no certificate was created.'))
    def test_uncertainty(self):self.assertEqual(self.kinds('The desk cannot determine whether a signed change was ever created.'),['existence_or_execution_unresolved'])
    def test_request(self):self.assertEqual(self.kinds('Public Records Request\n\nPlease identify records that were not located.'),[])
    def test_omission(self):self.assertIn('reported_not_supplied',self.kinds('The signature sheet is not in this export.'))
    def test_withholding(self):self.assertIn('reported_whole_record_withholding',self.kinds('Invoice withheld in full because of bank identifiers.'))
    def test_negation(self):self.assertEqual(self.kinds('The invoice was not withheld in full.'),[])
    def test_basis(self):self.assertIn('partial_release_or_basis_not_documented',self.kinds('Partial release: not prepared.'))
    def test_attachment(self):self.assertIn('attachment_reference',self.kinds('Attachments        REC-053_INV-11_Invoice.pdf'))
    def test_attachment_crossref(self):
        r=analyze(fake('Attachment reference: FN-820.','Field note FN-820.','Unrelated FN-820X.'))['leads'][0]
        self.assertEqual(r['other_literal_mention_count'],1);self.assertEqual(r['attachment_production_status'],'unresolved_not_inferred_from_mentions')
    def test_filename(self):
        r=analyze(fake('Attachments REC-053_INV-11_Invoice.pdf'))['leads'][0];self.assertIn('rec-053_inv-11_invoice.pdf',r['attachment_reference_keys'])
    def test_no_absence_inference(self):self.assertEqual(analyze(fake('Attachment reference: FN-820.'))['counts']['confirmed_missing_records'],0)
    def test_closure(self):self.assertIn('reported_closure',self.kinds('The request is marked closed. No additional dispatch is scheduled.'))
    def test_page(self):self.assertIn('printed_agreement_page_gap',self.kinds('Municipal Services Agreement\nAB-1 | REC-1\nPage 1 of 3'))
    def test_wrapped_offset(self):
        t='Header\n\nI cannot\n locate the signed sheet.\n\nFooter';r=analyze(fake(t))['leads'][0]['evidence'][0];self.assertEqual(t[r['start']:r['end']],r['quote'])
    def test_no_match_not_complete(self):
        r=analyze(fake('An unfamiliar document.'));self.assertEqual(r['counts']['completeness_certifications'],0);self.assertEqual(r['coverage'][0]['screening_status'],'no_supported_pattern_detected')
    def test_no_overwrite(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'out';save(p,'x');self.assertRaises(FileExistsError,save,p,'y')
    def test_distinct_sources(self):self.assertEqual(len(self.kinds('Invoice withheld in full.','Invoice withheld in full.')),2)
    def test_multiple_statuses(self):self.assertEqual(set(self.kinds('Earlier editions were not located.\n\nThe request is marked closed.')),{'reported_search_failure','reported_closure'})

def main():
    p=argparse.ArgumentParser(description=__doc__);s=p.add_subparsers(dest='cmd',required=True);s.add_parser('self-test');r=s.add_parser('run');r.add_argument('--input',required=True);r.add_argument('--output',required=True);r.add_argument('--confirm-synthetic',action='store_true');a=p.parse_args()
    if a.cmd=='self-test':unittest.main(argv=['self-test'],verbosity=2);return
    if not a.confirm_synthetic:p.error('--confirm-synthetic required')
    try:
        raw=Path(a.input).read_bytes();out=analyze(n.build(json.loads(raw)));out['input_file_sha256']=hashlib.sha256(raw).hexdigest();save(a.output,render(out) if a.output.lower().endswith('.md') else json.dumps(out,indent=2,ensure_ascii=False)+'\n');print(VERSION+' | no model calls');print(json.dumps(out['counts'],indent=2));print('Saved:',a.output)
    except (ValueError,OSError,KeyError,TypeError,AssertionError) as e:p.exit(1,f'STOPPED: {e}\n')
if __name__=='__main__':main()
