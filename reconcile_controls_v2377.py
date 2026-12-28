"""LexAudit 2.3.7.7-alpha: physical-source and contractual ceiling controls.
Synthetic-only, offline, supplemental; no semantic or legal approval.
"""
import argparse, hashlib, json, os, re, sqlite3, tempfile, unittest
from collections import Counter, defaultdict
from datetime import date
from decimal import Decimal
from pathlib import Path
import batch_analyze_v211 as batch
import normalize_candidates_v237 as n
import reconcile_procedure_v2374 as proc
import report_integrated_v2375 as report

VERSION='2.3.7.7-alpha-controls'

def hash_file(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
    return h.hexdigest()

def verify_files(root, docs):
    root=Path(root)
    if not root.is_dir() or root.is_symlink():raise ValueError('Source root must be a real directory')
    actual=set()
    for base,dirs,files in os.walk(root,followlinks=False):
        if any((Path(base)/d).is_symlink() for d in dirs):raise ValueError('Source directory symlink')
        for name in files:
            p=Path(base)/name
            if p.is_symlink() or not p.is_file():raise ValueError('Nonregular source file')
            actual.add(p.relative_to(root).as_posix())
    expected={d['path'] for d in docs}
    if len(expected)!=len(docs) or actual!=expected:raise ValueError('Current source inventory differs from present ingestion records')
    groups=defaultdict(list)
    for d in docs:
        rel=d['path']; p=root/rel
        if d['status'] not in ('complete','review','partial') or not d['sha256']:raise ValueError('Source without eligible recorded hash: '+rel)
        if p.stat().st_size!=d['size'] or hash_file(p)!=d['sha256']:raise ValueError('Source size or SHA-256 differs: '+rel)
        groups[d['sha256']].append(rel)
    return dict(files_verified=len(docs),duplicate_groups=[dict(sha256=h,paths=sorted(v)) for h,v in sorted(groups.items()) if len(v)>1],documents=docs)

def verify_ingestion(db,root,raw):
    # Match every saved extraction chunk and its batch identifier to the frozen planner.
    plan,info=batch.build_plan(Path(db),'v2.1-luna-prompt-test003')
    expected={bid:chunks for bid,chunks in plan}
    supplied={b['output']['batch_id']:b['input'] for b in raw}
    if len(supplied)!=len(raw) or expected!=supplied:raise ValueError('Extraction export differs from current ingestion batch plan')
    with sqlite3.connect(Path(db).resolve().as_uri()+'?mode=ro',uri=True) as con:
        con.row_factory=sqlite3.Row
        docs=[dict(r) for r in con.execute('SELECT id,path,sha256,size,status FROM documents WHERE present=1 ORDER BY path')]
    result=verify_files(root,docs); result['plan_id']=info['plan_id'];result['chunks_verified']=info['chunks'];return result

def unique_match(pattern,t):
    ms=list(re.finditer(pattern,t,re.I|re.M));return ms[0] if len(ms)==1 else None

def linked_agreement(ch,record):
    # Explicit relationship fields only; never resolve by arbitrary co-mention.
    I=proc.I; r=re.escape(record)
    pats=[rf'^\s*{r}\s*\|\s*({I})\s*\|\s*(?:Board action\s+)?BA-\S+',rf'^\s*Procurement file:\s*{I}\s*\|\s*({I})\s*$',rf'^\s*Instrument\s+{I}\s+to\s+({I})\s*$',rf'^\s*Separate agreement\s+({I})\s*;']
    hits=[m for pat in pats if (m:=unique_match(pat,ch['source_text']))]
    if len(hits)!=1:return None
    m=hits[0];return m[1],proc.source_ref(ch,m.start(),m.end())

def signed_variation(ch,auth):
    t=ch['source_text']; d=auth.get('execution_date')
    if auth.get('execution_status')!='execution_date_recorded' or not d:return None
    m=unique_match(r'Signed\s+('+proc.D+r')\s*:\s*/s/[^\n;]+;\s*/s/\s*[^\n]+(?:\n[^\n]+)?',t)
    if not m or n.date_value(m[1])!=d:return None
    return proc.source_ref(ch,m.start(),m.end())

def controls(c,pr):
    obs=pr['observations']; by=lambda k:[x for x in obs if x['kind']==k]; chunks={x['chunk_id']:x for x in c['chunks']}
    changes=[]; results=[]; extras=[]
    for a in by('authorization_chronology'):
        ch=chunks[a['evidence'][0]['chunk_id']]; link=linked_agreement(ch,a['record']); sig=signed_variation(ch,a)
        arithmetic=[x for x in by('ceiling_change_arithmetic') if x['record']==a['record']]
        refs=a['evidence']+([link[1]] if link else [])+([sig] if sig else [])
        if len(arithmetic)==1:refs+=arithmetic[0]['evidence']
        m=unique_match(r'(?:Funds certification dated|Available funds certified[^\n]*?on)\s+('+proc.D+r')',ch['source_text'])
        funds=n.date_value(m[1]) if m else None
        if funds:refs.append(proc.source_ref(ch,m.start(),m.end()))
        ed=a['execution_date']; wd=a['work_start']
        changes.append(dict(record=a['record'],agreement=link[0] if link else None,authorization_date=a['authorization_date'],execution_date=ed,work_start=wd,work_days_after_recorded_execution=(date.fromisoformat(wd)-date.fromisoformat(ed)).days if wd and ed else None,funds_date=funds,signed_instrument_candidate=bool(sig),arithmetic=arithmetic[0] if len(arithmetic)==1 else None,evidence=refs))
    for base in by('agreement_original_ceiling'):
        k=base['agreement']; initial=Decimal(base['amount']); refs=list(base['evidence']); sigs=[s for s in by('signature_markers_present') if s['agreement']==k]; pages=[p for p in by('printed_page_inventory') if p['agreement']==k]
        signed_base=bool(sigs) and len(pages)==1 and not pages[0]['missing']
        for x in sigs+pages:refs+=x['evidence']
        attached=sorted([a for a in changes if a['agreement']==k],key=lambda a:a['authorization_date']); current=initial; applied=[]; unresolved=[]; blocked=False; last_execution=base.get('agreement_date') or '9999-12-31'
        if len({a['authorization_date'] for a in attached})!=len(attached) or len({a['record'] for a in attached})!=len(attached):blocked=True
        for a in attached:
            refs+=a['evidence']; m=a['arithmetic']; ed=a['execution_date']; ad=a['authorization_date']
            eligible=(not blocked and signed_base and a['signed_instrument_candidate'] and ed and ed>=ad and ed>last_execution and m and m['arithmetic_consistent'] and Decimal(m['prior'])==current)
            if eligible:
                current=Decimal(m['stated_revised']);applied.append(a['record']);last_execution=ed
            else:unresolved.append(a['record']);blocked=True
        results.append(dict(agreement=k,original_stated_ceiling=str(initial),original_signature_and_pages_candidate=signed_base,last_supported_signed_ceiling=str(current) if signed_base else None,applied_variations=applied,unresolved_variations=unresolved,evidence=refs))
    for ch in c['chunks']:
        t=ch['source_text']
        for kind,pat in [('no_minimum',r'(?:The ceiling is not a\s*guaranteed minimum\.|No minimum is\s*guaranteed\.|no minimum guaranteed\.)'),('service_period',r'(?:Service period:|Term:)\s*'+proc.D+r'\s+through\s+'+proc.D),('no_renewal',r'(?:expires\s+'+proc.D+r',?\s+without (?:automatic )?renewal)')]:
            m=unique_match(pat,t)
            if m:extras.append(dict(kind=kind,evidence=[proc.source_ref(ch,m.start(),m.end())]))
    return changes,results,extras

def render(c,pr,physical):
    changes,roll,extras=controls(c,pr);ev=report.Evidence(c);lines=['# LexAudit — contractual and physical-source controls', '', 'SYNTHETIC / FICTIONAL • DEVELOPMENT CANDIDATES ONLY', '', '## Physical source verification','']
    if physical:
        lines += [f"- Rehashed {physical['files_verified']} present files; current inventory and frozen extraction batch plan matched ({physical['chunks_verified']} chunks).",f"- Plan fingerprint: `{physical['plan_id']}`."]
        for g in physical['duplicate_groups']:lines.append('- SHA-256 duplicate group: '+report.text(g['paths'])+'; `'+g['sha256']+'`.')
        if not physical['duplicate_groups']:lines.append('- No equal SHA-256 file groups in the verified inventory.')
        lines += ['', '| Source filename | SHA-256 |','|---|---|']
        for d in physical['documents']:lines.append('| '+report.text(d['path'])+' | `'+d['sha256']+'` |')
    else:lines.append('- Not performed; no physical duplicate conclusion authorized.')
    lines+=['','## Recorded contractual ceiling candidates','']
    for a in roll:
        lines.append(f"- **{a['agreement']}**: original stated {report.money(a['original_stated_ceiling'])}; last supported signed ceiling candidate {report.money(a['last_supported_signed_ceiling'])}; applied signed variations {report.text(a['applied_variations'])}; unresolved changes {report.text(a['unresolved_variations'])}."+ev.cite(a['evidence']))
    lines+=['','## Authorization and execution links','']
    for a in changes:
        lines.append(f"- {a['record']} → {report.text(a['agreement'])}; authorized {a['authorization_date']}; recorded execution {report.text(a['execution_date'])}; work start {report.text(a['work_start'])}; days after recorded execution {report.text(a['work_days_after_recorded_execution'])}; funds date {report.text(a['funds_date'])}; signed instrument candidate: {a['signed_instrument_candidate']}."+ev.cite(a['evidence']))
    lines+=['','## Additional source terms','']
    for a in extras:lines.append('- '+report.label(a['kind'])+': '+report.text(a['evidence'][0]['quote'])+ev.cite(a['evidence']))
    lines+=['','## Limitations','','- Signature markers and dates are source claims, not authenticated execution or legal validity. Unresolved changes are not counted in the supported signed ceiling; this does not establish that they never took effect. The chain stops at an unresolved change. Layout coverage is limited; completeness, legal responsiveness and semantic approval are not established. File verification compares current bytes to ingestion hashes and reproduces the saved batch plan; it does not re-extract PDF text or authenticate the custodian.','','## Evidence appendix','']
    for eid,r in ev.rows.values():lines.extend([f"### {eid} — {r['document_id']} / {r['source_locator']}",f"Chunk {r['chunk_id']}; offsets {r['start']}–{r['end']} (end exclusive).",'', '    '+json.dumps(r['quote'],ensure_ascii=False),''])
    return '\n'.join(lines)+'\n',dict(files_verified=physical['files_verified'] if physical else 0,physical_duplicate_groups=len(physical['duplicate_groups']) if physical else None,agreement_candidates=len(roll),authorization_links=sum(a['agreement'] is not None for a in changes),signed_variations_applied=sum(len(a['applied_variations']) for a in roll),unresolved_linked_variations=sum(len(a['unresolved_variations']) for a in roll),additional_terms=len(extras),evidence_instances=ev.instances,unique_evidence_spans=len(ev.rows),semantic_approvals=0)

class Tests(unittest.TestCase):
    def test_files(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td);(p/'a.pdf').write_bytes(b'a');(p/'b.pdf').write_bytes(b'a');docs=[dict(path=x,size=1,sha256=hash_file(p/x),status='complete') for x in ('a.pdf','b.pdf')];self.assertEqual(len(verify_files(p,docs)['duplicate_groups']),1);(p/'b.pdf').write_bytes(b'b');self.assertRaises(ValueError,verify_files,p,docs)
    def test_inventory(self):
        with tempfile.TemporaryDirectory() as td:
            (Path(td)/'extra.pdf').touch();self.assertRaises(ValueError,verify_files,td,[])
    def ch(self,t):return dict(chunk_id='c',document_id='d',source_locator='p',source_text=t,source_text_sha256=hashlib.sha256(t.encode()).hexdigest())
    def test_link(self):self.assertEqual(linked_agreement(self.ch('V-99 | AG-99 | Board action BA-99'),'V-99')[0],'AG-99')
    def test_mention(self):self.assertIsNone(linked_agreement(self.ch('V-99 refers to AG-99'),'V-99'))
    def test_signed(self):self.assertIsNotNone(signed_variation(self.ch('Signed 14 April 2025: /s/ A; /s/ B.'),dict(execution_status='execution_date_recorded',execution_date='2025-04-14')))
    def test_unsigned(self):self.assertIsNone(signed_variation(self.ch('Signed 14 April 2025: /s/ A; /s/ B.'),dict(execution_status='conditional_or_future',execution_date=None)))
    def test_date_conflict(self):self.assertIsNone(signed_variation(self.ch('Signed 14 April 2025: /s/ A; /s/ B.'),dict(execution_status='execution_date_recorded',execution_date='2025-04-15')))
    def test_symlink(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td);(p/'a').write_bytes(b'a');(p/'b').symlink_to(p/'a');self.assertRaises(ValueError,verify_files,p,[])
    def test_conflicting_links(self):
        self.assertIsNone(linked_agreement(self.ch('V-99 | AG-99 | Board action BA-99\nInstrument AMD-99 to AG-98'),'V-99'))
    def test_no_overwrite(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'r';report.save(p,'first');self.assertRaises(FileExistsError,report.save,p,'second')

def main():
    ap=argparse.ArgumentParser(description=__doc__);s=ap.add_subparsers(dest='cmd',required=True);s.add_parser('self-test');r=s.add_parser('run')
    for k in ('input','candidates','identity','events','finance','procedure','ingest-db','records','output'):r.add_argument('--'+k,required=True)
    r.add_argument('--confirm-synthetic',action='store_true');a=ap.parse_args()
    if a.cmd=='self-test':unittest.main(argv=['self-test'],verbosity=2);return
    if not a.confirm_synthetic:ap.error('--confirm-synthetic required')
    try:
        pr=proc.build(a.input,a.candidates,a.identity,a.events,a.finance)
        if pr!=json.loads(Path(a.procedure).read_bytes()):raise ValueError('Procedural artifact differs from recomputation')
        raw=json.loads(Path(a.input).read_bytes());c=json.loads(Path(a.candidates).read_bytes());physical=verify_ingestion(a.ingest_db,a.records,raw);text,counts=render(c,pr,physical);report.save(a.output,text);print(VERSION+' | no model calls');print(json.dumps(counts,indent=2));print('Saved:',a.output)
    except (ValueError,OSError,KeyError,TypeError,AssertionError,sqlite3.Error) as e:ap.exit(1,f'STOPPED: {e}\n')
if __name__=='__main__':main()
