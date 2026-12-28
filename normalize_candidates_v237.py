"""LexAudit V2.3.7-alpha — source-local assertion normalization, synthetic only.
No network or evaluation-key access. Role hints are not semantic verdicts.
Requires frozen batch_analyze_v211.py for structural and quotation validation.
"""
import argparse, hashlib, json, re, unittest, tempfile
from collections import Counter, defaultdict
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from batch_analyze_v211 import validate, quote_match

VERSION='2.3.7-alpha-candidate-schema'
# Open identifier syntax, not a list of familiar record prefixes. Only lexical candidates.
ID=re.compile(r'(?<![\w-])(?=[A-Za-z0-9-]*[A-Za-z])(?=[A-Za-z0-9-]*\d)[A-Za-z0-9]+(?:-[A-Za-z0-9]+)+(?![\w-])')
MONEY=re.compile(r'(?<![\w\d])(?:\$|USD\s+)(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d{2})?(?![\d.,])',re.I)
MONTH=r'Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?'
DATE=re.compile(r'\b(?:\d{4}-\d{2}-\d{2}|\d{1,2}\s+(?:'+MONTH+r')\s+\d{4}|(?:'+MONTH+r')\s+\d{1,2},?\s+\d{4})\b',re.I)
# Nonexclusive predicate-based hints; these do not classify entire documents.
ROLES={
 'request_scope':r'\brequest(?:ed|s)?\b|\basked\b',
 'identity_or_reference':r'\b(?:identif\w*|reference\w*|trace|attachment|related contract|associated with|applies to|belongs to)\b',
 'party_or_agent':r'\b(?:vendor|payee|beneficiary|supplier|parties|signatory|sender|recipient|customer|recorded by|issued by)\b',
 'monetary_term':r'\b(?:amount|total|maximum|ceiling|compensation|increase|billed|price|balance|cost)\b',
 'credit_adjustment':r'\b(?:credit\w*|refund\w*|adjustment\w*)\b',
 'settlement_or_reversal':r'\b(?:settle\w*|revers\w*|returned|clearing)\b',
 'payment_release':r'\b(?:release\w*|disburse\w*|payment|transfer\w*|remittance)\b',
 'temporal_term':r'\b(?:date\w*|period|term|commenc\w*|start\w*|begin\w*|expire\w*|processed|sent)\b',
 'authorization_or_execution':r'\b(?:approv\w*|authoriz\w*|execut\w*|sign\w*|certif\w*)\b',
 'acceptance_or_inspection':r'\b(?:accept\w*|inspect\w*|performed|functional test)\b',
 'production_or_custody':r'\b(?:withh\w*|disclos\w*|retain\w*|locat\w*|furnished|enclos\w*|transmi\w*|dispatch\w*|produc\w*|creat\w*|clos\w*|included|supplied|partial release)\b',
 'obligation_or_condition':r'\b(?:must|shall|require\w*|condition\w*|prohibit\w*|obligation\w*|limited|eligible)\b',
 'status_or_qualification':r'\b(?:status|disposition|not|no|does not|subject to|exception|limitation|unverified)\b',
}

