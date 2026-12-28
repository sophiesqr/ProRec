"""ProRec 3.7.6 alpha: unified local UI around the existing LexAudit engines.
Synthetic testing only. No new model calls, legal conclusions or automatic approvals.
Run from the existing project: python prorec_app_v376.py serve
"""
from datetime import date
import argparse, hashlib, io, json, re, secrets, tempfile, threading, unittest, webbrowser, zipfile
from pathlib import Path
from http.server import ThreadingHTTPServer
from urllib.parse import urlsplit, parse_qs
import lexaudit_app_v320 as app
import lexaudit_review_v330 as review
import lexaudit_cases_v350 as cases
import lexaudit_exports_v340 as exports
import compliance_checklist_v243 as checklist
import consolidate_followups_v244 as followups
import copy

ROOT=Path(__file__).resolve().parent
VERSION='3.7.6-alpha'
ROLES=('request','correspondence','production')
SCOPE='Synthetic testing only. Primary-record candidates and gap wording are review leads, not verified fulfillment, legal violations or evidence of concealment.'

def require(ok,msg):
    if not ok: raise ValueError(msg)

def valid_id(s):
    require(isinstance(s,str) and re.fullmatch('[0-9a-f]{24}',s),'Invalid run ID')
    return s

def folder_for(root,rid):
    base=root.resolve()/'lexaudit_runs_v320'; p=base/valid_id(rid)
    require(p.is_dir() and not p.is_symlink() and not base.is_symlink(),'Run unavailable')
    return p

def role_manifest(folder,roles):
    require(isinstance(roles,dict) and all(isinstance(k,str) and v in ROLES for k,v in roles.items()),'Invalid input categories')
    records=folder/'records'
    require(records.is_dir() and not records.is_symlink(),'Source folder unavailable')
    files=list(records.iterdir())
    require(set(roles)=={p.name for p in files} and all(p.is_file() and not p.is_symlink() for p in files),'Input category inventory mismatch')
    return {'version':'3.6-operator-categories','files':{p.name:{'category':roles[p.name],'sha256':review.digest(p)} for p in sorted(files)},'scope':'Operator-assigned categories, not independently determined document types.'}

class Workspace(app.Workspace):
    def categorize(self,jid,roles):
        with self.lock:
            j=self.get(jid)
            require(j['mode']=='mixed' and j['state']=='uploading' and not j['uploading_file'],'Categories require a staged mixed-format run')
            require(isinstance(roles,dict) and set(roles)==set(j['files']),'Assign every uploaded file exactly once')
            m=role_manifest(j['folder'],roles)
            with (j['folder']/'input_categories.json').open('x',encoding='utf-8') as f:json.dump(m,f,indent=2)
    def start(self,jid):
        with self.lock:
            j=self.get(jid)
            if j['mode']=='mixed':
                p=j['folder']/'input_categories.json';require(p.is_file() and not p.is_symlink(),'Assign input categories before analysis')
                m=json.loads(p.read_text());require(m==role_manifest(j['folder'],{k:v['category'] for k,v in m['files'].items()}),'Staged records or category inventory changed')
            return super().start(jid)

# A cumulative snapshot is a derived run, never a new production event.
CUMULATIVE='cumulative_sources.json'

def source_plan(root, case_id):
    with cases.connection(root) as c:
        c.execute('BEGIN')
        info=cases.case_row(c,case_id); rows=cases.production_rows(c,case_id)
    require(rows,'No registered productions')
    cases.verify_history(root,rows)
    by_key={}; used=set(); inputs=[]
    for row in rows:
        rid=row['run_id']; folder=folder_for(root,rid)
        require(not (folder/CUMULATIVE).exists(),'Derived snapshots cannot be registered as source productions')
        p=folder/'input_categories.json'
        require(p.is_file() and not p.is_symlink(),'Every registered run must have explicit input categories. Uncategorised run: '+rid)
        m=json.loads(p.read_text()); roles={k:v['category'] for k,v in m['files'].items()}
        require(m==role_manifest(folder,roles),'Source category inventory changed')
        docs={d['path']:d['sha256'] for d in row['snapshot']['documents']}
        require(docs=={k:v['sha256'] for k,v in m['files'].items()},'Source inventory mismatch')
        inputs.append({'run_id':rid,'production_number':row['seq'],'inventory_sha256':row['snapshot']['inventory_sha256'],'report_sha256':row['snapshot']['report_sha256'],'category_manifest_sha256':review.digest(p)})
        for name,entry in sorted(m['files'].items()):
            key=(entry['category'],entry['sha256']); source={'run_id':rid,'production_number':row['seq'],'file':name}
            if key in by_key:
                by_key[key]['sources'].append(source);continue
            # Never discard different content with the same filename.
            target=name
            if target.casefold() in used:
                suffix=Path(name).suffix; stem=Path(name).stem
                prefix=f'P{row["seq"]:03d}-'; target=prefix+stem[:200-len(prefix)-len(suffix)]+suffix
                i=1
                while target.casefold() in used:
                    prefix=f'P{row["seq"]:03d}-{i}-';target=prefix+stem[:200-len(prefix)-len(suffix)]+suffix;i+=1
            app.name_ok(target,Path(target).suffix.lower());used.add(target.casefold())
            by_key[key]={'file':target,'category':key[0],'sha256':key[1],'sources':[source]}
    files=list(by_key.values()); total=sum(len(f['sources']) for f in files)
    return {'version':'3.7.5-cumulative-snapshot','case_id':info['id'],'case_title':info['title'],'registered_runs':inputs,'files':files,'source_occurrences':total,'snapshot_files':len(files),'exact_copy_occurrences_consolidated':total-len(files),'scope':'Derived snapshot of explicitly registered runs. Exact bytes consolidated only within the same operator category. Different bytes retained. No automatic request closure or verified fulfillment.'}

def stage_cumulative(w,case_id):
    plan=source_plan(w.root,case_id)
    jid=w.new('mixed',True)
    try:
        for entry in plan['files']:
            src=entry['sources'][0]; path=folder_for(w.root,src['run_id'])/'records'/src['file']
            require(path.is_file() and not path.is_symlink(),'Source unavailable')
            with path.open('rb') as f:w.upload(jid,entry['file'],path.stat().st_size,f)
            require(review.digest(w.get(jid)['folder']/'records'/entry['file'])==entry['sha256'],'Source changed during copy')
        # Check case membership and all source fingerprints again before analysis.
        require(source_plan(w.root,case_id)==plan,'Case or source inventory changed during snapshot creation')
        w.categorize(jid,{f['file']:f['category'] for f in plan['files']})
        with (w.get(jid)['folder']/CUMULATIVE).open('x',encoding='utf-8') as f:json.dump(plan,f,indent=2)
        w.start(jid)
        return {'id':jid,'snapshot_files':plan['snapshot_files'],'source_occurrences':plan['source_occurrences'],'exact_copy_occurrences_consolidated':plan['exact_copy_occurrences_consolidated']}
    except Exception:
        if w.get(jid)['state']=='uploading':w.discard(jid)
        raise

def cumulative_info(root,rid):
    folder=folder_for(root,rid);p=folder/CUMULATIVE
    if not p.exists():return None
    require(p.is_file() and not p.is_symlink(),'Unsafe cumulative manifest')
    m=json.loads(p.read_text());require(m['version']=='3.7.5-cumulative-snapshot','Unknown cumulative manifest')
    # Validate against actual snapshot bytes, not just names.
    expected={x['file']:{'category':x['category'],'sha256':x['sha256']} for x in m['files']}
    actual=role_manifest(folder,{k:v['category'] for k,v in expected.items()})['files']
    require(expected==actual,'Cumulative source manifest mismatch')
    cat=folder/'input_categories.json';require(cat.is_file() and not cat.is_symlink() and json.loads(cat.read_text())['files']==expected,'Cumulative categories differ from staged categories')
    return m

def case_with_snapshots(root,res):
    cid=res['case']['id']; registered=[x['run_id'] for x in res['productions']]; snapshots=[]
    for rid in review.find_runs(root):
        folder=folder_for(root,rid);p=folder/CUMULATIVE
        if not p.exists():continue
        m=cumulative_info(root,rid)
        if m['case_id']==cid:
            snapshots.append({'id':rid,'files':m['snapshot_files'],'registered_runs':len(m['registered_runs']),'current_membership':[x['run_id'] for x in m['registered_runs']]==registered,'copies_consolidated':m['exact_copy_occurrences_consolidated']})
    res['cumulative_snapshots']=snapshots;return res

# Compare immutable cumulative snapshots; stable keys use source bytes, not run-local names.
CHANGE_SCOPE='Changes in screening observations only. New references or primary candidates do not establish fulfillment. Earlier gaps are not automatically closed. Historical correspondence remains historical. No legal or financial conclusion is authorized.'
def snapshot_keys(m):
    return {(f['category'],f['sha256']):f for f in m['files']}

def validate_snapshot_membership(m,current):
    require(m['case_id']==current['case_id'],'Snapshots must belong to the selected investigation')
    runs=m['registered_runs']; require(bool(runs) and runs==current['registered_runs'][:len(runs)],'Snapshot membership is not a verified prefix of registered production history')
    ids={r['run_id'] for r in runs}; expected={}
    for k,f in snapshot_keys(current).items():
        src=[x for x in f['sources'] if x['run_id'] in ids]
        if src:expected[k]=src
    actual=snapshot_keys(m)
    require(len(actual)==len(m['files']) and set(actual)==set(expected),'Snapshot source inventory differs from registered history')
    require(all(actual[k]['sources']==expected[k] for k in actual),'Snapshot original source mapping differs from registered history')
    require(m['source_occurrences']==sum(len(s) for s in expected.values()) and m['snapshot_files']==len(expected) and m['exact_copy_occurrences_consolidated']==m['source_occurrences']-len(expected),'Snapshot counts do not match source history')

def change_report(root,case_id,before_id,after_id):
    require(before_id!=after_id,'Choose two different cumulative snapshots')
    a=cumulative_info(root,valid_id(before_id)); b=cumulative_info(root,valid_id(after_id))
    require(a is not None and b is not None,'Select cumulative snapshots, not individual uploads')
    current=source_plan(root,case_id)
    for m in (a,b):validate_snapshot_membership(m,current)
    require(len(a['registered_runs'])<len(b['registered_runs']) and a['registered_runs']==b['registered_runs'][:len(a['registered_runs'])],'Select an earlier snapshot followed by a later snapshot with additional registered records')
    # Same analysis rules for both snapshots, without an optional legal overlay.
    old=compare_references(root,before_id,False); new=compare_references(root,after_id,False)
    require(old['available'] and new['available'],'Both snapshots must have verified categorized evidence')
    return compare_snapshot_results(a,b,old,new,before_id,after_id)

def compare_snapshot_results(a,b,old,new,before_id,after_id):
    af,bf=snapshot_keys(a),snapshot_keys(b);require(set(af)<=set(bf),'Later snapshot is missing earlier source keys')
    am={f['file']:f for f in a['files']}; bm={f['file']:f for f in b['files']}
    def refkey(e,lookup,kind=''):
        f=lookup[e['file']];return (f['category'],f['sha256'],e['locator'],e.get('start'),e.get('end'),e.get('quote'),kind)
    def cite(e,lookup):
        f=lookup[e['file']];return {**e,'sha256':f['sha256'],'original_sources':f['sources']}
    def index(items,lookup):
        out={}
        for i in items:
            k=refkey(i,lookup);require(k not in out,'Ambiguous repeated request item identity');out[k]=i
        return out
    oi,ni=index(old['request_items'],am),index(new['request_items'],bm)
    added=[]; repeats=[]
    for k,f in bf.items():
        if k not in af:added.append(f)
        else:
            earlier=af[k]['sources']; extra=[s for s in f['sources'] if s not in earlier]
            if extra:repeats.append({**f,'new_occurrences':extra})
    rows=[]
    for k,i in ni.items():
        prior=oi.get(k)
        # Page/header/gap evidence stays traceable to the original source occurrence.
        def primary(x,l):return {refkey(e,l,e['identifier']):e for e in x['primary_record_candidates']} if x else {}
        def pages(x,l):
            return {(l[e['file']]['category'],l[e['file']]['sha256'],e['locator']):e for e in x['production_pages']} if x else {}
        def gaps(x,l):return {refkey(e,l,e['kind']):e for e in x['production_gap_leads']} if x else {}
        op,np=primary(prior,am),primary(i,bm);orr,nrr=pages(prior,am),pages(i,bm);og,ng=gaps(prior,am),gaps(i,bm)
        # Only actual new source keys warrant the term 'newly supplied'.
        new_primary=[cite(e,bm) for key,e in np.items() if key not in op]
        new_pages=[cite(e,bm) for key,e in nrr.items() if key not in orr]
        new_gaps=[cite(e,bm) for key,e in ng.items() if key not in og]
        earlier_gaps=[{**cite(e,am),'still_detected':key in ng} for key,e in og.items()]
        rows.append({'request':cite({k:i[k] for k in ('file','locator','start','end','quote','number')},bm),'status':'new_request_item_candidate' if prior is None else 'existing_item_new_screening_evidence' if new_primary or new_pages or new_gaps else 'existing_item_no_new_screening_evidence','previous_primary_count':len(op) if prior else None,'current_primary_count':len(np),'new_primary_candidates':new_primary,'new_reference_pages':new_pages,'new_gap_leads':new_gaps,'earlier_gap_leads':earlier_gaps,'prior_primary_not_redetected':[cite(e,am) for key,e in op.items() if key not in np],'fulfillment':'unassessed'})
    return {'scope':CHANGE_SCOPE,'case_id':a['case_id'],'before_id':before_id,'after_id':after_id,'before':{'registered_runs':len(a['registered_runs']),'source_occurrences':a['source_occurrences'],'snapshot_files':a['snapshot_files'],'request_items':len(oi)},'after':{'registered_runs':len(b['registered_runs']),'source_occurrences':b['source_occurrences'],'snapshot_files':b['snapshot_files'],'request_items':len(ni)},'added_sources':added,'repeated_sources':repeats,'items':rows,'prior_items_not_redetected':[cite({k:i[k] for k in ('file','locator','start','end','quote','number')},am) for k,i in oi.items() if k not in ni],'unsegmented_request_units_before':old['unsegmented_request_units'],'unsegmented_request_units_after':new['unsegmented_request_units'],'automatic_closures':0,'approved_fulfillment':0,'model_calls':0}

