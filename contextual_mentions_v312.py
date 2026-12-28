"""LexAudit 3.1.2 alpha — contextual mention candidates (synthetic only).
Read-only source database, exact evidence spans. No model, identity merge, totals,
legal conclusions, or approved facts. Uses explicit local labels, not filename IDs.
"""
import argparse, collections, json, re, sqlite3, tempfile, unittest
from pathlib import Path
import evidence_inventory_v310 as inv
import classify_records_v311 as clf
VERSION='3.1.2-alpha-contextual-mentions'
# Role candidates from an explicit label immediately before the literal. The role
# describes the statement, not whether it is true or legally effective.
MONEY={
 'original_contract_ceiling':r'original maximum compensation|maximum payable for original scope|original (?:contract )?(?:ceiling|maximum)',
 'previous_contract_ceiling':r'previous maximum|prior (?:authorized )?maximum',
 'proposed_contract_ceiling':r'proposed (?:revised )?(?:maximum|ceiling)',
 'revised_contract_ceiling_reported':r'revised (?:maximum|ceiling)',
 'contract_ceiling_reported':r'(?:contract )?ceiling|maximum compensation',
 'change_amount_reported':r'increase|additional compensation|change amount|board approved an additional',
 'invoice_total_reported':r'total billed|invoice total|total due|total payable|total',
 'original_bill_reported':r'original (?:bill|invoice)(?: amount)?',
 'adjusted_balance_reported':r'revised amount due|adjusted (?:balance|amount due)|balance due',
 'bill_credit_reported':r'credit(?: for [a-z][a-z ]{0,65})?|credit amount',
 'gross_transfer_reported':r'gross transfer|gross release|gross payment',
 'release_aggregate_reported':r'release totals(?: in this extract)?|total releases|aggregate releases',
 'net_settlement_reported':r'net settled|net settlement|net amount settled',
 'bank_credit_reported':r'credited|bank credit',
 'bank_return_reported':r'partial return|bank return|returned amount',
}
DATE={
 'authorization_date_reported':r'board authorization|approval date|authorized on|approved on',
 'execution_date_reported':r'execution by both parties|execution date|executed|signed',
 'work_start_date_reported':r'additional work begins|work begins|work commenced|(?:additional )?work (?:on|started on)|starting the additional work on',
 'funds_certification_date_reported':r'funds certification dated|funds certification date',
 'policy_effective_date_reported':r'effective|effective date|in force',
 'processing_date_reported':r'processed|processing date',
 'invoice_date_reported':r'invoice date|bill date',
 'release_date_reported':r'release date|released on',
 'bank_settlement_date_reported':r'settled on|settlement date',
}
# Explicit type-dependent labels are safer than assigning every amount in a bill
# to an invoice total or every amount in a ledger to a release.
TYPE_RESTRICT={
 'invoice_total_reported':{'invoice_or_bill'},
 'bill_credit_reported':{'credit'},
 'bank_credit_reported':{'bank_record'}, 'bank_return_reported':{'bank_record'},
 'net_settlement_reported':{'bank_record'}, 'release_aggregate_reported':{'payment'},
 'gross_transfer_reported':{'payment'},
}
NEG=re.compile(r'\b(?:not|never|no|without|denied|hypothetical|example|estimated|if|requested|requesting|may|would)\b',re.I)
STATUS={
 'pending_transfer_reported':r'queued\s*,?\s*not sent|pending|queued|not released|not sent',
 'release_reported':r'sent|released|dispatched',
 'bank_credit_reported':r'credited|settled',
 'bank_return_reported':r'partial return|returned in full|returned',
}

def evidence(t,a,b): return {'start':a,'end':b,'quote':t[a:b]}
def line_bounds(t,a,b):
 lo=t.rfind('\n',0,a)+1; hi=t.find('\n',b)
 return lo,len(t) if hi<0 else hi

