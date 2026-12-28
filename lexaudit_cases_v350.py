"""LexAudit V3.5 alpha: persistent synthetic case register, production history and manual follow-ups.
Uses verified completed V3.2 mixed-format runs by reference. No record modification,
AI, cross-production semantic reconciliation, or automatic closure of outstanding requests.
"""
import argparse
from collections import Counter, defaultdict
from contextlib import closing, contextmanager
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sqlite3
import tempfile
import unittest
import lexaudit_review_v330 as review

ROOT = Path(__file__).resolve().parent
DB_NAME = 'lexaudit_cases_v350.sqlite'
SCOPE = ('SYNTHETIC DEVELOPMENT ONLY. Productions linked by operator, not automatically merged. '
         'Byte matches do not prove transaction identity; matching names with different bytes are '
         'version review candidates only. No automated closure, completeness or reconciliation approval.')
STATUSES = ('outstanding', 'received_needs_review', 'closed_by_reviewer')
SCHEMA = '''
CREATE TABLE IF NOT EXISTS cases(id TEXT PRIMARY KEY, title TEXT NOT NULL, created TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS productions(case_id TEXT NOT NULL REFERENCES cases(id), seq INTEGER NOT NULL,
 run_id TEXT NOT NULL UNIQUE, added TEXT NOT NULL, snapshot TEXT NOT NULL, PRIMARY KEY(case_id, seq));
CREATE TABLE IF NOT EXISTS followup_events(case_id TEXT NOT NULL REFERENCES cases(id), item_id TEXT NOT NULL,
 seq INTEGER NOT NULL, at TEXT NOT NULL, description TEXT NOT NULL, status TEXT NOT NULL, note TEXT NOT NULL,
 PRIMARY KEY(case_id,item_id,seq));
'''

def require(ok, msg):
    if not ok: raise ValueError(msg)

def now(): return datetime.now(timezone.utc).isoformat(timespec='seconds')

def identifier(s):
    require(isinstance(s,str) and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,63}',s), 'Use a short identifier with letters, numbers, hyphens or underscores')
    return s

def text(s, maxlen=2000):
    require(isinstance(s,str) and 0<len(s.strip())<=maxlen and '\x00' not in s, 'Nonempty text required (within length limit)')
    return s.strip()

@contextmanager
def connection(root, *, write=False, initialize=False):
    p=Path(root).resolve()/DB_NAME
    require(not p.is_symlink(), 'Unsafe case database path')
    if initialize:
        require(write, 'Initialization requires write access')
        c=sqlite3.connect(p)
    else:
        require(p.is_file(), 'Case register does not exist; create a case first')
        c=sqlite3.connect(p.as_uri()+('?mode=rw' if write else '?mode=ro'),uri=True)
    with closing(c):
        c.row_factory=sqlite3.Row
        c.execute('PRAGMA foreign_keys=ON')
        if initialize: c.executescript(SCHEMA)
        if write:
            c.execute('BEGIN IMMEDIATE')
            try:
                yield c
                c.commit()
            except BaseException:
                c.rollback(); raise
        else:
            yield c

def capture(root, run_id):
    # Reuse existing reviewer: it verifies physical source files, extraction hashes,
    # exact quote offsets, synthetic attestation and completed mixed-run status.
    data=review.load_run(root,run_id)
    folder=Path(root).resolve()/'lexaudit_runs_v320'/run_id
    ep=folder/'inventory'/'evidence.json'; raw=ep.read_bytes()
    import hashlib
    require(hashlib.sha256(raw).hexdigest()==data['inventory_sha256'], 'Inventory changed during validation')
    docs=json.loads(raw)['components']['inventory']['documents']
    report=folder/'investigation.md'
    require(report.is_file() and not report.is_symlink() and report.resolve().is_relative_to(folder.resolve()), 'Completed report missing or unsafe')
    return {'run_id':run_id,'inventory_sha256':data['inventory_sha256'],'report_sha256':review.digest(report),
            'documents':sorted([{'document_id':str(d['id']),'path':d['path'],'sha256':d['sha256'],'status':d['status']} for d in docs],key=lambda x:x['document_id']),
            'review_bundles':data['summary']['review_bundles'], 'unresolved_mentions':data['summary']['unresolved_mentions']}

def case_row(c,case_id):
    r=c.execute('SELECT * FROM cases WHERE id=?',(identifier(case_id),)).fetchone()
    require(r is not None,'Unknown case identifier')
    return dict(r)