ITEM_MARKER=re.compile(r"(?m)^[ \t]*(\d{1,3})[.)][ \t]+(?=\S)")
SYNTHETIC_FOOTER=re.compile(r"(?mi)^[ \t]*[A-Z0-9-]+[ \t]*/[ \t]*Fictional training record[ \t]+Page[ \t]+\d+[ \t]*$")

def numbered_items(text):
    """Conservative page-local list segmentation. No scope or fulfillment inference."""
    marks=list(ITEM_MARKER.finditer(text))
    if len(marks)<2 or [int(m.group(1)) for m in marks]!=list(range(1,len(marks)+1)):
        return []
    result=[]
    for i,m in enumerate(marks):
        end=marks[i+1].start() if i+1<len(marks) else len(text)
        footer=SYNTHETIC_FOOTER.search(text,m.end(),end) if i+1==len(marks) else None
        if footer:end=footer.start()
        while end>m.start() and text[end-1].isspace():end-=1
        result.append({'number':int(m.group(1)),'start':m.start(),'end':end,'quote':text[m.start():end],
                       'boundary':'next_numbered_item' if i+1<len(marks) else 'recognized_synthetic_footer_review_boundary' if footer else 'end_of_extraction_unit_review_boundary'})
    return result

def group_pages(occ):
    """Display one source/page row, retain every underlying occurrence and offset."""
    pages={}
    for o in occ:
        key=(o['file'],o['locator']);p=pages.setdefault(key,{'file':o['file'],'locator':o['locator'],'identifiers':[],'occurrences':[]})
        p['occurrences'].append(o)
        if o['quote'] not in p['identifiers']:p['identifiers'].append(o['quote'])
    return list(pages.values())

def line_numbered_candidates(request_units):
    """Recover simple consecutive numbered TXT/paragraph items stored as separate units.
    Preserve each original source locator and span. Multi-line item scope remains unverified.
    """
    by_file={}
    for file,locator,text,mentions in request_units:
        loc=re.fullmatch(r"(line|paragraph):(\d+)",locator)
        if loc:by_file.setdefault((file,loc[1]),[]).append((int(loc[2]),locator,text))
    out={}
    for (file,_),units in by_file.items():
        matched=[]
        for ordinal,locator,text in sorted(units):
            m=ITEM_MARKER.match(text)
            if m and len(list(ITEM_MARKER.finditer(text)))==1:
                matched.append((ordinal,locator,text,m))
        numbers=[int(m.group(1)) for _,_,_,m in matched]
        if len(numbers)<2 or numbers!=list(range(1,len(numbers)+1)):continue
        for ordinal,locator,text,m in matched:
            end=len(text.rstrip())
            out[file,locator]=[{"number":int(m.group(1)),"start":m.start(),"end":end,
                "quote":text[m.start():end],"boundary":"numbered_line_or_paragraph_review_boundary"}]
    return out


def item_comparisons(request_units, index, roles, metadata):
    rows=[];unsegmented=[]
    line_candidates=line_numbered_candidates(request_units)
    for file,locator,text,mentions in request_units:
        items=numbered_items(text) or line_candidates.get((file,locator),[])
        if not items:
            unsegmented.append({'file':file,'locator':locator,'reason':'No consecutive numbered list starting at 1 detected; manual item identification required.'});continue
        for item in items:
            identifiers=list(dict.fromkeys(x['value'] for x in mentions if item['start']<=x['start']<x['end']<=item['end']))
            groups={r:[] for r in ('correspondence','production')}
            for key in identifiers:
                for o in index.get(key,[]):
                    if o['category'] in groups:groups[o['category']].append(o)
            pages={r:group_pages(occ) for r,occ in groups.items()}
            for group in pages.values():
                for p in group:p.update(metadata[p['file']])
            missing=[k for k in identifiers if not any(o['category']=='production' for o in index.get(k,[]))]
            status=('manual_item_review_no_identifier' if not identifiers else 'no_literal_production_reference' if len(missing)==len(identifiers) else 'some_literal_references_not_found' if missing else 'literal_references_found_scope_unverified')
            rows.append({'file':file,'locator':locator,**item,'identifiers':identifiers,'identifiers_without_production_reference':missing,'status':status,'correspondence_pages':pages['correspondence'],'production_pages':pages['production'],'fulfillment_status':'unassessed'})
    return rows,unsegmented

# Record identity candidates require a recognizable heading and an identifier at the
# start of a header line. A body reference is deliberately not enough.
def primary_headers(doc):
    if doc['classification']=='unresolved':return []
    # Text files are stored one line at a time, so use only the explicit document
    # title family in early line units and retain the original locator/span.
    families={'agreement':r'(?:executed\s+)?contract','invoice_or_bill':r'invoice','payment':r'payment voucher'}
    family=families.get(doc['classification'])
    if family and Path(doc['path']).suffix.lower()=='.txt':
        hits=[]
        for u in doc['units']:
            if not re.fullmatch(r'line:[1-8]',u['locator']) or u['method'] in ('error','metadata','none'):continue
            t=u['text']
            if re.search(r'(?i)\b(?:referenced in|requested by|not attached|not provided|not included|not supplied|was not)\b',t):continue
            h=re.match(r'(?i)^\s*'+family+r'\s+([A-Z][A-Z0-9]*(?:-[A-Z0-9]+)+)\b',t)
            if h:hits.append({'identifier':h[1].upper(),'locator':u['locator'],'start':0,'end':len(t),'quote':t})
        return hits if len({h['identifier'] for h in hits})==1 else []
    first=[u for u in doc['units'] if u['locator']=='page:1' and u['method'] not in ('error','metadata','none')]
    if len(first)!=1:return []
    t=first[0]['text'];out=[]
    for m in [m for m in re.finditer(r'[^\r\n]+',t) if m.group().strip()][:8]:
        h=re.match(r'\s*([A-Z][A-Z0-9]*(?:-[A-Z0-9]+)+)\s*\|',m.group())
        if h:out.append({'identifier':h.group(1),'locator':'page:1','start':m.start(),'end':m.end(),'quote':m.group()})
    # Multiple competing headers on page 1 are not an established identity.
    return out if len({x['identifier'] for x in out})==1 else []

GAP_RULES=[
    ('reported_search_failure',r'\b(?:could not be located|not (?:been )?located|unable to locate|not found)\b','Clarify the search, repositories and alternate custodians; request any later-located record.'),
    ('reported_withholding',r'\b(?:has retained|was withheld|is withheld|withholding|entire bill retained|no electronic release)\b','Request the specific disposition, stated basis and any releasable copy.'),
    ('reported_noncreation',r'\b(?:never (?:created|issued)|no\s+[^.;]{1,100}\s+was created|not created)\b','Clarify creation history and the basis for the reported noncreation.'),
    ('execution_or_component_gap',r'\b(?:signature sheet is\s+not in this export|execution\s+date:\s*not entered|signature page (?:missing|not included))\b','Request the complete instrument and any missing signature or execution evidence.'),
    ('prior_version_reference',r'\bsupersedes\s+(?:issue|edition|version)\s+[A-Za-z0-9.-]+','Request the earlier version and effective-date history if within the requested period.'),
]

def screen_items(items,verified):
    """Screen only scoped pages, using exact evidence spans. No completeness inference."""
    docs={d['path']:d for d in verified['documents'].values()}
    for item in items:
        primary=[];refs=[];leads=[];seen=set()
        def add(kind,p,u,a,b,action):
            key=(kind,p['sha256'],u['locator'],a,b)
            if key in seen:return
            seen.add(key);leads.append({'kind':kind,'file':p['file'],'locator':u['locator'],'start':a,'end':b,'quote':u['text'][a:b],'action':action})
        for p in item['production_pages']:
            d=docs[p['file']];hits=[h for h in primary_headers(d) if h['identifier'] in item['identifiers']]
            is_primary=bool(hits)
            if hits:
                for h in hits:primary.append({'file':p['file'],'classification':d['classification'],'sha256':p['sha256'],**h})
            else:refs.append({'file':p['file'],'locator':p['locator'],'classification':d['classification']})
            if not is_primary:continue
            for u in d['units']:
                t=u['text']
                for m in re.finditer(r'(?i)\b(?:printed\s+)?(?:agreement|variation|contract|document|schedule|instrument)\s+page\s+(\d+)\s+of\s+(\d+)\b',t):
                    if 1<=int(m[1])<=int(m[2]) and int(m[2])>len([x for x in d['units'] if x['locator'].startswith('page:')]):
                        add('printed_page_count_gap',p,u,m.start(),m.end(),'Compare the printed pagination against the original complete instrument and request missing pages or clarification.')
                for kind,pat,action in GAP_RULES:
                    if kind not in ('execution_or_component_gap','prior_version_reference'):continue
                    if kind=='prior_version_reference' and d['classification']!='policy':continue
                    for m in re.finditer(pat,t,re.I):add(kind,p,u,m.start(),m.end(),action)
        for p in item['correspondence_pages']:
            d=docs[p['file']];u=next(x for x in d['units'] if x['locator']==p['locator']);t=u['text']
            # A sentence must explicitly contain a requested identifier, not merely
            # occur in a document that mentions it elsewhere. Adjacent pronouns remain unresolved.
            for m in re.finditer(r'[^.!?\n]*(?:\n(?!\s*\n)[^.!?\n]*)*[.!?]?',t):
                if not m.group().strip():continue
                if not any(re.search(r'(?<![A-Za-z0-9-])'+re.escape(k)+r'(?![A-Za-z0-9-])',m.group()) for k in item['identifiers']):continue
                for kind,pat,action in GAP_RULES[:3]:
                    if re.search(pat,m.group(),re.I) and not re.search(r'\b(?:no withholding|not withheld|not retained|not missing|never withheld)\b',m.group(),re.I):add(kind,p,u,m.start(),m.end(),action)
        item['primary_record_candidates']=list({(x['file'],x['identifier']):x for x in primary}.values())
        item['reference_only_pages']=refs;item['production_gap_leads']=leads
        item['substantive_screening']='documented_gap_wording_review' if leads else 'primary_record_candidate_scope_unverified' if primary else 'other_reference_or_unmatched_review'
        item['fulfillment_status']='unassessed'
    return items



# A deliberately narrow, locale-independent date grammar. Date matches are
# observations, not proof of the scope, execution, or effective life of a record.
MONTHS={name:i for i,names in enumerate(('January Jan','February Feb','March Mar','April Apr','May','June Jun','July Jul','August Aug','September Sep Sept','October Oct','November Nov','December Dec'),1) for name in names.lower().split()}
MONTH_PATTERN='(?:'+'|'.join(sorted(MONTHS,key=len,reverse=True))+')'
DATE_CORE=r'(\d{1,2})\s+('+MONTH_PATTERN+r')'
RANGE_PATTERN=re.compile(r'(?<!\w)'+DATE_CORE+r'(?:\s+(\d{4}))?\s+(?:through|to|until)\s+'+DATE_CORE+r'\s+(\d{4})(?!\d)',re.I)
FULL_DATE=re.compile(r'(?<!\w)'+DATE_CORE+r'\s+(\d{4})(?!\d)',re.I)

def date_value(day,month,year):
    return date(int(year),MONTHS[month.lower()],int(day))

def request_window(quote,offset=0):
    matches=list(RANGE_PATTERN.finditer(quote))
    if len(matches)!=1:return {'status':'multiple_date_ranges_review' if matches else 'no_supported_date_range_detected'}
    m=matches[0];d1,m1,y1,d2,m2,y2=m.groups()
    out={'quote':m.group(),'start':offset+m.start(),'end':offset+m.end(),'first_year_inferred_from_range_end':y1 is None}
    try:
        start=date_value(d1,m1,y1 or y2);end=date_value(d2,m2,y2)
        if start>end:raise ValueError('reversed range')
    except ValueError:return {**out,'status':'invalid_or_reversed_date_range_review'}
    return {**out,'status':'date_range_candidate','from':start.isoformat(),'through':end.isoformat()}

