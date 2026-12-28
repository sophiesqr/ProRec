"""ProRec 3.9.3 alpha — evidence-first attorney review with one-step verified launch.
Synthetic development only; no inference, model calls or external services.
"""
import argparse, copy, hashlib, html, io, re, secrets, threading, unittest, webbrowser, json
from collections import Counter
from decimal import Decimal
from pathlib import Path
from urllib.parse import urlsplit, parse_qs
from http.server import ThreadingHTTPServer
import xml.etree.ElementTree as ET
import pymupdf as pdf
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.section import WD_ORIENT
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
import prorec_app_v377 as prev
base=prev.base
ROOT=Path(__file__).resolve().parent
VERSION='3.9.3-alpha'
MIME={'docx':'application/vnd.openxmlformats-officedocument.wordprocessingml.document','pdf':'application/pdf'}

def text(x):return ''.join(x.itertext())
def parse_report(report):
    # Only parse the generated main element, never user-uploaded HTML.
    start=report.index('<main id="top">');end=report.index('</main>',start)+7
    tree=ET.fromstring(report[start:end]);ids=[x.get('id') for x in tree.iter() if x.get('id')]
    base.require(len(ids)==len(set(ids)) and all(re.fullmatch(r'[A-Za-z][A-Za-z0-9_]*',i) for i in ids),'Invalid report anchors')
    for a in tree.iter('a'):base.require(a.get('href','').startswith('#') and a.get('href')[1:] in ids,'Invalid report link')
    base.require(len(tree.findall('section'))==len(prev.NAV),'Incomplete visual report')
    return tree

def chart_data(node):
    rows=[]
    for r in node.findall('div'):
        label=r.find('span');v=r.find('strong');base.require(label is not None and v is not None,'Invalid chart row')
        count=int(text(v));base.require(count>=0,'Negative chart value');rows.append((text(label),count))
    return rows

def weights(rows):
    # Use readable wider columns for long excerpts, while retaining narrow count columns.
    n=len(rows[0]);sizes=[]
    for j in range(n):
        values=[len(text(r[j])) for r in rows];sizes.append(max(13,min(95,max(values))))
    return [v/sum(sizes) for v in sizes]

def set_shade(cell,color):
    tcPr=cell._tc.get_or_add_tcPr();node=OxmlElement('w:shd');node.set(qn('w:fill'),color);tcPr.append(node)

def word_report(tree):
    d=Document();s=d.sections[0];s.orientation=WD_ORIENT.LANDSCAPE;s.page_width=Inches(11);s.page_height=Inches(8.5);s.left_margin=s.right_margin=Inches(.55);s.top_margin=s.bottom_margin=Inches(.55)
    s.header_distance=s.footer_distance=Inches(.25)
    for name,size in [('Normal',10),('Title',26),('Heading 1',19),('Heading 2',14),('Heading 3',11)]:
        st=d.styles[name];st.font.name='Georgia';st.font.size=Pt(size);st.font.color.rgb=RGBColor.from_string('263548');st.paragraph_format.space_after=Pt(5)
    d.styles['Normal'].paragraph_format.line_spacing=1.12
    s.header.paragraphs[0].text='PROREC  /  RECORDS INTELLIGENCE  /  SYNTHETIC DEVELOPMENT'
    f=s.footer.paragraphs[0];f.text='Preliminary records review  |  Page ';field=OxmlElement('w:fldSimple');field.set(qn('w:instr'),'PAGE');f._p.append(field)
    for p in (s.header.paragraphs[0],f):
        for r in p.runs:r.font.size=Pt(8);r.font.color.rgb=RGBColor.from_string('647D95')
    d.core_properties.title='ProRec — Preliminary rule-based review';d.core_properties.author='ProRec'
    bookmark_id=0
    def bookmark(p,name):
        nonlocal bookmark_id
        bookmark_id+=1;start=OxmlElement('w:bookmarkStart');start.set(qn('w:id'),str(bookmark_id));start.set(qn('w:name'),name);end=OxmlElement('w:bookmarkEnd');end.set(qn('w:id'),str(bookmark_id));p._p.insert(1 if p._p.pPr is not None else 0,start);p._p.append(end)
    def inline(p,x):
        if x.text:p.add_run(x.text)
        for child in x:
            if child.tag=='a':
                h=OxmlElement('w:hyperlink');h.set(qn('w:anchor'),child.get('href')[1:]);r=OxmlElement('w:r');pr=OxmlElement('w:rPr');c=OxmlElement('w:color');c.set(qn('w:val'),'315B82');pr.append(c);u=OxmlElement('w:u');u.set(qn('w:val'),'single');pr.append(u);r.append(pr);t=OxmlElement('w:t');t.text=text(child);r.append(t);h.append(r);p._p.append(h)
            else:
                inline(p,child)
                if child.tag in ('p','div'):p.add_run(' \n')
            if child.tail:p.add_run(child.tail)
    def table(rows):
        t=d.add_table(rows=0,cols=len(rows[0]));t.style='Table Grid';t.alignment=WD_TABLE_ALIGNMENT.CENTER;t.autofit=False
        w=weights(rows)
        for c,v in zip(t.columns,w):c.width=Inches(9.9*v)
        for j,row in enumerate(rows):
            r=t.add_row();
            if j==0:r._tr.get_or_add_trPr().append(OxmlElement('w:tblHeader'))
            if max(len(text(x)) for x in row)<1200:r._tr.get_or_add_trPr().append(OxmlElement('w:cantSplit'))
            for k,(c,x) in enumerate(zip(r.cells,row)):
                c.width=Inches(9.9*w[k]);c.vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.TOP;p=c.paragraphs[0];p.paragraph_format.space_after=Pt(3);p.paragraph_format.space_before=Pt(2);inline(p,x)
                for a in p.runs:a.font.size=Pt(9);a.bold=j==0
                if j==0:set_shade(c,'E2E8F0')
                elif j%2==0:set_shade(c,'F5F7FA')
        d.add_paragraph().paragraph_format.space_after=Pt(0)
    def chart(rows):
        if not rows:return
        hi=max([v for _,v in rows]+[1]);t=d.add_table(rows=0,cols=22);t.autofit=False
        ws=[3.1]+[.3]*20+[.8]
        for c,w in zip(t.columns,ws):c.width=Inches(w)
        for label,v in rows:
            r=t.add_row();filled=round(20*v/hi)
            for k,c in enumerate(r.cells):
                c.width=Inches(ws[k]);c.vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.CENTER
                p=c.paragraphs[0];p.paragraph_format.space_after=Pt(2);p.paragraph_format.space_before=Pt(2)
                if k==0:p.add_run(label)
                elif k==21:p.add_run(str(v)).bold=True
                else:set_shade(c,'647D95' if k<=filled else 'E5EAF0')
        d.add_paragraph().paragraph_format.space_after=Pt(0)
    def walk(x):
        tag=x.tag;cl=x.get('class','');anchor=x.get('id')
        if tag in ('main','section','article','details') or (tag=='div' and cl not in ('metrics','bars')):
            for idx,c in enumerate(x):
                if idx==0 and anchor and c.tag in ('h1','h2','h3'):
                    p=d.add_paragraph(style={'h1':'Title','h2':'Heading 1','h3':'Heading 2' if tag!='article' else 'Heading 3'}[c.tag]);inline(p,c);bookmark(p,anchor)
                else:walk(c)
        elif tag=='table':
            rows=[list(r) for r in x.findall('thead/tr')+x.findall('tbody/tr')];table(rows)
        elif cl=='metrics':
            rows=[]
            for r in x:rows.append((text(r.find('small')),int(text(r.find('strong')))))
            h=ET.Element('tr');v=ET.Element('tr')
            for k,n in rows:ET.SubElement(h,'th').text=k;ET.SubElement(v,'td').text=str(n)
            table([list(h),list(v)])
        elif cl=='bars':chart(chart_data(x))
        elif tag in ('h1','h2','h3','summary','p','blockquote','a'):
            p=d.add_paragraph(style={'h1':'Title','h2':'Heading 1','h3':'Heading 2','summary':'Heading 3'}.get(tag,'Normal'))
            if tag=='a':
                tmp=ET.Element('p');tmp.append(copy.deepcopy(x));inline(p,tmp)
            else:inline(p,x)
            if tag=='blockquote':p.paragraph_format.left_indent=Inches(.18)
            if cl=='notice':
                for r in p.runs:r.bold=True
            if anchor:bookmark(p,anchor)
        else:raise ValueError('Unsupported report element: '+tag)
    walk(tree);out=io.BytesIO();d.save(out);return out.getvalue()

