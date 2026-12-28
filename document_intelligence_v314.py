"""LexAudit 3.1.4 alpha: combine the four source-grounded candidate screens.
Synthetic only; no model calls, answer manifest, or automatic findings.
Outputs evidence.json and review.md in a new folder outside the records root.
"""
import argparse
from collections import Counter, defaultdict
from contextlib import closing
import json
from pathlib import Path
import shutil
import sqlite3
import tempfile
import unittest

import evidence_inventory_v310 as inv
import classify_records_v311 as clf
import contextual_mentions_v312 as ctx
import relationship_candidates_v313 as rel

VERSION = '3.1.4-alpha-document-intelligence'
LIMIT = ('Candidate review only. Literal matches do not establish identity, custody, '
         'payment, settlement, compliance, concealment or completeness. Known development '
         'vocabulary; no independent generalization claim. No automatic reconciliations.')


def snapshot(db, target):
    if not db.is_file():
        raise ValueError('Ingestion database not found')
    with closing(sqlite3.connect(db.resolve().as_uri()+'?mode=ro', uri=True)) as src:
        with closing(sqlite3.connect(target)) as dst:
            src.backup(dst)
    with closing(sqlite3.connect(target.resolve().as_uri()+'?mode=ro', uri=True)) as c:
        row = c.execute("SELECT value FROM meta WHERE key='root'").fetchone()
        if not row or not Path(row[0]).is_dir():
            raise ValueError('Original records folder unavailable')
        root = Path(row[0]).resolve()
        if c.execute("SELECT count(*) FROM documents WHERE present=1 AND status NOT IN ('complete','review','partial')").fetchone()[0]:
            raise ValueError('Ingestion contains failed, unsupported, excluded or unfinished records; review ingestion status before continuing')
    return root


def make_queue(base, types, contextual, relationships):
    docs = {d['id']:d for d in base['documents']}
    by_doc = defaultdict(list)
    queue = []
    def add(priority, kind, ids, instruction, evidence):
        queue.append(dict(priority=priority, kind=kind, document_ids=sorted(set(ids)),
                          instruction=instruction, evidence=evidence, status='review_required'))
    for g in relationships['shared_identifier_candidates']:
        kind = g['candidate_type']
        if kind == 'possible_vendor_reference_collision':
            add(1, kind, [x['document_id'] for x in g['occurrences']],
                'Compare vendor identity and bill identifiers before linking records; do not merge by this reference alone.', g['occurrences'])
        elif kind == 'payment_bank_shared_identifier':
            add(2, kind, [x['document_id'] for x in g['occurrences']],
                'Compare transfer identity, amount, status, dates and returns; shared references do not prove settlement.', g['occurrences'])
    for d in base['byte_duplicate_groups']:
        add(1, 'byte_duplicate_group', d, 'Retain provenance for all copies; avoid counting copies as independent transactions.',
            [{'document_id':i,'path':docs[i]['path'],'source_sha256':docs[i]['sha256']} for i in d])
    for d in types['documents']:
        if d['classification_hint'] == 'unresolved':
            add(2, 'unresolved_classification', [d['document_id']], 'Inspect the original record and establish its document type.', d['heading_evidence'])
    for x in contextual['mentions']:
        if x['status'] != 'role_candidate':
            by_doc[x['document_id']].append(x)
    for i, items in sorted(by_doc.items()):
        add(2, 'unresolved_context', [i], 'Establish the meaning and record association of each unresolved or ambiguous amount/date before calculation.', items)
    for d in docs.values():
        bad = [u for u in d['units'] if u['status']!='ok' or u['method'] in ('error','metadata','none')]
        if d['status']!='complete' or bad or not d['units']:
            add(1, 'extraction_coverage_review', [d['id']], 'Verify extraction coverage against the source; review status is not proof of missing records.', bad)
    queue.sort(key=lambda x:(x['priority'], x['kind'], x['document_ids']))
    for i,x in enumerate(queue,1): x['review_id']=f'REV-{i:04d}'
    return queue


