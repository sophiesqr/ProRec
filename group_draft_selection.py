"""Bound group-draft context without changing or hiding the original group reports."""
import json,re

MAX_FINDINGS_CHARS=100000
REF_PATTERN=re.compile(r"\[Source:\s*([^\]|]+)\s*\|\s*Locator:\s*([^\]]+)\]")

def size(value):
    # Match the serialization used by SynthesisClient.
    return len(json.dumps(value,ensure_ascii=False))

def select_group_context(payload,groups,selected_originals,*,limit=MAX_FINDINGS_CHARS):
    """Return context and explicit line coverage. Group drafts remain unverified leads."""
    if not 1000<=limit<=MAX_FINDINGS_CHARS:raise ValueError("Invalid findings limit")
    reports=[]
    for g in groups:
        if g.get("status")!="succeeded":raise ValueError("Unsuccessful group")
        report=g["result"]["report"]
        if not isinstance(report,str) or not report.strip():raise ValueError("Empty group report")
        reports.append((g["group"],report))
    if not reports:raise ValueError("No group reports")
    full=dict(payload,groups=[{"group":group,"report":report} for group,report in reports])
    def counts(group,report,included,mode):
        line_count=len(report.splitlines())
        return {"group":group,"mode":mode,"total_lines":line_count,"included_lines":included,
            "omitted_lines":line_count-included}
    if size(full)<=limit:
        return full,[counts(group,report,len(report.splitlines()),"FULL DRAFT") for group,report in reports]
    # The original group drafts remain intact in the evidence ledger. The model only
    # receives whole, numbered lines from each group and a warning to verify originals.
    scope=payload["scope"]+" GROUP CONTEXT IS EXCERPTED: some draft lines may be omitted. Treat all excerpts as unverified leads, never as evidence."
    result=dict(payload,scope=scope,groups=[{"group":group,"mode":"EXCERPTS ONLY","total_lines":len(report.splitlines()),"excerpts":[]} for group,report in reports])
    available=limit-size(result)
    if available<0:raise ValueError("Group metadata exceeds findings limit")
    per_group=available//len(reports)
    index={(str(e.source_id),str(e.locator)) for e in selected_originals}
    coverage=[]
    for entry,(group,report) in zip(result["groups"],reports):
        choices=[]
        for i,line in enumerate(report.splitlines(),1):
            if not line.strip():continue
            keys={tuple(s.strip() for s in m.groups()) for m in REF_PATTERN.finditer(line)}
            # Prioritize lines whose original references are actually available. Uncited
            # context may help interpretation; lines citing omitted originals are last.
            rank=0 if keys and keys<=index else 1 if not keys else 2
            choices.append((rank,i,line))
        budget=per_group
        chosen=[]
        for _,i,line in sorted(choices):
            part={"line":i,"text":line}
            cost=size(part)+2  # safe upper bound for JSON list separator
            if cost>budget:continue
            chosen.append(part);budget-=cost
        entry["excerpts"]=sorted(chosen,key=lambda x:x["line"])
        coverage.append(dict(counts(group,report,len(chosen),"EXCERPTS ONLY"),included_line_numbers=[part["line"] for part in entry["excerpts"]]))
    if size(result)>limit:raise ValueError("Group excerpt context exceeds findings limit")
    return result,coverage