def pdf_report(tree):
    # Draw text and table rows explicitly: Story's automatic pagination can omit
    # entire citation blocks on a long document. Every line is placed once.
    doc=pdf.open();W,H=792,612;left,right=39,753;top,bottom=36,570
    ink=(.15,.21,.28);muted=(.37,.46,.55);line=(.82,.86,.90);shade=(.89,.92,.95)
    fonts={False:pdf.Font('tiro'),True:pdf.Font('tibo')};fallback=pdf.Font('cjk');anchors={};pending_links=[];page=None;y=top
    def new_page():
        nonlocal page,y
        page=doc.new_page(width=W,height=H);y=top
        writer=pdf.TextWriter(page.rect);writer.append((left,23),'PROREC  /  RECORDS INTELLIGENCE  /  SYNTHETIC DEVELOPMENT',font=fonts[True],fontsize=8);writer.write_text(page,color=muted)
    def need(h):
        if page is None or y+h>bottom:new_page()
    def font_for(s,bold=False):
        f=fonts[bold]
        if any(not f.has_glyph(ord(c)) for c in s):f=fallback
        base.require(all(f.has_glyph(ord(c)) for c in s),'Unsupported PDF text character; use Word export')
        return f
    def measure(s,size,bold=False):return font_for(s,bold).text_length(s,fontsize=size)
    def wrap(s,width,size,bold=False):
        result=[]
        for part in s.expandtabs(4).splitlines() or ['']:
            words=part.split();cur=''
            for token in words:
                if measure(token,size,bold)>width:
                    if cur:result.append(cur);cur=''
                    piece=''
                    for char in token:
                        if piece and measure(piece+char,size,bold)>width:result.append(piece);piece=''
                        piece+=char
                    cur=piece
                elif cur and measure(cur+' '+token,size,bold)>width:result.append(cur);cur=token
                else:cur=(cur+' ' if cur else '')+token
            result.append(cur)
        return result or ['']
    def line_links(ls,node):
        # Generated report links are appended after the source wording. Resolve
        # those exact link nodes, not arbitrary citation-like text in quotations.
        result=[[] for _ in ls];i=len(ls)-1;end=len(ls[i])
        links=[(text(a),a.get('href')[1:]) for a in node.iter('a')] if node is not None else []
        for label,target in reversed(links):
            while i>=0:
                at=ls[i].rfind(label,0,end)
                if at>=0:result[i].append((at,at+len(label),target));end=at;break
                i-=1
                if i>=0:end=len(ls[i])
            base.require(i>=0,'PDF citation label did not fit in a line')
        return result
    def draw(s,x,baseline,size=10,bold=False,color=ink,links=()):
        if not s:return
        f=font_for(s,bold);writer=pdf.TextWriter(page.rect);writer.append((x,baseline),s,font=f,fontsize=size);writer.write_text(page,color=color)
        for a,b,target in links:
            pending_links.append((page.number,pdf.Rect(x+f.text_length(s[:a],fontsize=size),baseline-size,x+f.text_length(s[:b],fontsize=size),baseline+size*.22),target))
    def para(s,size=10,bold=False,indent=0,anchor=None,space=5,keep=0,node=None):
        nonlocal y
        ls=wrap(s,right-left-indent,size,bold);step=size*1.34;total=len(ls)*step+keep;need(total if total<=bottom-top else step+keep);links=line_links(ls,node)
        if anchor:anchors[anchor]=(page.number,y)
        for i,a in enumerate(ls):
            need(step);draw(a,left+indent,y+size,size,bold,links=links[i]);y+=step
        y+=space
    def table(rows):
        nonlocal y
        if not rows:return
        size=9;step=12;ww=[(right-left)*v for v in weights(rows)];xs=[left]
        for w in ww:xs.append(xs[-1]+w)
        def lines(row,bold):return [wrap(text(c),w-10,size,bold) for c,w in zip(row,ww)]
        hdr=lines(rows[0],True);hh=max(map(len,hdr))*step+8
        base.require(hh<100,'Oversized PDF table heading')
        def part(ls,start,take,bold,fill,links=None):
            nonlocal y
            h=take*step+8
            for j,l in enumerate(ls):
                page.draw_rect(pdf.Rect(xs[j],y,xs[j+1],y+h),color=line,fill=fill,width=.4)
                for k,s in enumerate(l[start:start+take]):draw(s,xs[j]+5,y+4+size+k*step,size,bold,links=links[j][start+k] if links else ())
            y+=h
        need(hh+22);part(hdr,0,max(map(len,hdr)),True,shade)
        for i,row in enumerate(rows[1:],1):
            ls=lines(row,False);links=[line_links(l,c) for l,c in zip(ls,row)];n=max(map(len,ls));offset=0
            while offset<n:
                capacity=int((bottom-y-8)//step)
                if capacity<1 or (offset==0 and n<=int((bottom-top-hh-8)//step) and n>capacity):
                    new_page();part(hdr,0,max(map(len,hdr)),True,shade);capacity=int((bottom-y-8)//step)
                take=min(n-offset,capacity);base.require(take>0,'PDF row pagination failed')
                part(ls,offset,take,False,(.97,.98,.99) if i%2==0 else None,links);offset+=take
        y+=9
    def chart(rows):
        nonlocal y
        hi=max([v for _,v in rows]+[1])
        for label,v in rows:
            ls=wrap(label,205,10);h=max(23,len(ls)*13+6);need(h)
            for k,s in enumerate(ls):draw(s,left,y+10+k*13)
            x=left+216;bar=right-x-45;page.draw_rect(pdf.Rect(x,y+3,x+bar,y+15),fill=shade,color=None)
            if v:page.draw_rect(pdf.Rect(x,y+3,x+bar*v/hi,y+15),fill=muted,color=None)
            draw(str(v),right-36,y+12,10,True);y+=h
        y+=6
    def walk(x):
        tag=x.tag;cl=x.get('class','');anchor=x.get('id')
        if tag in ('main','section','article','details') or (tag=='div' and cl not in ('metrics','bars')):
            for i,c in enumerate(x):
                if i==0 and anchor and c.tag in ('h1','h2','h3'):para(text(c),{'h1':24,'h2':17,'h3':12}[c.tag],True,anchor=anchor,keep=24,node=c)
                else:walk(c)
        elif tag=='table':table([list(r) for r in x.findall('thead/tr')+x.findall('tbody/tr')])
        elif cl=='metrics':
            h=ET.Element('tr');v=ET.Element('tr')
            for r in x:ET.SubElement(h,'th').text=text(r.find('small'));ET.SubElement(v,'td').text=text(r.find('strong'))
            table([list(h),list(v)])
        elif cl=='bars':chart(chart_data(x))
        elif tag in ('h1','h2','h3','summary','p','blockquote','a'):
            size={'h1':24,'h2':17,'h3':12,'summary':11}.get(tag,10);para(text(x),size,tag in ('h1','h2','h3','summary') or cl=='notice',indent=12 if tag=='blockquote' else 0,anchor=anchor,keep=18 if tag in ('h1','h2','h3','summary') else 0,node=x)
        else:raise ValueError('Unsupported report element: '+tag)
    try:
        walk(tree)
        expected={x.get('id') for x in tree.iter() if x.get('id')};base.require(expected==set(anchors),'Missing PDF anchor')
        for i,p in enumerate(doc,1):
            p.insert_text((left,594),f'PROREC | Synthetic development | {i} / {len(doc)}',fontsize=8,color=muted)
        base.require(len(pending_links)==len(list(tree.iter('a'))),'PDF hyperlink count mismatch')
        for pn,rect,target in pending_links:
            dst,yy=anchors[target];doc[pn].insert_link({'kind':pdf.LINK_GOTO,'from':rect,'page':dst,'to':pdf.Point(left,yy)})
        # The citation register must survive layout, including page breaks.
        alltext='\n'.join('\n'.join(l for l in p.get_text().splitlines() if l!='PROREC  /  RECORDS INTELLIGENCE  /  SYNTHETIC DEVELOPMENT' and not re.fullmatch(r'PROREC \| Synthetic development \| \d+ / \d+',l)) for p in doc)
        norm=lambda s:re.sub(r'\s+','',s)
        alltext=norm(alltext)
        for article in tree.findall('.//article'):
            base.require(norm(text(article.find('h3'))) in alltext and norm(text(article.find('blockquote'))) in alltext,'PDF citation text missing: '+article.get('id',''))
        doc.set_toc([[1,text(s[0]),anchors[s.get('id')][0]+1] for s in tree.findall('section')])
        doc.set_metadata({'title':'ProRec — Preliminary rule-based review','author':'ProRec'})
        return doc.tobytes(garbage=3,deflate=True)
    finally:doc.close()

def checked_report(root,rid,la,before,digest):
    base.require(re.fullmatch(r'[0-9a-f]{64}',digest or ''),'Generate visual report first')
    report,meta=prev.build_report(root,rid,la,before)
    base.require(secrets.compare_digest(hashlib.sha256(report.encode()).hexdigest(),digest),'Report changed; generate the visual report again')
    return parse_report(report),meta


# User-facing report wording. Internal enum values and source quotations are unchanged.
esc=prev.esc; table=prev.table; cells=prev.cells; paragraph=prev.paragraph; section=prev.section; bars=prev.bars; Citations=prev.Citations; NAV=prev.NAV; CSS=prev.CSS
SCOPE="Synthetic development only. This report describes the supplied records and questions requiring review. It does not establish complete request fulfillment, bank settlement, statutory compliance or deliberate concealment."
LABELS={
 'request':'Public records request','correspondence':'Correspondence','production':'Produced record',
 'production_response':'Custodian response','invoice_or_bill':'Invoice or bill','change_or_approval':'Contract change or approval','inspection_or_acceptance':'Inspection or acceptance record','bank_record':'Bank record','agreement':'Agreement','attachment':'Contract attachment','credit':'Credit advice','payment':'Payment record','policy':'Policy or procurement instruction','disclosure_log':'Disclosure register','unresolved':'Document type not established',
 'documented_gap_or_context_leads_review':'Documentation gaps require review','primary_candidates_scope_unverified':'Related records identified; coverage not verified','primary_record_candidate':'Possible copy of requested record','no_literal_production_reference':'No matching reference found in produced records',
 'prior_version_reference':'Earlier version referenced','printed_page_count_gap':'Possible missing page','execution_or_component_gap':'Execution or attachment documentation incomplete','reported_search_failure':'Custodian reports unsuccessful search','reported_withholding':'Previously or currently reported withheld','adjacent_noncreation_candidate':'Possible related statement that a record was not created',
 'release_after_documented_hold_request':'Payment release after hold request','work_before_recorded_authorization':'Work before recorded authorization','closure_with_reported_unresolved_items':'Request closed with unresolved records','whole_withholding_with_review_gap':'Whole-record withholding and incomplete explanation','acceptance_search_and_noncreation_statements':'Acceptance records require clarification',
 'unresolved_context':'Meaning of extracted information requires review','unresolved_classification':'Document type requires review','possible_vendor_reference_collision':'Same reference used for different vendors','payment_bank_shared_identifier':'Payment and bank records share a reference','byte_duplicate_group':'Identical file copies',
 'existing_item_new_screening_evidence':'New evidence for an existing request','new_request_item_candidate':'Additional request item','existing_item_no_new_screening_evidence':'No new evidence detected','date_range_candidate':'Requested date range',
 'failed_search_trigger_unresolved':'Search unsuccessful; certification requirement not established','not_identified_in_screened_excerpt':'Not found in the reviewed excerpt','search_status_only_reason_for_absence_unresolved':'Search described; reason for absence not established','candidate_text_identified':'Relevant wording found; verify meaning',
 'reference_or_scope_unresolved':'Related records or coverage remain unclear','literal_references_found_scope_unverified':'Matching references found; scope not verified','literal_reference_candidate':'Matching record reference','unlinked_or_ambiguous':'Not linked to a specific request','applicant_inquiries_and_answers_require_review':'Review applicant inquiries and answers','manual_timing_review_required':'Review timing','response_history_review_required':'Review response history'}
def label(x):
    x=str(x);return LABELS.get(x,plain(x.replace('_',' ')))
def plain(x):
    # Only call on generated explanations, never evidence quotes, names or identifiers.
    return str(x).replace('candidate lead','issue requiring review').replace('source candidates','possible sources').replace('screening candidates','preliminary observations').replace('candidate relationship','possible relationship').replace('conditional_or_future','conditional or not yet executed').replace('scope_unverified','coverage not verified').replace('candidates','possible matches').replace('candidate','possible match').replace('upstream leads','issues identified').replace('review bundles','groups of related issues').replace('leads','issues').replace('unassessed','not yet determined')
def cited(c, wording, es):return '<p>'+esc(wording)+' '+c.many(es)+'</p>'
def source_blocks(doc):
    """Whole extracted paragraphs, not generated facts. Keep table headings and rows together."""
    result=[]
    for u in doc['units']:
        t=u['text']
        for m in re.finditer(r'[^\n]+(?:\n(?![ \t]*\n)[^\n]+)*',t):
            q=m.group();v=' '.join(q.split())
            if not v:continue
            # A label may share a paragraph with useful text. Split that paragraph into exact lines.
            marker=r'synthetic record|fictional training record|synthetic development'
            spans=[(m.start()+z.start(),m.start()+z.end(),z.group()) for z in re.finditer(r'[^\n]+',q)] if re.search(marker,v,re.I) else [(m.start(),m.end(),q)]
            for a,b,z in spans:
                if re.search(marker,z,re.I) or re.match(r'^\s*/s/',z) or not z.strip():continue
                result.append(dict(file=doc['path'],locator=u['locator'],start=a,end=b,quote=z))
    return result

def header_evidence(doc):
    blocks=source_blocks(doc);title=None;header=None
    for i,e in enumerate(blocks[:5]):
        if re.search(r'\b[A-Z]{1,8}-[A-Z0-9]+\b',e['quote']) and ('|' in e['quote'] or re.search(r'\b\d{4}\b',e['quote'])):
            header=e
            if i:title=blocks[i-1]
            break
    return title or next((e for e in blocks if '/' not in e['quote']),blocks[0] if blocks else None),header,blocks

def selected_source_evidence(doc,limit=3):
    title,header,blocks=header_evidence(doc)
    relevant=re.compile(r'\$|\b(?:executed|signed|withheld|retained|released|settled|returned|not located|not entered|not created|not issued|not prepared|supersedes|effective|approved|authorization|acceptance|inspection|redact|closure|closed|exception|attachment|contract|request|copies|copy|credit|amount|payment|invoice|bill)\b',re.I)
    scored=[]
    for i,e in enumerate(blocks):
        if e in (title,header):continue
        q=e['quote'];hits=len(relevant.findall(q));
        if hits:scored.append((min(hits,12),i,e))
    # Retain original order, never cut a selected paragraph in the middle.
    chosen=sorted(sorted(scored,key=lambda x:(-x[0],x[1]))[:limit],key=lambda x:x[1])
    return title,header,[e for _,_,e in chosen] or [e for e in blocks if e not in (title,header)][:1]

def assessment(i):
    """Conservative item-level assessment; dispositions are historical statements, not current facts."""
    kinds={g['kind'] for g in i['production_gap_leads']}
    primary=bool(i['primary_record_candidates'])
    if primary and kinds & {'printed_page_count_gap','execution_or_component_gap'}:
        return 'Apparently partial — execution or page documentation requires review'
    if 'reported_withholding' in kinds:
        return 'Withholding reported — current disposition requires review'
    if 'reported_noncreation' in kinds:
        return 'Noncreation reported — scope and current disposition require review'
    if 'reported_search_failure' in kinds:
        return 'Unsuccessful search reported — existence remains unresolved'
    if primary and 'prior_version_reference' in kinds:
        return 'Related policy supplied — earlier version coverage unresolved'
    if not i['production_pages']:
        return 'No responsive record identified by reference screening; review scope'
    if not primary:
        return 'Related references found; requested document not identified'
    return 'Related records supplied; complete fulfillment not verified'

def readable_status(i):return assessment(i)

GAP_EXPLANATIONS={
 'printed_page_count_gap':'Printed pagination suggests the supplied copy may omit pages. Compare the original instrument before treating it as complete.',
 'execution_or_component_gap':'The record expressly indicates missing execution information. An approval or unsigned copy does not establish execution.',
 'prior_version_reference':'The policy refers to an earlier version. The supplied version alone cannot establish policy coverage throughout the requested period.',
 'reported_search_failure':'The custodian describes an unsuccessful search. This is not a representation that the record never existed.',
 'reported_withholding':'The custodian describes withholding. A later production may change that disposition; review the complete history and stated basis.',
 'reported_noncreation':'The custodian describes noncreation. Verify the exact record and whether later correspondence changes that representation.',
 'adjacent_noncreation_candidate':'Nearby wording may describe noncreation of a related record. Confirm the reference before attributing the statement to the requested record.'}

def request_overview(i,c):
    primary=i['primary_record_candidates'];gaps=i['production_gap_leads'];missing=i['identifiers_without_production_reference'];tag=i['file']+' — item '+str(i['number'])
    requested=' '.join(re.split(r'\n\s*/s/',i['quote'],maxsplit=1)[0].split());requested=re.sub(r'^\d+[.)]\s*','',requested);out='<p><strong>'+esc(tag)+': </strong>'+esc(requested)+' '+c.add(i)+' '+esc(readable_status(i))+'.'
    if primary:
        # A header match may relate to a requested record without supplying it (e.g. a voucher vs an exception approval).
        out+=' Related records include '+ '; '.join(esc(x['quote'].strip())+' ('+esc(x['file']+' · '+x['locator'])+' '+c.add(x)+')' for x in primary)+'.'
    elif i['production_pages']:
        out+=' Other produced records mention the requested identifiers. '+c.many([e for p in i['production_pages'] for e in p['occurrences']])+'.'
    else:out+=' No matching reference was detected in the supplied production.'
    if missing:out+=' No production reference was identified for '+esc(', '.join(missing))+'.'
    out+='</p>'
    for g in gaps:
        es=[g]
        if 'context_quote' in g:es.append({**g,'quote':g['context_quote'],'start':g['context_start'],'end':g['context_end']})
        out+=cited(c,label(g['kind'])+': “'+ ' '.join(g['quote'].split())+'” ('+g['file']+' · '+g['locator']+').',es)
    return out

def source_summary(doc,c,category,items,selected):
    """Conservative structured summary, not a substitute for semantic AI review."""
    blocks=source_blocks(doc)
    def first(pattern):
        for e in blocks:
            m=re.search(pattern,e["quote"],re.I)
            if m:return m,e
        return None
    phrases=[];refs=[]
    def add(text,e):
        phrases.append(text);refs.append(e)
    if category=="request":
        own=[i for i in items if i["file"]==doc["path"]]
        if own:
            requested=[re.sub(r"^\s*\d+[.)]\s*(?:provide|supply|produce|furnish|give me)\s+","",i["quote"],flags=re.I).rstrip(".") for i in own]
            return esc(f"Requests {len(own)} numbered record groups: "+"; ".join(requested)+".")+ " "+c.many(own)
    if doc["classification"]=="agreement":
        h=first(r"^\s*(executed\s+)?contract\s+([A-Z][A-Z0-9]*(?:-[A-Z0-9]+)+)(?:,\s*(?:fictional\s+)?vendor\s+([^.;]+))?")
        if h:
            m,e=h;add("Contract "+m[2]+(" identifies "+m[3].strip()+" as vendor" if m[3] else "")+(" and is labeled executed" if m[1] else ""),e)
        for pat,label_name in [(r"authorized contract amount\s*:\s*(\$[\d,.]+)","States an authorized amount of "),(r"effective\s+(?:date\s*:\s*)?([A-Za-z]+\s+\d{1,2},\s+\d{4})","States an effective date of ")]:
            h=first(pat)
            if h:add(label_name+h[0][1],h[1])
    elif doc["classification"]=="invoice_or_bill":
        h=first(r"^\s*invoice\s+([A-Z][A-Z0-9]*(?:-[A-Z0-9]+)+)(?:,\s*dated\s+([A-Za-z]+\s+\d{1,2},\s+\d{4}))?")
        if h:
            m,e=h;add("Invoice "+m[1]+(" dated "+m[2] if m[2] else ""),e)
        h=first(r"references?\s+(?:executed\s+)?contract\s+([A-Z][A-Z0-9]*(?:-[A-Z0-9]+)+)")
        if h:add("Links the invoice to contract "+h[0][1],h[1])
        h=first(r"invoice amount\s*:\s*(\$[\d,.]+)")
        if h:add("States an invoiced amount of "+h[0][1],h[1])
        h=first(r"is not a receipt or proof of payment")
        if h:add("Expressly states that the invoice does not establish payment",h[1])
    elif category=="correspondence":
        h=first(r"response dated\s+([A-Za-z]+\s+\d{1,2},\s+\d{4})\s*:\s*attached are\s+([^.;]+)")
        if h:add("The "+h[0][1]+" response reports supplying "+h[0][2],h[1])
        h=first(r"payment voucher\s+([A-Z][A-Z0-9]*(?:-[A-Z0-9]+)+)\s+is referenced in (?:the )?accounting system")
        if h:add("Identifies an accounting-system reference to voucher "+h[0][1],h[1])
        h=first(r"no voucher or proof of payment is attached")
        if h:add("Reports that neither the voucher nor proof of payment was attached",h[1])
    if phrases:return esc(". ".join(phrases)+".")+" "+c.many(refs)
    # An unfamiliar layout cannot be honestly summarized by simple lexical rules.
    # Preserve the most important exact excerpt as evidence, and label the limitation.
    if selected:
        return esc("Preliminary screening could not establish a substantive summary. Review the AI draft. Relevant source wording: ")+("; ".join("“"+esc(" ".join(e["quote"].split()))+"” "+c.add(e) for e in selected[:2]))
    return esc("No usable source text was identified; review the original record.")


def source_description(doc,c,category,items):
    title,header,selected=selected_source_evidence(doc)
    links=[i['file']+' item '+str(i['number']) for i in items if any(x['file']==doc['path'] for x in i['production_pages']+i['correspondence_pages']) or i['file']==doc['path']]
    title_cell=esc(' '.join(title['quote'].split()) if title else doc['path'])+(' '+c.add(title) if title else '')
    # Show short, exact passages and retain enough context for table rows, negation and reported statements.
    summary=source_summary(doc,c,category,items,([header] if header else [])+selected)
    notes='Related to '+', '.join(links) if links else 'No direct request reference identified; relevance requires review.'
    related=[g for i in items for g in i['production_gap_leads'] if g['file']==doc['path']]
    if related:notes+=' Issues: '+ '; '.join(dict.fromkeys(label(g['kind']) for g in related))+'.'
    return [esc(doc['path']),title_cell,esc(label(doc['classification'])),summary,esc(notes)+' '+c.many(related),esc(c.origin(doc['path']))]

def explicit_contract_invoice_variances(docs,manifest):
    """Narrow labeled amount comparison; no payment, amendment, or legal inference."""
    contract_header=re.compile(r"(?im)^\s*(?:executed\s+)?contract\s+([A-Z][A-Z0-9]*(?:-[A-Z0-9]+)+)\b")
    invoice_header=re.compile(r"(?im)^\s*invoice\s+([A-Z][A-Z0-9]*(?:-[A-Z0-9]+)+)\b")
    reference=re.compile(r"(?i)\breferences?\s+(?:executed\s+)?contract\s+([A-Z][A-Z0-9]*(?:-[A-Z0-9]+)+)\b")
    amount_patterns={
        "contract":re.compile(r"(?im)^\s*authorized contract amount\s*:\s*\$((?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d{2})?)(?=$|\s|[;,)]|\.(?!\d))"),
        "invoice":re.compile(r"(?im)^\s*invoice amount\s*:\s*\$((?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d{2})?)(?=$|\s|[;,)]|\.(?!\d))")}
    contracts={};invoices=[]
    def evidence(doc,u,m):
        return {"file":doc["path"],"locator":u["locator"],"start":m.start(),"end":m.end(),"quote":m.group()}
    for doc in docs.values():
        if manifest[doc["path"]]["category"]!="production":continue
        first=[u for u in doc["units"] if u["locator"]=="page:1" or re.fullmatch(r"line:[1-8]",u["locator"])]
        if not first:continue
        def hits(pattern,units):
            return [(m,evidence(doc,u,m)) for u in units if u.get("method") not in ("error","metadata","none") for m in pattern.finditer(u["text"])]
        ch=hits(contract_header,first);ih=hits(invoice_header,first)
        if bool(ch)==bool(ih):continue
        kind="contract" if ch else "invoice"
        heads=ch or ih
        amounts=hits(amount_patterns[kind],doc["units"])
        if len(heads)!=1 or len(amounts)!=1:continue
        identity=heads[0][0][1].upper()
        amount=Decimal(amounts[0][0][1].replace(",",""))
        row={"document":doc["path"],"id":identity,"amount":amount,"refs":[heads[0][1],amounts[0][1]]}
        if kind=="contract":contracts.setdefault(identity,[]).append(row)
        else:
            related=hits(reference,doc["units"])
            if len({m[1].upper() for m,_ in related})!=1:continue
            row["contract"]=related[0][0][1].upper();row["refs"].append(related[0][1]);invoices.append(row)
    out=[]
    for bill in invoices:
        candidates=contracts.get(bill["contract"],[])
        if len(candidates)!=1:continue
        contract=candidates[0];delta=bill["amount"]-contract["amount"]
        if delta<=0:continue
        out.append({"text":f"Invoice {bill['id']} states ${bill['amount']:,.2f}, ${delta:,.2f} above the explicitly labeled authorization of ${contract['amount']:,.2f} in contract {contract['id']}. Request applicable amendments or other authority and verify whether any payment occurred. This is not proof of an improper charge or payment.",
            "evidence":contract["refs"]+bill["refs"]})
    return out


def attorney_overview(d,docs,manifest,c,before,root,rid):
    """Short, source-cited synthesis of the existing screening output, not new fact approval."""
    items=d['request_items'];counts=d['input_counts'];q=d['followup_queue'];m=d['cumulative']
    types=Counter(label(x['classification']) for x in docs.values() if manifest[x['path']]['category']=='production')
    intro=paragraph(f"The supplied materials contain {counts.get('request',0)} public records request files, {counts.get('correspondence',0)} custodian correspondence files and {counts.get('production',0)} produced records. " + ('Produced document types identified include '+', '.join(k.lower() for k in sorted(types))+'. ' if types else '')+'This review addresses what was supplied, not whether other records exist.')
    custody='';request_headers=[]
    for doc in docs.values():
        cat=manifest[doc['path']]['category'];title,header,selected=selected_source_evidence(doc,3)
        if cat=='request' and header:request_headers.append(header)
        if cat=='correspondence':
            if header:custody+=cited(c,'Custodian correspondence: '+' '.join(header['quote'].split())+'.',[header])
            for e in selected:custody+=cited(c,'Custodian states: “'+' '.join(e['quote'].split())+'”',[e])
    if request_headers:
        intro+='<p><strong>Requests reviewed:</strong> '+ '; '.join(esc(' '.join(x['quote'].split()))+' '+c.add(x) for x in request_headers)+'. A request document alone does not prove transmission or receipt.</p>'
    direct=sum(bool(i['primary_record_candidates']) for i in items)
    with_gaps=sum(bool(i['production_gap_leads']) for i in items)
    no_refs=sum(not i['production_pages'] for i in items)
    intro+=paragraph(f"Of {len(items)} numbered request items, {direct} have at least one produced record with a matching heading or identifier, {with_gaps} have documented questions about completeness or custody, and {no_refs} have no detected production reference. These groups can overlap. A related bill, payment voucher or policy does not establish that every component requested was supplied. No item has been independently verified as completely fulfilled.")
    # Show distinct documented issues, rather than repeating identical text under each request.
    gaps={};missing={};rows=[]
    for i in items:
        tag=i['file']+' — item '+str(i['number']);ref=c.add(i)
        wording=' '.join(re.split(r'\n\s*/s/',i['quote'],maxsplit=1)[0].split())
        primary=i['primary_record_candidates'];g=i['production_gap_leads'];other_keys={(x['file'],x['locator']) for x in i['reference_only_pages']};others=[x for x in i['production_pages'] if (x['file'],x['locator']) in other_keys]
        identified='; '.join(esc(x['file']+' · '+x['locator'])+' '+c.add(x) for x in primary)
        if others:
            identified+=(' <p>' if identified else '<p>')+'Related references: '+ '; '.join(esc(x['file']+' · '+x['locator'])+' '+c.many(x['occurrences']) for x in others)+'</p>'
        if not identified:identified='No related record identified by these checks.'
        unresolved=esc(readable_status(i))+'.'
        for e in g:
            k=(e['file'],e['locator'],e['start'],e['end'],e['kind']);gaps[k]=e
            unresolved+='<p>'+esc(GAP_EXPLANATIONS.get(e['kind'],label(e['kind'])))+' '+esc(label(e['kind']))+' — “'+esc(' '.join(e['quote'].split()))+'” '+c.add(e)+'</p>'
        for ident in i['identifiers_without_production_reference']:
            missing.setdefault(ident,[]).append(i)
        if i['identifiers_without_production_reference']:unresolved+='<p>No production reference identified for '+esc(', '.join(i['identifiers_without_production_reference']))+'. '+ref+'</p>'
        rows.append([esc(tag)+ ' '+ref+'<p>'+esc(wording)+'</p>',identified,unresolved])
    if before:
        base.require(m is not None,'Change report requires a cumulative snapshot');delta=base.change_report(root,m['case_id'],before,rid)
        intro+=paragraph(f"Compared with the earlier analysis, {len(delta['added_sources'])} new source files were identified. Earlier custodian statements remain historical, and new records do not automatically resolve an outstanding request.")
        for x in delta['items']:
            if x['new_primary_candidates'] and x['status']!='new_request_item_candidate':intro+=cited(c,'New related record for '+x['request']['file']+' item '+str(x['request']['number'])+': '+', '.join(y['file'] for y in x['new_primary_candidates'])+'. Confirm the requested scope.',[x['request']]+x['new_primary_candidates'])
    intro+='<h3>Request fulfillment overview</h3>'+table(['Preliminary assessment','Request items'],[cells(k,v) for k,v in Counter(assessment(i) for i in items).items()])+paragraph('These are mutually exclusive screening summaries, not final legal dispositions. Review each item for overlapping issues and later productions.')
    intro+='<h3>Material findings</h3>'
    # Present source-backed gaps and patterns first; full quotes and context remain in sections 3–7.
    selected={}
    for e in gaps.values():
        selected.setdefault(e['kind'],[]).append(e)
    for kind,es in selected.items():
        intro+='<p><strong>'+esc(label(kind))+': </strong>'+esc(GAP_EXPLANATIONS.get(kind,''))+' '+ '; '.join('“'+esc(' '.join(e['quote'].split()))+'” '+c.add(e) for e in es)+'.</p>'
        for e in es:
            if 'context_quote' in e:
                intro+=cited(c,'Related wording: “'+' '.join(e['context_quote'].split())+'”',[{**e,'quote':e['context_quote'],'start':e['context_start'],'end':e['context_end']}])
    for ident,related in missing.items():intro+=cited(c,'No production reference was identified for '+ident+'. This is a search result, not proof the record is missing.',related)
    patterns=[l for b in q['bundles'] for l in b['leads'] if l['layer']=='pattern']
    for l in patterns:intro+=cited(c,label(l['kind'])+': '+plain(l['qualification']),l['primary']+l['extra'])
    variances=explicit_contract_invoice_variances(docs,manifest)
    for row in variances:intro+=cited(c,row['text'],row['evidence'])
    if not selected and not missing and not patterns and not variances:
        intro+=paragraph('No specific issue was detected by these limited rule-based checks. This is not evidence of completeness; use the AI investigative draft and independent source review for broader analysis.')
    intro+='<h3>Recommended investigative focus</h3>'
    for b in q['bundles']:
        if b['priority']!=1:continue
        es=[e for l in b['leads'] for e in l['primary']+l['extra']]
        intro+=cited(c,b['title']+'. '+(plain(b['actions'][0]['text']) if b['actions'] else 'Review the related evidence.'),es)
    intro+=paragraph('See the request-by-request table and supporting document summaries for the complete evidence and suggested records to obtain. These observations do not establish intentional concealment or statutory violations.')
    return intro,rows,custody

def source_location(e):
    loc=e.get('locator',e.get('source_locator'))
    return e['file']+' · '+('p. '+loc[5:] if loc.startswith('page:') else loc)

def full_unit(c,f,loc):
    t=c.units[f,loc]
    return dict(file=f,locator=loc,start=0,end=len(t),quote=t) if t.strip() else None

def evidence_wording(c,es,with_context=False):
    """Display exact source strings, with the same checked citation in all exports."""
    out=[];seen=set();context_seen=set()
    for e in es:
        ref=c.add(e) # validate before using any metadata or extending a span
        f=e['file'];loc=e.get('locator',e.get('source_locator'));key=(f,loc,e['start'],e['end'])
        if key in seen:continue
        seen.add(key)
        out.append('<p><strong>'+esc(source_location(e))+'</strong> · '+esc(c.origin(f))+' '+ref+'</p>\n<blockquote>'+esc(e['quote'])+'</blockquote>\n')
        if with_context:
            whole=full_unit(c,f,loc)
            if whole and (f,loc) not in context_seen and (e['start']!=0 or e['end']!=whole['end']):
                context_seen.add((f,loc))
                out.append('<p>Read full extracted page / unit: '+c.add(whole)+'</p>\n')
    return ''.join(out) or paragraph('No specific supporting wording was identified. Review the associated original records; no quotation can be supplied for this observation.')

def review_wording(x,docs,c):
    # Do not silently substitute a different document or fabricate a missing span.
    es=[];target_values=[];covered=set();documents={str(k):docs[str(k)] for k in x['document_ids']}
    for e in x['evidence']:
        i=str(e.get('document_id',x['document_ids'][0]));doc=documents[i];loc=e['locator']
        z=e.get('line_context') or e.get('mention') or e.get('evidence') or e
        if 'quote' in z:
            a={**z,'file':doc['path'],'locator':loc};c.add(a);es.append(a);covered.add((doc['path'],loc))
        if x['kind']=='unresolved_context':
            m=e.get('mention') or e.get('evidence') or z
            if 'quote' in m:
                a={**m,'file':doc['path'],'locator':loc};c.add(a);target_values.append(a)
    # If no particular passage was identified, show the complete available extracted
    # units of the associated source (e.g. unknown document type). Do not imply it is a finding.
    fallback=[];empty=[]
    for doc in documents.values():
        if any(f==doc['path'] for f,_ in covered):continue
        for u in doc['units']:
            a=full_unit(c,doc['path'],u['locator'])
            if a:fallback.append(a)
            else:empty.append(doc['path']+' · '+u['locator'])
        if not doc['units']:empty.append(doc['path']+' · no extraction units')
    out=''
    if target_values:out+='<p><strong>Specific amounts or dates requiring interpretation:</strong> '+ '; '.join(dict.fromkeys('“'+esc(e['quote'])+'” ('+esc(source_location(e))+' '+c.add(e)+')' for e in target_values))+'</p>'
    if es:out+=evidence_wording(c,es,True)
    if fallback:out+=paragraph('No precise passage was selected for the following associated source(s). Read the complete extracted text to assess this issue.')+evidence_wording(c,fallback)
    if empty:out+=paragraph('No readable extracted text: '+ '; '.join(empty)+'. Open the original record; a quotation is unavailable.')
    return out or paragraph('No supporting text available; inspect the associated original records.')

def request_unit_wording(c,x):
    e=full_unit(c,x['file'],x['locator'])
    return evidence_wording(c,[e]) if e else paragraph('No readable extracted text in '+x['file']+' · '+x['locator']+'. Inspect the original record.')


def financial_comparison(docs,manifest):
    """Strict adapter for explicit release-ledger and net-clearing tables; no inferred joins."""
    from decimal import Decimal
    money=r'\$([\d,]+\.\d{2})'
    def amount(x):return Decimal(x.replace(',',''))
    def fmt(x):return f'${x:,.2f}'
    releases={};banks={};bills={};credits={};seen=set();warnings=[]
    def put(target,key,value,e):
        target.setdefault(key,[]).append((value,e))
    for doc in docs.values():
        f=doc['path'];meta=manifest[f]
        if meta['category']!='production' or meta['sha256'] in seen:continue
        seen.add(meta['sha256'])
        for u in doc['units']:
            t=u['text'];e=dict(file=f,locator=u['locator'],start=0,end=len(t),quote=t)
            if re.search(r'Treasury release ledger extract',t,re.I) and 'All rows\nbelow are recorded as released.' in t:
                for m in re.finditer(r'^([A-Z]+-\d+) / ([A-Z]+-\d+)\n([A-Z]+-\d+) / [^\n]+\n[^\n]+\n'+money+r'$',t,re.M):
                    rid,trace,bill,v=m.groups();put(releases,trace,(rid,bill,amount(v)),e)
            if 'Bank reconciliation advice' in t and 'Net settled' in t:
                for m in re.finditer(r'^([A-Z]+-\d+)\n(Settled [^\n]+|Returned in full [^\n]+; no net settlement)\n'+money+r'$',t,re.M):
                    trace,status,v=m.groups();put(banks,trace,(status,amount(v)),e)
            m=re.search(r'^([A-Z]+-\d+) \| Vendor bill [^\n]+',t,re.M)
            v=re.search(r'^Total billed\n'+money+r'$',t,re.M)
            if m and v and 'Service bill' in t:put(bills,m[1],amount(v[1]),e)
            m=re.search(r'Applies to ([A-Z]+-\d+) /',t)
            v=re.search(r'Credit for [^:\n]+: '+money+r'\. Original bill '+money+r'; revised amount due '+money,t)
            if m and v and 'not a cash refund or bank reversal' in t:put(credits,m[1],tuple(amount(x) for x in v.groups()),e)
    groups={}
    for trace,rs in releases.items():
        for (rid,bill,v),e in rs:groups.setdefault(bill,[]).append((trace,rid,v,e))
    result=[]
    for bill,rows in sorted(groups.items()):
        es=[r[3] for r in rows];gross=None;net=None;due=None;notes=[]
        if any(len(releases[r[0]])!=1 for r in rows) or len({r[1] for r in rows})!=len(rows):notes.append('Repeated or conflicting release identifiers; totals withheld.')
        else:
            gross=sum(r[2] for r in rows)
            matches=[banks.get(r[0],[]) for r in rows]
            es.extend(e for ms in matches for _,e in ms)
            if all(len(ms)==1 and ((ms[0][0][0].startswith('Settled ') and ms[0][0][1]==r[2]) or (ms[0][0][0].startswith('Returned in full ') and ms[0][0][1]==0)) for r,ms in zip(rows,matches)):
                net=sum(ms[0][0][1] for ms in matches)
            else:notes.append('Net settlement cannot be determined for every listed release.')
        bs=bills.get(bill,[]);cs=credits.get(bill,[]);es.extend(e for _,e in bs+cs)
        if len(bs)==1 and len(cs)==1:
            original=bs[0][0];credit,reported,adjusted=cs[0][0]
            if original==reported and original-credit==adjusted:due=adjusted
            else:notes.append('Bill and credit figures do not reconcile.')
        elif len(bs)==1 and not cs:notes.append('Original bill identified; absence of additional credits is not established.')
        else:notes.append('A unique bill and explicit adjusted balance were not established.')
        if due is not None and gross is not None:notes.append('Listed releases '+fmt(gross)+' versus documented adjusted balance '+fmt(due)+'; difference '+fmt(gross-due)+'.')
        if due is not None and net is not None:notes.append('Matched clearing records show net '+fmt(net)+'; difference from documented adjusted balance '+fmt(net-due)+'. This is limited to the listed transfers, not proof of full account settlement.')
        result.append((bill,fmt(due) if due is not None else 'Not established',fmt(gross) if gross is not None else 'Not established',fmt(net) if net is not None else 'Not established',' '.join(notes),list({(e['file'],e['locator']):e for e in es}.values())))
    return result

def finance_section(docs,manifest,c):
    rows=financial_comparison(docs,manifest)
    return '<h3>Financial reconciliation of recognized tables</h3>'+paragraph('Limited to explicitly labeled release and bank tables. Other layouts, standalone vouchers and unrecognized transactions are not included. No completeness or payment approval is inferred.')+(table(['Bill','Documented adjusted balance','Listed releases','Matched net clearing','Explanation and exact source wording'],[[esc(b),esc(d),esc(g),esc(n),paragraph(note)+evidence_wording(c,es,True)] for b,d,g,n,note,es in rows]) if rows else paragraph('No supported release table was recognized. Financial reconciliation remains unresolved.'))

def chronology_comparison(docs,manifest):
    """Explicitly labeled date comparisons; never infer absence or legal breach."""
    from datetime import datetime
    date=r'\d{1,2} [A-Za-z]+ \d{4}'
    def dt(s):
        try:return datetime.strptime(s,'%d %B %Y').date()
        except ValueError:return None
    def capture(pattern,t):
        m=re.search(pattern,t,re.M|re.I);return m.groups() if m else None
    out=[];seen=set();holds={};vouchers={}
    for doc in docs.values():
        f=doc['path'];meta=manifest[f]
        if meta['category']!='production' or meta['sha256'] in seen:continue
        seen.add(meta['sha256'])
        for u in doc['units']:
            t=u['text'];e=dict(file=f,locator=u['locator'],start=0,end=len(t),quote=t)
            if re.search(r'^Variation [^\n]+',t,re.M):
                a=capture(r'^([A-Z]+-[\w]+) \| ([A-Z]+-\d+) \| [A-Z]+-[\w]+ \| ('+date+r')$',t)
                w=capture(r'Operations reported starting\s+the additional work on ('+date+r')\.',t)
                if a and w and 'Board approved' in t and dt(a[2]) and dt(w[0]) and dt(w[0])<dt(a[2]):
                    out.append((a[0],'Work reported before recorded board action',f'Work was reported to start {w[0]}, {(dt(a[2])-dt(w[0])).days} days before the board action dated {a[2]}. Earlier authorization is not ruled out.','Request earlier authorization, work orders and execution records.',[e]))
                if a and 'signature sheet is\nnot in this export' in t and 'Execution\ndate: not entered' in t:
                    out.append((a[0],'Execution documentation incomplete in export','The source expressly describes a signature sheet outside this export and an unentered execution date. Execution itself remains unresolved.','Request the complete executed instrument and signature sheet.',[e]))
            h=capture(r'^[A-Z]+-\d+ \| ('+date+r') \| [^\n]+\nSubject: ([A-Z]+-\d+) / [^\n]+',t)
            if h and 'Please hold the' in t and 'obtain a written exception before dispatch' in t and dt(h[0]):holds.setdefault(h[1],[]).append((dt(h[0]),e))
            v=capture(r'^([A-Z]+-\d+) \| ('+date+r') \| Trace [^\n]+',t);b=capture(r'^Bill / agreement\n([A-Z]+-\d+) / [^\n]+',t)
            if v and b and dt(v[1]) and 'Disposition\nReleased' in t:vouchers.setdefault(b[0],[]).append((dt(v[1]),e))
    for bill,hs in holds.items():
        vs=vouchers.get(bill,[])
        if len(hs)!=1 or len(vs)!=1:continue
        hd,he=hs[0];vd,ve=vs[0]
        if vd>hd:
            note=f'The voucher records release {(vd-hd).days} days after the hold-or-exception request.'
            if 'Exception approval reference\nNot entered' in ve['quote']:note+=' The voucher has no entered exception reference; this does not establish that approval never existed.'
            out.append((bill,'Release after hold-or-exception request',note+' Bank settlement is not established by the voucher.','Request written exception approval, acceptance records and intervening correspondence.',[he,ve]))
    return out

def chronology_section(docs,manifest,c):
    rows=chronology_comparison(docs,manifest)
    return '<h3>Authorization, execution and payment chronology</h3>'+paragraph('These comparisons use explicitly labeled dates and shared record identifiers in recognized layouts. They do not establish unlawful conduct or exhaustive coverage.')+(table(['Record','Issue','What the records show','Additional records to request','Exact source wording'],[[esc(a),esc(b),esc(d),esc(f),evidence_wording(c,es,True)] for a,b,d,f,es in rows]) if rows else paragraph('No supported chronology comparison identified by these checks; other issues may remain.'))

def contextual_review(docs,manifest,items):
    """Conservative text retrieval, not semantic approval. No evaluation inputs."""
    rows=[]; seen=set(); lines=[]
    for doc in docs.values():
        f=doc['path']; m=manifest[f]
        if m['category'] not in ('production','correspondence') or m['sha256'] in seen:continue
        seen.add(m['sha256'])
        for u in doc['units']:
            for match in re.finditer(r'[^\n]+',u['text']):
                q=match.group();lines.append((m['category'],dict(file=f,locator=u['locator'],start=match.start(),end=match.end(),quote=q)))
    for role,e in lines:
        q=e['quote']
        if role=='correspondence' and re.search(r'\b(?:not located|could not (?:find|locate)|unable to locate|never created|not created|not retained|withheld)\b',q,re.I):
            rows.append(('Custodian statement requiring review','The response reports a search, noncreation or withholding issue. Determine which requested component it concerns; absence or legal justification is not independently established.',[e]))
    # Match distinctive requested phrases against actual headings, independent of known document types.
    for i in items:
        q=i['quote']; years=set(re.findall(r'\b(?:19|20)\d{2}\b',q))
        if len(years)!=1:continue
        year=next(iter(years)); words=re.findall(r'[a-z]+',q.lower()); stop={'supply','provide','the','all','for','and','of','copies','copy','records','request','please','from','to','in','a','an','during'}
        terms=[w for w in words if w not in stop and len(w)>2]
        if len(terms)<2:continue
        for role,e in lines:
            if role!='production' or not all(re.search(r'\b'+re.escape(w)+r'\b',e['quote'],re.I) for w in terms):continue
            for r,v in lines:
                if v['file']!=e['file'] or v['locator']!=e['locator']:continue
                match=re.fullmatch(r'\s*(?:calendar|fiscal|reporting) year\s+((?:19|20)\d{2})\s*\.?',v['quote'],re.I)
                if match and match[1]!=year:
                    rows.append(('Requested year differs from supplied record','The request specifies '+year+'; the related document identifies '+match[1]+'. Check whether the requested year was supplied elsewhere.',[i,e,v]))
    return rows

def build_report(root,rid,hypothetical=False,before=None):
    verified=base.review.load_run(root,rid);d=base.compare_references(root,rid,hypothetical);base.require(d['available'],d.get('message','Categorized run required'))
    m=d['cumulative']; folder=base.folder_for(root,rid)
    if m:base.validate_snapshot_membership(m,base.source_plan(root,m['case_id']))
    manifest=json.loads((folder/'input_categories.json').read_text())['files'];origins={x['file']:x['sources'] for x in m['files']} if m else {}
    c=Citations(verified,origins);parts=[]; items=d['request_items']; q=d['followup_queue'];counts=q['counts'];comp=d['compliance'];docs=verified['documents'];
    metrics=[('Source files',len(docs)),('Request items',len(items)),('Issues to review',counts['upstream_leads']),('Suggested follow-up groups',counts['request_bundles']),('High-priority follow-ups',counts['priority_review_bundles'])]
    summary='<div class="metrics">'+''.join('<div class="metric"><strong>'+str(v)+'</strong><small>'+esc(k)+'</small></div>' for k,v in metrics)+'</div>'
    summary+='<h3>Document composition</h3>'+bars([(label(k),v) for k,v in d['input_counts'].items()])+'<h3>Follow-up priorities</h3>'+bars([('Priority 1',counts['priority_review_bundles']),('Priority 2',counts['routine_review_bundles'])])
    summary+=paragraph('No request item has been verified as completely fulfilled. These counts are not counts of missing records or violations. Priorities indicate where further review may be most useful.')
    narrative,request_rows,custody_detail=attorney_overview(d,docs,manifest,c,before,root,rid)
    extra=contextual_review(docs,manifest,items)
    extra_html=''.join('<h3>'+esc(title)+'</h3>'+paragraph(note)+evidence_wording(c,es,True) for title,note,es in extra)
    parts.append(section('overview','1. Executive summary',narrative+('<h3>Additional documented issues</h3>'+extra_html if extra else '')+'<h3>At a glance</h3>'+summary))
    parts.append(section('inventory','2. Document inventory',table(['Source file','Source title / opening heading','Source classification','Source summary','Source notes','Original source history'],[source_description(x,c,manifest[x['path']]['category'],items) for x in docs.values()])))
    rows=[];detail=[];gaprows=[]
    for i in items:
        ref=c.add(i);tag=i['file']+' · item '+str(i['number']);primary=i['primary_record_candidates'];gaps=i['production_gap_leads'];
        rows.append(request_rows[len(rows)])
        s='<h3>'+esc(tag)+' '+ref+'</h3><blockquote>'+esc(i['quote'])+'</blockquote>'+paragraph(readable_status(i)+'.')
        w=i['request_window'];s+=paragraph('Requested date window: '+(w['from']+' to '+w['through'] if w['status']=='date_range_candidate' else label(w['status'])))
        s+=table(['Potentially responsive document','Heading evidence'],[[esc(x['file']+' · '+x['locator']),evidence_wording(c,[x],True)] for x in primary]) if primary else paragraph('No requested document identified by the heading and reference checks; absence is not established.')
        relevant={x['file'] for x in i['production_pages']};source_rows=[]
        for doc in docs.values():
            if doc['path'] not in relevant:continue
            title,header,selected=selected_source_evidence(doc,2)
            if selected:source_rows.append([esc(doc['path']),esc(label(doc['classification'])), ' · '.join('“'+esc(' '.join(e['quote'].split()))+'” '+c.add(e) for e in selected)])
        if source_rows:s+='<details><summary>What the related produced records say</summary>'+table(['Source','Document type','Key contents (quoted from source)'],source_rows)+'</details>'
        if i['date_screening']:s+=table(['Source','Date screening'],[[esc(x['file']+' · '+x['locator']),esc(label(x['status']))+(' · '+esc(x.get('date',''))+' '+evidence_wording(c,[x],True) if 'quote' in x else ' '+request_unit_wording(c,x))] for x in i['date_screening']])
        for group,name in [('production_pages','Production references'),('correspondence_pages','Correspondence references')]:
            s+='<details><summary>'+esc(name)+' ('+str(len(i[group]))+' pages)</summary>'+table(['Source','Matching record references / citations'],[[esc(x['file']+' · '+x['locator']),esc(', '.join(x['identifiers']))+' '+c.many(x['occurrences'])] for x in i[group]])+'</details>'
        for g in gaps:
            refs=c.add(g)
            if 'context_quote' in g:refs+=' '+c.add({**g,'quote':g['context_quote'],'start':g['context_start'],'end':g['context_end']})
            gaprows.append([esc(tag)+' '+ref,esc(label(g['kind'])),evidence_wording(c,[g]+([{**g,'quote':g['context_quote'],'start':g['context_start'],'end':g['context_end']}] if 'context_quote' in g else []),True),esc(GAP_EXPLANATIONS.get(g['kind'],''))+' '+esc(g['action'])])
        detail.append(s)
    parts.append(section('requests','3. Request-by-request reconciliation',table(['Request and scope','Records identified','Outstanding questions / preliminary assessment'],rows)+''.join(detail)))
    parts.append(section('gaps','4. Outstanding and partial records',paragraph('Documented gaps and related statements; no-match alone is not proof of absence.')+table(['Request','Documentation issue','Source wording','Follow-up'],gaprows)))
    patterns=[l for b in q['bundles'] for l in b['leads'] if l['layer']=='pattern'];parts.append(section('patterns','5. Investigative discrepancies',paragraph('Chronological and financial pattern screening only. The limited financial comparison below distinguishes recorded releases from matched net clearing; full account reconciliation is not established.')+table(['Issue requiring investigation','Qualification','Evidence'],[[esc(label(l['kind'])),esc(plain(l['qualification'])),evidence_wording(c,l['primary']+l['extra'],True)] for l in patterns])+chronology_section(docs,manifest,c)+finance_section(docs,manifest,c)))
    duplicates=Counter(x['sha256'] for x in manifest.values());dups=[[esc(k),esc('; '.join(f for f,x in manifest.items() if x['sha256']==k))] for k,v in duplicates.items() if v>1]
    repeat=[]
    if m:repeat=[[esc(x['file']),esc(c.origin(x['file'])),str(len(x['sources'])-1)] for x in m['files'] if len(x['sources'])>1]
    parts.append(section('duplicates','6. Duplicates and relevance',paragraph('Byte identity does not establish transaction identity. Relevance has not been fully assessed.')+table(['File hash','Exact copies in snapshot'],dups)+table(['Snapshot file','Original source history','Consolidated copies'],repeat)))
    ch=paragraph('Hypothetical Louisiana checklist enabled. Historical statutory versions and applicability remain unverified.') if comp['enabled'] else paragraph('Checklist not enabled for this report.')
    for x in comp['cases']:
        ch+='<h3>La. R.S. '+esc(x['rule'])+' · '+esc(label(x['kind']))+'</h3>'+paragraph(label(x['item_link_status']))+evidence_wording(c,x['evidence'],True)+table(['Checklist element','Screening result','Source citations'],[[esc(f['label']),esc(label(f['status'])),evidence_wording(c,f['evidence']) if f['evidence'] else 'No specific wording identified in this check.' ] for f in x['fields']])+paragraph(x['followup'])
    parts.append(section('compliance','7. Custodian representations and compliance',custody_detail+ch))
    rev=[]
    for x in verified['queue']:
        rev.append('<h3>'+esc(x['review_id']+' — '+label(x['kind']))+'</h3>'+paragraph('Source files: '+ '; '.join(docs[str(k)]['path'] for k in x['document_ids']))+paragraph('What to check: '+plain(x['instruction']))+review_wording(x,docs,c))
    unseg=''
    for x in d['unsegmented_request_units']:
        unseg+='<h3>'+esc(x['file']+' · '+x['locator'])+'</h3>'+paragraph(x['reason'])+request_unit_wording(c,x)
    parts.append(section('review','8. Items requiring human review',paragraph('Each item includes the exact extracted wording or, if no specific passage was identified, the available complete source text. Full-page links lead to the source citation register. Extracted wording can differ from the original due to OCR or formatting. Review notes are not imported.')+''.join(rev)+unseg))
    fo=''
    for b in q['bundles']:
        fo+='<h3>Priority '+str(b['priority'])+' · '+esc(b['title'])+'</h3>'+table(['Suggested request','Supporting citations'],[[esc(a['text']),evidence_wording(c,[e for l in b['leads'] if l['id'] in a['lead_ids'] for e in l['primary']+l['extra']])] for a in b['actions']])
    parts.append(section('followups','9. Recommended follow-up requests',paragraph('Review before sending. No requests are sent by ProRec.')+fo))
    changes=paragraph('No earlier cumulative snapshot selected. Changes not assessed.')
    if before:
        base.require(m is not None,'Change report requires a cumulative snapshot');delta=base.change_report(root,m['case_id'],before,rid)
        changes=table(['Metric','Earlier','Later'],[cells(label(k),v,delta['after'][k]) for k,v in delta['before'].items()])+table(['New file','Category','Original source history'],[cells(x['file'],x['category'],c.origin(x['file'])) for x in delta['added_sources']])+table(['Request item','Observed change','New related documents'],[[esc(x['request']['file']+' · item '+str(x['request']['number']))+' '+c.add(x['request']),esc(label(x['status'])),c.many(x['new_primary_candidates'])] for x in delta['items']])+paragraph('New records or references do not by themselves establish fulfillment. Earlier custody statements remain part of the investigation history. No outstanding item is automatically closed.')
    parts.append(section('changes','10. Changes since previous production',changes))
    limitations=paragraph(SCOPE)+paragraph(plain(d['message']))+paragraph('Suggested follow-up requests are based on the available evidence. Priority reflects usefulness for review, not wrongdoing. These checks can miss unfamiliar records. No requests have been sent.')+paragraph('This report does not establish document identity, bank settlement, full contract or invoice reconciliation, statutory violation or deliberate concealment. Original-source rendering and passage highlighting are not available here. Citations lead to verified extracted excerpts, which may contain OCR or extraction errors.')+paragraph('Run: '+rid+' | Evidence inventory SHA-256: '+verified['inventory_sha256'])+table(['Source','Extraction unit','Method','Status'],[cells(x['path'],u['locator'],u['method'],u['status']) for x in docs.values() for u in x['units']])
    parts.append(section('limits','11. Limitations and verification',limitations))
    parts.append(section('citations','Source citation register ('+str(len(c.refs))+')',c.register()))
    nav='<nav><h1>ProRec</h1><small>RECORDS INTELLIGENCE</small>'+''.join('<a href="#'+k+'">'+esc(t)+'</a>' for k,t in NAV)+'</nav>'
    title='Preliminary rule-based review (no AI analysis)'+(' · '+m['case_id'] if m else '')
    result='<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; base-uri \'none\'; form-action \'none\'"><title>ProRec | Investigative review report</title><style>'+CSS+'</style></head><body>'+nav+'<main id="top"><h1>'+esc(title)+'</h1><p class="notice">'+esc(SCOPE)+'</p>'+''.join(parts)+'</main></body></html>'
    return result,{'documents':len(docs),'request_items':len(items),'review_bundles':counts['request_bundles'],'citation_count':len(c.refs),'changes_included':bool(before)}


prev.build_report=build_report
# Change only generated interface labels; do not rewrite source wording or stored data.
base.COMPARE_JS=base.COMPARE_JS.replace('Investigative leads and follow-up requests','Issues requiring investigation and recommended follow-ups').replace(' review bundles · ',' related issue groups · ').replace(' priority bundles · ',' high-priority groups · ').replace(' upstream leads · ',' issues identified · ').replace("+' leads)'","+' issues)'").replace('Numbered request item candidates — ','Request items — ').replace('Candidate disposition','Preliminary record status').replace('Primary-record candidates: ','Potentially responsive documents: ').replace('Custodian correspondence candidates','Related custodian correspondence').replace('Produced record candidates','Related produced records').replace('All literal identifier candidates (including references outside numbered items)','All matching record references (including references outside numbered items)').replace('Field candidates are page-level','The identified wording is page-level').replace('supporting text candidates','supporting wording').replace('No linked checklist leads identified','No linked checklist issues identified').replace('No supported leads detected','No issues detected by these checks').replace('Substantive screening: ','Documentation review: ')

BODY=prev.BODY.replace('<hr><h3>Existing evidence-review exports','<p id="fullExportStatus" role="status"></p><hr><h3>Existing evidence-review exports')
# Capture the exact report selection and fingerprint after visual generation, not mutable inputs.
JS=prev.JS.replace("visualURL=URL.createObjectURL(new Blob([await r.text()],{type:'text/html'}));", "const source=await r.text();const digest=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(source))),x=>x.toString(16).padStart(2,'0')).join('');visualURL=URL.createObjectURL(new Blob([source],{type:'text/html'}));")
JS=JS.replace("$('visualLinks').append(a,n('span',' · '),b);", """$('visualLinks').append(a,n('span',' · '),b); for(const [fmt,title] of [['docx','Download complete Word report (.docx)'],['pdf','Download complete PDF report (.pdf)']]){const button=n('button',title);button.style.margin='8px';button.onclick=()=>action(async()=>{button.disabled=true;$('fullExportStatus').textContent='Generating '+fmt.toUpperCase()+' report…';try{const ep=new URLSearchParams(p);ep.set('format',fmt);ep.set('sha256',digest);const rr=await fetch('/api/full-report/'+rid+'?'+ep,{headers:{'X-LexAudit-Token':TOKEN},cache:'no-store'});if(!rr.ok){const error=await rr.json();throw Error(error.error)}const u=URL.createObjectURL(await rr.blob());const link=n('a','Download');link.href=u;link.download='ProRec_investigation_'+rid+'.'+fmt;document.body.append(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(u),60000);$('fullExportStatus').textContent=fmt.toUpperCase()+' download requested.'}finally{button.disabled=false}});$('visualLinks').append(button)}""")

def handler(w):
    Parent=prev.handler(w)
    class Handler(Parent):
        def dispatch(self,method):
            p=urlsplit(self.path);path=p.path
            if path!='/reports' and not path.startswith('/api/full-report/'):return super().dispatch(method)
            try:
                origin=f'http://127.0.0.1:{self.server.server_port}'
                if self.headers.get('Host')!=origin[7:] or self.headers.get('Origin',origin)!=origin or self.headers.get('Sec-Fetch-Site')=='cross-site':self.js(403,{'error':'Local origin required'});return
                if method!='GET':self.js(405,{'error':'GET required'});return
                if path=='/reports':
                    page=base.simple_page(w.token,'reports','Investigative reports','Complete exports match the generated visual report. Word text and tables are editable; PDF requires compatible editing software. All results remain provisional.',BODY,JS)
                    self.send_data(200,page.encode(),'text/html; charset=utf-8');return
                if not secrets.compare_digest(self.headers.get('X-LexAudit-Token',''),w.token):self.js(403,{'error':'Session token required'});return
                rid=base.valid_id(path.split('/')[-1]);params=parse_qs(p.query);fmt=params.get('format',[''])[0];base.require(fmt in MIME,'Unsupported export format')
                tree,_=checked_report(w.root,rid,params.get('louisiana')==['1'],params.get('before',[None])[0],params.get('sha256',[''])[0]);data=(word_report if fmt=='docx' else pdf_report)(tree)
                self.send_data(200,data,MIME[fmt])
            except Exception as e:self.js(400,{'error':str(e)})
    return Handler

class Tests(unittest.TestCase):
    def test_contextual_year(self):
        docs={'x':{'path':'x','units':[{'locator':'page:1','text':'Staff travel register\nCalendar year 2024'}]}}
        m={'x':{'category':'production','sha256':'x'}}
        i={'quote':'Supply the 2025 staff travel register.'}
        self.assertEqual(len(contextual_review(docs,m,[i])),1)
        m['x']['category']='request';self.assertEqual(contextual_review(docs,m,[i]),[])
    def test_contextual_custodian(self):
        docs={'x':{'path':'x','units':[{'locator':'page:1','text':'Schedule Q was not located after a search.'}]}}
        m={'x':{'category':'correspondence','sha256':'x'}}
        self.assertEqual(len(contextual_review(docs,m,[])),1)

    def test_chronology_empty(self):self.assertEqual(chronology_comparison({},{}),[])
    def test_chronology_hold(self):
        texts=['COR-1 | 11 August 2025 | Sender to Finance\nSubject: B-1 / WO-1\nPlease hold the $32.00 release or obtain a written exception before dispatch.', 'RL-1 | 13 August 2025 | Trace FT-1\nBill / agreement\nB-1 / AG-1\nDisposition\nReleased\nException approval reference\nNot entered']
        docs={str(i):{'path':str(i),'units':[{'locator':'page:1','text':t}]} for i,t in enumerate(texts)};m={str(i):{'category':'production','sha256':str(i)} for i in range(2)}
        r=chronology_comparison(docs,m);self.assertEqual(len(r),1);self.assertIn('2 days',r[0][2]);self.assertEqual(len(r[0][4]),2)
        m['1']['category']='request';self.assertEqual(chronology_comparison(docs,m),[])
    def test_finance_empty(self):self.assertEqual(financial_comparison({},{}),[])
    def test_finance_fixture(self):
        texts=['Treasury release ledger extract\nAll rows\nbelow are recorded as released.\nRL-1 / FT-1\nB-1 / Vendor\n20 Mar 2025\n$10.00\nRL-2 / FT-2\nB-1 / Vendor\n21 Mar 2025\n$5.00','Bank reconciliation advice\nNet settled\nFT-1\nSettled 21 Mar 2025\n$10.00\nFT-2\nReturned in full 22 Mar 2025; no net settlement\n$0.00','Service bill\nB-1 | Vendor bill V-1\nTotal billed\n$12.00','Applies to B-1 / V-1\nCredit for material: $2.00. Original bill $12.00; revised amount due $10.00. not a cash refund or bank reversal']
        docs={str(i):{'path':str(i),'units':[{'locator':'page:1','text':t}]} for i,t in enumerate(texts)};manifest={str(i):{'category':'production','sha256':str(i)} for i in range(4)}
        r=financial_comparison(docs,manifest)[0];self.assertEqual(r[:4],('B-1','$10.00','$15.00','$10.00'));self.assertEqual(len(r[5]),4)
        manifest['1']['category']='request';self.assertEqual(financial_comparison(docs,manifest)[0][3],'Not established')

    def test_plain_labels(self):self.assertEqual(label('primary_record_candidate'),'Possible copy of requested record');self.assertNotIn('candidate',plain('candidate lead'))
    def test_source_summary_exact(self):
        doc={'path':'a.pdf','classification':'policy','units':[{'locator':'page:1','text':'Issuer / Registry\nSYNTHETIC RECORD\nPurchasing policy\nPrior version not located.'}]};c=Citations({'documents':{'1':doc}},{});r=source_description(doc,c,'production',[]);self.assertIn('Purchasing policy',r[1]);self.assertIn('Prior version not located.',r[3]);self.assertTrue(c.refs)

    def fixture(self):
        return '<main id="top"><h1>ProRec</h1><p class="notice">'+prev.SCOPE+'</p>'+''.join(prev.section(k,t,('<p>Amount $42 <a href="#C001">[C001]</a></p><table><thead><tr><th>A</th><th>B</th></tr></thead><tbody><tr><td>Text</td><td>42</td></tr></tbody></table>'+prev.bars([('A',2),('B',3)])) if k=='overview' else '<article id="C001"><h3>C001</h3><blockquote>Exact source</blockquote></article>' if k=='citations' else '<p>Unassessed</p>') for k,t in prev.NAV)+'</main>'
    def test_parse(self):self.assertEqual(len(parse_report(self.fixture()).findall('section')),12)
    def test_bad_link(self):
        with self.assertRaises(ValueError):parse_report(self.fixture().replace('href="#C001"','href="#absent"'))
    def test_chart(self):self.assertEqual(chart_data(parse_report(self.fixture()).find('.//div[@class="bars"]')),[('A',2),('B',3)])
    def test_word(self):
        d=Document(io.BytesIO(word_report(parse_report(self.fixture()))));self.assertGreaterEqual(len(d.tables),2);self.assertIn('Exact source',' '.join(p.text for p in d.paragraphs));self.assertIn('w:anchor="C001"',d._element.xml)
    def test_pdf(self):
        with pdf.open(stream=pdf_report(parse_report(self.fixture())),filetype='pdf') as d:self.assertIn('Exact source',' '.join(p.get_text() for p in d));self.assertTrue(any(p.get_links() for p in d))
    def test_request_status_reference_only(self):
        self.assertIn('requested document not identified',readable_status(dict(production_gap_leads=[],production_pages=[{}],primary_record_candidates=[])))
    def test_nested_word_citations(self):
        tree=parse_report(self.fixture().replace('<td>Text</td>','<td><p>Text <a href="#C001">[C001]</a></p></td>'));d=Document(io.BytesIO(word_report(tree)));self.assertEqual(d._element.xml.count('w:anchor="C001"'),2)
    def test_summary_no_inferred_fulfillment(self):
        d={'request_items':[],'input_counts':{'request':1,'production':0},'followup_queue':{'bundles':[]},'cumulative':None};c=Citations({'documents':{}},{})
        intro,rows,custody=attorney_overview(d,{}, {},c,None,None,'test');self.assertIn('No item has been independently verified',intro);self.assertEqual(rows,[])
    def test_summary_reference_only(self):
        d={'request_items':[{'file':'r.pdf','locator':'page:1','start':0,'end':6,'quote':'1. XYZ','number':1,'primary_record_candidates':[],'production_gap_leads':[],'production_pages':[],'reference_only_pages':[],'identifiers_without_production_reference':['XYZ']}],'input_counts':{'request':1,'production':0},'followup_queue':{'bundles':[]},'cumulative':None};c=Citations({'documents':{'1':{'path':'r.pdf','units':[{'locator':'page:1','text':'1. XYZ'}]}}},{})
        intro,rows,_=attorney_overview(d,{}, {},c,None,None,'test');self.assertIn('not proof the record is missing',intro);self.assertIn('No production reference identified for XYZ',rows[0][2]);self.assertEqual(len(c.refs),1)
    def test_review_exact_wording(self):
        t='Ledger header\nAmount $42 & $19\nPending, not released.';doc={'path':'a.pdf','units':[{'locator':'page:1','text':t}]};docs={'1':doc};c=Citations({'documents':docs},{})
        q='$42';a=t.index(q);x={'document_ids':['1'],'kind':'unresolved_context','evidence':[{'document_id':'1','locator':'page:1','mention':{'quote':q,'start':a,'end':a+len(q)}}]}
        out=review_wording(x,docs,c);self.assertIn('$42',out);self.assertIn('a.pdf · p. 1',out);self.assertIn('Read full extracted page',out);self.assertIn('Pending, not released.',c.register());self.assertEqual(len(c.refs),2)
    def test_review_no_excerpt(self):
        doc={'path':'a.pdf','units':[{'locator':'page:1','text':'Heading\nFull contents'},{'locator':'page:2','text':''}]};docs={'1':doc};c=Citations({'documents':docs},{})
        out=review_wording({'document_ids':['1'],'kind':'unresolved_classification','evidence':[]},docs,c);self.assertIn('Heading\nFull contents',out);self.assertIn('No readable extracted text',out);self.assertEqual(len(c.refs),1)
    def test_review_two_sides(self):
        docs={'1':{'path':'a.pdf','units':[{'locator':'page:1','text':'Hold payment'}]},'2':{'path':'b.pdf','units':[{'locator':'page:2','text':'Payment released'}]}};c=Citations({'documents':docs},{})
        es=[full_unit(c,'a.pdf','page:1'),full_unit(c,'b.pdf','page:2')];out=evidence_wording(c,es);self.assertIn('Hold payment',out);self.assertIn('Payment released',out);self.assertIn('b.pdf · p. 2',out);self.assertEqual(len(c.refs),2)
    def test_review_bad_quote(self):
        c=Citations({'documents':{'1':{'path':'a.pdf','units':[{'locator':'page:1','text':'Actual'}]}}},{})
        with self.assertRaises(ValueError):evidence_wording(c,[{'file':'a.pdf','locator':'page:1','start':0,'end':6,'quote':'Forged'}])
    def test_partial_assessment(self):
        self.assertIn('Apparently partial',assessment(dict(primary_record_candidates=[{}],production_pages=[{}],production_gap_leads=[{'kind':'printed_page_count_gap'}])))
    def test_historical_withholding(self):
        self.assertIn('current disposition requires review',assessment(dict(primary_record_candidates=[{}],production_pages=[{}],production_gap_leads=[{'kind':'reported_withholding'}])))
    def test_search_not_noncreation(self):
        self.assertIn('existence remains unresolved',assessment(dict(primary_record_candidates=[],production_pages=[],production_gap_leads=[{'kind':'reported_search_failure'}])))
    def test_no_complete_inference(self):
        self.assertIn('not verified',assessment(dict(primary_record_candidates=[{}],production_pages=[{}],production_gap_leads=[])))
    def test_ui(self):self.assertIn('Download complete Word report',JS);self.assertIn('sha256',JS);self.assertIn('Download complete PDF report',JS)

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('command',choices=['serve','self-test','launch']);p.add_argument('--no-browser',action='store_true');a=p.parse_args()
    if a.command in ('self-test','launch'):
        suite=unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromTestCase(c) for c in (base.Tests,base.ScreeningTests,base.DateTests,base.DispositionTests,base.ChecklistTests,base.FollowupTests,base.CumulativeTests,base.ChangeTests,prev.Tests,Tests));passed=unittest.TextTestRunner(verbosity=1).run(suite).wasSuccessful()
        if not passed:return 1
        if a.command=='self-test':return 0
        print('Release checks passed. Opening ProRec.',flush=True)
    old=base.themed;base.themed=lambda s,k:old(s,k).replace('V3.7.6 alpha','V3.9.3 alpha')
    w=base.Workspace(ROOT);s=ThreadingHTTPServer(('127.0.0.1',0),handler(w));url=f'http://127.0.0.1:{s.server_port}';print('ProRec '+VERSION+' | synthetic testing only | no model calls\nOpen in your browser: '+url+'\nKeep this Terminal open. Control+C stops the server.',flush=True)
    if not a.no_browser:threading.Thread(target=webbrowser.open,args=(url,),daemon=True).start()
    try:s.serve_forever()
    except KeyboardInterrupt:print('\nServer stopped. Run files retained.')
    finally:s.server_close()
    return 0
if __name__=='__main__':raise SystemExit(main())
