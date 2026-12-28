"""Conservative reconstruction of simple visible Word decimal list labels.

Word stores automatic list numbers outside paragraph text. Keep labels as separate
derived metadata, never verbatim quotations. Unsupported numbering arrangements
are explicitly left unresolved rather than guessing.
"""
import re
from collections import defaultdict
from docx.oxml.ns import qn
from docx.text.paragraph import Paragraph

def child(node,tag):
    return node.find(qn("w:"+tag)) if node is not None else None

def val(node,tag,default=None):
    element=child(node,tag)
    return element.get(qn("w:val"),default) if element is not None else default

def integer(value):
    try:return int(value)
    except (TypeError,ValueError):return None

def number_props(paragraph):
    # Direct properties override the paragraph style chain. A numId of zero
    # overrides inherited numbering. Some built-in list styles set numId alone.
    nodes=[paragraph._p.pPr]
    try:
        style=paragraph.style;seen=set()
        for _ in range(24):
            if style is None or style.style_id in seen:break
            seen.add(style.style_id);nodes.append(child(style._element,"pPr"));style=style.base_style
    except (KeyError,ValueError,AttributeError):pass
    num=level=None
    for node in nodes:
        props=child(node,"numPr")
        if props is None:continue
        if num is None:num=integer(val(props,"numId"))
        if level is None:level=integer(val(props,"ilvl"))
    return (num,level if level is not None else 0) if num is not None and num>0 else None

def level_spec(node,start_override=None):
    if node is None:return None
    fmt=val(node,"numFmt")
    start=integer(start_override if start_override is not None else val(node,"start"))
    template=val(node,"lvlText")
    restart=integer(val(node,"lvlRestart"))
    if fmt is None or start is None or start<0 or start>1000000:return None
    return {"fmt":fmt,"start":start,"template":template,"restart":restart}

def load_specs(document):
    try:root=document.part.numbering_part.element
    except (AttributeError,KeyError,NotImplementedError):return {}
    abstracts={}
    for a in root.findall(qn("w:abstractNum")):
        aid=integer(a.get(qn("w:abstractNumId")))
        # A section-break restart or linked numbering style is outside this
        # deliberately bounded renderer.
        if any(k.endswith("restartNumberingAfterBreak") and v not in ("0","false") for k,v in a.attrib.items()):continue
        if child(a,"numStyleLink") is not None or child(a,"styleLink") is not None:continue
        abstracts[aid]={integer(l.get(qn("w:ilvl"))):l for l in a.findall(qn("w:lvl"))}
    specs={}
    for n in root.findall(qn("w:num")):
        nid=integer(n.get(qn("w:numId")));aid=integer(val(n,"abstractNumId"))
        if nid is None or aid not in abstracts:continue
        levels=dict(abstracts[aid]);overrides={}
        for o in n.findall(qn("w:lvlOverride")):
            i=integer(o.get(qn("w:ilvl")));overrides[i]=val(o,"startOverride")
            if child(o,"lvl") is not None:levels[i]=child(o,"lvl")
        table={i:level_spec(l,overrides.get(i)) for i,l in levels.items() if isinstance(i,int) and 0<=i<=8}
        # Custom restart semantics can affect other levels; do not guess at them.
        if any(v and v["restart"] not in (None,0,i) for i,v in table.items()):continue
        specs[nid]=table
    return specs

def extract_word_markers(document):
    specs=load_specs(document);counters=defaultdict(dict);markers={};section_hints={};heading_members=set();unresolved=0
    paragraphs=list(document.paragraphs)
    top={p._p for p in paragraphs};blocked=set()
    # Tables or nested content may change list counters. We do not render their
    # list labels here, so block affected list instances instead of guessing.
    for p in document.element.body.iter(qn("w:p")):
        if p not in top:
            prop=number_props(Paragraph(p,document))
            if prop:blocked.add(prop[0])
    heading=None
    for index,p in enumerate(paragraphs,1):
        try:is_heading=bool(re.fullmatch(r"Heading [1-9]",str(p.style.name),re.I))
        except (AttributeError,KeyError,ValueError):is_heading=False
        if is_heading and p.text.strip():heading=" ".join(p.text.split())[:160]
        prop=number_props(p)
        if not prop:continue
        num,level=prop;available=specs.get(num,{})
        spec=available.get(level);state=counters[num]
        if num in blocked or not spec:
            if p.text.strip():unresolved+=1
            continue
        for lower in list(state):
            lower_spec=available.get(lower)
            if lower>level and lower_spec and lower_spec["restart"]!=0:state.pop(lower)
        state[level]=state.get(level,spec["start"]-1)+1
        # Bullets are deliberately not numbered-request candidates. Other
        # number formats remain unresolved, rather than inventing labels.
        if spec["fmt"]=="bullet":continue
        if spec["fmt"] not in ("decimal","decimalZero") or not p.text.strip():
            if p.text.strip():unresolved+=1
            continue
        template=spec["template"] or ""
        refs=[int(x)-1 for x in re.findall(r"%([1-9])",template)]
        if not refs or level not in refs or len(template)>80 or any(i not in state or (available.get(i) or {}).get("fmt") not in ("decimal","decimalZero") for i in refs):
            unresolved+=1;continue
        if re.search(r"[^A-Za-z0-9% .()\-:]",template):
            unresolved+=1;continue
        def replace(match):
            i=int(match[1])-1
            return str(state[i]).zfill(2) if available[i]["fmt"]=="decimalZero" else str(state[i])
        marker=re.sub(r"%([1-9])",replace,template).strip()
        if marker:
            markers[index]=marker
            if heading:section_hints[index]=heading
            if is_heading:heading_members.add(index)
        else:unresolved+=1
    return {"markers":markers,"section_hints":section_hints,"heading_members":heading_members,"unresolved_numbered_paragraphs":unresolved}