def build(db, output=None):
    with tempfile.TemporaryDirectory(prefix='lexaudit314-') as temp:
        copy=Path(temp)/'snapshot.sqlite'
        root=snapshot(db,copy)
        if output is not None and output.resolve().is_relative_to(root):
            raise ValueError('Output folder must be outside the source records folder')
        # Existing components retain all of their original source validation.
        base=inv.build(copy); types=clf.build(copy); contextual=ctx.build(copy); relationships=rel.build(copy)
        # Recheck inventory after all screens. Prevent changes between component runs.
        if inv.build(copy)!=base:
            raise ValueError('Source inventory changed during screening')
        ids={d['id'] for d in base['documents']}
        if {d['document_id'] for d in types['documents']}!=ids:
            raise ValueError('Classification inventory mismatch')
        if any(x['document_id'] not in ids for x in contextual['mentions']):
            raise ValueError('Context inventory mismatch')
        if contextual['summary']['mentions_screened'] != sum(base['summary']['mention_counts'].get(k,0) for k in ('money','date')):
            raise ValueError('Context occurrence count mismatch')
        if relationships['summary']['identifier_occurrences'] != base['summary']['mention_counts'].get('identifier',0):
            raise ValueError('Identifier occurrence count mismatch')
        if relationships['byte_duplicate_groups']!=base['byte_duplicate_groups']:
            raise ValueError('Duplicate inventory mismatch')
        queue=make_queue(base,types,contextual,relationships)
        summary={'documents':len(ids),'units':base['summary']['units'],
                 'classification_candidates':len(ids)-types['summary']['unresolved'],
                 'unresolved_classifications':types['summary']['unresolved'],
                 'contextual_role_candidates':contextual['summary']['candidate_roles'],
                 'unresolved_mentions':contextual['summary']['unresolved_mentions'],
                 'ambiguous_mentions':contextual['summary']['ambiguous_mentions'],
                 'shared_identifier_groups':relationships['summary']['shared_identifier_groups'],
                 'byte_duplicate_groups':base['summary']['byte_duplicate_groups'],
                 'review_bundles':len(queue),'review_bundle_types':dict(Counter(q['kind'] for q in queue)),
                 'priority_review_bundles':sum(q['priority']==1 for q in queue),
                 'model_calls':0,'approved_relationships':0,'approved_reconciliations':0}
        return {'version':VERSION,'synthetic_operator_attestation':True,'scope':LIMIT,'summary':summary,
                'components':{'inventory':base,'classification':types,'contextual':contextual,'relationships':relationships},
                'review_queue':queue}


def render(data):
    # Markdown is intended for local review; escape source lines so they remain literal.
    def safe(x): return str(x).replace('&','&amp;').replace('<','&lt;').replace('>','&gt;').replace('`','&#96;').replace('|','\\|').replace('\n',' / ')
    lines=['# LexAudit — synthetic document intelligence review','',data['scope'],'',
           '## Coverage','', '| Metric | Count |','|---|---:|']
    lines.extend(f'| {k.replace("_"," ")} | {v} |' for k,v in data['summary'].items() if isinstance(v,int))
    lines+=['','## Document inventory','', '| Source | Classification candidate | Ingestion status |','|---|---|---|']
    for d in data['components']['classification']['documents']:
        lines.append(f"| {safe(d['path'])} | {safe(d['classification_hint'])} | {safe(d['ingestion_status'])} |")
    lines+=['','## Review queue','','Priority 1 = source integrity/coverage or collision safeguards. Priority 2 = contextual or relationship review. These are workflow priorities, not estimates of wrongdoing.','']
    by_id={d['id']:d['path'] for d in data['components']['inventory']['documents']}
    for q in data['review_queue']:
        lines += [f"### {q['review_id']} — {q['kind'].replace('_',' ')} (priority {q['priority']})",'',q['instruction'],'',
                  'Sources: '+', '.join(safe(by_id[i]) for i in q['document_ids']),'']
        for e in q['evidence']:
            s=e.get('line_context') or e.get('mention') or e.get('evidence') or e
            if 'quote' in s:
                lines.append(f"- {safe(e.get('path',by_id.get(e.get('document_id'),'')))} {safe(e.get('locator',''))}, characters {s['start']}–{s['end']}: `{safe(s['quote'])}`")
        lines.append('')
    lines+=['## Limitations','','This report is not a reconciliation, compliance assessment, or missing-record determination. The full evidence.json retains every extracted mention, duplicate occurrence, heading candidate and source reference. Priority does not imply concealment. Unsupported or failed ingestion inputs stop this release rather than being silently skipped.','']
    return '\n'.join(lines)


