"""Conservative explicit-text hints to support open-ended AI investigation."""
import re
from collections import defaultdict
from targeted_evidence import identifiers

PATTERNS=[
 ("blank signature field", re.compile(r"(?im)^\s*(?:signature(?: of [^:\n]{1,70})?|signed by|witness signature)\s*:\s*(?:_{2,}|\[blank\]|\[unsigned\]|<blank>|not entered|missing)?\s*$"),
  "Apparent blank or placeholder; inspect original visual page and surrounding fields. Not proof that a document is unsigned."),
 ("signature or execution issue", re.compile(r"\b(?:signature (?:sheet|page|block|line) (?:is )?(?:missing|not included|not entered|blank)|unsigned (?:copy|draft|contract)|execution date (?:is )?(?:missing|not entered|blank))\b",re.I),
  "Express signature/execution wording; check complete instrument, other pages and versions."),
 ("redaction reference", re.compile(r"\[(?:REDACTED|WITHHELD|BLACKED OUT)\]|\b(?:redact(?:ed|ions?)|withheld portion|blacked out)\b",re.I),
  "Wording or marker suggests potential redaction; check original page and any stated legal basis. Negation or unrelated references may occur."),
 ("blank labeled field", re.compile(r"(?im)^\s*(?:date|effective date|amount|address|approval|authorization|invoice number|contract number)\s*:\s*(?:_{2,}|\[blank\]|<blank>|not entered|missing|N/A)?\s*$"),
  "Potential incomplete labeled field; check next line, original layout, attachments and applicability."),
 ("related record reference", re.compile(r"\b(?:see|refer(?:s|red|ence)?\s+to|pursuant to|per|attached|attachment|enclosed|incorporated by reference)\s+(?:the\s+)?(?:[A-Za-z0-9-]+\s+){0,3}(?:contracts?|agreements?|amendments?|invoices?|vouchers?|purchase orders?|schedules?|exhibits?|attachments?|appendix|appendices|reports?|records?|letters?|memorand(?:um|a)|registers?|certificates?|photographs?|photos?|images?|logs?|minutes|notes?|emails?|correspondence|forms?|receipts?|worksheets?|statements?)\b",re.I),
  "Possible additional record or attachment. A reference is not the record itself; review any identified candidate and the request scope."),
]
PERSON=re.compile(r"(?im:^\s*(?:name|signed by|prepared by|approved by|authorized by|custodian|request(?:er|or)|employee|director|manager|officer|witness|contact person)\s*:\s*)([A-Z][a-z][A-Za-z.'’-]*(?:\s+[A-Z][a-z][A-Za-z.'’-]*){1,3})")

def context(e,m):
    start=e.text.rfind("\n",0,m.start())+1
    end=e.text.find("\n",m.end());end=len(e.text) if end==-1 else end
    start=max(start,m.start()-120);end=min(end,m.end()+160)
    return e.text[start:end],start,end

def discover(production):
    index=defaultdict(set)
    for e in production:
        for token in identifiers(e.text):index[token].add((e.source_id,e.locator))
    signals=[];people=[]
    for e in production:
        for label,pattern,qualification in PATTERNS:
            for m in pattern.finditer(e.text):
                quote,a,b=context(e,m)
                related=[]
                if label=="related record reference":
                    for token in sorted(identifiers(quote)):
                        candidates=sorted((sid,loc) for sid,loc in index[token] if sid!=e.source_id)
                        related.append({"identifier":token,"candidate_locations":[{"source_id":sid,"locator":loc} for sid,loc in candidates],
                            "status":"RELATED CANDIDATES FOUND" if candidates else "NO OTHER EXACT TEXT REFERENCE IDENTIFIED"})
                signals.append({"kind":label,"source_id":e.source_id,"locator":e.locator,"quote":quote,
                    "start":a,"end":b,"qualification":qualification,"related_identifiers":related})
        for m in PERSON.finditer(e.text):
            quote,a,b=context(e,m)
            people.append({"name_candidate":m[1],"source_id":e.source_id,"locator":e.locator,"quote":quote,"start":a,"end":b,
                           "qualification":"Name/role candidate from an explicit label; verify identity and role."})
    return {"signals":signals,"people_candidates":people,
        "scope":"Explicit textual discovery hints only; open-ended AI analysis may identify further people, responsive records and anomalies. Blank visual signature lines, image-only redactions, handwriting and unrecognized layouts may require original-page review. No signal proves missing records, misconduct or a legal violation."}
