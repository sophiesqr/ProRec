"""LexAudit V2.5.1: generate and score a synthetic raster PDF benchmark offline."""
import argparse
import hashlib
import json
import random
import re
import shutil
import sqlite3
from pathlib import Path

VERSION = '2.5.1-synthetic-scan-benchmark'
KINDS = ('Invoice', 'Payment release', 'Acceptance record', 'Transaction register')
AGENCY = 'Synthetic Velqorin Facilities District'
VENDOR = 'Synthetic Tervaxi Relay Services LLC'

def sha(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(1048576), b''):
            h.update(block)
    return h.hexdigest()

def page_data(g, n, k, count):
    serial = (g-1)*10+n
    transaction = f'LX-TX-{serial:04d}'
    docid = f'LX-SCAN-{g:02d}-{k+1:02d}'
    pageid = f'{docid}-P{n:02d}'
    amount = 2200+serial*37
    day = 1+(serial-1)%20
    dates = [f'2026-04-{day:02d}', f'2026-05-{day:02d}', f'2026-04-{day+1:02d}', f'2026-05-{day:02d}']
    bill = f'LX-INV-{serial:04d}'
    release = f'LX-PAY-{serial:04d}'
    acceptance = f'LX-ACC-{serial:04d}'
    details = [
        [('Invoice reference', bill), ('Invoice date', dates[0]), ('Service', 'Inspection and calibration of relay equipment'), ('Amount invoiced', f'${amount:,.2f}'), ('Currency', 'USD'), ('Agreement reference', f'LX-AGR-{g:02d}')],
        [('Payment reference', release), ('Invoice reference', bill), ('Release date', dates[1]), ('Amount released', f'${amount:,.2f}'), ('Payment method', 'Synthetic electronic transfer'), ('Release status', 'Released')],
        [('Acceptance reference', acceptance), ('Invoice reference', bill), ('Acceptance date', dates[2]), ('Service', 'Inspection and calibration of relay equipment'), ('Accepted value', f'${amount:,.2f}'), ('Acceptance status', 'Accepted')],
        [('Invoice reference', bill), ('Payment reference', release), ('Acceptance reference', acceptance), ('Register date', dates[3]), ('Recorded amount', f'${amount:,.2f}'), ('Register status', 'Posted')],
    ][k]
    return docid, pageid, transaction, details, dates[k], amount