def screen_dates(items):
    for item in items:
        window=request_window(item['quote'],item['start']);item['request_window']=window
        comparisons=[]
        for h in item['primary_record_candidates']:
            matches=list(FULL_DATE.finditer(h['quote']))
            base={k:h[k] for k in ('file','locator','identifier','classification')}
            if not matches:comparisons.append({**base,'status':'no_supported_header_date_detected'});continue
            for m in matches:
                obs={**base,'quote':m.group(),'start':h['start']+m.start(),'end':h['start']+m.end(),'header_context':h['quote']}
                try:v=date_value(*m.groups()).isoformat()
                except ValueError:comparisons.append({**obs,'status':'invalid_header_date_review'});continue
                status='request_window_unresolved'
                if window['status']=='date_range_candidate':
                    status='header_date_within_candidate_window' if window['from']<=v<=window['through'] else 'header_date_outside_candidate_window_review'
                comparisons.append({**obs,'date':v,'status':status})
        item['date_screening']=comparisons
    return items


# Dispositions are scoped observations, never a finding of request fulfillment.
DISPOSITION_LABELS={
    'reported_search_failure':'Custodian reports unsuccessful search',
    'reported_withholding':'Custodian wording indicates withholding',
    'reported_noncreation':'Custodian wording indicates noncreation',
    'execution_or_component_gap':'Possible execution or component gap',
    'printed_page_count_gap':'Possible missing printed pages',
    'prior_version_reference':'Earlier version referenced',
    'adjacent_noncreation_candidate':'Possible related noncreation statement — verify reference',
}

def adjacent_noncreation(item,verified):
    """Candidate only: an adjacent sentence explicitly says 'that bill/record'.
    Never resolve a pronoun across pages or across competing identifiers.
    """
    docs={d['path']:d for d in verified['documents'].values()}
    found=[]
    for p in item['correspondence_pages']:
        d=docs[p['file']];u=next(x for x in d['units'] if x['locator']==p['locator']);t=u['text']
        # Sentences with decimal points may be split; abstain rather than infer.
        sentences=[m for m in re.finditer(r'[^.!?]+[.!?]?',t) if m.group().strip()]
        for a,b in zip(sentences,sentences[1:]):
            ids=set(re.findall(r'(?<![A-Za-z0-9-])[A-Z][A-Z0-9]*(?:-[A-Z0-9]+)+(?![A-Za-z0-9-])',a.group()))
            if len(ids)!=1 or not ids.issubset(set(item['identifiers'])):continue
            key=next(iter(ids))
            if re.search(r'(?<![A-Za-z0-9-])[A-Z][A-Z0-9]*(?:-[A-Z0-9]+)+(?![A-Za-z0-9-])',b.group()):continue
            noun=re.search(r'\b(bill|invoice|record|agreement|variation)\s+'+re.escape(key)+r'\b',a.group(),re.I)
            if not noun or not re.search(r'\b(?:that|the same)\s+'+noun[1]+r'\b',b.group(),re.I):continue
            if not re.search(r'\b(?:no\s+[^.;]{1,100}\s+was created|never created|not created)\b',b.group(),re.I):continue
            if re.search(r'\b(?:not clear|uncertain|whether|if|may|might|alleged|disputed|denied)\b',b.group(),re.I):continue
            # Explicitly store both spans, not an invented resolved statement.
            found.append({'kind':'adjacent_noncreation_candidate','file':p['file'],'locator':u['locator'],'start':b.start(),'end':b.end(),'quote':b.group(),'context_start':a.start(),'context_end':a.end(),'context_quote':a.group(),'identifier_candidate':key,'action':'Clarify whether the adjacent noncreation statement concerns '+key+' and which specific document was reportedly not created.'})
    return found

def screen_dispositions(items,verified):
    for item in items:
        adjacent=adjacent_noncreation(item,verified)
        item['production_gap_leads'].extend(adjacent)
        groups=[]
        for ident in item['identifiers']:
            primary=[x for x in item['primary_record_candidates'] if x['identifier']==ident]
            refs=[p for p in item['production_pages'] if any(o['quote']==ident for o in p['occurrences'])]
            corr=[p for p in item['correspondence_pages'] if any(o['quote']==ident for o in p['occurrences'])]
            status='primary_record_candidate' if primary else 'other_reference_only' if refs else 'no_literal_production_reference'
            groups.append({'identifier':ident,'status':status,'primary_files':sorted(set(x['file'] for x in primary)),'production_reference_pages':len(refs),'correspondence_reference_pages':len(corr)})
        item['reference_dispositions']=groups
        item['gap_dispositions']=[{'label':DISPOSITION_LABELS.get(g['kind'],g['kind']),'kind':g['kind'],'file':g['file'],'locator':g['locator'],'start':g['start'],'end':g['end'],'quote':g['quote']} for g in item['production_gap_leads']]
        item['disposition_summary']=('documented_gap_or_context_leads_review' if item['production_gap_leads'] else 'primary_candidates_scope_unverified' if item['primary_record_candidates'] else 'reference_or_scope_unresolved')
        # An item can include unnumbered attachments, all versions, and multiple record types.
        item['fulfillment_status']='unassessed'
    return items

def integrated_checklist(items, verified, roles, enabled):
    """Run the existing fixed checklist on verified source units, never model answers.
    Item links are literal reference candidates only; ambiguous cases stay run-level.
    """
    for item in items:item['compliance_cases']=[]
    if not enabled:return {'enabled':False,'cases':[],'unlinked_cases':[]}
    chunks=[]; lookup={}; excluded=[]
    for did,d in verified['documents'].items():
        for u in d['units']:
            t=u['text']; cid='unit-'+str(len(chunks)+len(excluded)+1)
            if not t.strip() or u.get('method') in ('error','metadata','none'):
                excluded.append({'file':d['path'],'locator':u['locator'],'reason':'No usable source text'});continue
            ch={'chunk_id':cid,'document_id':str(did),'source_locator':u['locator'],'source_text':t,'source_text_sha256':hashlib.sha256(t.encode()).hexdigest(),'extraction_status':'extracted' if u.get('status')=='ok' else 'review_required'}
            chunks.append(ch);lookup[cid]=(ch,d['path'],roles[d['path']])
    # Operator-specified request text cannot be used as a custody or withholding statement.
    def run(selected):
        return checklist.assess({'chunks':selected,'assertions':[],'input_content_sha256':verified['inventory_sha256']},True)['cases']
    request_chunks=[c for c in chunks if lookup[c['chunk_id']][2]=='request']
    other_chunks=[c for c in chunks if lookup[c['chunk_id']][2]!='request']
    cases=[c for c in run(request_chunks) if c['rule']=='44:35(A)']+[c for c in run(other_chunks) if c['rule']!='44:35(A)']
    unlinked=[]
    def enrich(e):
        ch,file,category=lookup[e['chunk_id']];a,b=e['start'],e['end']
        require(type(a) is int and type(b) is int and 0<=a<b<=len(ch['source_text']) and ch['source_text'][a:b]==e['quote'] and e['source_text_sha256']==ch['source_text_sha256'],'Checklist source mismatch')
        e.update(file=file,category=category)
    for c in cases:
        for e in c['evidence']:enrich(e)
        for f in c['fields']:
            for e in f['evidence']:enrich(e)
        # Use identifiers in the trigger excerpt only, not unrelated page fields.
        ids=set(c['record_identifiers']); matches=[i for i in items if ids.intersection(i['identifiers'])] if c['rule']!='44:35(A)' else []
        c['item_link_status']='literal_reference_candidate' if len(matches)==1 else 'unlinked_or_ambiguous_run_level_review'
        if len(matches)==1:matches[0]['compliance_cases'].append(c)
        else:unlinked.append(c)
    return {'enabled':True,'jurisdiction':'Hypothetical Louisiana only','source_checked_on':'2026-12-27','historical_versions_verified':False,'rules':checklist.RULES,'cases':cases,'unlinked_cases':unlinked,'units_screened':len(chunks),'excluded_units':excluded,'linked_cases':len(cases)-len(unlinked),'certifications_validated':0,'legal_violations_found':0,'applicability_determined':0}

def integrated_followups(items, verified, roles, compliance):
    """Use only verified source text. Preserve action-specific evidence and categories.
    Existing layout adapters generate investigative leads, never findings of intent.
    """
    chunks=[]; lookup={}; locations={}; excluded=[]
    for did,d in verified['documents'].items():
        for u in d['units']:
            t=u['text'];cid='unit-'+str(len(chunks)+len(excluded)+1)
            if not t.strip() or u.get('method') in ('error','metadata','none'):
                excluded.append({'file':d['path'],'locator':u['locator'],'reason':'No usable source text'});continue
            ch={'chunk_id':cid,'document_id':str(did),'source_locator':u['locator'],'source_text':t,'source_text_sha256':hashlib.sha256(t.encode()).hexdigest(),'extraction_status':'extracted' if u.get('status')=='ok' else 'review_required'}
            require((d['path'],u['locator']) not in locations,'Duplicate source locator')
            chunks.append(ch);lookup[cid]=(ch,d['path'],roles[d['path']]);locations[d['path'],u['locator']]=ch
    fingerprint=verified['inventory_sha256']; all_input={'chunks':chunks,'assertions':[],'input_content_sha256':fingerprint}
    other={**all_input,'chunks':[ch for ch in chunks if lookup[ch['chunk_id']][2]!='request']}
    g=followups.gaps.analyze(other);p=followups.patterns.analyze(other)
    # Keep the page-level item-specific leads in the same queue. A request may contain
    # multiple record types; no automatic identity or fulfillment decision is made.
    seen=set(); item_links={}
    for i in items:
        for lead in i['production_gap_leads']:
            ch=locations[lead['file'],lead['locator']];a,b=lead['start'],lead['end']
            require(lookup[ch['chunk_id']][2]!='request' and 0<=a<b<=len(ch['source_text']) and ch['source_text'][a:b]==lead['quote'],'Item lead source mismatch')
            refs=[followups.gaps.ref(ch,a,b)]
            if 'context_quote' in lead:
                a,b=lead['context_start'],lead['context_end'];require(0<=a<b<=len(ch['source_text']) and ch['source_text'][a:b]==lead['context_quote'],'Adjacent source mismatch');refs.append(followups.gaps.ref(ch,a,b))
            ident='ITEM-'+hashlib.sha256(json.dumps([lead['kind'],refs,lead['action']],sort_keys=True).encode()).hexdigest()[:20]
            item_links.setdefault(ident,[]).append({'file':i['file'],'locator':i['locator'],'number':i['number']})
            if ident in seen:continue
            seen.add(ident);g['leads'].append({'lead_id':ident,'kind':lead['kind'],'evidence':refs,'followup':lead['action'],'qualification':'Item-scoped candidate; record identity and responsiveness require review.'})
    # Compliance opt-in is respected. Reuse the already-validated cases and remove
    # display metadata before passing them through the original strict span checks.
    cc=copy.deepcopy(compliance['cases']) if compliance['enabled'] else []
    for c in cc:
        for e in c['evidence']+[e for f in c['fields'] for e in f['evidence']]:
            e.pop('file',None);e.pop('category',None)
    h={'input_content_sha256':fingerprint,'cases':cc,'jurisdiction_context':'Hypothetical Louisiana only' if compliance['enabled'] else 'Checklist disabled','source_checked_on':compliance.get('source_checked_on'),'rules':compliance.get('rules',{})}
    result=followups.combine(all_input,g,p,h)
    def decorate(e):
        ch,file,category=lookup[e['chunk_id']]
        e.update(file=file,category=category)
    for b in result['bundles']:
        for e in b['evidence']:decorate(e)
        for l in b['leads']:
            l['request_item_candidates']=item_links.get(l['id'],[])
            for e in l['primary']+l['extra']:decorate(e)
            # Only explicit item links are shown; no identity inferred from theme.
    result['excluded_units']=excluded
    result['nonrequest_units_screened']=len(other['chunks'])
    result['scope']='Candidate follow-ups only. Priorities reflect review usefulness, not wrongdoing. Known-layout adapters can miss unfamiliar records. No absence, intent, fulfillment or legal determination; no requests sent.'
    return result

