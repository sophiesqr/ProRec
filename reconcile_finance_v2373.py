"""LexAudit V2.3.7.3-alpha: offline financial source-layout pilot.
Recognized layouts only; not a complete audit. No semantic approval or model calls.
Recomputes upstream artifacts; uses original source text, not candidate counts or answer keys.
"""
import argparse, hashlib, json, re, tempfile, unittest
from pathlib import Path
from collections import defaultdict, Counter
from decimal import Decimal
import normalize_candidates_v237 as n
import resolve_events_v2372 as e

VERSION='2.3.7.3-alpha-financial-layout-pilot'
I=r'[A-Za-z0-9]+(?:-[A-Za-z0-9]+)+'
M=r'\$(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d{2})?'
D=n.DATE.pattern

def money(s):
    if not re.fullmatch(M,s): raise ValueError('Unsupported amount: '+s)
    return Decimal(s[1:].replace(',',''))
def fmt(x): return format(x,'.2f') if x is not None else None
def key(s): return ' '.join(s.split()).casefold()
def date(s):
    d=n.date_value(s)
    if not d: raise ValueError('Unsupported date: '+s)
    return d

def parse(ch):
    t=ch['source_text']; lines=[x.strip() for x in t.splitlines() if x.strip()]
    def span(m):
        return dict(chunk_id=ch['chunk_id'],document_id=ch['document_id'],source_locator=ch['source_locator'],start=m.start(),end=m.end(),quote=m.group(),source_text_sha256=ch['source_text_sha256'])
    def get(p):
        ms=list(re.finditer(p,t,re.M|re.I))
        if len(ms)!=1: raise ValueError('Expected exactly one field: '+p)
        return ms[0]
    def field(label,pat): return get(r'^\s*(?:'+label+r')[ \t]+('+pat+r')[ \t]*$')
    def row(kind,refs,**kw): return dict(kind=kind,**kw,evidence=[span(m) for m in refs])
    def title(s): return any(re.fullmatch(s,x,re.I) for x in lines[:5])
    if title(r'Invoice|Service bill|Bill for .+'):
        total=field('TOTAL|Total billed',M)
        if title('Invoice'):
            h=get(r'^\s*'+I+r'\s*/\s*('+I+r')[ \t]+('+D+r')[ \t]*$')
            # Invoice format has vendor as its own line before the title; no alias inferred.
            vendors=[x for x in lines[:5] if re.fullmatch(r'.+ LLC',x,re.I)]
            if len(vendors)!=1: raise ValueError('Vendor heading not unique')
            v=get(r'^\s*('+re.escape(vendors[0])+r')[ \t]*$')
        else:
            h=get(r'^\s*('+I+r')\s*\|\s*Vendor bill '+I+r'\s*\|\s*('+D+r')[ \t]*$')
            v=get(r'^\s*(.+? LLC)\s*/\s*(?:ACCOUNTS|BILLING)[^\n]*$')
        return 'bill',[row('bill',[h,v,total],bill=h[1],vendor=v[1],date=date(h[2]),amount=fmt(money(total[1])))]
    if title('Credit advice'):
        h=get(r'^\s*('+I+r')\s*\|\s*('+D+r')\s*\|\s*Applies to ('+I+r')\s*/\s*'+I+r'[ \t]*$')
        a=get(r'Credit for [^:\n]+:\s*('+M+r')\.\s*Original bill ('+M+r');\s*revised amount due ('+M+r')\.')
        q=get(r'This credit\s+reduces the bill balance; it is not a cash refund or bank reversal\.')
        v=get(r'^\s*(.+? LLC)\s*/\s*ACCOUNTS[^\n]*$')
        return 'credit',[row('credit',[h,a,q,v],credit=h[1],bill=h[3],vendor=v[1],date=date(h[2]),amount=fmt(money(a[1])),original=fmt(money(a[2])),revised=fmt(money(a[3])))]
    if title('Treasury release ledger extract'):
        q=get(r'All rows\s+below are recorded as released\.')
        total=get(r'Release totals in this extract:\s*('+M+r')\.')
        header=get(r'^\s*Release ID / trace[^\n]*Bill / vendor[^\n]*Date[^\n]*Amount[ \t]*$')
        body=t[header.end():total.start()]; out=[]
        # Every nonempty body line must conform; unknown rows block this layout.
        pattern=r'[ \t]*('+I+r')\s*/\s*('+I+r')[ \t]+('+I+r')\s*/\s*(\S+(?:[ \t]+\S+)*?)[ \t]{2,}('+D+r')[ \t]+('+M+r')[ \t]*'
        for m in re.finditer(r'[^\n]+',body):
            if not m.group().strip(): continue
            r=re.fullmatch(pattern,m.group())
            if not r: raise ValueError('Unrecognized ledger row: '+m.group().strip())
            ref=dict(chunk_id=ch['chunk_id'],document_id=ch['document_id'],source_locator=ch['source_locator'],start=header.end()+m.start(),end=header.end()+m.end(),quote=m.group(),source_text_sha256=ch['source_text_sha256'])
            x=row('release',[q,total],release=r[1],trace=r[2],bill=r[3],vendor=r[4],date=date(r[5]),amount=fmt(money(r[6])),status='released');x['evidence'].append(ref);out.append(x)
        if not out or sum(money('$'+r['amount']) for r in out)!=money(total[1]): raise ValueError('Ledger control total mismatch')
        return 'ledger',out
    if title('Bank reconciliation advice'):
        q=get(r'Amounts below are net of the listed reversal\.')
        header=get(r'^\s*Trace[ \t]+Result[ \t]+Net settled[ \t]*$')
        footer=get(r'No other transaction or bank history is certified by this advice\.')
        body=t[header.end():footer.start()];out=[]
        pattern=r'[ \t]*('+I+r')[ \t]+(?:(Settled)[ \t]+('+D+r')|(Returned in full)[ \t]+('+D+r'); no net settlement)[ \t]+('+M+r')[ \t]*'
        for m in re.finditer(r'[^\n]+',body):
            if not m.group().strip():continue
            r=re.fullmatch(pattern,m.group(),re.I)
            if not r:raise ValueError('Unrecognized clearing row: '+m.group().strip())
            ref=dict(chunk_id=ch['chunk_id'],document_id=ch['document_id'],source_locator=ch['source_locator'],start=header.end()+m.start(),end=header.end()+m.end(),quote=m.group(),source_text_sha256=ch['source_text_sha256'])
            x=row('clearing',[q,footer],trace=r[1],status='settled' if r[2] else 'returned_in_full',date=date(r[3] or r[5]),net=fmt(money(r[6])));x['evidence'].append(ref);out.append(x)
        if not out:raise ValueError('Empty clearing table')
        return 'clearing',out
    if title('ACH disbursement confirmation|Electronic funds transfer advice|Release voucher'):
        if title('ACH disbursement confirmation'):
            h=get(r'^\s*'+I+r'\s*/\s*('+I+r')[ \t]+('+D+r')[ \t]*$'); rid=h[1]; dt=date(h[2]); trace=field('ACH TRACE',I); tr=trace[1]; refs=[h,trace]
            b=field('INVOICE REFERENCE',I); v=field('PAYEE',r'[^\n]+?'); a=field('TOTAL',M); st=field('STATUS','Released|Pending')
        elif title('Electronic funds transfer advice'):
            h=field('Record',I+r'\s*/\s*'+I);rid=h[1].split('/')[-1].strip(); d=field('Processed',D);dt=date(d[1]);trace=field('Transfer identifier',I);tr=trace[1];refs=[h,d,trace]
            b=field('Bill applied to',I);v=field('Beneficiary',r'[^\n]+?');a=field('Gross transfer',M);st=field('Disposition','Released|Pending')
        else:
            h=get(r'^\s*('+I+r')\s*\|\s*('+D+r')\s*\|\s*Trace ('+I+r')[ \t]*$');rid=h[1];dt=date(h[2]);tr=h[3];refs=[h]
            b=field('Bill / agreement',I+r'\s*/\s*'+I);v=field('Beneficiary',r'[^\n]+?');a=field('Amount',M);st=field('Disposition','Released|Pending')
        return 'release',[row('release',refs+[b,v,a,st],release=rid,trace=tr,bill=b[1].split('/')[0].strip(),vendor=v[1].strip(),date=dt,amount=fmt(money(a[1])),status=key(st[1]))]
    return 'outside_supported_layouts',[]

