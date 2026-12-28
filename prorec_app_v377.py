"""ProRec 3.7.7 alpha — visual report for verified categorized snapshots.
Reuses V3.7.6; no model calls. Synthetic testing only.
"""
import argparse, html, secrets, unittest, threading, webbrowser, json, hashlib
from collections import Counter
from pathlib import Path
from http.server import ThreadingHTTPServer
from urllib.parse import urlsplit, parse_qs
import prorec_app_v376 as base

ROOT=Path(__file__).resolve().parent
VERSION='3.7.7-alpha'
SCOPE='Synthetic development only. Screening candidates, not verified fulfillment, bank settlement, statutory compliance or concealment. Review original records before relying on this report.'

def esc(x):return html.escape(str(x),quote=True)
def label(x):return str(x).replace('_',' ')
def table(headers,rows):
    return '<div class="tablewrap"><table><thead><tr>'+''.join('<th>'+esc(x)+'</th>' for x in headers)+'</tr></thead><tbody>'+''.join('<tr>'+''.join('<td>'+x+'</td>' for x in row)+'</tr>' for row in rows)+'</tbody></table></div>'
def cells(*xs):return [esc(x) for x in xs]
def paragraph(x):return '<p>'+esc(x)+'</p>'
def section(key,title,body):return '<section id="'+key+'"><h2>'+esc(title)+'</h2>'+body+'</section>'
def bars(pairs):
    high=max([v for _,v in pairs]+[1]);return '<div class="bars">'+''.join('<div class="bar"><span>'+esc(k)+'</span><div class="track"><div style="width:'+str(round(v/high*100,3))+'%"></div></div><strong>'+str(v)+'</strong></div>' for k,v in pairs)+'</div>'

class Citations:
    def __init__(self,verified,origins):
        self.units={(d['path'],u['locator']):u['text'] for d in verified['documents'].values() for u in d['units']};self.origins=origins;self.refs={}
    def add(self,e):
        f=e['file'];loc=e.get('locator',e.get('source_locator'));a=e['start'];b=e['end'];q=e['quote'];t=self.units[f,loc]
        base.require(type(a) is int and type(b) is int and 0<=a<b<=len(t) and t[a:b]==q,'Report citation does not match extracted text')
        k=(f,loc,a,b,q)
        if k not in self.refs:self.refs[k]='C'+str(len(self.refs)+1).zfill(3)
        cid=self.refs[k];return '<a class="cite" href="#'+cid+'">['+cid+']</a>'
    def many(self,es):return ' '.join(dict.fromkeys(self.add(e) for e in es))
    def origin(self,f):
        return '; '.join('Production '+str(x['production_number'])+' · '+x['file'] for x in self.origins.get(f,[])) or 'Selected upload · '+f
    def register(self):
        return ''.join('<article class="citation" id="'+cid+'"><h3>'+cid+' · '+esc(f)+' · '+esc(loc)+'</h3>'+paragraph(self.origin(f)+' | extracted text characters '+str(a)+'–'+str(b))+'<blockquote>'+esc(q)+'</blockquote><a href="#top">Back to top</a></article>' for (f,loc,a,b,q),cid in self.refs.items())