def compare_references(root,rid,hypothetical=False):
    verified=review.load_run(root,rid)
    folder=folder_for(root,rid);p=folder/'input_categories.json'
    if not p.exists():return {'scope':SCOPE,'available':False,'message':'This earlier investigation has no explicit request/response/production categories. Create a categorized upload; do not infer categories from filenames.'}
    require(p.is_file() and not p.is_symlink(),'Unsafe category manifest')
    m=json.loads(p.read_text());roles={k:v['category'] for k,v in m['files'].items()}
    require(m==role_manifest(folder,roles),'Category inventory or source bytes changed')
    raw=(folder/'inventory/evidence.json').read_bytes()
    require(hashlib.sha256(raw).hexdigest()==verified['inventory_sha256'],'Evidence inventory changed')
    docs=json.loads(raw)['components']['inventory']['documents']; index={}; req=[]; request_units=[]; metadata={}
    for d in docs:
        did=str(d['id']);path=d['path'];category=roles[path]
        if category=='request':req.append(path)
        metadata[path]={'classification':verified['documents'][did]['classification'],'sha256':d['sha256']}
        unit_text={x['locator']:x['text'] for x in verified['documents'][did]['units']}
        for u in d['units']:
            if category=='request':request_units.append((path,u['locator'],unit_text[u['locator']],[x for x in u['mentions'] if x['kind']=='identifier']))
            for x in u['mentions']:
                if x['kind']!='identifier':continue
                t=unit_text[u['locator']];a,b=x['start'],x['end']
                require(type(a) is int and type(b) is int and 0<=a<b<=len(t) and t[a:b]==x['quote'],'Identifier quotation mismatch')
                # Do not normalize different identifiers into the same key.
                index.setdefault(x['value'],[]).append({'file':path,'category':category,'locator':u['locator'],'quote':x['quote'],'start':a,'end':b})
    rows=[]
    for key,occ in sorted(index.items()):
        groups={r:[o for o in occ if o['category']==r] for r in ROLES}
        if groups['request']:
            rows.append({'identifier':key,**groups,'status':'literal_production_reference_candidate' if groups['production'] else 'no_literal_production_match_detected'})
    items,unsegmented=item_comparisons(request_units,index,roles,metadata)
    screen_items(items,verified)
    screen_dates(items)
    screen_dispositions(items,verified)
    compliance=integrated_checklist(items,verified,roles,hypothetical)
    queue=integrated_followups(items,verified,roles,compliance)
    cumulative=cumulative_info(root,rid)
    return {'cumulative':cumulative,'followup_queue':queue,'compliance':compliance,'request_items':items,'unsegmented_request_units':unsegmented,'request_item_candidates':len(items),'approved_request_items':0,'available':True,'scope':SCOPE,'input_counts':{r:sum(v==r for v in roles.values()) for r in ROLES},'request_documents':req,'request_reference_candidates':rows,'references_with_production_candidates':sum(bool(x['production']) for x in rows),'references_without_production_candidates':sum(not x['production'] for x in rows),'approved_request_matches':0,'automatic_missing_record_findings':0,'message':'Numbered request items are segmented as candidates. Header identifiers distinguish possible primary records from other references. Explicit gap wording is screened separately. Explicit named-month request windows are compared with primary header dates. Date meaning, scope, partial records, redactions and custody statements still require review. No-match is not proof of absence. The final item of each list ends at the extraction-unit boundary or a recognized synthetic footer; inspect its boundary.'}

CSS='''
:root{--slate:#334155;--accent:#647d95;--paper:#f7f8fa;--ink:#263548;--border:#d7dee7}
body{background:var(--paper)!important;color:var(--ink)!important;font:16px/1.55 Georgia,'Times New Roman',serif!important;margin:0 0 0 218px!important}
header{background:#fff!important;color:var(--ink)!important;padding:23px 28px!important;border-bottom:1px solid var(--border)}header small{color:#52657a!important}h1,h2,h3{font-family:Georgia,'Times New Roman',serif!important}h1{font-weight:normal!important;letter-spacing:-.5px}main{max-width:1280px!important;padding:0 24px!important;margin:20px auto!important}section{border-color:var(--border)!important;border-radius:8px!important}button{background:var(--slate)!important;border-color:var(--slate)!important}button.secondary,.item{background:white!important;color:var(--slate)!important}.item.selected,.route:has(input:checked){background:#edf2f7!important;border-color:var(--accent)!important}input,select,textarea,button{font-family:inherit!important}pre{font:13px/1.55 ui-monospace,monospace!important}#prorec-nav{position:fixed;left:0;top:0;bottom:0;width:218px;background:var(--slate);color:white;padding:28px 17px;overflow:auto}#prorec-nav .brand{font:30px Georgia,serif;letter-spacing:-1px;margin:0 8px}#prorec-nav small{display:block;color:#d2dce7;margin:2px 8px 25px;font:11px Arial,sans-serif;letter-spacing:1px}#prorec-nav a{display:block;color:#e6edf5;text-decoration:none;padding:11px 12px;margin:4px 0;border-radius:6px;font-size:15px}#prorec-nav a.active{background:#52677f;color:white}#prorec-nav a:hover{background:#465970}#prorec-nav footer{font:12px/1.5 Arial,sans-serif;color:#cbd5e1;margin:30px 8px}.prorec-category{padding:14px;border:1px solid var(--border);border-radius:7px;margin:12px 0;background:#fafbfd}.prorec-category label{font-weight:bold}.prorec-category small{display:block}.prorec-form{display:flex;gap:12px;flex-wrap:wrap;align-items:end}.prorec-form label{flex:1;min-width:180px}.prorec-form input,.prorec-form select{display:block;width:100%;padding:9px;border:1px solid var(--border);border-radius:5px}.prorec-table{width:100%;border-collapse:collapse;overflow-wrap:anywhere;font-size:14px}.prorec-table th,.prorec-table td{text-align:left;padding:10px;border-bottom:1px solid var(--border);vertical-align:top}.prorec-table th{background:#edf2f7}#result{overflow-wrap:anywhere}.notice{background:#f6f3ec!important}a{color:#334155} [hidden]{display:none!important}
@media(max-width:800px){body{margin:0!important}#prorec-nav{position:static;width:100%;padding:14px}#prorec-nav a{display:inline-block;padding:7px}#prorec-nav small,#prorec-nav footer{display:none}header{padding:18px!important}main{padding:0 14px!important}}
'''
CSS+=r'''
html{margin:0;max-width:100%;overflow-x:hidden}
body{margin:0!important;display:grid;grid-template-columns:218px minmax(0,1fr);grid-template-rows:auto 1fr;min-height:100vh;max-width:100%;align-items:start}
#prorec-nav{position:sticky;left:auto;top:0;bottom:auto;grid-column:1;grid-row:1/span 2;width:100%;height:100vh;min-width:0;overflow:auto;align-self:start}
header{grid-column:2;grid-row:1;min-width:0;width:100%}
main{grid-column:2;grid-row:2;min-width:0;width:100%;max-width:1280px!important;margin:16px auto!important;padding:0 clamp(12px,2vw,28px)!important}
section,main>div,#result{min-width:0;max-width:100%}
.prorec-table{table-layout:fixed;overflow-wrap:anywhere}
.prorec-item{padding:16px;margin:12px 0;background:#fff;border:1px solid var(--border);border-radius:7px}
.prorec-item blockquote{margin:8px 0;padding:10px 12px;border-left:3px solid var(--accent);background:#f7f8fa;white-space:pre-wrap;overflow-wrap:anywhere}
.prorec-item details{margin:9px 0}.prorec-item summary{cursor:pointer;color:#334155;font-weight:bold}.prorec-item small{color:#52657a;overflow-wrap:anywhere}
.prorec-item ul{padding-left:20px}.prorec-item li{margin:5px 0;overflow-wrap:anywhere}
@media(max-width:900px){body{display:block;margin:0!important}#prorec-nav{position:static;height:auto;width:100%;padding:14px}#prorec-nav a{display:inline-block;padding:7px}#prorec-nav small,#prorec-nav footer{display:none}header,main{width:100%}main{padding:0 14px!important}}
'''
NAV=[('upload','/','New investigation'),('cases','/cases','Investigations'),('reconciliation','/reconciliation','Request comparison'),('review','/review','Evidence review'),('reports','/reports','Reports')]
def themed(html,active):
    nav='<aside id="prorec-nav"><div class="brand">ProRec</div><small>RECORDS INTELLIGENCE</small>'+''.join(f'<a class="{"active" if k==active else ""}" href="{url}">{label}</a>' for k,url,label in NAV)+'<footer>V3.7.6 alpha<br>Synthetic development only<br>Local • No model calls</footer></aside>'
    html=html.replace('</style>',CSS+'</style>',1).replace('<header>',nav+'<header>',1).replace('LEXAUDIT · LOCAL DEVELOPMENT','PROREC · LOCAL DEVELOPMENT').replace('<title>LexAudit |','<title>ProRec |').replace('V3.2 alpha · offline analysis','V3.7.6 alpha · offline analysis').replace('V3.3 alpha · synthetic records','V3.7.6 alpha · synthetic records')
    return html

EXTRA='''<div id="categoryArea"><div class="prorec-category"><label for="requestFiles">01 — Public records requests</label><small>Original requests and supplemental requests. Optional for productions without a new request.</small><input id="requestFiles" type="file" multiple accept=".pdf,.docx,.xlsx,.csv,.txt,.eml"></div><div class="prorec-category"><label for="responseFiles">02 — Custodian correspondence</label><small>Responses, acknowledgments, certifications and denials.</small><input id="responseFiles" type="file" multiple accept=".pdf,.docx,.xlsx,.csv,.txt,.eml"></div></div>'''
def upload_page(token):
    h=app.HTML.replace('<div id="fileArea">',EXTRA+'<div id="fileArea">')
    h=h.replace('New mixed-format records</strong>','Categorized mixed-format records</strong>').replace("'Select synthetic mixed-format files'","'03 — Records produced (mixed formats)'")
    h=h.replace("const r=route();$('dbArea')", "const r=route();$('categoryArea').hidden=r!=='mixed';$('requestFiles').value='';$('responseFiles').value='';$('dbArea')",1)
    h=h.replace("const r=route(),fs=Array.from($('files').files);", "const r=route(),categorized=r==='mixed'?[...Array.from($('requestFiles').files,f=>[f,'request']),...Array.from($('responseFiles').files,f=>[f,'correspondence']),...Array.from($('files').files,f=>[f,'production'])]:Array.from($('files').files,f=>[f,'production']),fs=categorized.map(x=>x[0]);if(new Set(fs.map(f=>f.name.toLowerCase())).size!==fs.length){$('error').textContent='Duplicate filenames across input categories. Give each file a distinct name before upload.';return;}")
    h=h.replace("await post('/start/'+jid,{});", "if(r==='mixed')await post('/categories/'+jid,Object.fromEntries(categorized.map(([f,c])=>[f.name,c])));await post('/start/'+jid,{});",1)
    h=h.replace("$('copy').disabled=false;", "$('copy').disabled=false;if(route()==='mixed'){$('nextlinks').hidden=false;for(const a of $('nextlinks').querySelectorAll('a'))a.href=a.dataset.path+'?run='+encodeURIComponent(jid);}",1)
    h=h.replace("$('reset').onclick=()=>{", "$('reset').onclick=()=>{$('nextlinks').hidden=true;",1)
    h=h.replace('<pre id="preview">','<div id="nextlinks" hidden class="actions"><a data-path="/reconciliation">Compare request references</a><a data-path="/review">Review evidence</a><a data-path="/reports">Export reports</a><a data-path="/cases">Register investigation</a></div><pre id="preview">')
    h=h.replace('lexaudit_investigation_','prorec_investigation_')
    h=h.replace('<section><h2>1. Select investigation input','<section><p id="caseTarget" hidden></p><h2>1. Select investigation input',1)
    h=h.replace('</script></html>',"""const targetCase=new URLSearchParams(location.search).get('case');if(targetCase){$('caseTarget').hidden=false;$('caseTarget').textContent='Additional records for '+targetCase+' — after processing, register this run to the selected investigation.';}</script></html>""")
    h=h.replace("a.href=a.dataset.path+'?run='+encodeURIComponent(jid)","a.href=a.dataset.path+'?run='+encodeURIComponent(jid)+(a.dataset.path==='/cases'&&targetCase?'&case='+encodeURIComponent(targetCase):'')")
    return themed(h,'upload').replace('__TOKEN__',token)

BASE='''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>ProRec</title><style> *{box-sizing:border-box}section{background:white;border:1px solid #dbe2ea;padding:20px;margin:16px 0}button{color:white;border:1px solid #334155;border-radius:6px;padding:10px 14px;cursor:pointer}button:disabled{opacity:.5}label{display:block;margin:6px 0}select,input,textarea{max-width:100%;font:inherit}textarea{width:100%;min-height:70px}pre{white-space:pre-wrap;background:#f1f5f9;padding:12px}#error{color:#9b332b}.notice{padding:12px;border-left:4px solid #9c815b}</style><header><small>PROREC · RECORDS INTELLIGENCE</small><h1>__TITLE__</h1></header><main><p class="notice">__NOTICE__</p><section>__BODY__</section><p id="error" role="alert"></p><div id="result"></div></main><script>
const TOKEN='__TOKEN__',$=id=>document.getElementById(id),q=new URLSearchParams(location.search);function n(tag,text){const x=document.createElement(tag);x.textContent=text;return x}async function api(path,obj){const opt={headers:{'X-LexAudit-Token':TOKEN},cache:'no-store'};if(obj!==undefined){opt.method='POST';opt.headers['Content-Type']='application/json';opt.body=JSON.stringify(obj)}const r=await fetch(path,opt);const d=await r.json();if(!r.ok)throw Error(d.error||'Request failed');return d}async function action(fn){$('error').textContent='';try{await fn()}catch(e){$('error').textContent=e.message}}function table(headers,rows){const t=n('table','');t.className='prorec-table';let h=n('tr','');headers.forEach(x=>h.append(n('th',x)));t.append(h);rows.forEach(row=>{let tr=n('tr','');row.forEach(x=>tr.append(n('td',String(x??''))));t.append(tr)});return t}async function runs(){const d=await api('/api/runs');const s=$('run');s.replaceChildren();for(const x of d.runs){const o=n('option',x.id+' · '+x.documents+' documents'+(x.cumulative?' · cumulative snapshot':''));o.value=x.id;s.append(o)}if(q.has('run')&&d.runs.some(x=>x.id===q.get('run')))s.value=q.get('run');return d}function runSelect(){if(!$('run').value)throw Error('Select a completed mixed-format run first');return $('run').value}
__SCRIPT__</script></html>'''

