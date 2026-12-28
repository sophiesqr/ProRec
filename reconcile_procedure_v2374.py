"""LexAudit 2.3.7.4-alpha: offline contractual/procedural source-layout pilot.
Recognized source layouts only; no legal conclusions, semantic approval or model calls.
"""
import argparse, hashlib, json, re, unittest
from pathlib import Path
from collections import Counter, defaultdict
from datetime import date
from decimal import Decimal
import normalize_candidates_v237 as n
import reconcile_finance_v2373 as f

VERSION='2.3.7.4-alpha-procedure-layout-pilot'
I=f.I; D=f.D; M=f.M

def source_ref(ch,a,z):
    return dict(chunk_id=ch['chunk_id'],document_id=ch['document_id'],source_locator=ch['source_locator'],start=a,end=z,quote=ch['source_text'][a:z],source_text_sha256=ch['source_text_sha256'])

def analyze(c, finance):
    obs=[]; coverage=[]; pages=defaultdict(list); agreement_headers=defaultdict(list); warnings=[]
    def emit(kind,refs,**fields):
        assert refs
        obs.append(dict(kind=kind,**fields,evidence=refs,semantic_status='not_reviewed'))
    for ch in c['chunks']:
        t=ch['source_text']; lines=[x.strip() for x in t.splitlines() if x.strip()]; kind='outside_supported_layouts'
        def title(p):return any(re.fullmatch(p,x,re.I) for x in lines[:5])
        def match(p):
            ms=list(re.finditer(p,t,re.I|re.M));return ms[0] if len(ms)==1 else None
        def refs(*ms):return [source_ref(ch,m.start(),m.end()) for m in ms if m is not None]
        def record(p):return match(r'^[ \t]*('+I+r')[ \t]*\|[ \t]*(?:'+p+r')[^\n]*$')
        def datefield(p):return match(p+r'[ \t]*('+D+r')')
        def out(k,ms,**kw):emit(k,refs(*ms),**kw)
        if title(r'Public Records Request|Request for electronic records'):
            kind='request'; items=list(re.finditer(r'^[ \t]*(\d+)\.[ \t]+(.+?)(?=\n[ \t]*\d+\.[ \t]+|\n[ \t]*(?:Please provide searchable|Please identify withheld|RQ-\S+\s+/|PRR-\S+\s*\||LexAudit\s*\|)|\n\s*\n|\Z)',t,re.M|re.S))
            if [int(m[1]) for m in items]==list(range(1,len(items)+1)):
                for m in items:out('request_item_text',[m],item=int(m[1]),requested_text=' '.join(m[2].split()),assessment='not_assessed')
        elif title('Competitive procurement|Purchasing directive|Purchasing instruction'):
            kind='policy'; a=match(r'^[ \t]*(?:Below|Under|Less than)\s+\$[\d,]+[\s\S]{0,350}?(?:sealed bids\.|sealed competitive bids\.|Publicly advertised competitive tender)')
            b=match(r'Combine[\s\S]{0,180}?(?:competition\.|competition is prohibited\.)')
            if a:out('internal_policy_thresholds',[a],authority='fictional_internal_policy',text=' '.join(a.group().split()))
            if b:out('internal_policy_aggregation',[b],authority='fictional_internal_policy',text=' '.join(b.group().split()))
        elif title('Municipal Services Agreement|General Terms and Conditions|Maintenance agreement|Expired maintenance agreement|Execution'):
            kind='agreement'; h=match(r'^[ \t]*('+I+r')\s*\|[ \t]*REC-\S+[ \t]*$') or record(r'Contract register');
            if h is None:h=match(r'^[ \t]*('+I+r')\s*\|\s*'+D+r'[ \t]*$')
            if h:
                k=h[1]; agreement_headers[(ch['document_id'],ch['source_locator'],k)].extend(refs(h)); p=match(r'Page\s+(\d+)\s+of\s+(\d+)');
                if p and 0<int(p[1])<=int(p[2])<=1000:pages[k].append((int(p[1]),int(p[2]),refs(h,p)))
                a=match(r'(?:Total compensation under this original agreement shall not exceed|Original maximum compensation:|Maximum compensation of|ceiling\s*\n?)\s*('+M+r')')
                d=datefield(r'(?:Agreement date:|Contract register '+I+r'\s*\|)')
                if d is None and title('Expired maintenance agreement'):d=match(r'^[ \t]*'+I+r'\s*\|[ \t]*('+D+r')[ \t]*$')
                party=match(r'(?:Contracting parties:|Parties:)\s*[^\n]+(?:\n[^\n]+)?')
                if a:out('agreement_original_ceiling',[h,a,d,party],agreement=k,amount=f.fmt(f.money(a[1])),agreement_date=n.date_value(d[1]) if d else None)
                if title('Expired maintenance agreement') or (d and n.date_value(d[1]) and a):
                    # Date is descriptive only; request-date filtering is not inferred.
                    out('agreement_identity',[h,d,party],agreement=k,agreement_date=n.date_value(d[1]) if d else None)
                sig=list(re.finditer(r'/s/[^\n]+',t))
                if len(sig)>=2 or (sig and len(re.findall(r'/s/',t))>=2):out('signature_markers_present',[h,*sig],agreement=k,qualification='Signature markers in supplied source, authenticity not verified')
                r=match(r'(?:Changes to scope, price or term|Changes to price, term or scope|Variations to price or term)[\s\S]{0,300}?(?:certification\.|both parties\.)')
                if r:out('written_change_control',[h,r],agreement=k,text=' '.join(r.group().split()))
                r=match(r'(?:No purchase order alone|A purchase order alone)[\s\S]{0,80}?(?:ceiling|maximum)\.')
                if r:out('purchase_order_not_ceiling_change',[h,r],agreement=k,text=' '.join(r.group().split()))
        elif title(r'Exhibit [A-Z] \| Statement of Work|Schedule [A-Z] - service specifications'):
            kind='attachment'; h=match(r'(?:Agreement:\s*|Attachment to\s+)('+I+r')');
            if h:out('agreement_attachment_present',[h],agreement=h[1],title=next(x for x in lines if re.match(r'Exhibit|Schedule',x,re.I)))
        elif title(r'Council Action Record|Board resolution extract|Variation [A-Z] - .+'):
            kind='authorization'; h=match(r'^\s*Resolution\s+('+I+r')\s*/\s*REC-\S+') or record(I+r'\s*\|');
            if h is None:h=match(r'^[ \t]*('+I+r')\s*\|\s*REC-\S+[^\n]*$')
            if h is None:h=match(r'^\s*Resolution\s+('+I+r')\s*/\s*REC-\S+')
            approval=datefield(r'(?:Action date:|Meeting held|Board authorization)')
            if approval is None and title(r'Variation [A-Z] - board action and draft instrument'):approval=match(r'\|\s*('+D+r')[ \t]*$')
            work=datefield(r'(?:Additional work begins|Additional work commenced|work began on|starting\s+the additional work on)\s*')
            if work is None:work=datefield(r'starting\s+the additional work on')
            executed=datefield(r'(?:Execution by both parties|recorded as executed)')
            cond=match(r'(?:subject to execution of (?:a|the) written (?:amendment|variation)|amendment instrument is to be executed following this action)')
            absent=match(r'(?:signature sheet is\s*not in this export|signed instrument itself is not\s*enclosed|Execution\s*date: not entered)')
            if h and approval:
                ad=n.date_value(approval[1]); wd=n.date_value(work[1]) if work else None; ed=n.date_value(executed[1]) if executed else None
                if ad:
                    out('authorization_chronology',[h,approval,work,executed,cond,absent],record=h[1],authorization_date=ad,work_start=wd,days_work_after_authorization=(date.fromisoformat(wd)-date.fromisoformat(ad)).days if wd else None,execution_date=ed,execution_status='reported_executed_instrument_not_enclosed' if ed and absent else 'execution_date_recorded' if ed else 'conditional_or_future' if cond else 'unknown',qualification='Dates recorded by supplied source; no legal violation inferred')
                vp=match(r'Printed variation page (\d+) of (\d+)'); missing_signature=match(r'signature sheet is\s*not in this export'); no_date=match(r'Execution\s*date: not entered')
                if vp and missing_signature and no_date:out('variation_execution_evidence_gap',[h,vp,missing_signature,no_date],record=h[1],printed_page=int(vp[1]),printed_total=int(vp[2]),qualification='Signature sheet absent from export; no determination of whether executed')
                old=match(r'(?:Previous maximum|Prior limit|prior authorized\s*maximum is|original ceiling of)\s*('+M+r')'); inc=match(r'(?:Increase authorized|Increase[ \t]+|Amount authorized:|approved an additional)\s*('+M+r')'); new=match(r'(?:Revised maximum|Approved revised limit|proposed revised maximum is|increased to)\s*('+M+r')')
                if old and inc and new:
                    o,i,v=[f.money(m[1]) for m in (old,inc,new)];out('ceiling_change_arithmetic',[h,old,inc,new,cond,executed],record=h[1],prior=f.fmt(o),increase=f.fmt(i),stated_revised=f.fmt(v),arithmetic_consistent=o+i==v,percent_increase=str((i/o*100).quantize(Decimal('.01'))) if o else None,qualification='Approval or proposed ceiling, not automatically an executed ceiling' if not ed else 'Recorded execution; instrument completeness not established')
        elif title(r'Public Records Response|Production transmittal|Dispatch memorandum'):
            kind='production_response'
            for k,p in [('reported_not_located',r'(?:The signature sheet for '+I+r' could not be located)[\s\S]{0,210}?ever executed\.'),('instrument_not_furnished',r'(?:The separate signed '+I+r' instrument is not included in this\s*transmission\.|The clerk has not furnished a separate\s*amendment instrument with this transmission\.)'),('reported_noncreation',r'(?:The inspection unit reports that|Public Works\s*reports that|Operations reports)\s+(?:no|a signed)[\s\S]{0,150}?(?:created for (?:that bill|this invoice|'+I+r'))\.'),('reported_closure',r'(?:The records office considers this request closed|The Town considers the available releasable records furnished and is closing this request|The request is marked closed);?\.?\s*[Nn]o[\s\S]{0,90}?scheduled\.')]:
                m=match(p)
                if m:out(k,[m],qualification='Custodian statement, not independent verification')
        elif title('Withholding register entry|Disclosure decision log|Disclosure register entry'):
            kind='disclosure_register'; s=match(r'^\s*Source\s+('+I+r')\s*/\s*('+I+r')'); disp=match(r'(?:Withhold entire invoice from electronic release\.|Entire bill retained; no electronic release)'); reason=match(r'(?:Reason entered: invoice contains bank routing\s*information\.|Reason\s+(?:Account identifiers are present\.|Contains account identifiers))'); partial=match(r'Partial release:?\s+not prepared'); basis=match(r'(?:Specific field-level rationale: not entered|Field-specific basis\s+Not recorded|Field-level explanation\s+Not entered)'); amt=match(r'(?:Invoice|Bill date / amount)\s+[^\n]+?('+M+r')')
            if s and disp:out('whole_record_withholding',[s,disp,reason,partial,basis,amt],source_identifiers=[s[1],s[2]],amount=f.fmt(f.money(amt[1])) if amt else None,partial_not_prepared=bool(partial),field_basis_missing=bool(basis),qualification='Recorded custody/disclosure disposition; no conclusion on legal justification')
        elif title('Interim field note'):
            kind='interim_inspection'; h=record(I+r'\s*/\s*'+I); m=match(r'This note documents observed work; it is not final acceptance\.')
            if h and m:out('interim_not_final_acceptance',[h,m],record=h[1])
        elif title('Missing acceptance|Message export|Internal message export'):
            kind='warning'; dt=datefield(r'Sent');
            if dt is None:dt=match(r'^[ \t]*'+I+r'\s*\|\s*('+D+r')\s*\|')
            hold=match(r'Please hold[\s\S]{0,180}?(?:handled\.|before release\.|before dispatch\.)'); subject=match(r'Subject:\s*('+I+r')\s*/\s*'+I)
            bill=match(r'\b('+I+r') for \$[\d,.]+ is (?:in the payment queue|queued)')
            b=bill or subject
            if dt and hold and b and n.date_value(dt[1]):
                ev=refs(dt,hold,b);warnings.append((b[1].casefold(),n.date_value(dt[1]),ev));emit('hold_or_exception_requested',ev,bill=b[1],warning_date=n.date_value(dt[1]),qualification='Request to hold or obtain exception, not a binding prohibition finding')
        coverage.append(dict(chunk_id=ch['chunk_id'],layout=kind))
    # Recover standalone printed footer chunks only with an explicit matching header on the same document locator.
    for ch in c['chunks']:
        t=ch['source_text']; m=re.fullmatch(r'\s*LexAudit\s*\|\s*('+I+r')\s*\|[^\n]*?Page\s+(\d+)\s+of\s+(\d+)\s*',t,re.I)
        if m:
            h=agreement_headers.get((ch['document_id'],ch['source_locator'],m[1]))
            if h and 0<int(m[2])<=int(m[3])<=1000:pages[m[1]].append((int(m[2]),int(m[3]),h+[source_ref(ch,m.start(),m.end())]))
    for k,ps in pages.items():
        totals={p[1] for p in ps}; present=sorted({p[0] for p in ps})
        if len(totals)==1:
            total=next(iter(totals)); missing=sorted(set(range(1,total+1))-set(present));emit('printed_page_inventory',[e for p in ps for e in p[2]],agreement=k,present=present,expected=total,missing=missing,qualification='Printed page inventory within recognized agreement sources; not proof of nonexecution')
    for k,d,ev in warnings:
        g=[x for x in finance['groups'] if x['bill_key']==k]
        if len(g)!=1 or g[0]['gross_recorded_releases'] is None:continue
        for r in g[0]['releases']:
            if r['status']=='released' and r['date']>d:
                emit('recorded_release_after_hold_request',ev+r['evidence'],bill=k,release=r['release'],amount=r['amount'],warning_date=d,release_date=r['date'],days_after=(date.fromisoformat(r['date'])-date.fromisoformat(d)).days,qualification='Chronology only; exception or subsequent acceptance may exist outside supplied sources')
    return dict(version=VERSION,synthetic_only=True,input_content_sha256=c['input_content_sha256'],counts=dict(chunks=len(c['chunks']),layout_coverage=dict(Counter(x['layout'] for x in coverage)),observations=len(obs),observation_types=dict(Counter(x['kind'] for x in obs)),semantic_approvals=0),coverage=coverage,observations=obs,limitations=['Development-layout pilot only. Unrecognized clauses and layouts may be missed.','Request items are captured but not adjudicated; no complete scope/date filtering, cross-document executed ceiling roll-forward, or legal authority assessment.','Printed page counts do not establish completeness of a contract or execution. Source statements of noncreation, closure and withholding are not independently verified.','Warning-to-release links use explicit bill keys and recognized financial rows only; no inference of intent or legal violation.','No semantic approval or physical file rehash.'])