def dedup(rows,field):
    groups=defaultdict(list)
    for r in rows:groups[key(r[field])].append(r)
    out={};conflicts=[];duplicates=0
    for k,rs in groups.items():
        signatures={n.digest({a:b for a,b in r.items() if a!='evidence'}) for r in rs}
        if len(signatures)!=1:conflicts.append(dict(key=k,records=rs));continue
        out[k]=dict(rs[0],evidence=[x for r in rs for x in r['evidence']]);duplicates+=len(rs)-1
    return out,conflicts,duplicates

def reconcile(c):
    by=defaultdict(list); coverage=[]; failures=[]
    for ch in c['chunks']:
        try: kind,rows=parse(ch)
        except ValueError as err:
            failures.append(dict(chunk_id=ch['chunk_id'],reason=str(err)));kind='layout_parse_failed';rows=[]
        coverage.append(dict(chunk_id=ch['chunk_id'],layout=kind,rows=len(rows)))
        for r in rows:by[r['kind']].append(r)
    bills,bc,bd=dedup(by['bill'],'bill'); releases,rc,rd=dedup(by['release'],'trace');credits,cc,cd=dedup(by['credit'],'credit'); clearing,sc,sd=dedup(by['clearing'],'trace')
    # Release IDs cannot identify competing traces. Exact duplicates only, never fuzzy merge.
    rid=defaultdict(list)
    for r in releases.values():rid[key(r['release'])].append(r)
    rc.extend(dict(key=k,records=rs) for k,rs in rid.items() if len(rs)>1)
    conflicts=bc+rc+cc+sc
    results=[];issues=[]; assigned=set()
    for k in sorted(set(bills)|{key(r['bill']) for r in releases.values()}|{key(r['bill']) for r in credits.values()}):
        b=bills.get(k);rs=[r for r in releases.values() if key(r['bill'])==k];cs=[r for r in credits.values() if key(r['bill'])==k]; blockers=[]
        if failures or conflicts: blockers.append('Global recognized-layout parse failure or conflicting key; arithmetic withheld')
        if not b: blockers.append('Original bill not recognized in supplied sources')
        if b:
            # Accept full vendor name or a unique leading word from a ledger, only within explicit bill key.
            vendor=key(b['vendor']); first=vendor.split()[0]; unique=sum(key(x['vendor']).split()[0]==first and key(x['vendor'])!=vendor for x in bills.values())==0
            if any(key(r['vendor'])!=vendor and not (unique and key(r['vendor'])==first) for r in rs):blockers.append('Vendor mismatch or ambiguous abbreviated vendor')
            if any(key(r['vendor'])!=vendor for r in cs):blockers.append('Credit vendor mismatch')
        released=[r for r in rs if r['status']=='released']; pending=[r for r in rs if r['status']=='pending']; original=Decimal(b['amount']) if b else None;adjusted=original
        if cs:
            if len(cs)!=1 or not b: blockers.append('Unsupported multiple-credit chain or missing original bill')
            else:
                cr=cs[0];adjusted=original-Decimal(cr['amount'])
                if original!=Decimal(cr['original']) or adjusted!=Decimal(cr['revised']) or adjusted<0 or cr['date']<b['date']:blockers.append('Credit arithmetic or chronology mismatch')
        matched=[];settle_block=[]
        for r in released:
            s=clearing.get(key(r['trace']))
            if not s: settle_block.append('Missing clearing for '+r['trace']);continue
            if s['date']<r['date'] or (s['status']=='settled' and Decimal(s['net'])!=Decimal(r['amount'])) or (s['status']=='returned_in_full' and Decimal(s['net'])!=0):settle_block.append('Clearing mismatch for '+r['trace']);continue
            matched.append(s);assigned.add(key(r['trace']))
        # A pending transfer with clearing is contradictory, not an automatic release.
        if any(key(r['trace']) in clearing for r in pending):blockers.append('Pending transfer has clearing record')
        gross=sum((Decimal(r['amount']) for r in released),Decimal(0)); pend=sum((Decimal(r['amount']) for r in pending),Decimal(0))
        net=sum((Decimal(s['net']) for s in matched),Decimal(0)) if released and len(matched)==len(released) and not settle_block else None
        # Missing original bill prevents excess calculation but not descriptive recorded releases.
        fatal=any(x!='Original bill not recognized in supplied sources' for x in blockers)
        results.append(dict(bill_key=k,original_bill=b,credits=cs,releases=rs,clearing_matches=matched,blockers=blockers,settlement_limitations=settle_block,status='review_required' if blockers else 'provisional_source_arithmetic',original_amount=fmt(original),adjusted_amount_due=fmt(adjusted) if not blockers else None,gross_recorded_releases=fmt(gross) if not fatal else None,pending_excluded=fmt(pend) if not fatal else None,gross_release_minus_adjusted_due=fmt(gross-adjusted) if not blockers and released else None,net_settled_for_matched_releases=fmt(net) if not fatal else None,net_settlement_minus_adjusted_due=fmt(net-adjusted) if net is not None and not blockers else None,semantic_status='not_reviewed'))
    for k,s in clearing.items():
        if k not in assigned:issues.append(dict(kind='unmatched_clearing',record=s))
    return dict(version=VERSION,synthetic_only=True,input_content_sha256=c['input_content_sha256'],counts=dict(chunks=len(c['chunks']),layout_coverage=dict(Counter(x['layout'] for x in coverage)),bill_records=len(bills),unique_transfer_traces=len(releases),duplicate_release_rows_excluded=rd,credit_records=len(credits),clearing_records=len(clearing),conflicting_keys=len(conflicts),parse_failures=len(failures),bill_groups=len(results),provisional_arithmetic_groups=sum(x['status']=='provisional_source_arithmetic' for x in results),complete_matched_settlement_groups=sum(x['net_settled_for_matched_releases'] is not None for x in results),semantic_approvals=0),coverage=coverage,parse_failures=failures,conflicts=conflicts,unmatched_clearing=issues,groups=results,limitations=['Layout adapters for known development records, not general financial extraction. Unrecognized chunks may contain additional transactions.','Source text only; not verified against physical files or bank systems. Vendor short-name matching is heuristic; no canonical entity merges.','Totals reflect only recognized rows in supplied source text, not complete account history. Positive differences are not findings of fraud, illegality, or settled overpayment.','No date-scope filtering, multi-credit chain, currency conversion, partial returns, or general ledger debit/credit support. No semantic approval.'])

