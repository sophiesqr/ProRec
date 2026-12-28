"""Local narrow financial arithmetic across explicit invoice/register identifiers.

No settlement, overpayment, authorization, contractual or legal inference. Only
structured, headed rows with signed amounts and recognized transaction labels;
separate registers are never summed. Ambiguity suppresses numerical conclusions.
"""
import json,re
from collections import defaultdict,Counter
from decimal import Decimal,InvalidOperation

SCOPE=("Candidate arithmetic from labeled invoices and structured register rows in locally extracted evidence. "
       "Amounts are in stated source units, no currency conversion. A register entry is not proof of funds settlement; duplicate, reversal, installment, credit, amendments and omitted records may affect interpretation. Separate registers are not added together. Verify originals, account scope and completeness.")
ROW=re.compile(r"^(?:sheet:(.+)/)?row:(\d+)$")
IDENT=r"[A-Za-z][A-Za-z0-9]*(?:[-_/][A-Za-z0-9]+)+"
INVOICE=re.compile(r"(?im)^\s*invoice(?:\s+(?:no\.?|number|id)\s*:?)?\s+("+IDENT+r")\b")
MONEY=r"\(?-?\$?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d{1,2})?\)?"
LABEL_AMOUNT=re.compile(r"(?im)^\s*(?:invoice amount|invoice total|total due|amount due|amount)\s*:\s*("+MONEY+r")\s*(?:test dollars|dollars|USD)?\s*$")

def amount(value):
    s=str(value or "").strip()
    if not re.fullmatch(MONEY,s):return None
    if s.startswith("(") != s.endswith(")"):return None
    if s.startswith("(") and "-" in s:return None
    try:
        v=Decimal(s.replace("$","").replace(",","").replace("(","-").replace(")",""))
        return v if v.is_finite() and abs(v)<=Decimal("1000000000000") else None
    except InvalidOperation:return None

def number(v):return format(v,".2f")
def ref(e):return {"source_id":e.source_id,"locator":e.locator,"quote":e.text[:1000]}
def id_value(value):
    s=str(value or "").strip().upper()
    return s if re.fullmatch(IDENT,s,re.I) and any(c.isdigit() for c in s) else None

def invoice_amounts(production):
    grouped=defaultdict(list)
    for e in production:grouped[e.source_id].append(e)
    records=defaultdict(list)
    def add(units):
        heads=[(m,e) for e in units for m in INVOICE.finditer(e.text)]
        amounts=[(amount(m[1]),e) for e in units for m in LABEL_AMOUNT.finditer(e.text)]
        ids={m[1].upper() for m,_ in heads}
        values={v for v,_ in amounts if v is not None}
        if len(ids)!=1 or len(values)!=1 or not heads or not amounts:return
        ident=next(iter(ids));v=next(iter(values))
        if v<0:return
        refs=[ref(heads[0][1]),ref(next(e for a,e in amounts if a==v))]
        if refs[0]==refs[1]:refs=refs[:1]
        if not any(r["value"]==v and r["refs"]==refs for r in records[ident]):records[ident].append({"value":v,"refs":refs})
    for units in grouped.values():
        # Many produced records may share one PDF; never combine distinct invoice
        # identifiers from separate pages into a source-wide total.
        for e in units:add([e])
        if len({m[1].upper() for e in units for m in INVOICE.finditer(e.text)})==1:add(units)
    return records

HEADERS={
 "tx":{"transaction","transaction id","transaction number","voucher","voucher id","voucher number","payment id","payment reference"},
 "invoice":{"invoice","invoice id","invoice number","bill id","bill number"},
 "amount":{"amount","payment amount","signed amount","transaction amount"},
 "kind":{"entry type","transaction type","payment type","type","note","description","status"},
}
def header(cells):
    normalized=[" ".join(re.sub(r"[^a-z0-9]+"," ",str(c or "").casefold()).split()) for c in cells]
    fields={}
    for key,names in HEADERS.items():
        matches=[i for i,c in enumerate(normalized) if c in names]
        if len(matches)>1:return None
        if matches:fields[key]=matches[0]
    return fields if all(k in fields for k in ("tx","amount","kind")) else None

def classify(kind,value):
    t=" ".join(str(kind or "").casefold().split())
    if re.fullmatch(r"(?:payment|debit|disbursement|payment issued|payment recorded|duplicate payment|duplicate disbursement|paid)",t):
        return "positive" if value>0 else None
    if re.fullmatch(r"(?:reversal(?: of "+IDENT+r")?|reversal settled|refund|credit|credit memo)",t,re.I):
        return "negative" if value<0 else None
    return None

