"""LexAudit V2.3.7.1-alpha: source-backed identifier index and identity review.
Offline, synthetic only. Never merges records, certifies identity, or reconciles money.
Requires normalize_candidates_v237.py and frozen batch_analyze_v211.py.
"""
import argparse, hashlib, json, re, unittest, tempfile, copy
from collections import defaultdict, Counter
from pathlib import Path
import normalize_candidates_v237 as n

VERSION='2.3.7.1-alpha-identity-review'
# These are semantic phrase hints, not identifier-prefix lists.
VENDOR_LABEL=r'vendor\s+(?:bill|invoice)(?:\s+(?:number|reference|identifier|no\.?))?'
REF=re.compile(r'\b(?:reference\w*|applies to|attachment to|associated with|related contract|bill applied to|for bill|for invoice|queued against)\b',re.I)
IDENT=re.compile(r'\b(?:identif\w*|identifier\w*|number|has trace|trace identifier)\b',re.I)

def identifier_tokens(s):
    return [x for x in n.tokens(s) if x['kind']=='identifier']

def uniq(xs): return list(dict.fromkeys(xs))

def key(s): return s.casefold()

def evidence(a):
    return {'assertion_id':a['assertion_id'],'chunk_id':a['chunk_id'],'document_id':a['document_id'],'source_locator':a['source_locator'],'evidence':a['evidence']}

def vendor_alias(a):
    """Only explicit vendor-number wording; never infer same invoice from reference alone."""
    s,p,v=a['subject'],a['predicate'],a['value']
    # Exclude ordinary references, remittance, dates, and negated applicability.
    if re.search(r'\b(?:not|no|other|different|applies|assigned within)\b',p,re.I): return None
    ss=uniq([t['value'] for t in identifier_tokens(s)])
    vs=identifier_tokens(v)
    anchor=alias=None
    if len(ss)==1 and re.search(VENDOR_LABEL,p,re.I) and len(vs)==1:
        anchor,alias=ss[0],vs[0]['value']
    elif not ss and re.search(r'\bidentif\w*\b',p,re.I) and len(vs)==2:
        first,second=vs
        if re.search(VENDOR_LABEL,v[first['end']:second['start']],re.I):
            anchor,alias=first['value'],second['value']
    if not anchor or key(anchor)==key(alias): return None
    # Both literal strings must occur in the source. This is NOT semantic verification.
    supported={key(t['value']) for t in a['typed_literals'] if t['kind']=='identifier' and t['support']!='literal_not_located'}
    if not {key(anchor),key(alias)} <= supported: return None
    return dict(record_anchor=key(anchor),vendor_reference=key(alias),raw_anchor=anchor,raw_reference=alias,**evidence(a),status='candidate_alias_not_verified')

def build(source,candidates):
    # Recompute from the source export, reject mismatched or tampered candidate artifacts.
    raw=Path(source).read_bytes(); data=json.loads(raw); expected=n.build(data)
    expected['input_file_sha256']=hashlib.sha256(raw).hexdigest()
    got=json.loads(Path(candidates).read_bytes())
    if got!=expected: raise ValueError('Candidate artifact differs from recomputed source export; check exact input files')
    return analyze(got,hashlib.sha256(Path(candidates).read_bytes()).hexdigest())

