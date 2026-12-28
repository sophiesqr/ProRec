"""Narrow record-identified procurement chronology and counterevidence leads.

Compare only explicit purchase-order and approval date statements, with exact
order/contract identifier links. No inference of actual authorization or legality.
"""
import re
from collections import defaultdict
from datetime import date
from event_timelines import DATE_PATTERN,parse_mentioned_date

SCOPE=("Local screening of explicit purchase-order and procurement-approval date statements. Exact shared identifiers are candidate links, not verified transaction identity. "
       "A later approval date may reflect a different approval, ratification, correction or recording delay; an earlier approval may exist outside reviewed text. No conclusion of unauthorized spending, procurement breach or intentional wrongdoing.")
IDENT=r"[A-Za-z][A-Za-z0-9]*(?:[-_/][A-Za-z0-9]+)+"
ORDER=re.compile(r"(?im)^\s*(?:purchase order|PO)\b\s*(?:no\.?|number|id)?\s*[:#]?\s*("+IDENT+r")\b([^\n]*)")
APPROVAL=re.compile(r"(?im)^\s*(?:procurement approval|purchase approval|order approval|authorization record)\b\s*(?:no\.?|number|id)?\s*[:#]?\s*("+IDENT+r")\b([^\n]*)")
CONTRACT=re.compile(r"(?i)\bcontract\b\s*(?:no\.?|number|id)?\s*[:#]?\s*("+IDENT+r")\b")
ORDERDATE=re.compile(r"(?im)^\s*(?:purchase order|order|PO)(?:\s+"+IDENT+r")?\s+(?:dated|date\s*:|entered(?: on)?|issued(?: on)?|created(?: on)?)\s*[:]?\s*("+DATE_PATTERN.pattern+r")")
APPROVALDATE=re.compile(r"(?im)^\s*(?:approved(?: on)?|approval date\s*:|authorization date\s*:)\s*("+DATE_PATTERN.pattern+r")")
DRAFT=re.compile(r"\b(?:draft|proposed|unsigned|void(?:ed)?|cancel(?:led|ed)|not approved|pending)\b",re.I)
def ref(e,m):
    return {"source_id":e.source_id,"locator":e.locator,"start":m.start(),"end":m.end(),"quote":m.group()}

def extract_records(production):
    grouped=defaultdict(list)
    for e in production:grouped[e.source_id].append(e)
    records={}
    for sid,units in grouped.items():
        def candidate(parts):
            orders=[(e,m) for e in parts for m in ORDER.finditer(e.text)]
            approvals=[(e,m) for e in parts for m in APPROVAL.finditer(e.text)]
            # Approval records may explicitly name a purchase order as a
            # reference as well. An approval heading takes precedence only if
            # there is one unique explicit approval identifier.
            kind="approval" if approvals else "order"
            heads=approvals or orders
            ids={m[1].upper() for e,m in heads}
            if len(ids)!=1 or any(DRAFT.search(m[2]) for e,m in heads):return
            if any(re.search(r"(?im)^\s*(?:status\s*:\s*(?:draft|proposed|pending|not approved|void)|this (?:record|approval) is (?:a )?(?:draft|pending|not approved))\b",e.text) for e in parts):return
            if kind=="approval" and orders and any(ORDERDATE.search(e.text) for e in parts):return # distinct order record in same source
            pattern=APPROVALDATE if kind=="approval" else ORDERDATE
            dates=[]
            for e in parts:
                for m in pattern.finditer(e.text):
                    parsed,precision=parse_mentioned_date(m[1])
                    if parsed and precision=="day precision":dates.append((parsed,ref(e,m)))
            given={d for d,_ in dates}
            if len(given)!=1:return
            contracts={m[1].upper() for e in parts for m in CONTRACT.finditer(e.text)}
            order_refs={m[1].upper() for e,m in orders} if kind=="approval" else set()
            identity=next(iter(ids));day=next(iter(given))
            if len(contracts)>1 or len(order_refs)>1:return
            refs=[ref(*heads[0]),dates[0][1]]
            for e in parts:
                for m in CONTRACT.finditer(e.text):
                    if m[1].upper() in contracts:refs.append(ref(e,m));break
                if refs and contracts and any("contract" in r["quote"].lower() for r in refs[2:]):break
            if kind=="approval" and order_refs:refs.append(ref(*orders[0]))
            unique={(r["source_id"],r["locator"],r["start"],r["end"]):r for r in refs}
            key=(sid,kind,identity,day,tuple(sorted(contracts)),tuple(sorted(order_refs)))
            records[key]={"kind":kind,"record_id":identity,"date":day,"source_id":sid,
                          "contract_id":next(iter(contracts),None),"order_reference":next(iter(order_refs),None),
                          "references":list(unique.values())}
        # One page can contain an entire record; source-wide comparison is
        # attempted only when one heading kind/id can be isolated. Prefer
        # source-wide explicit links rather than a page with no link.
        raw_heads=[(e,m) for e in units for pat in (ORDER,APPROVAL) for m in pat.finditer(e.text)]
        if len({m[1].upper() for e,m in raw_heads})==1 or len({m[1].upper() for e in units for m in APPROVAL.finditer(e.text)})==1:
            before=len(records);candidate(units)
            if len(records)>before:continue
        for e in units:candidate([e])
    return list(records.values())