NAV=[('overview','Executive summary'),('inventory','Document inventory'),('requests','Request-by-request reconciliation'),('gaps','Outstanding and partial records'),('patterns','Investigative discrepancies'),('duplicates','Duplicates and relevance'),('compliance','Custodian representations and compliance'),('review','Human review'),('followups','Recommended follow-up requests'),('changes','Changes since previous production'),('limits','Limitations and verification'),('citations','Source citation register')]
CSS='''*{box-sizing:border-box}html{scroll-behavior:smooth}body{margin:0;color:#263548;background:#f7f8fa;font:16px/1.55 Georgia,serif}nav{position:fixed;top:0;bottom:0;left:0;width:240px;background:#334155;color:white;padding:24px 18px;overflow:auto}nav h1{font-size:32px;margin:0}nav a{display:block;color:#f1f5f9;text-decoration:none;padding:7px 0;font-size:14px}nav a:hover{text-decoration:underline}nav small{display:block;font:11px Arial,sans-serif;margin:8px 0 18px;letter-spacing:1px}main{margin-left:240px;max-width:1500px;padding:30px 40px}section{background:white;border:1px solid #d7dee7;border-radius:8px;padding:22px;margin:20px 0;scroll-margin-top:15px}h1,h2,h3{line-height:1.2;color:inherit}h1{font-size:30px}h2{font-size:23px;margin-top:0}h3{font-size:18px;margin-bottom:8px}p{margin:8px 0 12px}a{color:#315b82}nav a:focus,a:focus{outline:2px solid #9c815b}.notice{background:#f6f1e8;border-left:4px solid #9c815b;padding:12px}.metrics{display:grid;grid-template-columns:repeat(auto-fit,minmax(120px,1fr));gap:10px;margin:15px 0}.metric{background:#eef2f6;border:1px solid #d7dee7;padding:14px;border-radius:6px}.metric strong{display:block;font-size:30px}.metric small{display:block}.bars{margin:14px 0}.bar{display:grid;grid-template-columns:minmax(110px,1fr) 2fr 40px;gap:10px;align-items:center;margin:8px 0}.track{background:#e6ebf0;height:15px;border-radius:3px;overflow:hidden}.track div{height:100%;background:#647d95}.tablewrap{overflow-x:auto}table{border-collapse:collapse;width:100%;font-size:14px;margin:12px 0}th,td{text-align:left;vertical-align:top;padding:9px;border-bottom:1px solid #d7dee7;overflow-wrap:anywhere}th{background:#eaf0f5}tr:nth-child(even) td{background:#f9fafb}blockquote{white-space:pre-wrap;overflow-wrap:anywhere;background:#f4f6f8;border-left:3px solid #647d95;margin:10px 0;padding:10px 14px}.cite{font:11px Arial,sans-serif;display:inline-block;margin:2px 1px;white-space:nowrap}.citation{border-bottom:1px solid #d7dee7;padding-bottom:14px}.citation:target{outline:3px solid #9c815b;padding:12px}details{margin:10px 0}summary{cursor:pointer;font-weight:bold}.muted{color:#52657a}code{overflow-wrap:anywhere} @media(max-width:850px){nav{position:static;width:auto}nav a{display:inline-block;margin-right:12px}main{margin:0;padding:15px}section{padding:15px}}@media print{nav{display:none}main{margin:0;padding:0}section{border:0;padding:0}tr{break-inside:avoid}}'''

