"""Evidence-linked underlying-event and records-investigation date timelines.
Dates are source statements or mentions, never silently promoted to verified events.
"""
import json,re
from collections import defaultdict
from datetime import date,datetime

MONTHS=r"January|February|March|April|May|June|July|August|September|October|November|December|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec"
DATE_PATTERN=re.compile(r"(?<![\w-])(?:\d{4}-\d{2}-\d{2}|\d{1,2}/\d{1,2}/\d{4}|(?:"+MONTHS+r")\s+\d{1,2},?\s+\d{4}|\d{1,2}\s+(?:"+MONTHS+r")\s+\d{4}|(?:"+MONTHS+r")\s+\d{4})(?![\w/-])",re.I)

# Ordered phrases prioritize specific events over general keywords.
PROCESS=[
 ("Request sent/submitted (stated)",r"\b(?:records? request|request)\b.{0,55}\b(?:sent|submitted|transmitted|emailed|filed)\b|\b(?:sent|submitted|transmitted|emailed|filed)\b.{0,55}\b(?:records? request|request)\b"),
 ("Request received (stated)",r"\b(?:records? request|request)\b.{0,45}\breceived\b|\breceived\b.{0,45}\brequest\b"),
 ("Production sent/provided (stated)",r"\b(?:production|records?\s+production|records|documents)\b.{0,50}\b(?:sent|provided|produced|transmitted|released|delivered)\b|\b(?:sent|provided|produced|transmitted|released|delivered)\b.{0,50}\b(?:production|records|documents)\b"),
 ("Production received (stated)",r"\b(?:production|records|documents)\b.{0,50}\breceived\b|\breceived\b.{0,50}\b(?:production|records|documents)\b"),
 ("Follow-up communication date",r"\b(?:follow[- ]?up|supplemental request|reminder)\b"),
 ("Correspondence document date",r"\b(?:response|correspondence|email|letter|memorandum|transmittal)\s+(?:dated|date\s*:)|\b(?:response|correspondence)\b"),
 ("Request document date",r"\b(?:public records request|records request|request)\s+(?:dated|date\s*:)")
]
EVENTS=[
 ("Contract signature/execution date (stated)",r"\b(?:contract|agreement|instrument)\b.{0,60}\b(?:signed|executed)\b|\b(?:signature|execution)\s+date\b|\b(?:signed|executed)\s+(?:on|by)\b"),
 ("Effective date (stated)",r"\b(?:effective(?: date)?|commences?)\b"),
 ("Contract expiration date (stated)",r"\b(?:expir(?:es|ation)|term ends|terminates)\b"),
 ("Renewal/extension date or deadline (stated)",r"\b(?:renewal|renewed|extension|extended)\b"),
 ("Amendment/change order date (stated)",r"\b(?:amendment|change order|variation)\b"),
 ("Purchase/order date (stated)",r"\b(?:purchase(?:d| order| date)?|ordered)\b"),
 ("Invoice document date",r"\b(?:invoice|bill)\b.{0,50}\b(?:dated|date\s*:|issued)\b|\b(?:invoice|bill)\s+[A-Z0-9-]+,?\s+(?:dated|date)\b"),
 ("Payment/settlement date (stated)",r"\b(?:paid|payment (?:date|released|made|authorized)|settlement|cleared|disbursed|payment received)\b"),
 ("Approval/acceptance/inspection date (stated)",r"\b(?:approved|approval|accepted|acceptance|inspection|inspected|authorized)\b"),
 ("Performance/delivery date (stated)",r"\b(?:work commenced|completed|delivered|delivery date|performance date)\b"),
]
SCOPE=re.compile(r"\b(?:records? from|records? between|date range|for the period|since|through|between)\b",re.I)

def parse_mentioned_date(raw):
    text=raw.strip().replace(",","").replace("Sept ","Sep ")
    if "/" in text:
        a,b,y=map(int,text.split("/"))
        if a<=12 and b<=12 and a!=b:return None,"ambiguous numeric date"
        try:return date(y,a,b).isoformat(),"day precision"
        except ValueError:
            try:return date(y,b,a).isoformat(),"day precision; non-US ordering inferred from impossible month"
            except ValueError:return None,"invalid date"
    for fmt in ("%Y-%m-%d","%B %d %Y","%b %d %Y","%d %B %Y","%d %b %Y"):
        try:return datetime.strptime(text,fmt).date().isoformat(),"day precision"
        except ValueError:pass
    for fmt in ("%B %Y","%b %Y"):
        try:return datetime.strptime(text,fmt).strftime("%Y-%m"),"month precision; day unspecified"
        except ValueError:pass
    return None,"unparsed date"

def near_patterns(context,patterns):
    return next((label for label,pat in patterns if re.search(pat,context,re.I)),None)