def production_rows(c,case_id):
    return [{**dict(r),'snapshot':json.loads(r['snapshot'])} for r in c.execute('SELECT * FROM productions WHERE case_id=? ORDER BY seq',(case_id,))]

def verify_history(root,rows):
    for r in rows:
        require(capture(root,r['run_id'])==r['snapshot'],'Previously registered production changed: '+r['run_id'])

def create(root,case_id,title,run_id):
    case_id=identifier(case_id); title=text(title,200); snap=capture(root,run_id)
    with connection(root,write=True,initialize=True) as c:
        require(not c.execute('SELECT 1 FROM cases WHERE id=?',(case_id,)).fetchone(),'Case already exists; use add for supplemental productions')
        require(not c.execute('SELECT 1 FROM productions WHERE run_id=?',(run_id,)).fetchone(),'Run already registered to a case')
        c.execute('INSERT INTO cases VALUES(?,?,?)',(case_id,title,now()))
        c.execute('INSERT INTO productions VALUES(?,?,?,?,?)',(case_id,1,run_id,now(),json.dumps(snap,sort_keys=True)))
    return show(root,case_id)

def add(root,case_id,run_id):
    snap=capture(root,run_id)
    with connection(root,write=True) as c:
        case_row(c,case_id); rows=production_rows(c,case_id); verify_history(root,rows)
        require(not c.execute('SELECT 1 FROM productions WHERE run_id=?',(run_id,)).fetchone(),'Run already registered; do not register a production twice')
        c.execute('INSERT INTO productions VALUES(?,?,?,?,?)',(case_id,len(rows)+1,run_id,now(),json.dumps(snap,sort_keys=True)))
    return show(root,case_id)

def compare(rows):
    seen_hash=defaultdict(list); seen_name=defaultdict(list); out=[]
    for r in rows:
        # Compare with earlier productions only, not documents within the current production.
        entries=[]; new_hashes=set(); within=Counter(d['sha256'] for d in r['snapshot']['documents'])
        for d in r['snapshot']['documents']:
            h=d['sha256']; name=Path(d['path']).name.casefold()
            same=list(seen_hash[h]); diff=[x for x in seen_name[name] if x['sha256']!=h]
            if not same:new_hashes.add(h)
            entries.append({**d,'previous_exact_copies':same,'previous_same_name_different_bytes':diff,
                            'within_production_duplicate':within[h]>1})
        out.append({'production_number':r['seq'],'run_id':r['run_id'],'registered_at':r['added'],
                    'documents':len(entries),'new_unique_hashes':len(new_hashes),
                    'documents_matching_previous_bytes':sum(bool(x['previous_exact_copies']) for x in entries),
                    'same_name_changed_content_candidates':sum(bool(x['previous_same_name_different_bytes']) for x in entries),
                    'within_production_duplicate_groups':sum(n>1 for n in within.values()),
                    'review_bundles':r['snapshot']['review_bundles'],'unresolved_mentions':r['snapshot']['unresolved_mentions'],
                    'inventory_sha256':r['snapshot']['inventory_sha256'],'report_sha256':r['snapshot']['report_sha256'],
                    'document_comparison':entries})
        for d in r['snapshot']['documents']:
            ref={**d,'production_number':r['seq'],'run_id':r['run_id']}
            seen_hash[d['sha256']].append(ref);seen_name[Path(d['path']).name.casefold()].append(ref)
    return out,len(seen_hash)

def track(root,case_id,item_id,description):
    identifier(item_id);description=text(description)
    with connection(root,write=True) as c:
        case_row(c,case_id);verify_history(root,production_rows(c,case_id))
        require(not c.execute('SELECT 1 FROM followup_events WHERE case_id=? AND item_id=?',(case_id,item_id)).fetchone(),'Follow-up already exists')
        c.execute('INSERT INTO followup_events VALUES(?,?,?,?,?,?,?)',(case_id,item_id,1,now(),description,'outstanding','Manually registered'))

def update(root,case_id,item_id,status,note):
    identifier(item_id);require(status in STATUSES,'Invalid follow-up status');note=text(note)
    with connection(root,write=True) as c:
        case_row(c,case_id);verify_history(root,production_rows(c,case_id))
        r=c.execute('SELECT * FROM followup_events WHERE case_id=? AND item_id=? ORDER BY seq DESC LIMIT 1',(case_id,item_id)).fetchone()
        require(r is not None,'Unknown follow-up')
        c.execute('INSERT INTO followup_events VALUES(?,?,?,?,?,?,?)',(case_id,item_id,r['seq']+1,now(),r['description'],status,note))