def analyze(c,artifact_hash):
    idx=defaultdict(lambda:{'spellings':set(),'source_mentions':[],'claim_mentions':[]}); edges=[]; aliases=[]; groups=defaultdict(list)
    for ch in c['chunks']:
        groups[ch['source_text_sha256']].append({'chunk_id':ch['chunk_id'],'document_id':ch['document_id'],'source_locator':ch['source_locator']})
        for t in ch['source_literals']:
            if t['kind']!='identifier': continue
            row=idx[key(t['value'])]; row['spellings'].add(t['raw'])
            row['source_mentions'].append(dict(chunk_id=ch['chunk_id'],document_id=ch['document_id'],source_locator=ch['source_locator'],start=t['start'],end=t['end'],raw=t['raw']))
    for a in c['assertions']:
        for t in a['typed_literals']:
            if t['kind']!='identifier': continue
            row=idx[key(t['value'])]; row['spellings'].add(t['raw'])
            row['claim_mentions'].append(dict(assertion_id=a['assertion_id'],chunk_id=a['chunk_id'],claim_field=t['claim_field'],raw=t['raw'],support=t['support'],source_occurrences=t['source_occurrences']))
        # Keep sets on each side; never generate Cartesian-product edges or merge IDs.
        ss=uniq([key(t['value']) for t in a['typed_literals'] if t['kind']=='identifier' and t['claim_field']=='subject'])
        vv=uniq([key(t['value']) for t in a['typed_literals'] if t['kind']=='identifier' and t['claim_field']=='value'])
        pp=uniq([key(t['value']) for t in a['typed_literals'] if t['kind']=='identifier' and t['claim_field']=='predicate'])
        if len(set(ss+vv+pp))>=2:
            p=a['predicate']; kind='reference_hint' if REF.search(p) else 'identity_hint' if IDENT.search(p) else 'co_mention_only'
            edges.append(dict(subject_identifiers=ss,predicate_identifiers=pp,value_identifiers=vv,subject=a['subject'],predicate=p,value=a['value'],kind=kind,all_identifier_literals_located=all(t['support']!='literal_not_located' for t in a['typed_literals'] if t['kind']=='identifier'),status='unresolved_assertion_relationship',**evidence(a)))
        alias=vendor_alias(a)
        if alias: aliases.append(alias)
    by_alias=defaultdict(list)
    for a in aliases: by_alias[a['vendor_reference']].append(a)
    collisions=[]
    for ref,rows in sorted(by_alias.items()):
        anchors=sorted({a['record_anchor'] for a in rows})
        if len(anchors)>1:
            collisions.append(dict(vendor_reference=ref,competing_record_anchors=anchors,alias_candidates=rows,status='ambiguous_reference_do_not_merge',qualification='Distinct record anchors share a proposed vendor reference. May reflect a namespace collision, duplicate numbering, or extraction error; identity requires review.'))
    duplicates=[dict(source_text_sha256=h,members=members,status='identical_extracted_text_not_physical_file_verification') for h,members in sorted(groups.items()) if len(members)>1]
    index=[]
    for k,row in sorted(idx.items()):
        index.append(dict(identifier_key=k,spellings=sorted(row['spellings']),source_mentions=row['source_mentions'],claim_mentions=row['claim_mentions'],distinct_source_chunks=len({x['chunk_id'] for x in row['source_mentions']}),status='lexical_index_not_entity'))
    return dict(version=VERSION,synthetic_only=True,input_content_sha256=c['input_content_sha256'],candidate_file_sha256=artifact_hash,counts=dict(assertions_indexed=len(c['assertions']),source_chunks=len(c['chunks']),distinct_identifier_keys=len(index),identifier_keys_in_multiple_chunks=sum(x['distinct_source_chunks']>1 for x in index),source_identifier_occurrences=sum(len(x['source_mentions']) for x in index),claim_identifier_occurrences=sum(len(x['claim_mentions']) for x in index),relationship_candidates=len(edges),relationship_kinds=dict(Counter(x['kind'] for x in edges)),vendor_reference_candidates=len(aliases),ambiguous_vendor_references=len(collisions),identical_source_text_groups=len(duplicates),automatic_entity_merges=0,canonical_entities_resolved=0,semantic_verdicts_completed=0,reconciliations_completed=0),identifier_index=index,relationship_candidates=edges,vendor_reference_candidates=aliases,identity_review_queue=collisions,identical_source_text_groups=duplicates,limitations=['All identifiers are case-folded lexical keys, not canonical entities; original spelling and every source occurrence are retained.','Identity/reference hints and vendor-number candidates are heuristic, not semantic verdicts. No merging or equivalence inference, even for identical references or text.','Collision review only detects the explicit vendor-number constructions supported by this pilot; absence of a flag does not imply uniqueness.','Source-text duplicates are not physical-file duplicates. Source offsets refer to stored extraction chunks.','No API calls, financial calculations, legal conclusions or evaluation-key access.'])