def screen(production):
    records=extract_records(production);orders=[x for x in records if x["kind"]=="order"];approvals=[x for x in records if x["kind"]=="approval"];findings=[]
    for order in orders:
        direct=[a for a in approvals if a["order_reference"]==order["record_id"] and (not a["contract_id"] or not order["contract_id"] or a["contract_id"]==order["contract_id"])]
        contract=order["contract_id"]
        # Contract-only association is weaker and ambiguous when multiple
        # different order identifiers are linked to that same contract.
        contract_orders={x["record_id"] for x in orders if contract and x["contract_id"]==contract}
        shared=[a for a in approvals if contract and a["contract_id"]==contract and not a["order_reference"]] if len(contract_orders)==1 else []
        related=direct+shared
        if not related:continue
        later=[a for a in related if a["date"]>order["date"]]
        earlier=[a for a in related if a["date"]<=order["date"]]
        if not later:continue
        later.sort(key=lambda a:(a["order_reference"]!=order["record_id"],a["date"]))
        comparison=later[0];basis="Exact purchase-order reference" if comparison["order_reference"]==order["record_id"] else "Shared contract identifier only; confirm same transaction"
        delta=(date.fromisoformat(comparison["date"])-date.fromisoformat(order["date"])).days
        # Conflicting date versions of the same order prevent a definitive span.
        versions=sorted({x["date"] for x in orders if x["record_id"]==order["record_id"]})
        if len(versions)>1:continue
        label="Later approval date with earlier or same-day approval candidate" if earlier else "Purchase-order date precedes a related recorded approval date"
        refs=order["references"]+comparison["references"]+[r for a in earlier for r in a["references"]]
        findings.append({"kind":label,"order_id":order["record_id"],"contract_id":contract,
                         "order_date":order["date"],"approval_record_id":comparison["record_id"],"approval_date":comparison["date"],"calendar_days":delta,
                         "link_basis":basis,"earlier_or_same_day_approvals":[{"record_id":a["record_id"],"date":a["date"]} for a in earlier],
                         "other_later_approvals":[{"record_id":a["record_id"],"date":a["date"]} for a in later[1:]],
                         "references":list({(r["source_id"],r["locator"],r["start"],r["end"]):r for r in refs}.values()),
                         "qualification":"Verify the original purchase order, approval type, same transaction, earlier approvals and amendments. Date ordering is not proof of unauthorized procurement."})
    # Repeated copies of an order or approval are not separate events.
    unique={}
    for finding in findings:
        key=tuple(finding[k] for k in ("order_id","order_date","approval_record_id","approval_date","link_basis"))
        if key not in unique:unique[key]=finding;continue
        previous=unique[key]
        previous["references"]=list({(r["source_id"],r["locator"],r["start"],r["end"]):r for r in previous["references"]+finding["references"]}.values())
        for key2 in ("earlier_or_same_day_approvals","other_later_approvals"):
            previous[key2]=list({(r["record_id"],r["date"]):r for r in previous[key2]+finding[key2]}.values())
    return {"scope":SCOPE,"recognized_orders":len(orders),"recognized_approvals":len(approvals),"findings":list(unique.values())}