def screen_finance(production):
    invoices=invoice_amounts(production);tables=defaultdict(list);findings=[];registers=[]
    for e in production:
        m=ROW.fullmatch(e.locator)
        if not m:continue
        try:cells=json.loads(e.text)
        except (ValueError,TypeError):continue
        if isinstance(cells,list):tables[(e.source_id,m[1] or "CSV rows")].append((int(m[2]),cells,e))
    for (sid,sheet),rows in sorted(tables.items()):
        rows.sort(key=lambda x:x[0])
        # Only a structured table with a single unambiguous header shape.
        heads=[(i,fields) for i,(_,cells,e) in enumerate(rows) if (fields:=header(cells))]
        if not heads or any(f!=heads[0][1] for _,f in heads):continue
        first,fields=heads[0];head_ref=ref(rows[first][2]);entries=[];unparsed=0
        for rownum,cells,e in rows[first+1:]:
            if header(cells):continue
            if len(cells)<=max(fields.values()):unparsed+=1;continue
            tx=id_value(cells[fields["tx"]]);value=amount(cells[fields["amount"]])
            kind=str(cells[fields["kind"]] or "")
            disposition=classify(kind,value) if value is not None else None
            if not tx or value is None or disposition is None:unparsed+=1;continue
            invoice=id_value(cells[fields["invoice"]]) if "invoice" in fields else None
            reversal=re.search(r"(?i)\breversal of ("+IDENT+r")\b",kind)
            entries.append({"tx":tx,"invoice":invoice,"value":value,"kind":kind,"disposition":disposition,
                            "reversal_of":reversal[1].upper() if reversal else None,"ref":ref(e)})
        dup={t for t,n in Counter(e["tx"] for e in entries).items() if n>1}
        registers.append({"source_id":sid,"sheet":sheet,"header":head_ref,"recognized_rows":len(entries),"unparsed_rows":unparsed,
                          "duplicate_transaction_ids":sorted(dup)})
        grouped=defaultdict(list)
        for e in entries:
            if e["invoice"]:grouped[e["invoice"]].append(e)
        for ident,items in sorted(grouped.items()):
            if any(e["tx"] in dup for e in items):
                findings.append({"kind":"Repeated register transaction identifier — arithmetic withheld","invoice_id":ident,"source_id":sid,"sheet":sheet,
                    "summary":"Repeated transaction identifier(s) prevent a reliable signed-row total; check repeated exports, versions or ledger entries.",
                    "references":[head_ref]+[e["ref"] for e in items if e["tx"] in dup],"amounts":{}})
                continue
            positives=[e for e in items if e["disposition"]=="positive"]
            negatives=[e for e in items if e["disposition"]=="negative"]
            if not positives:continue
            by_tx={e["tx"]:e for e in positives};offsets=[];used_originals=set()
            for neg in negatives:
                original=by_tx.get(neg["reversal_of"])
                if original and original["tx"] not in used_originals and neg["value"]==-original["value"]:
                    offsets.append([original["tx"],neg["tx"]]);used_originals.add(original["tx"])
            gross=sum((e["value"] for e in positives),Decimal(0));credits=sum((e["value"] for e in negatives),Decimal(0));net=gross+credits
            candidates=invoices.get(ident,[]);values={c["value"] for c in candidates};invoice_value=next(iter(values)) if len(values)==1 else None
            if len(positives)<2 and not negatives and (invoice_value is None or net==invoice_value):continue
            amounts={"positive_entries":number(gross),"negative_entries":number(credits),"signed_register_total":number(net)}
            refs=[head_ref]+[e["ref"] for e in items]
            if invoice_value is not None:
                amounts["labeled_invoice_amount"]=number(invoice_value);amounts["delta_register_total_minus_invoice"]=number(net-invoice_value)
                refs+=candidates[0]["refs"]
            if offsets:
                title="Explicit reversal offset — inspect signed register entries"
                summary=f"Register records {len(positives)} positive entries and {len(negatives)} negative entries for invoice {ident}. Exact equal-and-opposite reversal link(s): "+", ".join(a+" → "+b for a,b in offsets)+"."
            elif len(positives)>1:
                title="Multiple positive register entries — check installments or duplication"
                summary=f"{len(positives)} positive entries for invoice {ident}; do not conclude duplicate payment without settlement, reversal and installment evidence."
            else:
                title="Signed register and invoice amount comparison"
                summary=f"Register entries for invoice {ident} require reconciliation with the labeled invoice amount and supporting records."
            if len(negatives)>len(offsets):summary+=f" {len(negatives)-len(offsets)} negative row(s) lack a unique explicit equal-and-opposite reference in this invoice group; verify the original records."
            if unparsed:summary+=f" {unparsed} row(s) in this register were not classified; the total is not exhaustive."
            summary+=" Signed arithmetic covers recognized rows only; it is not verified settlement."
            if len(values)>1:summary+=" Multiple differing invoice amounts were found; no single invoice amount compared."
            findings.append({"kind":title,"invoice_id":ident,"source_id":sid,"sheet":sheet,"summary":summary,
                           "amounts":amounts,"references":refs,"matched_reversals":offsets})
    return {"scope":SCOPE,"registers":registers,"findings":findings}