def build_report(root,rid,hypothetical=False,before=None):
    verified=base.review.load_run(root,rid);d=base.compare_references(root,rid,hypothetical);base.require(d['available'],d.get('message','Categorized run required'))
    m=d['cumulative']; folder=base.folder_for(root,rid)
    if m:base.validate_snapshot_membership(m,base.source_plan(root,m['case_id']))
    manifest=json.loads((folder/'input_categories.json').read_text())['files'];origins={x['file']:x['sources'] for x in m['files']} if m else {}
    c=Citations(verified,origins);parts=[]; items=d['request_items']; q=d['followup_queue'];counts=q['counts'];comp=d['compliance'];docs=verified['documents'];
    metrics=[('Source files',len(docs)),('Request items',len(items)),('Investigative leads',counts['upstream_leads']),('Follow-up bundles',counts['request_bundles']),('Priority bundles',counts['priority_review_bundles'])]
    summary='<div class="metrics">'+''.join('<div class="metric"><strong>'+str(v)+'</strong><small>'+esc(k)+'</small></div>' for k,v in metrics)+'</div>'
    summary+='<h3>Document composition</h3>'+bars([(label(k),v) for k,v in d['input_counts'].items()])+'<h3>Follow-up priorities</h3>'+bars([('Priority 1',counts['priority_review_bundles']),('Priority 2',counts['routine_review_bundles'])])
    summary+=paragraph('All request-item fulfillment remains unassessed. Counts are screening metrics, not counts of missing records or violations. Priority reflects investigative usefulness.')
    parts.append(section('overview','1. Executive summary',summary))
    parts.append(section('inventory','2. Document inventory',table(['Source file','Operator category','Classification candidate','Extraction status','Original source history'],[cells(x['path'],manifest[x['path']]['category'],label(x['classification']),x['status'],c.origin(x['path'])) for x in docs.values()])))
    rows=[];detail=[];gaprows=[]
    for i in items:
        ref=c.add(i);tag=i['file']+' · item '+str(i['number']);primary=i['primary_record_candidates'];gaps=i['production_gap_leads'];
        rows.append([esc(tag)+' '+ref,esc(label(i['disposition_summary'])),str(len(primary)),str(len(i['production_pages'])),str(len(gaps)), 'Unassessed'])
        s='<h3>'+esc(tag)+' '+ref+'</h3><blockquote>'+esc(i['quote'])+'</blockquote>'+paragraph('Fulfillment unassessed. '+label(i['disposition_summary']))
        w=i['request_window'];s+=paragraph('Requested date window: '+(w['from']+' to '+w['through'] if w['status']=='date_range_candidate' else label(w['status'])))
        s+=table(['Primary-record candidate','Heading evidence'],[[esc(x['file']+' · '+x['locator']),esc(x['quote'])+' '+c.add(x)] for x in primary]) if primary else paragraph('No primary-record candidate detected; absence is not established.')
        if i['date_screening']:s+=table(['Source','Date screening'],[[esc(x['file']+' · '+x['locator']),esc(label(x['status']))+(' · '+esc(x.get('date',''))+' '+c.add(x) if 'quote' in x else '')] for x in i['date_screening']])
        for group,name in [('production_pages','Production references'),('correspondence_pages','Correspondence references')]:
            s+='<details><summary>'+esc(name)+' ('+str(len(i[group]))+' pages)</summary>'+table(['Source','Literal identifiers / citations'],[[esc(x['file']+' · '+x['locator']),esc(', '.join(x['identifiers']))+' '+c.many(x['occurrences'])] for x in i[group]])+'</details>'
        for g in gaps:
            refs=c.add(g)
            if 'context_quote' in g:refs+=' '+c.add({**g,'quote':g['context_quote'],'start':g['context_start'],'end':g['context_end']})
            gaprows.append([esc(tag)+' '+ref,esc(label(g['kind'])),esc(g['quote'])+' '+refs,esc(g['action'])])
        detail.append(s)
    parts.append(section('requests','3. Request-by-request reconciliation',table(['Request','Candidate disposition','Primary candidates','Production reference pages','Gap leads','Fulfillment'],rows)+''.join(detail)))
    parts.append(section('gaps','4. Outstanding and partial records',paragraph('Documented gap wording and contextual leads; no-match alone is not proof of absence.')+table(['Request','Gap candidate','Source wording','Follow-up'],gaprows)))
    patterns=[l for b in q['bundles'] for l in b['leads'] if l['layer']=='pattern'];parts.append(section('patterns','5. Investigative discrepancies',paragraph('Chronological and financial pattern screening only. Full transaction reconciliation, net settlement and financial totals are not established by this report.')+table(['Pattern candidate','Qualification','Evidence'],[[esc(label(l['kind'])),esc(l['qualification']),c.many(l['primary']+l['extra'])] for l in patterns])))
    duplicates=Counter(x['sha256'] for x in manifest.values());dups=[[esc(k),esc('; '.join(f for f,x in manifest.items() if x['sha256']==k))] for k,v in duplicates.items() if v>1]
    repeat=[]
    if m:repeat=[[esc(x['file']),esc(c.origin(x['file'])),str(len(x['sources'])-1)] for x in m['files'] if len(x['sources'])>1]
    parts.append(section('duplicates','6. Duplicates and relevance',paragraph('Byte identity does not establish transaction identity. No final nonresponsive-record determinations.')+table(['File hash','Exact copies in snapshot'],dups)+table(['Snapshot file','Original source history','Consolidated copies'],repeat)))
    ch=paragraph('Hypothetical Louisiana checklist enabled. Historical statutory versions and applicability remain unverified.') if comp['enabled'] else paragraph('Checklist not enabled for this report.')
    for x in comp['cases']:
        ch+='<h3>La. R.S. '+esc(x['rule'])+' · '+esc(label(x['kind']))+'</h3>'+paragraph(label(x['item_link_status']))+'<p>'+c.many(x['evidence'])+'</p>'+table(['Checklist element','Screening result','Source citations'],[[esc(f['label']),esc(label(f['status'])),c.many(f['evidence'])] for f in x['fields']])+paragraph(x['followup'])
    parts.append(section('compliance','7. Custodian representations and compliance',ch))
    rev=[]
    for x in verified['queue']:
        rs=[]
        for e in x['evidence']:
            z=e.get('line_context') or e.get('mention') or e.get('evidence') or e
            if 'quote' in z:rs.append(c.add({**z,'file':docs[str(e.get('document_id',x['document_ids'][0]))]['path'],'locator':e['locator']}))
        rev.append([esc(x['review_id']),esc(label(x['kind'])),esc('; '.join(docs[str(k)]['path'] for k in x['document_ids'])),esc(x['instruction']),' '.join(dict.fromkeys(rs)) or 'Source association only'])
    parts.append(section('review','8. Items requiring human review',paragraph('Review notes are not imported into this version. Source-associated unresolved classifications may have no excerpt.')+table(['Review ID','Type','Source','Review instruction','Citations'],rev)+table(['Unsegmented request source','Locator','Reason'],[cells(x['file'],x['locator'],x['reason']) for x in d['unsegmented_request_units']])))
    fo=''
    for b in q['bundles']:
        fo+='<h3>Priority '+str(b['priority'])+' · '+esc(b['title'])+'</h3>'+table(['Suggested request','Supporting citations'],[[esc(a['text']),c.many([e for l in b['leads'] if l['id'] in a['lead_ids'] for e in l['primary']+l['extra']])] for a in b['actions']])
    parts.append(section('followups','9. Recommended follow-up requests',paragraph('Review before sending. No requests are sent by ProRec.')+fo))
    changes=paragraph('No earlier cumulative snapshot selected. Changes not assessed.')
    if before:
        base.require(m is not None,'Change report requires a cumulative snapshot');delta=base.change_report(root,m['case_id'],before,rid)
        changes=table(['Metric','Earlier','Later'],[cells(label(k),v,delta['after'][k]) for k,v in delta['before'].items()])+table(['New file','Category','Original source history'],[cells(x['file'],x['category'],c.origin(x['file'])) for x in delta['added_sources']])+table(['Request item','Change candidate','New primary candidates'],[[esc(x['request']['file']+' · item '+str(x['request']['number']))+' '+c.add(x['request']),esc(label(x['status'])),c.many(x['new_primary_candidates'])] for x in delta['items']])+paragraph(delta['scope'])
    parts.append(section('changes','10. Changes since previous production',changes))
    limitations=paragraph(SCOPE)+paragraph(d['message'])+paragraph(q['scope'])+paragraph('This report does not establish document identity, bank settlement, full contract or invoice reconciliation, statutory violation or deliberate concealment. Original-source rendering and passage highlighting are not available here. Citations lead to verified extracted excerpts, which may contain OCR or extraction errors.')+paragraph('Run: '+rid+' | Evidence inventory SHA-256: '+verified['inventory_sha256'])+table(['Source','Extraction unit','Method','Status'],[cells(x['path'],u['locator'],u['method'],u['status']) for x in docs.values() for u in x['units']])
    parts.append(section('limits','11. Limitations and verification',limitations))
    parts.append(section('citations','Source citation register ('+str(len(c.refs))+')',c.register()))
    nav='<nav><h1>ProRec</h1><small>RECORDS INTELLIGENCE</small>'+''.join('<a href="#'+k+'">'+esc(t)+'</a>' for k,t in NAV)+'</nav>'
    title='Investigative review report'+(' · '+m['case_id'] if m else '')
    result='<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; base-uri \'none\'; form-action \'none\'"><title>ProRec | Investigative review report</title><style>'+CSS+'</style></head><body>'+nav+'<main id="top"><h1>'+esc(title)+'</h1><p class="notice">'+esc(SCOPE)+'</p>'+''.join(parts)+'</main></body></html>'
    return result,{'documents':len(docs),'request_items':len(items),'review_bundles':counts['request_bundles'],'citation_count':len(c.refs),'changes_included':bool(before)}