def simple_page(token,key,title,notice,body,script):
    h=BASE.replace('__TITLE__',title).replace('__NOTICE__',notice).replace('__BODY__',body).replace('__SCRIPT__',script).replace('__TOKEN__',token)
    return themed(h,key)

RUN='<label for="run">Completed mixed-format investigation</label><select id="run"></select>'
CASE_BODY='''<h2>Saved investigations</h2><div class="prorec-form"><label>Investigation<select id="case"></select></label><button id="show">Open investigation</button></div><h2>Register a completed production</h2>'''+RUN+'''<div class="prorec-form"><label>New investigation ID<input id="newid" placeholder="DEMO-002"></label><label>Title<input id="title" placeholder="Synthetic records investigation"></label><button id="create">Create investigation</button><button id="add" class="secondary">Add run to selected investigation</button></div><h2>Track a follow-up manually</h2><div class="prorec-form"><label>Item ID<input id="item" placeholder="F-001"></label><label>Requested record or clarification<input id="desc"></label><button id="track">Track item</button></div><div class="prorec-form"><label>Status<select id="status"><option value="outstanding">Outstanding</option><option value="received_needs_review">Received — review needed</option><option value="closed_by_reviewer">Closed by reviewer</option></select></label><label>Reason for status update<input id="note"></label><button id="update" class="secondary">Update item</button></div>'''
CASE_JS='''async function listCases(){const d=await api('/api/cases');let s=$('case'),old=s.value;s.replaceChildren();for(const x of d.cases){let o=n('option',x.id+' — '+x.title);o.value=x.id;s.append(o)}if(d.cases.some(x=>x.id===old))s.value=old}function cid(){if(!$('case').value)throw Error('Select an investigation');return $('case').value}function render(d){let r=$('result');r.replaceChildren(n('h2',d.case.id+' — '+d.case.title),n('p',d.scope),table(['Metric','Count'],Object.entries(d.summary)),n('h3','Production history'),table(['Production','Run ID','Documents','New file hashes','Matching previous bytes','Possible revisions'],d.productions.map(p=>[p.production_number,p.run_id,p.documents,p.new_unique_hashes,p.documents_matching_previous_bytes,p.same_name_changed_content_candidates])),n('h3','Tracked follow-ups'),table(['ID','Description','Status','Note'],d.current_followups.map(x=>[x.item_id,x.description,x.status,x.note])))}async function show(){render(await api('/api/case/show',{case_id:cid()}))}$('show').onclick=()=>action(show);$('create').onclick=()=>action(async()=>{let d=await api('/api/case/create',{case_id:$('newid').value,title:$('title').value,run_id:runSelect()});await listCases();$('case').value=d.case.id;render(d)});$('add').onclick=()=>action(async()=>{if(!confirm('Link this completed run as a supplemental production?'))return;render(await api('/api/case/add',{case_id:cid(),run_id:runSelect()}))});$('track').onclick=()=>action(async()=>render(await api('/api/case/track',{case_id:cid(),item_id:$('item').value,description:$('desc').value})));$('update').onclick=()=>action(async()=>render(await api('/api/case/update',{case_id:cid(),item_id:$('item').value,status:$('status').value,note:$('note').value})));action(async()=>{await runs();await listCases();if($('case').value)await show()});'''
CASE_BODY += "<h2>Analyze all registered records together</h2><p>Add each new request, response or production as a categorized run, then register it to this investigation. A cumulative snapshot combines all registered runs without changing previous results.</p><div class=\"actions\"><button id=\"uploadMore\" class=\"secondary\">Upload additional records</button> <button id=\"combine\">Analyze entire investigation</button></div><p id=\"combinedStatus\" role=\"status\"></p><div id=\"combinedLinks\"></div>"
CASE_JS=CASE_JS.replace("if(d.cases.some(x=>x.id===old))s.value=old", "if(old&&d.cases.some(x=>x.id===old))s.value=old;else if(q.has('case')&&d.cases.some(x=>x.id===q.get('case')))s.value=q.get('case')")
CASE_JS=CASE_JS.replace("d.current_followups.map(x=>[x.item_id,x.description,x.status,x.note])))}", "d.current_followups.map(x=>[x.item_id,x.description,x.status,x.note])));r.append(n('h3','Cumulative analysis history'));for(const s of d.cumulative_snapshots||[]){let a=n('a',s.id+' · '+s.files+' files · '+(s.current_membership?'all currently registered runs':'earlier snapshot'));a.href='/reconciliation?run='+encodeURIComponent(s.id);let p=n('p','');p.append(a);r.append(p)}}")
CASE_JS += r"""
$('uploadMore').onclick=()=>action(async()=>{location.href='/?case='+encodeURIComponent(cid())});
$('combine').onclick=()=>action(async()=>{
  const id=cid();if(!confirm('Create a new cumulative analysis of all registered records in '+id+'?'))return;
  $('combine').disabled=true;$('combinedLinks').replaceChildren();$('combinedStatus').textContent='Verifying and copying registered sources…';
  try{const d=await api('/api/case/combine',{case_id:id});
    while(true){const st=await api('/status/'+d.id);$('combinedStatus').textContent=st.state+' — '+st.message;
      if(st.state==='failed'||st.state==='discarded')throw Error(st.message);
      if(st.state==='complete'){const a=n('a','Open combined request comparison');a.href='/reconciliation?run='+encodeURIComponent(d.id);$('combinedLinks').append(a);$('combinedStatus').textContent='Complete — '+d.snapshot_files+' source files; '+d.exact_copy_occurrences_consolidated+' repeated copies consolidated.';if(cid()===id)await show();break;}
      await new Promise(r=>setTimeout(r,1200));}
  }finally{$('combine').disabled=false;}
});
"""

CASE_BODY += '<section id="changePanel" class="prorec-item"><h2>Changes since an earlier production</h2><p>Compare two completed cumulative snapshots of the selected investigation.</p><button id="loadChanges" class="secondary">Load saved snapshots</button><div class="prorec-form"><label>Earlier snapshot<select id="changeBefore"></select></label><label>Later snapshot<select id="changeAfter"></select></label></div><button id="compareChanges">Compare changes</button><p id="changeMessage" role="status"></p><div id="changeOutput"></div></section>'
CASE_JS += r"""
const changePanel=$('changePanel');let snapshots=[];
async function loadChangeSnapshots(){const d=await api('/api/case/show',{case_id:cid()});snapshots=d.cumulative_snapshots||[];const sorted=[...snapshots].sort((a,b)=>a.registered_runs-b.registered_runs);for(const id of ['changeBefore','changeAfter']){const select=$(id);select.replaceChildren();for(const s of sorted){const option=n('option',s.registered_runs+' registered runs · '+s.files+' files · '+s.id);option.value=s.id;select.append(option)}}if(sorted.length){$('changeBefore').value=sorted[0].id;$('changeAfter').value=sorted[sorted.length-1].id}$('changeOutput').replaceChildren();$('changeMessage').textContent=sorted.length<2?'Create two cumulative snapshots with different registered productions first.':'Choose an earlier and a later snapshot of this investigation.'}
$('loadChanges').onclick=()=>action(loadChangeSnapshots);
function provenance(e){return (e.original_sources||e.sources||[]).map(s=>'Production '+s.production_number+' · '+s.file).join(' | ')}
function citeChange(parent,e){parent.append(n('small',provenance(e)+' · '+(e.locator||'')+(e.start!==undefined?' · chars '+e.start+'–'+e.end:'')));if(e.quote)parent.append(n('blockquote',e.quote))}
$('compareChanges').onclick=()=>action(async()=>{const d=await api('/api/changes',{case_id:cid(),before_id:$('changeBefore').value,after_id:$('changeAfter').value});const r=$('changeOutput');r.replaceChildren(n('h3','Changes — '+d.case_id),n('p',d.scope),table(['Metric','Earlier','Later'],Object.keys(d.before).map(k=>[k.replaceAll('_',' '),d.before[k],d.after[k]])),n('h3','New source files'),table(['Category','File','Original production'],d.added_sources.map(f=>[f.category,f.file,provenance(f)])),n('h3','Additional exact copies'),table(['Category','New occurrence','Original source history'],d.repeated_sources.map(f=>[f.category,f.new_occurrences.map(x=>'Production '+x.production_number+' · '+x.file).join(' | '),provenance(f)])),n('h3','Request-item changes'));for(const i of d.items){const box=n('section','');box.className='prorec-item';box.append(n('h4','Item '+i.request.number+' — '+i.status.replaceAll('_',' ')));citeChange(box,i.request);box.append(n('p','Primary candidates: '+(i.previous_primary_count??'New item')+' → '+i.current_primary_count+' · Fulfillment unassessed'));for(const [label,items] of [['Newly detected primary candidates',i.new_primary_candidates],['Newly detected reference pages',i.new_reference_pages],['Newly detected gap leads',i.new_gap_leads],['Earlier gap leads (not closed)',i.earlier_gap_leads],['Earlier primary candidates not redetected',i.prior_primary_not_redetected]]){const detail=n('details','');detail.append(n('summary',label+' ('+items.length+')'));for(const e of items){if(e.still_detected!==undefined)detail.append(n('p',e.still_detected?'Still detected':'Not redetected — review required'));if(e.kind)detail.append(n('strong',e.kind.replaceAll('_',' ')));citeChange(detail,e);if(e.occurrences)for(const o of e.occurrences)detail.append(n('small',o.quote+' · chars '+o.start+'–'+o.end));}box.append(detail)}r.append(box)}if(d.prior_items_not_redetected.length){r.append(n('h3','Earlier request items not redetected — review required'));for(const i of d.prior_items_not_redetected)citeChange(r,i)}if(d.unsegmented_request_units_after.length)r.append(n('h3','Unsegmented request units'),table(['File','Unit','Reason'],d.unsegmented_request_units_after.map(x=>[x.file,x.locator,x.reason])));r.append(n('p','Automatic closures: 0. No approved fulfillment. Compliance and financial changes are not independently assessed in this report.'))});

"""