def fixture():
    d=n.fixture(); ch=d[0]['input'][0]; cr=d[0]['output']['chunk_results'][0]
    facts=[('Bill AX-123','is identified as vendor bill','VN-444','Bill AX-123 vendor bill VN-444'),('Bill BX-456','is identified as vendor bill','VN-444','Bill BX-456 vendor bill VN-444'),('Release ZZ-9','references bill','AX-123','Release ZZ-9 references bill AX-123'),('Service bill','is identified as','CX-789; vendor invoice VN-555','CX-789; vendor invoice VN-555')]
    ch['text']='\n'.join(q for _,_,_,q in facts); cr['facts']=[dict(category='financial',subject=s,predicate=p,value=v,evidence_quote=q) for s,p,v,q in facts];return d

class Tests(unittest.TestCase):
    def result(self): return analyze(n.build(fixture()),'test')
    def test_collision(self):
        r=self.result(); self.assertEqual(r['counts']['ambiguous_vendor_references'],1);self.assertEqual(r['identity_review_queue'][0]['competing_record_anchors'],['ax-123','bx-456'])
    def test_no_merge(self): self.assertEqual(self.result()['counts']['automatic_entity_merges'],0)
    def test_reference_not_alias(self): self.assertEqual(self.result()['counts']['vendor_reference_candidates'],3)
    def test_inline_alias(self): self.assertTrue(any(a['record_anchor']=='cx-789' for a in self.result()['vendor_reference_candidates']))
    def test_source_offsets(self):
        d=n.build(fixture());text=d['chunks'][0]['source_text'];r=analyze(d,'test')
        for x in r['identifier_index']:
            for m in x['source_mentions']: self.assertEqual(text[m['start']:m['end']],m['raw'])
    def test_preserve_spelling(self): self.assertIn('AX-123',next(x for x in self.result()['identifier_index'] if x['identifier_key']=='ax-123')['spellings'])
    def test_no_cross_product(self):
        d=fixture();f=d[0]['output']['chunk_results'][0]['facts'][2];f['subject']='Release ZZ-9 AX-123';f['value']='AX-123 BX-456';r=analyze(n.build(d),'test');e=next(x for x in r['relationship_candidates'] if x['kind']=='reference_hint');self.assertEqual(e['subject_identifiers'],['zz-9','ax-123']); self.assertFalse(e['all_identifier_literals_located'] is False) # both in chunk, not necessarily related
    def test_unlocated_alias(self):
        d=fixture();d[0]['output']['chunk_results'][0]['facts'][0]['value']='MISSING-1';r=analyze(n.build(d),'test');self.assertEqual(r['counts']['ambiguous_vendor_references'],0)
    def test_duplicate_text(self):
        d=fixture();e=copy.deepcopy(d[0]);e['output']['batch_id']='b2';e['input'][0]['chunk_id']='c2';e['output']['chunk_results'][0]['chunk_id']='c2';r=analyze(n.build(d+[e]),'test');self.assertEqual(r['counts']['identical_source_text_groups'],1)
    def test_tamper(self):
        with tempfile.TemporaryDirectory() as t:
            s=Path(t)/'s';p=Path(t)/'c';s.write_text(json.dumps(fixture()));d=n.build(fixture());d['input_file_sha256']=hashlib.sha256(s.read_bytes()).hexdigest();p.write_text(json.dumps(d));self.assertEqual(build(s,p)['counts']['assertions_indexed'],4);d['assertions'][0]['value']='bad';p.write_text(json.dumps(d));self.assertRaises(ValueError,build,s,p)
    def test_no_overwrite(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'x';n.save(p,{});self.assertRaises(FileExistsError,n.save,p,{})

def main():
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='cmd',required=True);sub.add_parser('self-test');r=sub.add_parser('run');r.add_argument('--input',required=True);r.add_argument('--candidates',required=True);r.add_argument('--output',required=True);r.add_argument('--confirm-synthetic',action='store_true');a=p.parse_args()
    if a.cmd=='self-test': unittest.main(argv=['self-test'],verbosity=2);return
    if not a.confirm_synthetic:p.error('--confirm-synthetic required')
    try:
        out=build(a.input,a.candidates);n.save(a.output,out);print('V2.3.7.1-alpha identity review | no model calls');print(json.dumps(out['counts'],indent=2));print('Saved:',a.output)
    except (ValueError,OSError,KeyError,TypeError) as e:p.exit(1,f'STOPPED: {e}\n')
if __name__=='__main__':main()