BODY=base.RUN+'''<p><label><input type="checkbox" id="visualLA"> Apply hypothetical Louisiana checklist</label></p><label>Optional earlier cumulative snapshot<select id="prior"><option value="">No change comparison</option></select></label><p><button id="visual">Generate visual investigative report</button></p><p id="visualStatus" role="status"></p><div id="visualLinks"></div><hr><h3>Existing evidence-review exports</h3><p>These Word, PDF and Excel exports contain the earlier review inventory, not the full visual report.</p><label>Optional saved review draft (.json)<input type="file" id="draft" accept=".json"></label><p><button id="go">Download evidence review exports (.zip)</button></p>'''
JS=base.REPORT_JS+'''\nlet visualURL=null;async function fillPrior(){const d=await api('/api/runs'),s=$('prior');for(const r of d.runs.filter(x=>x.cumulative)){let o=n('option',r.id+' · '+r.documents+' files');o.value=r.id;s.append(o)}}action(fillPrior);$('visual').onclick=()=>action(async()=>{const rid=runSelect();$('visual').disabled=true;$('visualStatus').textContent='Generating visual report…';$('visualLinks').replaceChildren();if(visualURL){URL.revokeObjectURL(visualURL);visualURL=null}try{const p=new URLSearchParams({louisiana:$('visualLA').checked?'1':'0',before:$('prior').value});let r=await fetch('/api/visual-report/'+rid+'?'+p,{headers:{'X-LexAudit-Token':TOKEN},cache:'no-store'});if(!r.ok){let d=await r.json();throw Error(d.error)}visualURL=URL.createObjectURL(new Blob([await r.text()],{type:'text/html'}));let a=n('a','Open visual report');a.href=visualURL;a.target='_blank';a.rel='noopener';let b=n('a','Download HTML report');b.href=visualURL;b.download='ProRec_investigation_'+rid+'.html';$('visualLinks').append(a,n('span',' · '),b);$('visualStatus').textContent='Report generated. Open or download below.'}finally{$('visual').disabled=false}});'''