def table_transaction_event(e,date_text):
    """Only explicit transaction labels in a structured source row.
    A register entry is not proof that funds settled or an invoice was paid.
    Rows with multiple date cells still need review because the date role is unclear.
    """
    if not (e.locator.startswith("sheet:") and "/row:" in e.locator or e.locator.startswith("row:")):
        return None
    try:cells=json.loads(e.text)
    except (TypeError,ValueError):return None
    if not isinstance(cells,list) or sum(len(list(DATE_PATTERN.finditer(str(v)))) for v in cells)!=1:
        return None
    if not any(str(v).strip()==date_text for v in cells):return None
    labels=[str(v).strip().casefold() for v in cells]
    kinds={
        "Payment-register entry (stated; settlement unverified)":r"payment|disbursement|payment issued|payment recorded|duplicate disbursement|duplicate payment",
        "Reversal or credit entry (stated; settlement unverified)":r"reversal(?: of [a-z0-9-]+)?|reversal settled|credit(?: memo)?|refund|void",
        "Debit entry (stated; purpose unverified)":r"debit",
    }
    candidates={kind for kind,pat in kinds.items() if any(re.fullmatch(pat,label) for label in labels)}
    return next(iter(candidates)) if len(candidates)==1 else None

def requested_scope_positions(text,role):
    """Identify explicit requested-date ranges before event-keyword matching.
    Copied request text in correspondence is also scope, not a production event.
    Keep every original date in the detailed date-review ledger.
    """
    dates=list(DATE_PATTERN.finditer(text));scope=set()
    connector=re.compile(r"^\s*(?:,?\s*)?(?:to|through|and|until|[-–—])\s*$",re.I)
    range_intro=re.compile(r"\b(?:between|from|since|date range|(?:for|during|applicable to|applicable for) (?:any |the )?period)\b",re.I)
    request_like=re.compile(r"\b(?:any|all|each)(?:\s+[A-Za-z-]+){0,2}\s+(?:documents?|records?|communications?|emails?|invoices?)\b|\b(?:requested|request scope|responsive records?)\b",re.I)
    for i,first in enumerate(dates[:-1]):
        second=dates[i+1]
        if second.start()-first.end()>60 or not connector.match(text[first.end():second.start()]):continue
        before=text[max(0,first.start()-180):first.start()]
        after=text[second.end():second.end()+150]
        if range_intro.search(before) and (role=="request" or request_like.search(before) or re.search(r"\b(?:referencing|memorializing|constituting|concerning)\b",after,re.I) and request_like.search(text[max(0,first.start()-300):first.start()])):
            scope.update((first.start(),second.start()))
    return scope

def timelines(requests,production,manifest):
    roles={d["id"]:d["role"] for d in manifest.get("documents",[])}
    result={"underlying_events":[],"records_investigation":[],"dates_for_review":[]}
    seen=set();request_ids={e.source_id for e in requests}
    for e in list(requests)+list(production):
        role=roles.get(e.source_id,"request" if e.source_id in request_ids else "production")
        scope_positions=requested_scope_positions(e.text,role)
        for m in DATE_PATTERN.finditer(e.text):
            key=(e.source_id,e.locator,m.start(),m.end())
            if key in seen:continue
            seen.add(key)
            # Keep exact line context, bounded around the date, not unrelated distant text.
            a=max(e.text.rfind("\n",0,m.start())+1,m.start()-190)
            b=e.text.find("\n",m.end());b=len(e.text) if b==-1 else b
            b=min(b,m.end()+190);context=e.text[a:b]
            normalized,precision=parse_mentioned_date(m.group())
            earlier=[x for x in DATE_PATTERN.finditer(e.text,a,m.start())]
            later=DATE_PATTERN.search(e.text,m.end(),b)
            # Bound event context midway between neighboring dates to avoid assigning
            # one event to every date in a sentence. All date mentions remain in the ledger.
            left=max(a,m.start()-105,(earlier[-1].end()+m.start())//2 if earlier else a)
            right=min(b,m.end()+65,(m.end()+later.start())//2 if later else b)
            local=e.text[left:right]
            process=near_patterns(local,PROCESS)
            underlying=table_transaction_event(e,m.group()) or near_patterns(local,EVENTS)
            # A request's date range is scope, not evidence that an event occurred.
            if m.start() in scope_positions or role=="request" and SCOPE.search(local) and not process:
                timeline="dates_for_review";label="Requested scope date; not an event"
            elif process and (role=="request" or not underlying):
                timeline="records_investigation";label=process
            elif underlying and role!="request":
                timeline="underlying_events";label=underlying
            elif role=="request" and re.search(r"\brequest\b",local,re.I):
                timeline="dates_for_review";label="Possible request-related date; purpose unverified"
            else:
                timeline="dates_for_review";label="Date mention; relevance or event type unverified"
            if normalized is None:
                timeline="dates_for_review";label+=" — "+precision
            if precision!="day precision" and timeline!="dates_for_review":
                # Month-level mentions and unusual numeric order need explicit review.
                timeline="dates_for_review";label+=" — "+precision
            entry={"date":normalized,"date_text":m.group(),"precision":precision,"event":label,
                   "source_id":e.source_id,"locator":e.locator,"start":m.start(),"end":m.end(),
                   "context":context,"context_start":a,"context_end":b,"source_role":role,
                   "status":"REVIEW REQUIRED" if timeline=="dates_for_review" else "SOURCE-STATED DATE — VERIFY EVENT AND RELEVANCE"}
            result[timeline].append(entry)
    for rows in result.values():rows.sort(key=lambda r:(r["date"] is None,r["date"] or "",r["source_id"],r["locator"],r["start"]))
    return {**result,"scope":"Chronologies of dates appearing in supplied extracted text. Document dates are not automatically transmission, receipt, production, execution or payment dates. Ambiguous or potentially relevant dates remain listed for review. Links and event meanings require independent verification."}