def show(root,case_id):
    with connection(root) as c:
        # A single SQLite read snapshot keeps the case, production and event history coherent.
        c.execute('BEGIN'); info=case_row(c,case_id); rows=production_rows(c,case_id)
        events=[dict(r) for r in c.execute('SELECT * FROM followup_events WHERE case_id=? ORDER BY item_id,seq',(case_id,))]
    verify_history(root,rows)
    productions,unique=compare(rows); current={e['item_id']:e for e in events}
    return {'case':info,'scope':SCOPE,'summary':{'productions':len(rows),'document_occurrences':sum(p['documents'] for p in productions),
            'unique_file_hashes':unique,'exact_copy_occurrences_after_first_production':sum(p['documents_matching_previous_bytes'] for p in productions),
            'same_name_changed_content_candidates':sum(p['same_name_changed_content_candidates'] for p in productions),
            'manual_followups':len(current),'open_manual_followups':sum(e['status']!='closed_by_reviewer' for e in current.values()),
            'automatic_followup_closures':0,'approved_reconciliations':0,'model_calls':0},
            'productions':productions,'current_followups':list(current.values()),'followup_history':events}

def list_cases(root):
    with connection(root) as c:
        return [dict(r) for r in c.execute('SELECT cases.*,count(productions.run_id) AS productions FROM cases LEFT JOIN productions ON cases.id=productions.case_id GROUP BY cases.id ORDER BY cases.id')]

class Tests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.root=Path(self.temp.name)
        self.a='a'*24;self.b='b'*24;self.c='c'*24
        self.make(self.a,[('record.txt','SYNTHETIC alpha')]);self.make(self.b,[('renamed.txt','SYNTHETIC alpha'),('record.txt','SYNTHETIC beta')]);self.make(self.c,[('record.txt','SYNTHETIC beta'),('duplicate.txt','SYNTHETIC beta')])
    def make(self,rid,files):
        f=self.root/'lexaudit_runs_v320'/rid;(f/'records').mkdir(parents=True);(f/'inventory').mkdir()
        docs=[];cls=[]
        with closing(sqlite3.connect(f/'evidence.sqlite')) as c:
            c.executescript('CREATE TABLE documents(id TEXT,path TEXT,sha256 TEXT,present INT);CREATE TABLE units(doc_id TEXT,locator TEXT,text TEXT);')
            for i,(name,body) in enumerate(files,1):
                i=str(i);p=f/'records'/name;p.write_text(body);h=review.digest(p);c.execute('INSERT INTO documents VALUES(?,?,?,1)',(i,name,h));c.execute('INSERT INTO units VALUES(?,?,?)',(i,'text:1',body))
                docs.append({'id':i,'path':name,'sha256':h,'status':'complete','units':[{'locator':'text:1','method':'native','status':'ok','text_sha256':review.text_hash(body)}]});cls.append({'document_id':i,'classification_hint':'unresolved'})
            c.commit()
        (f/'run_status.json').write_text(json.dumps({'id':rid,'mode':'mixed','state':'complete'}));(f/'investigation.md').write_text('SYNTHETIC report')
        (f/'inventory'/'evidence.json').write_text(json.dumps({'synthetic_operator_attestation':True,'scope':'Synthetic only','summary':{'documents':len(docs),'review_bundles':0,'unresolved_mentions':0},'components':{'inventory':{'documents':docs},'classification':{'documents':cls}},'review_queue':[]}))
    def start(self):return create(self.root,'TEST','Synthetic test case',self.a)
    def test_create(self):self.assertEqual(self.start()['summary']['productions'],1);self.assertEqual(list_cases(self.root)[0]['id'],'TEST')
    def test_comparison(self):
        self.start();x=add(self.root,'TEST',self.b);p=x['productions'][1];self.assertEqual((p['documents_matching_previous_bytes'],p['new_unique_hashes'],p['same_name_changed_content_candidates']),(1,1,1));self.assertEqual(x['summary']['unique_file_hashes'],2)
    def test_within_duplicates(self):self.start();x=add(self.root,'TEST',self.c);self.assertEqual(x['productions'][1]['within_production_duplicate_groups'],1);self.assertEqual(x['productions'][1]['documents_matching_previous_bytes'],0)
    def test_cross_case_reuse(self):self.start();self.assertRaises(ValueError,create,self.root,'OTHER','Synthetic case',self.a);self.assertEqual(len(list_cases(self.root)),1)
    def test_repeat(self):self.start();self.assertRaises(ValueError,add,self.root,'TEST',self.a);self.assertEqual(show(self.root,'TEST')['summary']['productions'],1)
    def test_tamper(self):self.start();(self.root/'lexaudit_runs_v320'/self.a/'records'/'record.txt').write_text('changed');self.assertRaises(ValueError,show,self.root,'TEST');self.assertRaises(ValueError,add,self.root,'TEST',self.b)
    def test_report_tamper(self):self.start();(self.root/'lexaudit_runs_v320'/self.a/'investigation.md').write_text('changed');self.assertRaises(ValueError,show,self.root,'TEST')
    def test_missing_db(self):self.assertRaises(ValueError,show,self.root,'TEST');self.assertFalse((self.root/DB_NAME).exists())
    def test_read_only(self):
        self.start();p=self.root/'lexaudit_runs_v320'/self.a/'evidence.sqlite';h=review.digest(p);db=review.digest(self.root/DB_NAME);show(self.root,'TEST');self.assertEqual(review.digest(p),h);self.assertEqual(review.digest(self.root/DB_NAME),db)
    def test_manual_followup(self):
        self.start();track(self.root,'TEST','REQ-1','Request complete synthetic contract');add(self.root,'TEST',self.b);self.assertEqual(show(self.root,'TEST')['summary']['open_manual_followups'],1);update(self.root,'TEST','REQ-1','closed_by_reviewer','Reviewed original');x=show(self.root,'TEST');self.assertEqual(x['summary']['open_manual_followups'],0);self.assertEqual(len(x['followup_history']),2);self.assertEqual(x['summary']['automatic_followup_closures'],0)
    def test_scope(self):x=self.start();self.assertEqual(x['summary']['approved_reconciliations'],0);self.assertEqual(x['summary']['model_calls'],0)
    def test_invalid_run(self):self.assertRaises(ValueError,create,self.root,'TEST','Synthetic test','../outside')