def handler(w):
    Parent=base.handler(w)
    class Handler(Parent):
        def dispatch(self,method):
            p=urlsplit(self.path);path=p.path
            if path!='/reports' and not path.startswith('/api/visual-report/'):
                return super().dispatch(method)
            try:
                origin=f'http://127.0.0.1:{self.server.server_port}'
                if self.headers.get('Host')!=origin[7:] or self.headers.get('Origin',origin)!=origin or self.headers.get('Sec-Fetch-Site')=='cross-site':self.js(403,{'error':'Local origin required'});return
                if method!='GET':self.js(405,{'error':'GET required'});return
                if path=='/reports':
                    s=base.simple_page(w.token,'reports','Investigative reports','Visual reports are based on verified extracted evidence and remain provisional.',BODY,JS)
                    self.send_data(200,s.encode(),'text/html; charset=utf-8');return
                if not secrets.compare_digest(self.headers.get('X-LexAudit-Token',''),w.token):self.js(403,{'error':'Session token required'});return
                rid=base.valid_id(path.split('/')[-1]);params=parse_qs(p.query);before=params.get('before',[None])[0]
                s,_=build_report(w.root,rid,params.get('louisiana')==['1'],before)
                self.send_data(200,s.encode(),'text/html; charset=utf-8')
            except Exception as e:self.js(400,{'error':str(e)})
    return Handler

class Tests(unittest.TestCase):
    def test_citations(self):
        c=Citations({'documents':{'1':{'path':'a.pdf','units':[{'locator':'page:1','text':'<script> evidence'}]}}},{})
        e=dict(file='a.pdf',locator='page:1',start=0,end=8,quote='<script>')
        self.assertEqual(c.add(e),c.add(e));self.assertEqual(len(c.refs),1);self.assertIn('&lt;script&gt;',c.register());self.assertNotIn('<script>',c.register())
    def test_bad_span(self):
        c=Citations({'documents':{'1':{'path':'a.pdf','units':[{'locator':'page:1','text':'evidence'}]}}},{})
        with self.assertRaises(ValueError):c.add(dict(file='a.pdf',locator='page:1',start=0,end=8,quote='invented'))
    def test_empty_bars(self):self.assertIn('0%',bars([('none',0)]).replace('0.0%','0%'))
    def test_escape(self):self.assertEqual(esc('<img>'),'&lt;img&gt;')
    def test_prior_optin(self):self.assertIn('No change comparison',BODY);self.assertIn('visualLA',BODY)
    def test_nav(self):self.assertEqual(len({k for k,t in NAV}),len(NAV))
    def test_legacy(self):self.assertIn('/api/export/',JS)

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('command',choices=['serve','self-test']);p.add_argument('--no-browser',action='store_true');a=p.parse_args()
    if a.command=='self-test':
        suite=unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromTestCase(c) for c in (base.Tests,base.ScreeningTests,base.DateTests,base.DispositionTests,base.ChecklistTests,base.FollowupTests,base.CumulativeTests,base.ChangeTests,Tests));return 0 if unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful() else 1
    old=base.themed
    base.themed=lambda s,k:old(s,k).replace('V3.7.6 alpha','V3.7.7 alpha')
    w=base.Workspace(ROOT);s=ThreadingHTTPServer(('127.0.0.1',0),handler(w));url=f'http://127.0.0.1:{s.server_port}'
    print('ProRec '+VERSION+' | synthetic testing only | no model calls\nOpen in your browser: '+url+'\nKeep this Terminal open. Control+C stops the server.',flush=True)
    if not a.no_browser:threading.Thread(target=webbrowser.open,args=(url,),daemon=True).start()
    try:s.serve_forever()
    except KeyboardInterrupt:print('\nServer stopped. Run files retained.')
    finally:s.server_close()
    return 0
if __name__=='__main__':raise SystemExit(main())