def local_roles(t,m,kind):
 a,b=m['start'],m['end']; lo,hi=line_bounds(t,a,b); line=t[lo:hi]; before=t[lo:a]; after=t[b:hi]
 candidates=[]
 def add(role,s,e,rule):
  if role in TYPE_RESTRICT and kind not in TYPE_RESTRICT[role]: return
  candidates.append((role,s,e,rule))
 # Don't interpret requested values as actual amounts or dates.
 if kind in ('request','unresolved'): return []
 rules=MONEY if m['kind']=='money' else DATE if m['kind']=='date' else {}
 for role,pat in rules.items():
  match=re.search(r'(?<![\w-])(?:'+pat+r')\s*(?:[:=]|\bis\b)?\s*$',before,re.I)
  if match:
   # Refuse negated/conditional label clauses; allow explicit proposed ceiling
   # and board approved additional value as reported, not effective.
   clause=re.split(r'[;|.!?]',before[:match.start()])[-1]
   if not NEG.search(clause) and not NEG.search(match.group()) and not (role=='invoice_total_reported' and match.group().strip().lower().rstrip(':=').strip()=='total' and before[:match.start()].strip()):
    add(role,lo+match.start(),b,'adjacent_label')
  elif not before.strip() and lo:
   prev_end=lo-1; prev_start=t.rfind('\n',0,prev_end)+1; prev=t[prev_start:prev_end]
   if re.fullmatch(r'\s*(?:'+pat+r')\s*[:=]?\s*',prev,re.I):
    add(role,prev_start,b,'preceding_label_line')
 # A status-qualified transfer on a pipe-delimited row. Never treat "not sent"
 # as sent, and require a literal ID and exactly one money mention on the row.
 if m['kind']=='money' and kind in ('payment','bank_record','credit') and len(list(inv.PATTERNS['money'].finditer(line)))==1 and inv.PATTERNS['identifier'].search(line):
  if kind=='payment' and '|' in before:
   status=before.rsplit('|',2)[-2].strip() if before.rstrip().endswith('|') and before.count('|')>=2 else ''
   for role in ('pending_transfer_reported','release_reported'):
    if re.fullmatch(STATUS[role],status,re.I): add(role,lo,b,'explicit_row_status')
  if kind=='bank_record' and '|' in before:
   tail=before.rsplit('|',1)[-1].strip()
   for role in ('bank_credit_reported','bank_return_reported'):
    if re.fullmatch(STATUS[role],tail,re.I): add(role,lo,b,'explicit_row_status')
  if kind=='credit':
   if re.search(r'\bcredit\s+'+inv.PATTERNS['identifier'].pattern+r'\s*[,;:]?\s*$',before,re.I) and not NEG.search(before): add('bill_credit_reported',lo,b,'explicit_credit_row')
 # A negation/alternative immediately after the number is not safely resolved.
 if re.match(r'\s*(?:or\b|rather than\b|was not\b|not\b)',after,re.I): return []
 # Deduplicate equal roles; retain the widest supporting context, not just the number.
 # Suppress less-specific suffix labels only when a longer literal label
 # ends at the same value (e.g. proposed revised maximum vs revised maximum).
 candidates=[x for x in candidates if not (x[3]=='adjacent_label' and any(y[3]=='adjacent_label' and y[1]<x[1] and y[2]==x[2] for y in candidates))]
 unique={}
 for role,s,e,rule in candidates:
  if role not in unique or s<unique[role][0]: unique[role]=(s,e,rule)
 return [{'role':r,'rule':v[2],'evidence':evidence(t,v[0],v[1])} for r,v in sorted(unique.items())]

def interpret(t,mentions,kind):
 out=[]
 for m in mentions:
  if t[m['start']:m['end']]!=m['quote']: raise ValueError('Mention span mismatch')
  if m['kind'] not in ('money','date'): continue
  roles=local_roles(t,m,kind)
  status='role_candidate' if len(roles)==1 else 'ambiguous' if roles else 'unresolved'
  lo,hi=line_bounds(t,m['start'],m['end'])
  # Local ID mentions are potential context only, never resolved identities.
  ids=[dict(evidence(t,lo+x.start(),lo+x.end()),value=x.group()) for x in inv.PATTERNS['identifier'].finditer(t[lo:hi])]
  out.append({'mention':m,'status':status,'role_candidates':roles,'line_context':evidence(t,lo,hi),'local_identifier_mentions':ids,'review_required':True})
 return out