COMPARE_JS=r'''function showFollowups(parent,q){const panel=n('section','');panel.className='prorec-item';panel.append(n('h2','Investigative leads and follow-up requests'),n('p',q.scope),n('p',q.counts.request_bundles+' review bundles · '+q.counts.priority_review_bundles+' priority bundles · '+q.counts.upstream_leads+' upstream leads · '+q.nonrequest_units_screened+' non-request source units screened · '+q.excluded_units.length+' unusable units'));for(const b of q.bundles){const d=n('details','');d.append(n('summary','Priority '+b.priority+' — '+b.title+' ('+b.leads.length+' leads)'));const ul=n('ul','');for(const a of b.actions)ul.append(n('li',a.text+' ['+a.lead_ids.join(', ')+']'));d.append(ul);for(const l of b.leads){const sub=n('div','');sub.append(n('strong',l.kind.replaceAll('_',' ')+' · '+l.id),n('p',l.qualification));if(l.rule)sub.append(n('small','Conditional checklist: La. R.S. '+l.rule));for(const i of l.request_item_candidates)sub.append(n('small','Request item '+i.number+' · '+i.file+' · '+i.locator));for(const e of l.primary){sub.append(n('small',e.file+' · '+e.source_locator+' · '+e.category+' · chars '+e.start+'–'+e.end),n('blockquote',e.quote))}if(l.extra.length){const extra=n('details','');extra.append(n('summary','Additional source references ('+l.extra.length+')'));for(const e of l.extra)extra.append(n('small',e.file+' · '+e.source_locator+' · chars '+e.start+'–'+e.end),n('blockquote',e.quote));sub.append(extra)}d.append(sub)}panel.append(d)}if(!q.bundles.length)panel.append(n('p','No supported leads detected. This is not a completeness assessment.'));parent.append(panel)}function showChecklist(parent,cases,meta,label){const detail=n('details','');detail.append(n('summary',label+' ('+cases.length+')'));detail.append(n('p','Hypothetical Louisiana screening only. Trigger and statutory version require review. Not identified means not found by this screening, not absent from the entire production. Field candidates are page-level, not verified answers for the requested record.'));for(const c of cases){let box=n('section','');box.className='prorec-item';let rule=meta.rules[c.rule],a=n('a','La. R.S. '+c.rule+' — '+rule.title);a.href=rule.url;a.target='_blank';a.rel='noopener noreferrer';box.append(a,n('p',c.kind.replaceAll('_',' ')),n('small',rule.trigger+' '+rule.note),n('p','Applicability unresolved — '+c.item_link_status.replaceAll('_',' ')));const quote=(e)=>{box.append(n('small',e.file+' · '+e.source_locator+' · '+e.category+' · chars '+e.start+'–'+e.end),n('blockquote',e.quote))};for(const e of c.evidence)quote(e);box.append(table(['Checklist element','Screening result'],c.fields.map(f=>[f.label,f.status.replaceAll('_',' ')])));for(const f of c.fields){if(f.evidence.length){box.append(n('small',f.label+' — supporting text candidates'));for(const e of f.evidence)quote(e)}}box.append(n('p','Follow-up: '+c.followup));detail.append(box)}if(!cases.length)detail.append(n('p','No linked checklist leads identified. This is not a finding of compliance.'));parent.append(detail)}function appendPages(parent,label,pages){const detail=n('details','');detail.append(n('summary',label+' ('+pages.length+' source pages)'));if(!pages.length){detail.append(n('p','No literal reference found in this category.'));parent.append(detail);return}const list=n('ul','');const hashes=new Map();for(const p of pages){let names=hashes.get(p.sha256)||new Set();names.add(p.file);hashes.set(p.sha256,names)}for(const p of pages){const li=n('li',p.file+' · '+p.locator+' · '+p.classification.replaceAll('_',' '));li.append(n('div','References: '+p.identifiers.join(', ')+' · '+p.occurrences.length+' occurrence(s)'));if(hashes.get(p.sha256).size>1)li.append(n('small','Exact file-byte match within these source candidates; not independent corroboration.'));list.append(li)}detail.append(list);parent.append(detail)}$('go').onclick=()=>action(async()=>{let d=await api('/api/compare/'+runSelect()+($('laChecklist').checked?'?louisiana=1':''));let r=$('result');r.replaceChildren(n('p',d.message));if(!d.available)return;if(d.cumulative){let c=d.cumulative;r.append(n('h2','Combined investigation — '+c.case_id),n('p',c.registered_runs.length+' registered runs · '+c.source_occurrences+' original file occurrences · '+c.snapshot_files+' analysis files · '+c.exact_copy_occurrences_consolidated+' repeated copies consolidated. This is a dated snapshot, not a live view of later uploads.'));const p=n('details','');p.append(n('summary','Original source and production mapping'),table(['Analysis file','Category','Original source occurrences'],c.files.map(f=>[f.file,f.category,f.sources.map(x=>'Production '+x.production_number+' · '+x.run_id+' · '+x.file).join(' | ')])));r.append(p)}r.append(table(['Input category','Documents'],Object.entries(d.input_counts)));showFollowups(r,d.followup_queue);r.append(n('h2','Numbered request item candidates — '+d.request_items.length));for(const item of d.request_items){const box=n('section','');box.className='prorec-item';box.append(n('h3','Item '+item.number+' · '+item.file+' · '+item.locator),n('blockquote',item.quote),n('p','Screening: '+item.status.replaceAll('_',' ')),n('small','Fulfillment not assessed. Scope, dates, completeness and document type require review.'));if(item.identifiers.length)box.append(n('p','Explicit identifiers: '+item.identifiers.join(', ')));if(item.identifiers_without_production_reference.length)box.append(n('p','Identifiers without literal production reference: '+item.identifiers_without_production_reference.join(', ')));if(item.boundary!=='next_numbered_item')box.append(n('small','Last item ends at '+(item.boundary==='recognized_synthetic_footer_review_boundary'?'recognized synthetic footer':'extraction-unit end')+'; verify continuation and boundary.'));const w=item.request_window;const dates=n('details','');dates.append(n('summary','Date-range screening'));dates.append(n('p',w.status.replaceAll('_',' ')));if(w.quote)dates.append(n('blockquote',w.quote));if(w.from)dates.append(n('p',w.from+' through '+w.through+(w.first_year_inferred_from_range_end?' (first year inferred from end date; verify)':'')));dates.append(n('small','Header dates only; a date inside or outside a window does not establish responsiveness, execution or effective-period coverage.'));dates.append(table(['Source','Date mention','Screening'],item.date_screening.map(x=>[x.file+' · '+x.locator,x.quote||'Not detected',x.status.replaceAll('_',' ')])));box.append(dates);box.append(n('h4','Production-status screening: '+item.disposition_summary.replaceAll('_',' ')));box.append(n('small','These are identifier-level observations, not determinations that a requested item or all its components were supplied.'));if(item.reference_dispositions.length)box.append(table(['Explicit identifier','Candidate disposition','Primary files','Production / correspondence pages'],item.reference_dispositions.map(x=>[x.identifier,x.status.replaceAll('_',' '),x.primary_files.join(', ')||'None identified',x.production_reference_pages+' / '+x.correspondence_reference_pages])));else box.append(n('p','No explicit identifier; review by document type and request wording.'));if(item.gap_dispositions.length)box.append(n('p','Gap observations (multiple may apply): '+[...new Set(item.gap_dispositions.map(x=>x.label))].join('; ')));box.append(n('h4','Substantive screening: '+item.substantive_screening.replaceAll('_',' ')));const primary=n('ul','');for(const p of item.primary_record_candidates){const li=n('li',p.file+' · '+p.locator+' · '+p.classification.replaceAll('_',' '));li.append(n('blockquote',p.quote));primary.append(li)}box.append(n('p','Primary-record candidates: '+item.primary_record_candidates.length+' (header identifier and type hint; identity unverified)'),primary,n('p','Other literal reference pages (may contain responsive records): '+item.reference_only_pages.length));for(const g of item.production_gap_leads){const lead=n('div','');lead.style.borderLeft='3px solid #9c815b';lead.style.padding='8px 12px';if(g.context_quote){lead.append(n('small','Adjacent context (possible reference to '+g.identifier_candidate+'; not confirmed)'),n('blockquote',g.context_quote),n('small','Context chars '+g.context_start+'–'+g.context_end))}lead.append(n('strong',g.kind.replaceAll('_',' ')),n('blockquote',g.quote),n('small',g.file+' · '+g.locator+' · chars '+g.start+'–'+g.end),n('p','Follow-up: '+g.action));box.append(lead)}if(!item.production_gap_leads.length)box.append(n('small','No scoped gap wording detected; this does not establish completeness.'));if(d.compliance.enabled)showChecklist(box,item.compliance_cases,d.compliance,'Louisiana documentation checklist');appendPages(box,'Custodian correspondence candidates',item.correspondence_pages);appendPages(box,'Produced record candidates',item.production_pages);r.append(box)}if(d.compliance.enabled){r.append(n('h3','Production-wide compliance review'),n('p','Checklist source units screened: '+d.compliance.units_screened+' · Excluded units: '+d.compliance.excluded_units.length+' · Linked cases: '+d.compliance.linked_cases+' · Historical versions unverified.'));showChecklist(r,d.compliance.unlinked_cases,d.compliance,'Unlinked or request-history checklist cases');if(d.compliance.excluded_units.length)r.append(table(['File','Unit','Reason'],d.compliance.excluded_units.map(x=>[x.file,x.locator,x.reason])))}if(d.unsegmented_request_units.length)r.append(n('h3','Request units requiring manual item identification'),table(['File','Unit','Reason'],d.unsegmented_request_units.map(x=>[x.file,x.locator,x.reason])));const detail=n('details','');detail.append(n('summary','All literal identifier candidates (including references outside numbered items)'));let fmt=xs=>[...new Set(xs.map(x=>x.file+' · '+x.locator))].join('\n');let t=table(['Identifier','Request source','Correspondence source','Production source','Screening status'],d.request_reference_candidates.map(x=>[x.identifier,fmt(x.request),fmt(x.correspondence),fmt(x.production),x.status.replaceAll('_',' ')]));t.style.whiteSpace='pre-wrap';detail.append(t);r.append(detail,n('p','No approved matches or automatic missing-record findings.'));});action(runs);''' 
REPORT_JS='''$('go').onclick=()=>action(async()=>{let rid=runSelect(),f=$('draft').files[0],draft=null;if(f){if(f.size>16*1024*1024)throw Error('Draft too large');draft=JSON.parse(await f.text())}$('go').disabled=true;$('result').textContent='Generating reports…';try{let r=await fetch('/api/export/'+rid,{method:'POST',headers:{'X-LexAudit-Token':TOKEN,'Content-Type':'application/json'},body:JSON.stringify({draft})});if(!r.ok){let d=await r.json();throw Error(d.error)}let blob=await r.blob(),url=URL.createObjectURL(blob),a=n('a','');a.href=url;a.download='ProRec_review_'+rid+'.zip';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);$('result').textContent='Export download requested. The original records and reports remain unchanged.'}finally{$('go').disabled=false}});action(runs);'''

def review_picker(token):return simple_page(token,'review','Evidence review','Choose a completed mixed-format run. Review notes do not approve findings.',RUN+'<p><button id="go">Open review dashboard</button></p>',"$('go').onclick=()=>action(async()=>{location.href='/review?run='+encodeURIComponent(runSelect())});action(runs);")

def handler(w):
    Parent=app.handler(w)
    class Handler(Parent):
        def dispatch(self,method):
            parsed=urlsplit(self.path);path=parsed.path;params=parse_qs(parsed.query)
            special=path in ('/','/cases','/review','/reports','/reconciliation') or path.startswith(('/api/','/categories/'))
            if not special:return super().dispatch(method)
            try:
                origin=f'http://127.0.0.1:{self.server.server_port}'
                if self.headers.get('Host')!=origin[7:] or self.headers.get('Origin',origin)!=origin or self.headers.get('Sec-Fetch-Site')=='cross-site':self.js(403,{'error':'Local origin required'});return
                if method=='GET' and path in ('/','/cases','/review','/reports','/reconciliation'):
                    if path=='/':html=upload_page(w.token)
                    elif path=='/cases':html=simple_page(w.token,'cases','Investigations','Link explicitly selected completed runs. No automatic case merges or request closures.',CASE_BODY,CASE_JS)
                    elif path=='/reconciliation':html=simple_page(w.token,'reconciliation','Request comparison',SCOPE,RUN+'<p><label><input type="checkbox" id="laChecklist"> Apply hypothetical Louisiana public records checklist</label></p><p><button id="go">Compare request items and references</button></p>',COMPARE_JS)
                    elif path=='/reports':html=simple_page(w.token,'reports','Report exports','Exports cover mixed-format review inventories, not full financial or legal reports.',RUN+'<label>Optional saved review draft (.json)<input type="file" id="draft" accept=".json"></label><p><button id="go">Download PDF, Word and Excel (.zip)</button></p>',REPORT_JS)
                    elif 'run' not in params:html=review_picker(w.token)
                    else:
                        rid=valid_id(params['run'][0]);html=themed(review.HTML,'review').replace("fetch('/data'",f"fetch('/api/review/{rid}'").replace('__TOKEN__',w.token).replace('lexaudit_review_','prorec_review_')
                    self.send_data(200,html.encode(),'text/html; charset=utf-8');return
                if not secrets.compare_digest(self.headers.get('X-LexAudit-Token',''),w.token):self.js(403,{'error':'Session token required'});return
                if method=='GET':
                    if path=='/api/runs':
                        runs=[]
                        for rid in review.find_runs(w.root):
                            p=folder_for(w.root,rid)/'run_status.json';s=json.loads(p.read_text());runs.append({'id':rid,'documents':len(s.get('files',[])),'cumulative':(p.parent/CUMULATIVE).exists()})
                        self.js(200,{'runs':runs});return
                    if path=='/api/cases':self.js(200,{'cases':cases.list_cases(w.root) if (w.root/cases.DB_NAME).exists() else []});return
                    if path.startswith('/api/review/'):self.js(200,review.load_run(w.root,valid_id(path.split('/')[-1])));return
                    if path.startswith('/api/compare/'):self.js(200,compare_references(w.root,valid_id(path.split('/')[-1]),params.get('louisiana')==['1']));return
                if method=='POST':
                    require(not self.headers.get('Transfer-Encoding'),'Chunked request unsupported')
                    length=int(self.headers.get('Content-Length','0'));require(0<=length<=17*1024**2,'Request too large');d=json.loads(self.rfile.read(length) or b'{}');require(isinstance(d,dict),'Expected object')
                    if path=='/api/changes':self.js(200,change_report(w.root,d.get('case_id'),d.get('before_id'),d.get('after_id')));return
                    if path.startswith('/categories/'):w.categorize(valid_id(path.split('/')[-1]),d);self.js(200,{'ok':True});return
                    if path.startswith('/api/case/'):
                        cid=d.get('case_id');kind=path.split('/')[-1]
                        if kind=='combine':self.js(200,stage_cumulative(w,cid));return
                        if kind in ('create','add'):require(not (folder_for(w.root,valid_id(d.get('run_id')))/CUMULATIVE).exists(),'A cumulative snapshot is not a new production; register only original upload runs')
                        if kind=='create':res=cases.create(w.root,cid,d.get('title'),valid_id(d.get('run_id')))
                        elif kind=='add':res=cases.add(w.root,cid,valid_id(d.get('run_id')))
                        elif kind=='show':res=cases.show(w.root,cid)
                        elif kind=='track':cases.track(w.root,cid,d.get('item_id'),d.get('description'));res=cases.show(w.root,cid)
                        elif kind=='update':cases.update(w.root,cid,d.get('item_id'),d.get('status'),d.get('note'));res=cases.show(w.root,cid)
                        else:raise ValueError('Unknown case operation')
                        self.js(200,case_with_snapshots(w.root,res));return
                    if path.startswith('/api/export/'):
                        rid=valid_id(path.split('/')[-1]);base=w.root/'prorec_exports_v360';require(not base.is_symlink(),'Unsafe export directory');base.mkdir(exist_ok=True)
                        out=base/(rid+'-'+secrets.token_hex(6))
                        with tempfile.TemporaryDirectory() as temp:
                            draft=None
                            if d.get('draft') is not None:draft=Path(temp)/'draft.json';draft.write_text(json.dumps(d['draft']),encoding='utf-8')
                            exports.export(w.root,rid,out,draft)
                            buf=io.BytesIO()
                            with zipfile.ZipFile(buf,'w',zipfile.ZIP_DEFLATED) as z:
                                for f in sorted(out.iterdir()):z.write(f,f.name)
                            self.send_data(200,buf.getvalue(),'application/zip');return
                self.js(404,{'error':'Unknown route'})
            except Exception as e:self.js(400,{'error':str(e)})
    return Handler

