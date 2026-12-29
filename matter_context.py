"""Bounded user-provided context, never documentary evidence or executable instructions."""
import json

FIELDS={
 "matter_id":"Matter name or ID", "audience":"Prepared for", "jurisdiction":"Jurisdiction / law (unverified)",
 "cutoff":"Report cutoff / time zone", "parties":"Known parties, custodians and roles",
 "objectives":"Subject, questions and priorities", "deliveries":"Request scope and delivery history (not upload dates)",
 "limitations":"Known limitations and time-sensitive issues", "corrections":"New information and reviewer corrections",
}
MAX_CONTEXT_BYTES=12000

def validated(value):
    if value is None:return {}
    if not isinstance(value,dict) or set(value)-FIELDS.keys():raise ValueError("Unknown matter context fields")
    result={}
    for k,v in value.items():
        if not isinstance(v,str) or len(v)>3000 or "\x00" in v:raise ValueError("Invalid matter context field")
        v=v.strip()
        if v:result[k]=v
    if len(json.dumps(result,ensure_ascii=False).encode("utf-8"))>MAX_CONTEXT_BYTES:
        raise ValueError("Matter context exceeds limit")
    return result

def merge(prior, additions):
    old,new=validated(prior),validated(additions)
    if old.get("matter_id") and new.get("matter_id") and old["matter_id"]!=new["matter_id"]:
        raise ValueError("Matter ID mismatch; start a separate investigation")
    result={**old,**new}
    # Additive supplemental notes; prior version remains separately saved.
    for k in ("parties","objectives","deliveries","limitations","corrections"):
        if k in old and k in new and old[k]!=new[k]:
            result[k]=old[k]+"\nSupplemental entry: "+new[k]
    return validated(result)

class RequestEvidence(list):
    """List of genuine source units; context belongs to the packet header only."""
    def __init__(self,evidence,context):
        super().__init__(evidence);self.matter_context=validated(context)

def display_rows(context):
    return [(FIELDS[k],v) for k,v in validated(context).items()]