def save(output, data):
    # Exclusive directory creation protects all existing output. Clean up only newly created folder on error.
    text=render(data); payload=json.dumps(data,ensure_ascii=False,indent=2)
    output.mkdir()
    try:
        (output/'evidence.json').write_text(payload,encoding='utf-8')
        (output/'review.md').write_text(text,encoding='utf-8')
    except Exception:
        shutil.rmtree(output)
        raise


class Tests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)/'records'; self.root.mkdir(); self.db=Path(self.temp.name)/'test.sqlite'
        with closing(sqlite3.connect(self.db)) as c:
            c.executescript('CREATE TABLE meta(key TEXT,value TEXT);CREATE TABLE documents(id TEXT,path TEXT,sha256 TEXT,status TEXT,error TEXT,present INTEGER);CREATE TABLE units(doc_id TEXT,locator TEXT,method TEXT,status TEXT,text TEXT);')
            c.execute('INSERT INTO meta VALUES(?,?)',('root',str(self.root)))
            for i,(name,text) in enumerate([('a.pdf','Invoice\nVendor bill reference: VG-123\nTotal billed: $20.00\n$4.00'),('b.pdf','Invoice\nVendor bill reference: VG-123\nTotal billed: $30.00'),('c.pdf','Payment release\nFT-123 $20.00'),('d.pdf','Bank statement\nFT-123 $20.00'),('e.pdf','Unknown title\n$10.00')]):
                p=self.root/name;p.write_text('SYNTHETIC UNIT TEST PLACEHOLDER '+text)
                c.execute('INSERT INTO documents VALUES(?,?,?,?,?,1)',(str(i),name,inv.file_sha(p),'complete',None))
                c.execute('INSERT INTO units VALUES(?,?,?,?,?)',(str(i),'page:1','text','ok',text))
            c.commit()
    def test_counts(self):
        s=build(self.db)['summary'];self.assertEqual(s['documents'],5);self.assertEqual(s['classification_candidates'],4);self.assertEqual(s['unresolved_classifications'],1);self.assertEqual(s['shared_identifier_groups'],2)
    def test_queue(self):
        d=build(self.db);types=Counter(x['kind'] for x in d['review_queue']);self.assertEqual(types['possible_vendor_reference_collision'],1);self.assertEqual(types['payment_bank_shared_identifier'],1);self.assertGreater(types['unresolved_context'],0)
        self.assertEqual(sum(len(x['evidence']) for x in d['review_queue'] if x['kind']=='unresolved_context'),d['summary']['unresolved_mentions']+d['summary']['ambiguous_mentions'])
    def test_read_only(self):
        before=inv.file_sha(self.db);build(self.db);self.assertEqual(inv.file_sha(self.db),before)
    def test_no_approval(self):
        s=build(self.db)['summary'];self.assertEqual((s['model_calls'],s['approved_relationships'],s['approved_reconciliations']),(0,0,0))
    def test_tamper(self):
        (self.root/'a.pdf').write_text('changed');self.assertRaises(ValueError,build,self.db)
    def test_missing(self):
        p=self.root.parent/'missing.sqlite';self.assertRaises(ValueError,build,p);self.assertFalse(p.exists())
    def test_inside_records(self):self.assertRaises(ValueError,build,self.db,self.root/'output')
    def test_output(self):
        d=build(self.db);p=self.root.parent/'report';save(p,d);self.assertEqual(json.loads((p/'evidence.json').read_text()),d);self.assertIn('REV-0001',(p/'review.md').read_text());self.assertRaises(FileExistsError,save,p,d)
    def test_failed_ingestion(self):
        with closing(sqlite3.connect(self.db)) as c:c.execute("UPDATE documents SET status='failed' WHERE id='0'");c.commit()
        self.assertRaises(ValueError,build,self.db)


def main():
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='cmd',required=True);sub.add_parser('self-test');r=sub.add_parser('run');r.add_argument('--db',type=Path,required=True);r.add_argument('--output',type=Path,required=True);r.add_argument('--confirm-synthetic',action='store_true',required=True);a=p.parse_args()
    if a.cmd=='self-test':return 0 if unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests)).wasSuccessful() else 1
    if a.output.exists():p.error('Output already exists; choose a new folder')
    try:
        data=build(a.db,a.output);save(a.output,data)
    except (ValueError,OSError,sqlite3.Error) as exc:p.error(str(exc))
    print(json.dumps(data['summary'],indent=2));print('Saved:',a.output/'review.md');print('Saved:',a.output/'evidence.json');return 0

if __name__=='__main__':raise SystemExit(main())