class ScreeningTests(unittest.TestCase):
    def fixture(self,body,category='production',kind='agreement',ident='AG-123'):
        p={'file':'a.pdf','locator':'page:1','sha256':'x'}
        d={'path':'a.pdf','classification':kind,'units':[{'locator':'page:1','method':'native','text':body}]}
        item={'identifiers':[ident],'production_pages':[p] if category=='production' else [],'correspondence_pages':[p] if category=='correspondence' else []}
        return screen_items([item],{'documents':{'1':d}})[0]
    def test_primary(self):
        i=self.fixture('Agreement\nAG-123 | dated 2025');self.assertEqual(len(i['primary_record_candidates']),1)
    def test_reference_only(self):
        i=self.fixture('Invoice\nINV-456 | dated 2025\nRef AG-123',kind='invoice_or_bill');self.assertEqual(len(i['primary_record_candidates']),0);self.assertEqual(len(i['reference_only_pages']),1)
    def test_printed_gap(self):
        t='Agreement\nAG-123 | dated 2025\nPrinted agreement page 1 of 2.';i=self.fixture(t);g=i['production_gap_leads'][0];self.assertEqual(g['kind'],'printed_page_count_gap');self.assertEqual(t[g['start']:g['end']],g['quote'])
    def test_version(self):
        i=self.fixture('Policy\nAG-123 | Issue 2\nThis supersedes Issue 1.',kind='policy');self.assertEqual(i['production_gap_leads'][0]['kind'],'prior_version_reference')
    def test_custody(self):
        i=self.fixture('The signature sheet for AG-123 could not be located.',category='correspondence');self.assertEqual(i['production_gap_leads'][0]['kind'],'reported_search_failure')
    def test_other_subject(self):
        i=self.fixture('AG-123 was supplied. AG-124 could not be located.',category='correspondence');self.assertFalse(i['production_gap_leads'])
    def test_negated_withholding(self):
        i=self.fixture('AG-123 was not withheld; no withholding occurred.',category='correspondence');self.assertFalse(i['production_gap_leads'])
    def test_never_approve(self):
        i=self.fixture('Agreement\nAG-123 | dated 2025');self.assertEqual(i['fulfillment_status'],'unassessed')

class DateTests(unittest.TestCase):
    def test_full_range(self):
        t='dated 1 January 2024 through 31 January 2026.';w=request_window(t,10);self.assertEqual((w['from'],w['through']),('2024-01-01','2026-01-31'));self.assertEqual(t[w['start']-10:w['end']-10],w['quote'])
    def test_shared_year(self):
        w=request_window('1 March through 30 June 2025');self.assertEqual(w['from'],'2025-03-01');self.assertTrue(w['first_year_inferred_from_range_end'])
    def test_invalid(self):self.assertEqual(request_window('31 February 2025 through 1 March 2025')['status'],'invalid_or_reversed_date_range_review')
    def test_reverse(self):self.assertEqual(request_window('1 December through 1 January 2025')['status'],'invalid_or_reversed_date_range_review')
    def test_multiple(self):self.assertEqual(request_window('1 Jan 2024 to 2 Feb 2024 and 1 Jan 2025 to 2 Feb 2025')['status'],'multiple_date_ranges_review')
    def test_unsupported(self):self.assertEqual(request_window('All records since 2025')['status'],'no_supported_date_range_detected')
    def test_observation(self):
        h={'file':'a.pdf','locator':'page:1','identifier':'PI-1','classification':'policy','start':4,'quote':'PI-1 | Effective 15 January 2023'}
        i={'quote':'1 January 2024 through 31 January 2026','start':0,'primary_record_candidates':[h],'fulfillment_status':'unassessed'};screen_dates([i]);x=i['date_screening'][0];self.assertEqual(x['status'],'header_date_outside_candidate_window_review');self.assertEqual(i['fulfillment_status'],'unassessed');self.assertEqual(h['quote'][x['start']-4:x['end']-4],x['quote'])
    def test_missing_header_date(self):
        h={'file':'a.pdf','locator':'page:1','identifier':'PI-1','classification':'policy','start':0,'quote':'PI-1 | Issue 2'};i={'quote':'1 Jan 2024 to 31 Jan 2026','start':0,'primary_record_candidates':[h]};screen_dates([i]);self.assertEqual(i['date_screening'][0]['status'],'no_supported_header_date_detected')

class Tests(unittest.TestCase):
    def setUp(self):self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.root=Path(self.temp.name);self.w=Workspace(self.root)
    def stage(self):
        j=self.w.new('mixed',True)
        for name in ('r.txt','p.txt'):
            b=b'SYNTHETIC RECORD INV-123';self.w.upload(j,name,len(b),io.BytesIO(b))
        return j
    def test_categories(self):
        j=self.stage();self.w.categorize(j,{'r.txt':'request','p.txt':'production'});m=json.loads((self.w.get(j)['folder']/'input_categories.json').read_text());self.assertEqual(m['files']['r.txt']['category'],'request')
    def test_missing_category(self):self.assertRaises(ValueError,self.w.categorize,self.stage(),{'r.txt':'request'})
    def test_bad_category(self):self.assertRaises(ValueError,self.w.categorize,self.stage(),{'r.txt':'request','p.txt':'approved'})
    def test_start_guard(self):self.assertRaises(ValueError,self.w.start,self.stage())
    def test_tamper(self):
        j=self.stage();self.w.categorize(j,{'r.txt':'request','p.txt':'production'});(self.w.get(j)['folder']/'records'/'p.txt').write_text('changed');self.assertRaises(ValueError,self.w.start,j)
    def test_brand(self):
        h=upload_page('token');self.assertIn('ProRec',h);self.assertIn('Georgia',h);self.assertIn('requestFiles',h);self.assertIn('responseFiles',h);self.assertIn('/categories/',h);self.assertNotIn('__TOKEN__',h)
    def test_http(self):
        import urllib.request,urllib.error
        s=ThreadingHTTPServer(('127.0.0.1',0),handler(self.w));t=threading.Thread(target=s.serve_forever,daemon=True);t.start()
        try:
            u=f'http://127.0.0.1:{s.server_port}'
            for path in ('/','/cases','/review','/reports','/reconciliation'):
                with urllib.request.urlopen(u+path) as r:self.assertIn(b'ProRec',r.read())
            with self.assertRaises(urllib.error.HTTPError) as e:urllib.request.urlopen(u+'/api/cases')
            self.assertEqual(e.exception.code,403)
            req=urllib.request.Request(u+'/api/cases',headers={'X-LexAudit-Token':self.w.token})
            with urllib.request.urlopen(req) as r:self.assertEqual(json.load(r),{'cases':[]})
        finally:s.shutdown();s.server_close();t.join()
    def test_numbered_items(self):
        text='Request\n1. Agreement AG-1 and\n annex.\n2. Correspondence without identifiers.\n'
        items=numbered_items(text);self.assertEqual(len(items),2);self.assertEqual(items[0]['quote'],'1. Agreement AG-1 and\n annex.');self.assertEqual(items[1]['boundary'],'end_of_extraction_unit_review_boundary')
        for x in items:self.assertEqual(text[x['start']:x['end']],x['quote'])
    def test_synthetic_footer(self):
        t="1. First\n2. Second\n\nREQ-123 / Fictional training record     Page 1";items=numbered_items(t);self.assertEqual(items[1]["quote"],"2. Second");self.assertEqual(items[1]["boundary"],"recognized_synthetic_footer_review_boundary")
    def test_nonsequential(self):
        for t in ('2. first\n3. second','1. first\n3. third','1. first','ordinary request'):self.assertEqual(numbered_items(t),[])
    def test_page_groups(self):
        a={'file':'a.pdf','locator':'page:1','quote':'X-1','start':0,'end':3};b={**a,'start':7,'end':10};g=group_pages([a,b]);self.assertEqual(len(g),1);self.assertEqual(len(g[0]['occurrences']),2)
    def test_item_candidates(self):
        text='1. AG-1\n2. All correspondence\n3. AG-2';mentions=[{'value':key,'start':text.index(key),'end':text.index(key)+len(key)} for key in ('AG-1','AG-2')];occ={'file':'p.pdf','locator':'page:1','category':'production','quote':'AG-1','start':0,'end':4};rows,u=item_comparisons([('r.pdf','page:1',text,mentions)],{'AG-1':[occ]}, {},{'p.pdf':{'classification':'agreement','sha256':'x'}});self.assertFalse(u);self.assertEqual([x['status'] for x in rows],['literal_references_found_scope_unverified','manual_item_review_no_identifier','no_literal_production_reference']);self.assertTrue(all(x['fulfillment_status']=='unassessed' for x in rows));self.assertEqual(rows[0]['production_pages'][0]['occurrences'],[occ])
    def test_layout(self):
        h=upload_page('test');self.assertIn('grid-template-columns:218px minmax(0,1fr)',h);self.assertIn('position:sticky',h);self.assertIn('@media(max-width:900px)',h)
    def test_bad_id(self):self.assertRaises(ValueError,valid_id,'../secret')
    def test_no_overwrite(self):
        j=self.stage();m={'r.txt':'request','p.txt':'production'};self.w.categorize(j,m);self.assertRaises(FileExistsError,self.w.categorize,j,m)


class DispositionTests(unittest.TestCase):
    def fixture(self,text,ident='B-123'):
        p={'file':'response.pdf','locator':'page:1','occurrences':[{'quote':ident}]}
        item={'identifiers':[ident],'primary_record_candidates':[],'production_pages':[],'correspondence_pages':[p],'production_gap_leads':[]}
        verified={'documents':{'1':{'path':'response.pdf','units':[{'locator':'page:1','text':text}]}}}
        return item,verified
    def test_adjacent(self):
        t='Finance has retained bill B-123; see register. Operations reports no final certificate was created for that bill.';i,v=self.fixture(t);screen_dispositions([i],v);g=i['production_gap_leads'][0];self.assertEqual(g['kind'],'adjacent_noncreation_candidate');self.assertEqual(t[g['start']:g['end']],g['quote']);self.assertEqual(t[g['context_start']:g['context_end']],g['context_quote']);self.assertEqual(i['fulfillment_status'],'unassessed')
    def test_competing(self):
        i,v=self.fixture('Bill B-123 and bill B-124 were retained. No certificate was created for that bill.');self.assertFalse(adjacent_noncreation(i,v))
    def test_wrong_noun(self):
        i,v=self.fixture('Bill B-123 was retained. No certificate was created for that agreement.');self.assertFalse(adjacent_noncreation(i,v))
    def test_uncertain(self):
        i,v=self.fixture('Bill B-123 was retained. It is unclear whether no certificate was created for that bill.');self.assertFalse(adjacent_noncreation(i,v))
    def test_intervening(self):
        i,v=self.fixture('Bill B-123 was retained. An unrelated matter was discussed. No certificate was created for that bill.');self.assertFalse(adjacent_noncreation(i,v))
    def test_other_explicit_identifier(self):
        i,v=self.fixture('Bill B-123 was retained. No certificate C-789 was created for that bill.');self.assertFalse(adjacent_noncreation(i,v))
    def test_reference_only(self):
        i,v=self.fixture('Nothing to add.');i['production_pages']=[{'file':'p.pdf','occurrences':[{'quote':'B-123'}]}];screen_dispositions([i],v);self.assertEqual(i['reference_dispositions'][0]['status'],'other_reference_only');self.assertEqual(i['fulfillment_status'],'unassessed')
    def test_primary_and_gap(self):
        i,v=self.fixture('Bill B-123 was retained. No certificate was created for that bill.');i['primary_record_candidates']=[{'identifier':'B-123','file':'p.pdf'}];screen_dispositions([i],v);self.assertEqual(i['reference_dispositions'][0]['status'],'primary_record_candidate');self.assertEqual(i['disposition_summary'],'documented_gap_or_context_leads_review');self.assertEqual(i['fulfillment_status'],'unassessed')
    def test_no_match(self):
        i,v=self.fixture('No relevant statement.');screen_dispositions([i],v);self.assertEqual(i['reference_dispositions'][0]['status'],'no_literal_production_reference');self.assertEqual(i['fulfillment_status'],'unassessed')