def build(source,candidates,identity,events,finance):
    expected=f.build(source,candidates,identity,events);raw=Path(finance).read_bytes()
    if expected!=json.loads(raw):raise ValueError('Financial artifact differs from recomputed upstream evidence')
    c=json.loads(Path(candidates).read_bytes());out=analyze(c,expected);out['finance_file_sha256']=hashlib.sha256(raw).hexdigest();return out

class Tests(unittest.TestCase):
    def runtext(self,t,groups=None):
        ch=dict(chunk_id='c',document_id='d',source_locator='page:1',source_text=t,source_text_sha256=hashlib.sha256(t.encode()).hexdigest());return analyze(dict(chunks=[ch],input_content_sha256='test'),dict(groups=groups or []))
    def test_request(self):self.assertEqual(self.runtext('SYNTHETIC\nPublic Records Request\n1. Provide item A.\n2. Provide item B.\n\n')['counts']['observation_types']['request_item_text'],2)
    def test_year_wrap(self):self.assertEqual(self.runtext('Public Records Request\n1. Provide through May 31,\n2026.\n\n2. Provide other.\n\n')['counts']['observation_types']['request_item_text'],2)
    def test_split_footer(self):
        def ch(t,i):return dict(chunk_id=i,document_id='d',source_locator='page:1',source_text=t,source_text_sha256=hashlib.sha256(t.encode()).hexdigest())
        result=analyze(dict(chunks=[ch('General Terms and Conditions\nAB-1 | REC-1','a'),ch('LexAudit | AB-1 | Synthetic municipal record Page 2 of 3','b')],input_content_sha256='test'),dict(groups=[]));self.assertEqual(result['observations'][0]['present'],[2])
    def test_request_gap(self):self.assertEqual(self.runtext('Public Records Request\n1. A\n3. B')['counts']['observations'],0)
    def test_pages(self):self.assertEqual(self.runtext('Municipal Services Agreement\nAB-1 | REC-1\nPage 1 of 3')['observations'][0]['missing'],[2,3])
    def test_attachment(self):self.assertEqual(self.runtext('Exhibit A | Statement of Work\nAgreement: AB-1')['observations'][0]['agreement'],'AB-1')
    def test_chronology(self):
        a=self.runtext('Council Action Record\nAP-1 | REC-1\nAction date: July 14, 2025\nAdditional work commenced June 23, 2025.\namendment instrument is to be executed following this action')['observations'][0];self.assertEqual(a['days_work_after_authorization'],-21);self.assertIsNone(a['execution_date'])
    def test_closure(self):self.assertEqual(self.runtext('Dispatch memorandum\nThe request is marked closed; no further dispatch is scheduled.')['observations'][0]['kind'],'reported_closure')
    def test_noncreation(self):self.assertEqual(self.runtext('Dispatch memorandum\nOperations reports no final inspection certificate was created for that bill.')['observations'][0]['kind'],'reported_noncreation')
    def test_withholding(self):self.assertEqual(self.runtext('Disclosure register entry\nSource B-1 / VG-1\nEntire bill retained; no electronic release\nPartial release Not prepared')['observations'][0]['partial_not_prepared'],True)
    def test_unknown(self):self.assertEqual(self.runtext('Other\nThe request is marked closed; no further dispatch is scheduled.')['counts']['observations'],0)
    def test_offsets(self):
        t='Dispatch memorandum\nThe request is marked closed; no further dispatch is scheduled.';r=self.runtext(t)['observations'][0]['evidence'][0];self.assertEqual(t[r['start']:r['end']],r['quote'])
    def test_no_approval(self):self.assertEqual(self.runtext('Other')['counts']['semantic_approvals'],0)
    def test_hold_link(self):
        t='Internal message export\nCOR-1 | 11 August 2025 | X\nSubject: B-1 / WO-1\nPlease hold the release or obtain a written exception before dispatch.';g=dict(bill_key='b-1',gross_recorded_releases='10.00',releases=[dict(status='released',date='2025-08-12',amount='10.00',release='R-1',evidence=[])]);self.assertEqual(self.runtext(t,[g])['observations'][-1]['days_after'],1)
    def test_pending_not_linked(self):
        t='Internal message export\nCOR-1 | 11 August 2025 | X\nSubject: B-1 / WO-1\nPlease hold the release or obtain a written exception before dispatch.';g=dict(bill_key='b-1',gross_recorded_releases='0.00',releases=[dict(status='pending',date='2025-08-12')]);self.assertEqual(self.runtext(t,[g])['counts']['observations'],1)

def main():
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='cmd',required=True);sub.add_parser('self-test');r=sub.add_parser('run')
    for k in ('input','candidates','identity','events','finance','output'):r.add_argument('--'+k,required=True)
    r.add_argument('--confirm-synthetic',action='store_true');a=p.parse_args()
    if a.cmd=='self-test':unittest.main(argv=['self-test'],verbosity=2);return
    if not a.confirm_synthetic:p.error('--confirm-synthetic required')
    try:
        out=build(a.input,a.candidates,a.identity,a.events,a.finance);n.save(a.output,out);print('V2.3.7.4-alpha procedural source-layout pilot | no model calls');print(json.dumps(out['counts'],indent=2));print(json.dumps([{k:v for k,v in x.items() if k!='evidence'} for x in out['observations'] if x['kind'] in ('authorization_chronology','ceiling_change_arithmetic','printed_page_inventory','recorded_release_after_hold_request')],indent=2));print('Saved:',a.output)
    except (ValueError,OSError,KeyError,TypeError,AssertionError) as err:p.exit(1,f'STOPPED: {err}\n')
if __name__=='__main__':main()
