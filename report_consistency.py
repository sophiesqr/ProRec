"""Narrow, independently flagged inconsistencies in model request-status tables."""
import re
from ai_report_render import split_row

def review_statuses(draft):
    if not isinstance(draft,str):return []
    findings=[];columns=None
    for line in draft.splitlines():
        row=split_row(line)
        if not row:
            columns=None;continue
        lower=[x.casefold().replace("*","") for x in row]
        if any("request" in x and ("identifier" in x or "item" in x) for x in lower) and any("status" in x for x in lower):
            columns=lower;continue
        if not columns or len(row)!=len(columns):continue
        try:
            status_index=next(i for i,x in enumerate(columns) if "status" in x)
            gap_index=next(i for i,x in enumerate(columns) if "deficienc" in x or "gap" in x)
            responsive_index=next(i for i,x in enumerate(columns) if "responsive" in x)
        except StopIteration:continue
        if "partially produced" not in lower[status_index]:continue
        gap=lower[gap_index];responsive=lower[responsive_index]
        missing=bool(re.search(r"\bneither\b.{0,180}\bnor\b.{0,100}\b(?:attached|supplied|produced|provided)\b|\bnone of the requested\b.{0,100}\b(?:provided|produced|supplied|attached)\b",gap,re.S))
        context=bool(re.search(r"\b(?:correspondence|response|related context|reference only|related record)\b",responsive))
        if missing and context:
            findings.append({"request_item":row[0],"model_status":row[status_index],
                "display_status":"Related records only; requested components not identified (review)",
                "reason":"The model labels this partially produced even though its own documented gaps say neither requested component is attached and its identified records are related context. Verify original sources and responsiveness.",
                "row":line,"status_column":status_index})
    return findings

def qualify_statuses(draft,findings):
    value=draft
    for item in findings:
        row=item["row"];cells=split_row(row)
        if not cells:continue
        cells[item["status_column"]]="**"+item["display_status"]+"**"
        replaced="| "+" | ".join(x.replace("|",r"\|") for x in cells)+" |"
        value=value.replace(row,replaced,1)
        number=re.escape(item["request_item"].strip("* "))
        # Match a request-specific summary label without altering unrelated status labels.
        value=re.sub(r"(?im)(^[ \t]*[-*]?[ \t]*(?:\*\*)?Request[ \t]+"+number+r"\b[^:\n]*:[ \t]*(?:\*\*)?[ \t]*)(?:\*\*)?PARTIALLY PRODUCED([.!])?(?:\*\*)?(?=[ \t.!*]|$)",lambda m:m[1]+"**"+item["display_status"]+"**"+(m[2] or ""),value)
    return value