def render(g, n, k, count):
    import pymupdf as fitz
    from PIL import Image, ImageChops
    docid, pageid, tx, details, date, amount = page_data(g,n,k,count)
    with fitz.open() as source:
        p = source.new_page(width=612, height=792)
        def put(x,y,text,size=12,bold=False,color=(0.12,0.15,0.18)):
            p.insert_text((x,y),text,fontsize=size,fontname='hebo' if bold else 'helv',color=color)
        put(48,42,'SYNTHETIC TEST RECORD - NOT AN OFFICIAL DOCUMENT',10,True)
        put(48,77,AGENCY,17,True)
        put(48,101,'Finance and records administration | Fictional benchmark',11)
        p.draw_line((48,117),(564,117),color=(.2,.3,.4),width=1)
        put(48,152,KINDS[k].upper(),22,True)
        put(48,182,'Document ID: '+docid,12)
        put(48,202,'Page record ID: '+pageid,12)
        put(48,222,'Transaction ID: '+tx,12)
        put(48,252,'Service provider: '+VENDOR,12)
        p.draw_rect(fitz.Rect(48,278,564,305),color=(.4,.4,.4),fill=(.89,.91,.93))
        put(58,296,'Record field',12,True); put(240,296,'Recorded value',12,True)
        for i,(label,value) in enumerate(details):
            y=329+i*35
            put(58,y,label,12,True); put(240,y,value,11)
            p.draw_line((48,y+11),(564,y+11),color=(.72,.72,.72),width=.5)
        put(48,573,'Record notes',12,True)
        put(48,596,'Prepared for the fictional district administrative file.',12)
        put(48,615,'All parties, identifiers and transactions are invented.',12)
        p.draw_line((48,730),(564,730),color=(.2,.3,.4),width=1)
        put(48,750,'SYNTHETIC | LEXAUDIT OCR BENCHMARK',10,True)
        put(465,750,f'Page {n} of {count}',10)
        pix=p.get_pixmap(matrix=fitz.Matrix(2,2),colorspace=fitz.csGRAY,alpha=False)
        image=Image.frombytes('L',(pix.width,pix.height),pix.samples)
    # Light deterministic scanner-like grain. Real image data, not inert padding.
    seed = 25010000 + g*1000+k*100+n
    rng=random.Random(seed)
    noise=Image.frombytes('L',image.size,rng.randbytes(image.width*image.height)).point([i*12//256 for i in range(256)])
    image=ImageChops.subtract(image,noise)
    expected={'page':n,'page_id':pageid,'transaction_id':tx,'amount':f'{amount:,.2f}','date':date,
              'reference_ids':[v for _,v in details if v.startswith('LX-')]}
    return image, expected

def generate(root, manifest, groups, pages):
    import pymupdf as fitz
    if not 1 <= groups <= 8 or not 1 <= pages <= 10:
        raise ValueError('groups must be 1-8 and pages 1-10')
    root=root.resolve(); manifest=manifest.resolve()
    if manifest == root or root in manifest.parents:
        raise ValueError('Evaluation manifest must remain outside input folder')
    if root.exists() or manifest.exists():
        raise FileExistsError('Output already exists; choose a new folder and manifest')
    if shutil.disk_usage(root.parent).free < groups*pages*4*1500000+50000000:
        raise OSError('Insufficient free space for benchmark generation')
    root.mkdir(); inventory=[]
    for g in range(1,groups+1):
        for k,kind in enumerate(KINDS):
            name=f'LX-SCAN-{g:02d}-{k+1:02d}.pdf'; path=root/name; expected=[]
            with fitz.open() as dest:
                for n in range(1,pages+1):
                    image, exp=render(g,n,k,pages)
                    pix=fitz.Pixmap(fitz.csGRAY,image.width,image.height,image.tobytes(),False)
                    dest.new_page(width=612,height=792).insert_image(fitz.Rect(0,0,612,792),pixmap=pix)
                    expected.append(exp)
                dest.set_metadata({'title':f'SYNTHETIC - {kind} - group {g:02d}', 'author':'LexAudit synthetic benchmark','subject':'Fictional OCR benchmark only'})
                dest.save(path,deflate=True)
            with fitz.open(path) as check:
                if len(check)!=pages or any(p.get_text().strip() or not p.get_images() for p in check):
                    raise ValueError(f'Raster-only page verification failed: {name}')
            inventory.append({'file':name,'sha256':sha(path),'bytes':path.stat().st_size,'pages':expected})
            print(f'Created {name}',flush=True)
    result={'version':VERSION,'synthetic':True,'purpose':'Evaluation only; never ingest','files':inventory}
    with manifest.open('x') as f: json.dump(result,f,indent=2)
    print(json.dumps({'files':len(inventory),'pages':len(inventory)*pages,'bytes':sum(r['bytes'] for r in inventory),'transactions':groups*pages,'evaluation_manifest':str(manifest)},indent=2))

def norm(s):
    return re.sub(r'\s+','',s).upper()

def score(dbpath, manifest):
    expected=json.loads(manifest.read_text()); root=None
    if expected.get('version')!=VERSION or expected.get('synthetic') is not True:
        raise ValueError('Unexpected benchmark manifest')
    totals={'expected_pages':0,'pages_with_ocr_text':0,'page_id_matches':0,'transaction_id_matches':0,'amount_matches':0,'date_matches':0,'reference_id_checks':0,'reference_id_matches':0,'all_fields_matched_pages':0,'source_hash_mismatches':0,'unexpected_present_files':0}
    mismatches=[]
    with sqlite3.connect(dbpath.resolve().as_uri()+'?mode=ro',uri=True) as db:
        db.row_factory=sqlite3.Row
        rootrow=db.execute("SELECT value FROM meta WHERE key='root'").fetchone()
        if rootrow is None: raise ValueError('Not an ingestion database')
        root=Path(rootrow[0]); docs={r['path']:r for r in db.execute('SELECT * FROM documents WHERE present=1')}
        totals['unexpected_present_files']=len(set(docs)-{f['file'] for f in expected['files']})
        for f in expected['files']:
            d=docs.get(f['file']); p=root/f['file']
            valid=bool(d and d['sha256']==f['sha256'] and p.is_file() and sha(p)==f['sha256'])
            if not valid: totals['source_hash_mismatches']+=1
            for e in f['pages']:
                totals['expected_pages']+=1
                u=db.execute('SELECT method,status,text FROM units WHERE doc_id=? AND locator=?',(d['id'],f"page:{e['page']}")).fetchone() if valid else None
                text=u['text'] if u and u['method']=='ocr' and u['status']!='error' else ''
                totals['pages_with_ocr_text']+=bool(text.strip())
                results={field:bool(re.search(r'(?<![A-Z0-9])'+re.escape(e[field].upper())+r'(?![A-Z0-9])',text.upper())) for field in ('page_id','transaction_id','amount','date')}
                for field,matched in results.items(): totals[field+'_matches']+=matched
                refs=[bool(re.search(r'(?<![A-Z0-9])'+re.escape(v)+r'(?![A-Z0-9])',text.upper())) for v in e['reference_ids']]
                totals['reference_id_checks']+=len(refs); totals['reference_id_matches']+=sum(refs)
                allmatch=all(results.values()) and all(refs)
                totals['all_fields_matched_pages']+=allmatch
                if not allmatch: mismatches.append({'file':f['file'],'page':e['page'],'failed_fields':[k for k,v in results.items() if not v]+(['reference_ids'] if not all(refs) else [])})
    print(json.dumps({'metrics':totals,'first_20_mismatches':mismatches[:20], 'scope':'Exact selected-field OCR checks only; not full-text or semantic accuracy.'},indent=2))

def main():
    ap=argparse.ArgumentParser(description=__doc__); sub=ap.add_subparsers(dest='command',required=True)
    g=sub.add_parser('generate'); g.add_argument('--records',type=Path,default=Path('records_scan_v251')); g.add_argument('--manifest',type=Path,default=Path('scan_v251_evaluation.json')); g.add_argument('--groups',type=int,default=8); g.add_argument('--pages',type=int,default=10); g.add_argument('--confirm-synthetic',action='store_true',required=True)
    s=sub.add_parser('score'); s.add_argument('--db',type=Path,required=True); s.add_argument('--manifest',type=Path,default=Path('scan_v251_evaluation.json')); s.add_argument('--confirm-synthetic',action='store_true',required=True)
    a=ap.parse_args()
    if a.command=='generate': generate(a.records,a.manifest,a.groups,a.pages)
    else: score(a.db,a.manifest)

if __name__=='__main__': main()