class ChecklistTests(unittest.TestCase):
    def make(self, text, category='correspondence', items=None, enabled=True):
        if items is None:items=[{'identifiers':['B-123']}]
        verified={'inventory_sha256':'fixture','documents':{'1':{'path':'sample.txt','units':[{'locator':'text:1','text':text,'method':'native','status':'ok'}]}}}
        return items,integrated_checklist(items,verified,{'sample.txt':category},enabled)
    def test_opt_in(self):
        i,r=self.make('Bill B-123 could not be located.',enabled=False);self.assertFalse(r['enabled']);self.assertEqual(i[0]['compliance_cases'],[])
    def test_failed_search(self):
        i,r=self.make('Bill B-123 could not be located.');self.assertEqual(r['linked_cases'],1);self.assertEqual(i[0]['compliance_cases'][0]['kind'],'failed_search_trigger_unresolved');self.assertEqual(r['applicability_determined'],0)
    def test_request_excluded(self):
        i,r=self.make('Bill B-123 could not be located.','request');self.assertFalse(r['cases'])
    def test_withholding(self):
        i,r=self.make('Bill B-123 withheld in full.');self.assertEqual([c['rule'] for c in r['cases']],['44:32(D)'])
    def test_noncreation(self):
        i,r=self.make('No final certificate was created for bill B-123.');self.assertFalse(r['cases'])
    def test_ambiguous(self):
        i,r=self.make('Bill B-123 could not be located.',items=[{'identifiers':['B-123']},{'identifiers':['B-123']}]);self.assertEqual(r['linked_cases'],0);self.assertEqual(len(r['unlinked_cases']),1)
    def test_certificate_unlinked(self):
        i,r=self.make('Absence certification\nRecord location: Fictional archive');self.assertEqual(r['linked_cases'],0);self.assertEqual(r['certifications_validated'],0);self.assertEqual(r['cases'][0]['evidence'][0]['file'],'sample.txt')
    def test_history(self):
        i,r=self.make('Public Records Request\nBill B-123','request');self.assertEqual([c['rule'] for c in r['unlinked_cases']],['44:35(A)'])
    def test_sources(self):
        text='Header\n\nBill B-123 could not be located.';i,r=self.make(text);e=r['cases'][0]['evidence'][0];self.assertEqual(text[e['start']:e['end']],e['quote']);self.assertEqual(e['category'],'correspondence')
    def test_empty(self):
        i,r=self.make('');self.assertEqual(len(r['excluded_units']),1);self.assertFalse(r['cases'])

class FollowupTests(unittest.TestCase):
    def fixture(self, text, category='correspondence', enabled=False):
        v={'inventory_sha256':'fixture','documents':{'1':{'path':'sample.txt','units':[{'locator':'text:1','text':text,'method':'native','status':'ok'}]}}};r={'sample.txt':category};items=[];c=integrated_checklist(items,v,r,enabled);return integrated_followups(items,v,r,c)
    def test_request_not_disposition(self):
        r=self.fixture('Bill B-123 could not be located.','request');self.assertEqual(r['counts']['upstream_leads'],0)
    def test_search(self):
        r=self.fixture('Bill B-123 could not be located.');self.assertGreater(r['counts']['upstream_leads'],0);self.assertEqual(r['counts']['checklist_cases'],0)
    def test_opt_in(self):
        r=self.fixture('Bill B-123 could not be located.',enabled=True);self.assertGreater(r['counts']['checklist_cases'],0)
    def test_provenance(self):
        t='Bill B-123 could not be located.';r=self.fixture(t);self.assertTrue(r['bundles']);self.assertTrue(all(e['file']=='sample.txt' and t[e['start']:e['end']]==e['quote'] for b in r['bundles'] for e in b['evidence']))
    def test_no_conclusions(self):
        r=self.fixture('Bill B-123 could not be located.');self.assertEqual([r['counts'][k] for k in ('confirmed_concealment_findings','legal_violations_found','completeness_certifications','requests_sent')],[0]*4)
    def test_empty_coverage(self):
        r=self.fixture('');self.assertEqual(len(r['excluded_units']),1);self.assertFalse(r['bundles'])
    def test_item_tamper(self):
        v={'inventory_sha256':'fixture','documents':{'1':{'path':'sample.txt','units':[{'locator':'text:1','text':'Actual text','method':'native','status':'ok'}]}}};i=[{'production_gap_leads':[{'file':'sample.txt','locator':'text:1','start':0,'end':6,'quote':'Forged'}]}];self.assertRaises(ValueError,integrated_followups,i,v,{'sample.txt':'production'},{'enabled':False,'cases':[]})

class CumulativeTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
    def fixture(self,rid,name,body,role):
        import sqlite3
        f=self.root/'lexaudit_runs_v320'/rid;(f/'records').mkdir(parents=True);(f/'inventory').mkdir()
        p=f/'records'/name;p.write_text(body);h=review.digest(p)
        with sqlite3.connect(f/'evidence.sqlite') as c:
            c.executescript('CREATE TABLE documents(id TEXT,path TEXT,sha256 TEXT,present INT);CREATE TABLE units(doc_id TEXT,locator TEXT,text TEXT);')
            c.execute('INSERT INTO documents VALUES(?,?,?,1)',('1',name,h));c.execute('INSERT INTO units VALUES(?,?,?)',('1','text:1',body))
        (f/'run_status.json').write_text(json.dumps({'id':rid,'mode':'mixed','state':'complete','files':[name]}))
        (f/'inventory'/'evidence.json').write_text(json.dumps({'synthetic_operator_attestation':True,'scope':'Synthetic only','summary':{'documents':1,'review_bundles':0,'priority_review_bundles':0,'unresolved_mentions':0},'components':{'inventory':{'documents':[{'id':'1','path':name,'sha256':h,'status':'complete','units':[{'locator':'text:1','method':'native','status':'ok','text_sha256':review.text_hash(body)}]}]},'classification':{'documents':[{'document_id':'1','classification_hint':'unresolved'}]}},'review_queue':[]}))
        (f/'investigation.md').write_text('Synthetic fixture report')
        (f/'input_categories.json').write_text(json.dumps(role_manifest(f,{name:role})))
        return f
    def register(self,rid,name,body,role,first=False):
        f=self.fixture(rid,name,body,role)
        if first:cases.create(self.root,'CASE-1','Synthetic case',rid)
        else:cases.add(self.root,'CASE-1',rid)
        return f
    def test_combined_sources(self):
        self.register('a'*24,'request.txt','Synthetic request','request',True)
        self.register('b'*24,'production.txt','Synthetic production','production')
        p=source_plan(self.root,'CASE-1');self.assertEqual(p['snapshot_files'],2);self.assertEqual(len(p['registered_runs']),2)
    def test_dedup(self):
        self.register('a'*24,'a.txt','Synthetic same','production',True);self.register('b'*24,'b.txt','Synthetic same','production')
        p=source_plan(self.root,'CASE-1');self.assertEqual(p['snapshot_files'],1);self.assertEqual(len(p['files'][0]['sources']),2)
    def test_roles_separate(self):
        self.register('a'*24,'a.txt','Synthetic same','request',True);self.register('b'*24,'a.txt','Synthetic same','production')
        p=source_plan(self.root,'CASE-1');self.assertEqual(p['snapshot_files'],2);self.assertEqual(len({x['file'] for x in p['files']}),2)
    def test_revision(self):
        self.register('a'*24,'a.txt','Synthetic original','production',True);self.register('b'*24,'a.txt','Synthetic revision','production')
        p=source_plan(self.root,'CASE-1');self.assertEqual(p['snapshot_files'],2);self.assertEqual(len({x['file'] for x in p['files']}),2)
    def test_uncategorized(self):
        f=self.register('a'*24,'a.txt','Synthetic original','production',True);(f/'input_categories.json').unlink();self.assertRaises(ValueError,source_plan,self.root,'CASE-1')
    def test_changed(self):
        f=self.register('a'*24,'a.txt','Synthetic original','production',True);(f/'records'/'a.txt').write_text('changed');self.assertRaises(ValueError,source_plan,self.root,'CASE-1')
    def test_derived_not_source(self):
        f=self.register('a'*24,'a.txt','Synthetic original','production',True);(f/CUMULATIVE).write_text('{}');self.assertRaises(ValueError,source_plan,self.root,'CASE-1')
    def test_stage(self):
        from unittest.mock import patch
        f=self.register('a'*24,'a.txt','Synthetic original','request',True);self.register('b'*24,'b.txt','Synthetic new','production')
        w=Workspace(self.root);before=review.digest(f/'records'/'a.txt')
        with patch.object(w,'start') as start:
            r=stage_cumulative(w,'CASE-1');start.assert_called_once_with(r['id'])
        self.assertEqual(cumulative_info(self.root,r['id'])['snapshot_files'],2);self.assertEqual(review.digest(f/'records'/'a.txt'),before);self.assertEqual(cases.show(self.root,'CASE-1')['summary']['productions'],2)

class ChangeTests(unittest.TestCase):
    def fixture(self):
        import hashlib
        def f(name,cat,seq):
            return {'file':name,'category':cat,'sha256':hashlib.sha256(name.encode()).hexdigest(),'sources':[{'run_id':str(seq),'production_number':seq,'file':name}]}
        req=f('request.pdf','request',1); old=f('ledger.pdf','production',1); new=f('bill.pdf','production',2); req2=f('later.pdf','request',2)
        a={'case_id':'TEST','registered_runs':[{'run_id':'1'}],'files':[req,old],'source_occurrences':2,'snapshot_files':2,'exact_copy_occurrences_consolidated':0}
        b=copy.deepcopy(a);b['registered_runs'].append({'run_id':'2'});b['files'] += [new,req2];b['files'][1]['sources'].append({'run_id':'2','production_number':2,'file':'copy.pdf'});b.update(source_occurrences=5,snapshot_files=4,exact_copy_occurrences_consolidated=1)
        item={'file':'request.pdf','locator':'page:1','start':0,'end':12,'quote':'1. Bill A-01','number':1,'primary_record_candidates':[],'production_pages':[],'production_gap_leads':[{'file':'ledger.pdf','locator':'page:1','start':1,'end':6,'quote':'gap!!','kind':'reported_withholding'}]}
        x={'request_items':[item],'unsegmented_request_units':[]};y=copy.deepcopy(x);y['request_items'][0]['primary_record_candidates'].append({'file':'bill.pdf','locator':'page:1','start':0,'end':4,'quote':'A-01','identifier':'A-01'});y['request_items'].append({**copy.deepcopy(item),'file':'later.pdf','production_gap_leads':[]});return a,b,x,y
    def test_membership(self):
        a,b,_,_=self.fixture();validate_snapshot_membership(a,b);validate_snapshot_membership(b,b)
    def test_cross_case(self):
        a,b,_,_=self.fixture();a['case_id']='OTHER';self.assertRaises(ValueError,validate_snapshot_membership,a,b)
    def test_mapping_tamper(self):
        a,b,_,_=self.fixture();a['files'][0]['sources'][0]['file']='wrong.pdf';self.assertRaises(ValueError,validate_snapshot_membership,a,b)
    def test_counts_tamper(self):
        a,b,_,_=self.fixture();a['source_occurrences']=9;self.assertRaises(ValueError,validate_snapshot_membership,a,b)
    def test_changes(self):
        a,b,x,y=self.fixture();d=compare_snapshot_results(a,b,x,y,'a','b');self.assertEqual(len(d['added_sources']),2);self.assertEqual(len(d['repeated_sources']),1);self.assertEqual(d['items'][0]['new_primary_candidates'][0]['original_sources'][0]['production_number'],2);self.assertEqual(d['items'][1]['status'],'new_request_item_candidate');self.assertEqual(d['automatic_closures'],0);self.assertTrue(d['items'][0]['earlier_gap_leads'][0]['still_detected'])
    def test_reverse(self):
        from unittest.mock import patch
        a,b,x,y=self.fixture()
        with patch(__name__+'.cumulative_info',side_effect=[b,a]),patch(__name__+'.source_plan',return_value=b):self.assertRaises(ValueError,change_report,Path('.'),'TEST','a'*24,'b'*24)
    def test_missing_prior_source(self):
        a,b,x,y=self.fixture();b['files'].pop(0);self.assertRaises(ValueError,compare_snapshot_results,a,b,x,y,'a','b')
    def test_not_redetected(self):
        a,b,x,y=self.fixture();y['request_items'][0]['production_gap_leads']=[];d=compare_snapshot_results(a,b,x,y,'a','b');self.assertFalse(d['items'][0]['earlier_gap_leads'][0]['still_detected']);self.assertEqual(d['approved_fulfillment'],0)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('command',choices=('serve','self-test'));p.add_argument('--no-browser',action='store_true');a=p.parse_args()
    if a.command=='self-test':return 0 if unittest.TextTestRunner(verbosity=2).run(unittest.TestSuite([unittest.defaultTestLoader.loadTestsFromTestCase(c) for c in (Tests,ScreeningTests,DateTests,DispositionTests,ChecklistTests,FollowupTests,CumulativeTests,ChangeTests)])).wasSuccessful() else 1
    missing=[n for n in ('ingest.py','investigation_report_v260.py','document_intelligence_v314.py','lexaudit_app_v320.py','lexaudit_review_v330.py','lexaudit_cases_v350.py','lexaudit_exports_v340.py') if not (ROOT/n).is_file()]
    if missing:p.error('Move this script to your existing project folder. Missing: '+', '.join(missing))
    w=Workspace();s=ThreadingHTTPServer(('127.0.0.1',0),handler(w));url=f'http://127.0.0.1:{s.server_port}'
    print('ProRec '+VERSION+' | synthetic testing only | no model calls',flush=True);print('Open in your browser: '+url,flush=True);print('Keep Terminal open. Control+C stops the server.',flush=True)
    if not a.no_browser:threading.Thread(target=webbrowser.open,args=(url,),daemon=True).start()
    try:s.serve_forever()
    except KeyboardInterrupt:print('\nServer stopped. Run files retained.')
    finally:s.server_close()
    return 0
if __name__=='__main__':raise SystemExit(main())