def build(db):
 base=inv.build(db); classifications=clf.build(db)
 with sqlite3.connect(db.resolve().as_uri()+'?mode=ro',uri=True) as c:
  rows=c.execute('SELECT u.doc_id,u.locator,u.text FROM units u JOIN documents d ON d.id=u.doc_id WHERE d.present=1').fetchall()
 texts={(d,l):t for d,l,t in rows}
 expected={(d['id'],u['locator']) for d in base['documents'] for u in d['units']}
 if len(texts)!=len(rows) or set(texts)!=expected: raise ValueError('Source unit inventory changed')
 by_id={d['document_id']:d for d in classifications['documents']}
 out=[]; counts=collections.Counter(); roles=collections.Counter(); kinds=collections.Counter()
 for d in base['documents']:
  cls=by_id[d['id']]
  if cls['sha256']!=d['sha256']: raise ValueError('Classification source mismatch')
  for u in d['units']:
   t=texts[d['id'],u['locator']]
   if inv.sha(t)!=u['text_sha256']: raise ValueError('Source text changed')
   entries=interpret(t,u['mentions'],cls['classification_hint'])
   for e in entries:
    counts[e['status']]+=1; kinds[e['mention']['kind']]+=1
    if e['status']=='role_candidate': roles[e['role_candidates'][0]['role']]+=1
    for span in [e['mention'],e['line_context']]+[r['evidence'] for r in e['role_candidates']]+e['local_identifier_mentions']:
     if t[span['start']:span['end']]!=span['quote']: raise ValueError('Evidence span mismatch')
    out.append(dict(e,document_id=d['id'],path=d['path'],source_sha256=d['sha256'],locator=u['locator'],text_sha256=u['text_sha256'],classification_hint=cls['classification_hint'],unit_status=u['status']))
 return {'version':VERSION,'synthetic_operator_attestation':True,'scope':'Explicit label and row-status candidates; unresolved values retained. Occurrences include duplicate source copies. Not identity resolution, settlement verification, reconciliation, legal analysis or generalization evidence.','summary':{'documents':len(base['documents']),'units':len(rows),'mentions_screened':len(out),'mention_types':dict(kinds),'candidate_roles':counts['role_candidate'],'ambiguous_mentions':counts['ambiguous'],'unresolved_mentions':counts['unresolved'],'role_counts':dict(roles),'byte_duplicate_groups':base['summary']['byte_duplicate_groups'],'model_calls':0,'approved_facts':0,'approved_relationships':0,'approved_reconciliations':0},'mentions':out}

class Tests(unittest.TestCase):
 def result(self,t,k): return interpret(t,inv.extract(t)[0],k)
 def role(self,t,k): return [x['role_candidates'][0]['role'] if x['status']=='role_candidate' else x['status'] for x in self.result(t,k)]
 def test_invoice(self): self.assertEqual(self.role('Total billed\n$20,000.00','invoice_or_bill'),['invoice_total_reported'])
 def test_bare(self): self.assertEqual(self.role('$20,000.00','invoice_or_bill'),['unresolved'])
 def test_proposed(self): self.assertEqual(self.role('proposed revised maximum is $117,000.00','change_or_approval'),['proposed_contract_ceiling']);self.assertEqual(self.role('proposed revised maximum: $117,000.00','change_or_approval'),['proposed_contract_ceiling'])
 def test_pending(self): self.assertEqual(self.role('WT-931C | queued, not sent | $5,000.00','payment'),['pending_transfer_reported'])
 def test_release(self): self.assertEqual(self.role('WT-931A | sent | $9,000.00','payment'),['release_reported'])
 def test_bank(self): self.assertEqual(self.role('WT-931A | credited $9,000.00','bank_record'),['bank_credit_reported']);self.assertEqual(self.role('WT-931A | partial return $1,500.00','bank_record'),['bank_return_reported'])
 def test_net(self): self.assertEqual(self.role('Net settled: $8,000.00','bank_record'),['net_settlement_reported'])
 def test_credit(self): self.assertEqual(self.role('credit CN-931A, $1,000.00, returned materials.','credit'),['bill_credit_reported'])
 def test_request(self): self.assertEqual(self.role('Total billed: $8.00','request'),['unresolved'])
 def test_negation(self): self.assertEqual(self.role('No invoice total: $8.00','invoice_or_bill'),['unresolved'])
 def test_type_guard(self): self.assertEqual(self.role('TOTAL $8.00','payment'),['unresolved'])
 def test_date(self): self.assertEqual(self.role('Board authorization\n10 April 2025','change_or_approval'),['authorization_date_reported'])
 def test_aggregate(self): self.assertEqual(self.role('Release totals in this extract: $31,600.00','payment'),['release_aggregate_reported'])
 def test_offsets(self):
  t='Heading\n  Total billed\n$20,000.00'; r=self.result(t,'invoice_or_bill')[0]['role_candidates'][0]['evidence'];self.assertEqual(t[r['start']:r['end']],r['quote'])
 def test_no_overwrite(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'x';p.write_text('old');self.assertRaises(FileExistsError,inv.save,p,{});self.assertEqual(p.read_text(),'old')

def main():
 p=argparse.ArgumentParser(description=__doc__);s=p.add_subparsers(dest='cmd',required=True);s.add_parser('self-test');r=s.add_parser('run');r.add_argument('--db',type=Path,required=True);r.add_argument('--output',type=Path,required=True);r.add_argument('--confirm-synthetic',action='store_true',required=True);a=p.parse_args()
 if a.cmd=='self-test': return 0 if unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests)).wasSuccessful() else 1
 if a.output.exists(): raise FileExistsError('Output already exists')
 result=build(a.db);inv.save(a.output,result);print(json.dumps(result['summary'],indent=2));print('Saved:',a.output);return 0
if __name__=='__main__': raise SystemExit(main())