def canon(x): return ' '.join(x.split()).casefold()
def digest(x): return hashlib.sha256(json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
def date_value(s):
    for fmt in ('%Y-%m-%d','%d %B %Y','%d %b %Y','%B %d, %Y','%b %d, %Y','%B %d %Y','%b %d %Y'):
        try: return datetime.strptime(s,fmt).date().isoformat()
        except ValueError: pass
    return None

def tokens(text):
    out=[]
    for kind,pat in [('identifier',ID),('amount',MONEY),('date',DATE)]:
        for m in pat.finditer(text):
            raw=m.group(); val=raw
            if kind=='amount': val=format(Decimal(re.sub(r'[^0-9.]','',raw)),'.2f')
            if kind=='date': val=date_value(raw)
            if val is not None: out.append(dict(kind=kind,raw=raw,value=val,start=m.start(),end=m.end()))
    return sorted(out,key=lambda x:(x['start'],x['end'],x['kind']))

def signature(t): return (t['kind'],t['value'].casefold())

def build(data):
    if not isinstance(data,list) or not data: raise ValueError('Expected nonempty validated extraction export')
    seen=set(); batches=set(); chunks=[]; assertions=[]; groups=[]; vocab=Counter(); counts=Counter()
    for b in data:
        src=b['input']; result=b['output']; bid=result['batch_id']
        if bid in batches: raise ValueError('Duplicate batch')
        batches.add(bid)
        byid={c['chunk_id']:c for c in src}
        if len(byid)!=len(src): raise ValueError('Duplicate input chunk')
        validate(bid,src,result)
        for cr in result['chunk_results']:
            cid=cr['chunk_id']
            if cid in seen: raise ValueError('Duplicate chunk across batches')
            seen.add(cid); c=byid[cid]; text=c['text']; local=defaultdict(list)
            st=tokens(text); source_index=defaultdict(list)
            for t in st: source_index[signature(t)].append(t)
            for i,f in enumerate(cr['facts']):
                aid='CLAIM-'+digest([bid,cid,i,f])[:32]; method,a,z=quote_match(f['evidence_quote'],text)
                q=text[a:z]; hints=[k for k,p in ROLES.items() if re.search(p,f['predicate'],re.I)]
                vocab[(f['category'],canon(f['predicate']))]+=1
                lex=[]
                for name in ('subject','predicate','value'):
                    for t in tokens(f[name]):
                        matches=source_index.get(signature(t),[])
                        inside=[m for m in matches if a<=m['start'] and m['end']<=z]
                        lex.append(dict(t,claim_field=name,support='literal_in_quote' if inside else 'literal_in_chunk' if matches else 'literal_not_located',source_occurrences=inside or matches))
                for hint in hints: counts[hint]+=1
                row=dict(assertion_id=aid,batch_id=bid,chunk_id=cid,document_id=c['document_id'],source_locator=c['source_locator'],category=f['category'],subject=f['subject'],predicate=f['predicate'],value=f['value'],model_quote=f['evidence_quote'],role_hints=hints,typed_literals=lex,evidence=dict(start=a,end=z,quote=q,match=method),semantic_status='not_reviewed',source_chunk_status=cr['status'])
                assertions.append(row); local[f['subject']].append(aid)
            for subject,aids in local.items():
                groups.append(dict(group_id='LOCAL-'+digest([cid,subject])[:32],chunk_id=cid,subject=subject,assertion_ids=aids,identity_status='unresolved_source_local_group'))
            chunks.append(dict(chunk_id=cid,document_id=c['document_id'],source_locator=c['source_locator'],source_text=text,source_text_sha256=hashlib.sha256(text.encode()).hexdigest(),extraction_status=cr['status'],notes=cr['notes'],assertion_count=len(cr['facts']),source_literals=st))
    lc=Counter(t['support'] for r in assertions for t in r['typed_literals']); kinds=Counter(t['kind'] for r in assertions for t in r['typed_literals'])
    return dict(version=VERSION,synthetic_only=True,input_content_sha256=digest(data),counts=dict(batches=len(batches),chunks=len(chunks),assertions=len(assertions),source_local_subject_groups=len(groups),assertions_with_role_hints=sum(bool(r['role_hints']) for r in assertions),assertions_without_role_hints=sum(not r['role_hints'] for r in assertions),typed_literal_occurrences=dict(kinds),literal_support=dict(lc),role_hint_occurrences=dict(counts),semantic_verdicts_completed=0,canonical_entities_resolved=0,reconciliations_completed=0),chunks=chunks,assertions=assertions,source_local_subject_groups=groups,predicate_inventory=[dict(category=c,predicate=p,count=n) for (c,p),n in sorted(vocab.items())],limitations=['Candidate schema only; no document classification, canonical entity resolution or reconciliation.','Role hints are nonexclusive predicate regex matches, not verified semantics. Raw claims are preserved even when no hint matches.','Literal matches only establish occurrence, not claim entailment or relationships. Amounts and dates are parsed conservatively; ranges, unmarked monetary values and partial dates may be missed.','Subject groups are exact strings local to a chunk, not resolved entities. Never sum candidate amounts or merge records based on these groups.','No legal authorities, model calls, or answer-key access. All claims remain unreviewed.'])

def save(path,result):
    with Path(path).open('x',encoding='utf-8') as f: json.dump(result,f,ensure_ascii=False,indent=2); f.write('\n')

def fixture():
    txt='Voucher ZX-900 records $1,250.00 on 12 March 2025.\nVoucher Q-2 records $20.00. No settlement certified.'
    c=dict(chunk_id='c',document_id='d',source_locator='page:1',text=txt)
    fs=[dict(category='financial',subject='ZX-900',predicate='records amount',value='$1,250.00',evidence_quote='Voucher ZX-900 records $1,250.00 on 12 March 2025.'),dict(category='financial',subject='Q-2',predicate='does not certify settlement',value='No settlement certified.',evidence_quote='No settlement certified.')]
    return [dict(input=[c],output=dict(batch_id='b',chunk_results=[dict(chunk_id='c',document_id='d',source_locator='page:1',status='extracted',facts=fs,notes=[])]))]

class Tests(unittest.TestCase):
    def test_preserve(self):
        d=fixture(); r=build(d); self.assertEqual(r['counts']['assertions'],2); self.assertEqual(r['assertions'][1]['predicate'],d[0]['output']['chunk_results'][0]['facts'][1]['predicate'])
    def test_generic_id(self): self.assertEqual([t['value'] for t in tokens('ZX-900 Q-2 2025-03-12') if t['kind']=='identifier'],['ZX-900','Q-2'])
    def test_typed(self): self.assertEqual([t['value'] for t in tokens('$1,250.00 12 March 2025')],['1250.00','2025-03-12'])
    def test_context_only(self): self.assertEqual(build(fixture())['assertions'][1]['typed_literals'][0]['support'],'literal_in_chunk')
    def test_missing_literal(self):
        d=fixture();d[0]['output']['chunk_results'][0]['facts'][0]['value']='$999.00'; self.assertEqual(build(d)['assertions'][0]['typed_literals'][-1]['support'],'literal_not_located')
    def test_bad_quote(self):
        d=fixture();d[0]['output']['chunk_results'][0]['facts'][0]['evidence_quote']='invented'; self.assertRaises(ValueError,build,d)
    def test_multi_subject(self): self.assertEqual(len(build(fixture())['source_local_subject_groups']),2)
    def test_duplicate_chunk(self):
        d=fixture(); import copy; e=copy.deepcopy(d[0]);e['output']['batch_id']='b2'; self.assertRaises(ValueError,build,d+[e])
    def test_no_approval(self):
        r=build(fixture()); self.assertEqual(r['counts']['semantic_verdicts_completed'],0);self.assertTrue(all(x['semantic_status']=='not_reviewed' for x in r['assertions']))
    def test_no_overwrite(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'r.json';save(p,{});self.assertRaises(FileExistsError,save,p,{})
    def test_unmapped(self):
        d=fixture();d[0]['output']['chunk_results'][0]['facts'][0]['predicate']='miscellaneous';self.assertEqual(build(d)['assertions'][0]['role_hints'],[])
    def test_invalid_date(self): self.assertEqual(tokens('2025-02-30'),[])

def main():
    p=argparse.ArgumentParser(description=__doc__); sub=p.add_subparsers(dest='cmd',required=True);sub.add_parser('self-test');r=sub.add_parser('run');r.add_argument('--input',required=True);r.add_argument('--output',required=True);r.add_argument('--confirm-synthetic',action='store_true');a=p.parse_args()
    if a.cmd=='self-test': unittest.main(argv=['self-test'],verbosity=2);return
    if not a.confirm_synthetic: p.error('--confirm-synthetic required')
    try:
        raw=Path(a.input).read_bytes();out=build(json.loads(raw));out['input_file_sha256']=hashlib.sha256(raw).hexdigest();save(a.output,out);print('V2.3.7-alpha candidate schema | no model calls');print(json.dumps(out['counts'],indent=2));print('Saved:',a.output)
    except (ValueError, OSError, KeyError, TypeError) as e: p.exit(1,f'STOPPED: {e}\n')
if __name__=='__main__': main()