def build(source,candidates,identity,events):
    expected=e.build(source,candidates,identity);raw=Path(events).read_bytes()
    if expected!=json.loads(raw):raise ValueError('Event artifact differs from recomputed upstream evidence')
    c=json.loads(Path(candidates).read_bytes());out=reconcile(c);out['events_file_sha256']=hashlib.sha256(raw).hexdigest();return out

class Tests(unittest.TestCase):
    def ch(self,t):return dict(chunk_id='c',document_id='d',source_locator='page:1',source_text=t,source_text_sha256=hashlib.sha256(t.encode()).hexdigest())
    def bill(self):return self.ch('SYNTHETIC\nVendor LLC\nInvoice\nREC-1 / X-1 2025-01-01\nTOTAL $100.00')
    def pay(self,trace='T-1',status='Released',amount='$100.00',rid='P-1',vendor='Vendor LLC'):
        return self.ch(f'SYNTHETIC\nACH disbursement confirmation\nREC-2 / {rid} 2025-01-02\nPAYEE {vendor}\nINVOICE REFERENCE X-1\nACH TRACE {trace}\nSTATUS {status}\nTOTAL {amount}')
    def runrows(self,*rows):return reconcile(dict(chunks=list(rows),input_content_sha256='test'))
    def test_bill(self):self.assertEqual(parse(self.bill())[1][0]['amount'],'100.00')
    def test_release(self):self.assertEqual(self.runrows(self.bill(),self.pay())['groups'][0]['gross_release_minus_adjusted_due'],'0.00')
    def test_duplicate(self):self.assertEqual(self.runrows(self.bill(),self.pay(),self.pay())['counts']['duplicate_release_rows_excluded'],1)
    def test_pending(self):self.assertEqual(self.runrows(self.bill(),self.pay(status='Pending'))['groups'][0]['gross_recorded_releases'],'0.00')
    def test_conflict(self):self.assertIsNone(self.runrows(self.bill(),self.pay(),self.pay(amount='$90.00'))['groups'][0]['gross_recorded_releases'])
    def test_release_id_conflict(self):self.assertEqual(self.runrows(self.bill(),self.pay(),self.pay(trace='T-2'))['counts']['conflicting_keys'],1)
    def test_missing_bill(self):self.assertIsNone(self.runrows(self.pay())['groups'][0]['gross_release_minus_adjusted_due'])
    def test_no_settlement(self):self.assertIsNone(self.runrows(self.bill(),self.pay())['groups'][0]['net_settled_for_matched_releases'])
    def test_vendor_mismatch(self):self.assertIsNone(self.runrows(self.bill(),self.pay(vendor='Other LLC'))['groups'][0]['gross_recorded_releases'])
    def test_negative_money(self):self.assertRaises(ValueError,money,'-$100.00')
    def test_bad_layout(self):self.assertEqual(self.runrows(self.bill(),self.pay(amount='not stated'))['counts']['parse_failures'],1)
    def test_no_overwrite(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'out';n.save(p,{});self.assertRaises(FileExistsError,n.save,p,{})
    def test_offsets(self):
        ch=self.pay()
        for x in parse(ch)[1][0]['evidence']:self.assertEqual(ch['source_text'][x['start']:x['end']],x['quote'])
    def test_no_approval(self):self.assertEqual(self.runrows(self.bill(),self.pay())['counts']['semantic_approvals'],0)
    def test_bank(self):
        b=self.ch('Bank reconciliation advice\nAmounts below are net of the listed reversal.\nTrace    Result    Net settled\nT-1    Returned in full 3 Jan 2025; no net settlement    $0.00\nNo other transaction or bank history is certified by this advice.')
        self.assertEqual(self.runrows(self.bill(),self.pay(),b)['groups'][0]['net_settled_for_matched_releases'],'0.00')
    def test_unknown(self):self.assertEqual(parse(self.ch('Request for invoice X-1 $100.00'))[1],[])
    def test_credit(self):
        cr=self.ch('Vendor LLC / ACCOUNTS\nCredit advice\nC-1 | 3 January 2025 | Applies to X-1 / Z-1\nCredit for material: $10.00. Original bill $100.00; revised amount due $90.00. This credit reduces the bill balance; it is not a cash refund or bank reversal.')
        self.assertEqual(self.runrows(self.bill(),self.pay(),cr)['groups'][0]['gross_release_minus_adjusted_due'],'10.00')
    def test_ledger_control(self):
        t='Treasury release ledger extract\nAll rows below are recorded as released.\nRelease ID / trace    Bill / vendor    Date    Amount\nP-1 / T-1    X-1 / Vendor    2 Jan 2025    $100.00\nRelease totals in this extract: $100.00.'
        self.assertEqual(parse(self.ch(t))[1][0]['trace'],'T-1')
        self.assertRaises(ValueError,parse,self.ch(t.replace('extract: $100.00','extract: $99.00')))
    def test_bad_clearing(self):
        b=self.ch('Bank reconciliation advice\nAmounts below are net of the listed reversal.\nTrace    Result    Net settled\nT-1    Settled 3 Jan 2025    $99.00\nNo other transaction or bank history is certified by this advice.')
        self.assertIsNone(self.runrows(self.bill(),self.pay(),b)['groups'][0]['net_settled_for_matched_releases'])

def main():
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='cmd',required=True);sub.add_parser('self-test');r=sub.add_parser('run')
    for k in ('input','candidates','identity','events','output'):r.add_argument('--'+k,required=True)
    r.add_argument('--confirm-synthetic',action='store_true');a=p.parse_args()
    if a.cmd=='self-test':unittest.main(argv=['self-test'],verbosity=2);return
    if not a.confirm_synthetic:p.error('--confirm-synthetic required')
    try:
        out=build(a.input,a.candidates,a.identity,a.events);n.save(a.output,out);print('V2.3.7.3-alpha financial layout pilot | no model calls');print(json.dumps(out['counts'],indent=2));print(json.dumps([{k:g[k] for k in ('bill_key','status','adjusted_amount_due','gross_recorded_releases','pending_excluded','gross_release_minus_adjusted_due','net_settled_for_matched_releases','net_settlement_minus_adjusted_due','blockers')} for g in out['groups']],indent=2));print('Saved:',a.output)
    except (ValueError,OSError,KeyError,TypeError,AssertionError) as err:p.exit(1,f'STOPPED: {err}\n')
if __name__=='__main__':main()
