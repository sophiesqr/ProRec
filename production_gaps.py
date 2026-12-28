"""Make a qualified, request-specific gap checklist from the model reconciliation.
No new factual classification from keywords in evidence: use explicit model status
and preserve all supporting text and uncertainty for human review.
"""
import re
from ai_report_render import split_row,is_separator
from report_consistency import review_statuses

LEVELS=[
    ("missing","Requested records not identified"),
    ("reference","Related reference only"),
    ("incomplete","Incomplete requested records"),
    ("partial_answer","Request answered only in part"),
    ("partial","Partially produced — nature of gap requires review"),
    ("review","Verification questions (not confirmed production gaps)"),
]

def clean(text):
    return re.sub(r"[*`]", "",text or "").strip()

def production_gaps(draft,*,limited=False):
    scope=("Draft-derived checklist; findings must be verified against original sources. "
           "Not identified means not identified in the evidence considered, not proof that a record does not exist.")
    if limited:scope+=" The selected evidence is incomplete; no global absence conclusions can be drawn."
    groups={key:[] for key,_ in LEVELS}
    result={"scope":scope,"groups":[],"unparsed":True,"limited":bool(limited)}
    if not isinstance(draft,str):return result
    audits={x["row"]:x for x in review_statuses(draft)}
    cols=None
    for line in draft.splitlines():
        cells=split_row(line)
        if not cells:cols=None;continue
        if is_separator(cells):continue
        low=[clean(x).casefold() for x in cells]
        if (any("request" in x and ("identifier" in x or "item" in x) for x in low) or (low[0].strip() in ("item","request") and any("requested" in x for x in low))) and any("status" in x for x in low):
            cols=low;result["unparsed"]=False;continue
        if not cols or len(cells)!=len(cols):continue
        def get(*terms):
            return next((cells[i] for i,c in enumerate(cols) if any(t in c for t in terms)),"")
        status=get("status");s=clean(status).casefold()
        request=get("requested records","requested record","request scope")
        gaps=get("deficienc","gap");uncertain=get("uncertaint","review requirement")
        citation=get("supporting evidence","source citation","citation")
        if not status or not request:continue
        if line in audits:level="reference"
        elif re.search(r"\b(?:not produced|not identified|missing|no responsive (?:records?|documents?))\b",s):level="missing"
        elif re.search(r"\b(?:reference|related records?|context) only\b|\b(?:response|correspondence) only\b",s):level="reference"
        elif re.search(r"\b(?:incomplete record|partially executed|incomplete document)\b",s):level="incomplete"
        elif re.search(r"\b(?:partial answer|answered (?:only )?in part|partially answered|partial response)\b",s):level="partial_answer"
        elif "partially produced" in s:level="partial"
        elif re.search(r"\b(?:fully produced|record identified)\b",s):
            no_gap=bool(re.match(r"^(?:none(?:\b|$)|n/a\b|no (?:established )?deficienc)",clean(gaps).casefold())) or not clean(gaps)
            if no_gap and clean(uncertain).casefold() in ("","none","none.","n/a"):continue
            if no_gap:gaps=""
            level="review"
        else:level="review"
        groups[level].append({"item":clean(cells[0]),"requested":request,"model_status":status,
                              "gap":gaps,"question":uncertain,"citations":citation,
                              "qualification":audits[line]["reason"] if line in audits else ""})
    result["groups"]=[{"level":key,"title":("Not located in reviewed subset — unreviewed evidence remains" if limited and key=="missing" else "Potential partial response in reviewed subset — overall status unverified" if limited and key in ("partial","partial_answer") else title),"items":groups[key]} for key,title in LEVELS if groups[key]]
    return result

def checklist_text(review):
    lines=["## Production gaps and follow-up checklist",review["scope"]]
    if review.get("unparsed"):
        return [] # No eligible consolidated table; do not imply there are no gaps.
    if not review["groups"]:
        return lines+["No gap category was extracted from the reconciliation table; this is not a completeness certification.",""]
    for group in review["groups"]:
        lines.append("### "+group["title"])
        for item in group["items"]:
            lines.append("- **Request "+item["item"]+":** "+item["requested"])
            if item["gap"]:lines.append(("Model-described possible gap (reviewed evidence only): " if review.get("limited") else "Documented gap: ")+item["gap"])
            if item["question"]:lines.append("Review / follow-up: "+item["question"])
            if item["qualification"]:lines.append("Related records do not establish production of the requested components.")
            if item["citations"]:lines.append("Sources: "+item["citations"])
    return lines+[""]