def main():
    p=argparse.ArgumentParser(description=__doc__);s=p.add_subparsers(dest='cmd',required=True);s.add_parser('self-test')
    for cmd in ('runs','list','create','add','show','track','update'):
        a=s.add_parser(cmd);a.add_argument('--confirm-synthetic',action='store_true',required=True)
        if cmd not in ('runs','list'):a.add_argument('--case-id',required=True)
        if cmd=='create':a.add_argument('--title',required=True)
        if cmd=='show':a.add_argument('--details',action='store_true')
        if cmd in ('create','add'):
            g=a.add_mutually_exclusive_group(required=True);g.add_argument('--run-id')
            if cmd=='create':g.add_argument('--latest',action='store_true')
        if cmd in ('track','update'):a.add_argument('--item-id',required=True)
        if cmd=='track':a.add_argument('--description',required=True)
        if cmd=='update':a.add_argument('--status',choices=STATUSES,required=True);a.add_argument('--note',required=True)
    a=p.parse_args()
    if a.cmd=='self-test':return 0 if unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests)).wasSuccessful() else 1
    try:
        if a.cmd=='runs':print(json.dumps({'completed_mixed_run_ids':review.find_runs(ROOT)},indent=2));return 0
        if a.cmd=='list':print(json.dumps(list_cases(ROOT),indent=2));return 0
        if a.cmd=='create':
            rid=a.run_id
            if a.latest:
                runs=review.find_runs(ROOT);require(bool(runs),'No completed mixed-format runs');rid=runs[0]
            result=create(ROOT,a.case_id,a.title,rid)
        elif a.cmd=='add':result=add(ROOT,a.case_id,a.run_id)
        elif a.cmd=='track':track(ROOT,a.case_id,a.item_id,a.description);result=show(ROOT,a.case_id)
        elif a.cmd=='update':update(ROOT,a.case_id,a.item_id,a.status,a.note);result=show(ROOT,a.case_id)
        else:result=show(ROOT,a.case_id)
        # Print concise summary for Terminal. Full production snapshots and follow-up event history persist in SQLite.
        print(json.dumps(result if getattr(a,'details',False) else {'case':result['case'],'summary':result['summary'],'productions':[{k:v for k,v in x.items() if k!='document_comparison'} for x in result['productions']], 'current_followups':result['current_followups'],'scope':result['scope']},indent=2));print('Case register:',ROOT/DB_NAME)
    except (ValueError,OSError,KeyError,TypeError,sqlite3.Error) as e:p.error(str(e))
    return 0

if __name__=='__main__':raise SystemExit(main())
