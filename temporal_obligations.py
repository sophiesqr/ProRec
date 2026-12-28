"""Source-grounded contract expiration/renewal screening. Leads, not legal findings."""
import re
from collections import defaultdict
from datetime import date,datetime

IDENT=r"[A-Z][A-Z0-9]*(?:-[A-Z0-9]+)+"
CONTRACT=re.compile(r"\b(?:contract|agreement)\s+("+IDENT+r")\b",re.I)
MONTHS=r"January|February|March|April|May|June|July|August|September|October|November|December|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec"
DATE=r"(?:\d{4}-\d{2}-\d{2}|(?:"+MONTHS+r")\s+\d{1,2},?\s+\d{4}|\d{1,2}\s+(?:"+MONTHS+r")\s+\d{4})"
DUE=[("expiration",re.compile(r"\b(?:expir(?:es|ation date)|term ends|terminates)\s*(?::|on|by)?\s*("+DATE+r")\b",re.I)),
     ("renewal deadline",re.compile(r"\b(?:must be renewed|shall be renewed|required to be renewed|renewal (?:deadline|due(?: date)?))\s*(?::|by|on|no later than)?\s*("+DATE+r")\b",re.I))]
RENEWAL_TITLE=re.compile(r"(?im)^\s*(?:(?:executed\s+)?(?:contract renewal|renewal agreement|renewed contract|contract extension|extension agreement|contract amendment)|amendment\s+[A-Z0-9-]+)\b")
AUTO=re.compile(r"\b(?:automatically renew\w*|automatic renewal|auto-renew\w*|unless .*?notice of (?:termination|nonrenewal))\b",re.I)

def parse_date(text):
    text=text.replace(",","").replace("Sept ","Sep ")
    for fmt in ("%Y-%m-%d","%B %d %Y","%b %d %Y","%d %B %Y","%d %b %Y"):
        try:return datetime.strptime(text,fmt).date()
        except ValueError:pass
    return None

def ref(e,match=None):
    return {"source_id":e.source_id,"locator":e.locator,"quote":match.group() if match else e.text,
        "start":match.start() if match else 0,"end":match.end() if match else len(e.text)}

def screen_temporal_obligations(requests,production,*,as_of=None):
    if as_of is None:as_of=date.today()
    if not isinstance(as_of,date):raise ValueError("Assessment date must be a date")
    groups=defaultdict(list)
    for e in production:groups[e.source_id].append(e)
    findings=[];seen=set()
    for source,units in groups.items():
        ids={m[1].upper() for e in units for m in CONTRACT.finditer(e.text) if any(c.isdigit() for c in m[1])}
        # Do not attach a deadline to one of several competing identifiers.
        if len(ids)!=1:continue
        ident=next(iter(ids))
        identity=next(ref(e,m) for e in units for m in CONTRACT.finditer(e.text) if m[1].upper()==ident)
        auto=[ref(e,m) for e in units for m in AUTO.finditer(e.text)]
        for e in units:
            for kind,pattern in DUE:
                for m in pattern.finditer(e.text):
                    due=parse_date(m[1])
                    if due is None or due>=as_of:continue
                    key=(source,ident,kind,due,e.locator,m.start())
                    if key in seen:continue
                    seen.add(key)
                    candidates=[]
                    for other,records in groups.items():
                        if other==source:continue
                        linked=[ref(u,h) for u in records for h in CONTRACT.finditer(u.text) if h[1].upper()==ident]
                        if not linked:continue
                        titles=[ref(u,h) for u in records for h in RENEWAL_TITLE.finditer(u.text)]
                        if titles:candidates.append({"source_id":other,"heading":titles[0],"contract_reference":linked[0]})
                    status=("RELATED RENEWAL OR EXTENSION CANDIDATE — REVIEW REQUIRED" if candidates else
                            "PAST DATE; NO IDENTIFIABLE RENEWAL OR EXTENSION IN SUPPLIED TEXT")
                    findings.append({"contract_identifier":ident,"kind":kind,"date":due.isoformat(),"as_of":as_of.isoformat(),
                        "status":status,"clause":ref(e,m),"identity_reference":identity,
                        "automatic_renewal_language":auto,"candidate_count":len(candidates),"renewal_candidates":candidates,
                        "qualification":"The supplied text does not establish whether the instrument expired without renewal, a renewal was not supplied or recognized, or the term was extended or renewed automatically. A related candidate is not proof of renewal.",
                        "followup":f"Request any renewal, extension, amendment, replacement agreement, and notices affecting contract {ident} after {due.isoformat()}, or clarification of its current term and the custodian's response. Confirm the original request covers these records."})
    return {"as_of":as_of.isoformat(),"findings":findings,
        "scope":"Explicitly dated expiration and mandatory renewal clauses in the supplied extracted production only. No findings of expiration, nonrenewal, withholding, legal compliance, or deliberate misconduct."}
