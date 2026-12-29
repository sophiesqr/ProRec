"""Curated fictional Alder Bay case. No real entities, uploads, or model calls.

Every record below is fabricated for portfolio demonstration. Preserve the
separate 24-file model-quality benchmark as its original reproducible fixture.
"""
import json

# Keep individual source units and their literal wording stable for inspection.
RECORDS = {
    "SYN-REQUEST": ("01_records_request.txt", [
        "Public records request sent on December 8, 2026, to the fictional Alder Bay Facilities Bureau. Records as available through the response date.",
        "1. Executed waterfront maintenance contract AB-240 including all signatures and exhibits.",
        "2. All amendments or renewals extending AB-240 beyond November 30, 2026.",
        "3. Invoice IV-781, itemized charges and supporting authorization.",
        "4. Payment voucher PV-410 and evidence of settlement for IV-781.",
        "5. All inspection reports and service acceptance for work under AB-240.",
        "6. All correspondence concerning the invoice discrepancy and renewal of AB-240.",
        "7. All purchase orders, procurement approvals and bid evaluations for AB-240.",
        "8. All payment register entries and adjustments for invoices IV-781 and IV-782."
    ]),
    "SYN-CONTRACT": ("02_maintenance_contract.txt", [
        "Waterfront lighting maintenance agreement AB-240, Alder Bay Facilities Bureau and fictional vendor Lantern Field Services.",
        "Effective date: June 1, 2026. The agreement expires November 30, 2026. Written renewal signed before expiration required for additional work.",
        "Maximum compensation: $18,000. Additional work requires written authorization before performance.",
        "Scope: monthly inspections and lighting maintenance. Exhibit A contains the work schedule.",
        "Authorized by: Jordan Vale, Facilities Director.",
        "Agency signature: [blank]",
        "Vendor signature: Morgan Reed. Entire Exhibit A is not attached to this copy."
    ]),
    "SYN-ORDER": ("03_work_order.txt", [
        "Work order WO-519, issued November 18, 2026 under contract AB-240.",
        "Approved by: Jordan Vale.",
        "Work description: replacement of three control units; estimated amount $1,800.",
        "See change order CO-106 for supplemental authorization. Purchase order PO-519 is the accounting reference."
    ]),
    "SYN-INVOICE": ("04_vendor_invoice.txt", [
        "Invoice IV-781 dated December 5, 2026, referencing AB-240 and WO-519.",
        "Service period: November 21, 2026 through December 3, 2026.",
        "Maintenance charges: $17,400. Replacement control units: $2,400. Total: $19,800.",
        "Invoice total: $19,800",
        "Invoice is a demand for payment, not proof that payment was made."
    ]),
    "SYN-INSPECT": ("05_inspection_log.txt", [
        "Inspection report IL-302 dated November 25, 2026; AB-240, WO-519.",
        "Inspected by: Casey Brook. Three control units replaced; one requires retesting.",
        "Service acceptance: [blank]",
        "Follow-up inspection report required after retest. Photos PH-302 referenced."
    ]),
    "SYN-MAIL": ("06_internal_email.txt", [
        "Internal email dated December 7, 2026. From: Casey Brook. To: Jordan Vale.",
        "IV-781 exceeds the original AB-240 ceiling. Please confirm whether CO-106 was approved and send the signed renewal.",
        "Payment approval should be held pending confirmation. The voucher PV-410 is listed in the accounting system.",
        "Related follow-up email sent December 9, 2026, referenced but not attached."
    ]),
    "SYN-REPLY": ("07_custodian_response.txt", [
        "Public records response correspondence dated December 14, 2026.",
        "Records production sent December 14, 2026: initial contract, work order, invoice IV-781, inspection log and December 7 email.",
        "Accounting references PV-410, but the voucher and settlement evidence were not enclosed in this initial production.",
        "One email supplied; search for additional correspondence remains in progress.",
        "Custodian: Riley Stone."
    ]),
    "SYN-FOLLOW": ("08_follow_up_request.txt", [
        "Supplemental records request sent December 16, 2026. Request received December 17, 2026, according to acknowledgment.",
        "1. Executed change order CO-106 and any further price or term amendment.",
        "2. Signed renewal for AB-240 and any authorization of work after November 30, 2026.",
        "3. Exhibit A and the completed agency signature page for AB-240.",
        "4. Retest report IL-303, photographs PH-302 and final signed acceptance.",
        "5. December 9 email and all attachments concerning IV-781, IV-782 and PO-519.",
        "6. Bid evaluation notes and scoring rationale for award AB-240."
    ]),
    "SYN-AMEND": ("09_executed_change_order.txt", [
        "Executed change order CO-106, contract AB-240, work order WO-519, signed November 27, 2026.",
        "Original maximum compensation: $18,000; revised maximum compensation: $19,500.",
        "Approved increase: $1,500 for additional control-unit work.",
        "CO-106 changes compensation only. Expiration November 30, 2026 remains unchanged.",
        "Signed: Jordan Vale; Morgan Reed."
    ]),
    "SYN-PO": ("10_purchase_order.txt", [
        "Purchase order PO-519 for contract AB-240.",
        "Purchase order entered on November 18, 2026.",
        "Amount: $1,800; buyer: Procurement Analyst Avery Wells.",
        "Refers to WO-519 and authorization AP-519."
    ]),
    "SYN-EARLY": ("11_pre_authorization.txt", [
        "Procurement approval AP-518 for contract AB-240.",
        "Purchase order PO-519",
        "Approved on November 17, 2026.",
        "Preliminary authorization for an amount not exceeding $1,800; final scope and payment approval separate.",
        "Approved by: Avery Wells."
    ]),
    "SYN-LATE": ("12_final_approval.txt", [
        "Procurement approval AP-519 for contract AB-240.",
        "Purchase order PO-519",
        "Approved on November 26, 2026.",
        "Final procurement approval recorded after initial purchase order; references preliminary AP-518.",
        "Signed: Jordan Vale."
    ]),
    "SYN-SECOND": ("13_second_invoice.txt", [
        "Invoice IV-782 dated December 6, 2026, under contract AB-240.",
        "Invoice total: $600",
        "Additional December emergency inspection at the same site; no separate written authorization is attached.",
        "Vendor: Lantern Field Services."
    ]),
    "SYN-REGISTER": ("14_payment_register.csv", [
        ["Transaction ID","Invoice ID","Signed Amount","Transaction Type","Posting date"],
        ["PV-410","IV-781","19800","Payment recorded","2026-12-10"],
        ["PV-411","IV-781","19800","Duplicate disbursement","2026-12-11"],
        ["RV-411","IV-781","-19800","Reversal of PV-411","2026-12-12"],
        ["PV-412","IV-782","450","Payment recorded","2026-12-13"]
    ]),
    "SYN-BANK": ("15_bank_confirmation.txt", [
        "Transaction confirmation dated December 13, 2026, covering voucher PV-411 and reversal RV-411 only.",
        "Debit recorded December 11, 2026: PV-411, $19,800.",
        "Reversal settled December 12, 2026: RV-411, $19,800 credit, offsets PV-411.",
        "This confirmation is limited to the identified reversal pair; it does not establish settlement for PV-410 or PV-412."
    ]),
    "SYN-VOUCHER": ("16_voucher_pv410.txt", [
        "Payment voucher PV-410 for invoice IV-781; contract AB-240.",
        "Voucher amount: $19,800; posting date December 10, 2026.",
        "Approval recorded: Dana Finch, Finance Supervisor.",
        "Bank trace number: [blank]",
        "Voucher is an accounting authorization, not a bank settlement record."
    ]),
    "SYN-RETEST": ("17_retest_report.txt", [
        "Inspection report IL-303, dated December 2, 2026; contract AB-240 and work order WO-519.",
        "Casey Brook records that the previously failed control unit passed a retest.",
        "Photos PH-302 referenced as an attachment; no photos attached to supplied copy.",
        "Final agency acceptance signature: [blank]"
    ]),
    "SYN-RENEWAL": ("18_renewal_draft.txt", [
        "DRAFT renewal RN-107, contract AB-240, prepared November 28, 2026.",
        "Proposed extension December 1, 2026 through January 31, 2027.",
        "Status: DRAFT; not executed or approved.",
        "Agency signature: [blank]. Vendor signature: [blank]",
        "No evidence of effective extension is supplied in this draft."
    ]),
    "SYN-BID": ("19_bid_summary.txt", [
        "Bid evaluation BE-240 for contract AB-240, dated May 20, 2026.",
        "Lantern Field Services: score 89; Harbor Beacon Works: score 84.",
        "Award recommended to Lantern Field Services.",
        "Reviewer comments: [REDACTED]. Individual scoring notes not attached."
    ]),
    "SYN-MINUTES": ("20_award_minutes.txt", [
        "Facilities committee minutes dated May 22, 2026. Agenda item AB-240.",
        "Board approved staff award recommendation after considering BE-240.",
        "Minutes refer to individual scoring sheets BE-241 and BE-242, not attached.",
        "No price amendment or later renewal authorization appears in these minutes."
    ]),
    "SYN-SECOND-PROD": ("21_supplemental_production.txt", [
        "Supplemental production sent December 20, 2026, following supplemental request received December 17, 2026.",
        "Enclosures: CO-106, AP-518, AP-519, PO-519, IV-782, payment register, limited bank confirmation, PV-410, IL-303, draft RN-107, BE-240 and committee minutes.",
        "Exhibit A, signed renewal, bank settlement evidence for PV-410 and final acceptance remain under search.",
        "The bureau located no photographs PH-302 in the initial inspection-file search; another search is pending.",
        "December 9 email located, but attachment CO-107 not located. Individual scoring notes BE-241 and BE-242 are not enclosed.",
        "No final determination concerning existence or exemptions for outstanding items has been supplied."
    ]),
    "SYN-MAIL2": ("22_december_9_email.txt", [
        "Internal email dated December 9, 2026. From: Dana Finch. To: Jordan Vale.",
        "Please check the $300 excess of IV-781 over revised ceiling in CO-106.",
        "Attachment CO-107 described as an additional draft price adjustment; attachment not included in supplied email.",
        "The email does not indicate whether CO-107 was executed."
    ]),
    "SYN-ACK": ("23_request_acknowledgment.txt", [
        "Custodian acknowledgment dated December 17, 2026.",
        "Supplemental request received December 17, 2026 and routed to finance and facilities.",
        "No response to this request predates receipt."
    ]),
    "SYN-FINAL": ("24_search_status.txt", [
        "Search status correspondence dated December 23, 2026.",
        "Search continues for original executed AB-240, signed RN-107, Exhibit A, PH-302, CO-107 and evaluation records.",
        "Finance has not yet supplied a settlement record for PV-410 or an explanation of the partial $450 register entry for IV-782.",
        "The custodian has not represented that the outstanding records do not exist."
    ]),
    "SYN-DECOY": ("25_unrelated_vendor_contract.txt", [
        "Separate contract AB-245, Alder Bay Facilities Bureau and Lantern Field Services, executed June 15, 2026.",
        "Maximum compensation: $6,000. Automatic renewal language applies to AB-245 only.",
        "Scope: street-sign replacement, not waterfront lighting.",
        "Vendor account is shared, but the instrument covers a different project."
    ]),
    "SYN-ESTIMATE": ("26_revised_vendor_estimate.txt", [
        "Revised estimate ES-519 dated November 24, 2026, for WO-519 and contract AB-240.",
        "Original estimate $1,800; revised replacement control-unit estimate $2,400.",
        "Prepared by Morgan Reed; no agency acceptance signature.",
        "Estimate does not independently amend the contract ceiling."
    ]),
}
REQUEST_IDS = {"SYN-REQUEST","SYN-FOLLOW"}
CORRESPONDENCE_IDS = {"SYN-REPLY","SYN-SECOND-PROD","SYN-ACK","SYN-FINAL"}

def units(sid):
    """Structured CSV rows retain row locators; all other excerpts use lines."""
    for i,line in enumerate(RECORDS[sid][1],1):
        if sid=="SYN-REGISTER":
            yield f"row:{i}",json.dumps(line,ensure_ascii=False)
        else:
            yield f"line:{i}",line

def role(sid):
    return "request" if sid in REQUEST_IDS else "correspondence" if sid in CORRESPONDENCE_IDS else "production"

def cite(sid,*positions):
    prefix="row" if sid=="SYN-REGISTER" else "line"
    return "; ".join(f"[Source: {sid} | Locator: {prefix}:{n}]" for n in positions)

def refs(*sources):
    return "; ".join(cite(sid,*positions) for sid,*positions in sources)

def table(headers,rows):
    return "\n".join(["| "+" | ".join(headers)+" |","|"+"---|"*len(headers)]+["| "+" | ".join(str(x) for x in row)+" |" for row in rows])

# Each row names the exact source request item and its evidence, independently
# of the matching contract or invoice. No inference of overall fulfillment.
ROWS=[
 ("Original item 1","SYN-REQUEST",2,"INCOMPLETE RECORD","SYN-CONTRACT","Exhibit A and agency signature missing from supplied copy.","Obtain complete executed instrument.",cite("SYN-CONTRACT",4,6,7)),
 ("Original item 2","SYN-REQUEST",3,"NOT PRODUCED","SYN-RENEWAL; SYN-AMEND","Draft renewal is explicitly unexecuted; change order preserves original term.","Obtain signed extension or confirm search scope.",refs(("SYN-AMEND",4),("SYN-RENEWAL",3,4),("SYN-FINAL",2))),
 ("Original item 3","SYN-REQUEST",4,"PARTIALLY PRODUCED","SYN-INVOICE; SYN-ORDER; SYN-AMEND; SYN-ESTIMATE","Invoice and estimate supplied; remaining $300 over revised ceiling unexplained.","Obtain any further executed authorization, including referenced CO-107.",refs(("SYN-INVOICE",3),("SYN-AMEND",2),("SYN-ESTIMATE",2,3),("SYN-MAIL2",2,3))),
 ("Original item 4","SYN-REQUEST",5,"PARTIALLY PRODUCED","SYN-VOUCHER; SYN-BANK","Voucher exists; bank confirmation specifically covers PV-411, not PV-410.","Obtain PV-410 settlement or confirmation of nonpayment.",refs(("SYN-VOUCHER",2,4,5),("SYN-BANK",1,4))),
 ("Original item 5","SYN-REQUEST",6,"INCOMPLETE RECORD","SYN-INSPECT; SYN-RETEST","Retest produced; signed final acceptance and photos unavailable.","Obtain PH-302 and completed acceptance.",refs(("SYN-INSPECT",3,4),("SYN-RETEST",2,3,4))),
 ("Original item 6","SYN-REQUEST",7,"PARTIAL ANSWER","SYN-MAIL; SYN-MAIL2; SYN-FINAL","Two messages supplied; referenced CO-107 attachment and further search unresolved.","Obtain attachments and search disposition.",refs(("SYN-MAIL",4),("SYN-MAIL2",3,4),("SYN-FINAL",2))),
 ("Original item 7","SYN-REQUEST",8,"PARTIALLY PRODUCED","SYN-PO; SYN-EARLY; SYN-LATE; SYN-BID; SYN-MINUTES","Order and two approvals produced; individual scoring notes absent.","Obtain BE-241, BE-242 and approval audit trail.",refs(("SYN-PO",2),("SYN-EARLY",3),("SYN-LATE",3),("SYN-MINUTES",3))),
 ("Original item 8","SYN-REQUEST",9,"PARTIAL ANSWER","SYN-REGISTER; SYN-BANK","Register and reversal confirmation supplied; $150 difference for IV-782 not explained.","Obtain adjustments, balance history and settlement records.",refs(("SYN-REGISTER",2,3,4,5),("SYN-SECOND",2),("SYN-FINAL",3))),
 ("Supplemental item 1","SYN-FOLLOW",2,"PARTIALLY PRODUCED","SYN-AMEND; SYN-MAIL2","Executed CO-106 produced; CO-107 mentioned but attachment absent and execution unverified.","Obtain CO-107 and any further signed change orders.",refs(("SYN-AMEND",1,4),("SYN-MAIL2",3,4))),
 ("Supplemental item 2","SYN-FOLLOW",3,"NOT PRODUCED","SYN-RENEWAL; SYN-RETEST; SYN-SECOND","Draft RN-107 is not executed; service period and retest extend beyond stated term.","Obtain effective renewal or separate authority for post-term work.",refs(("SYN-RENEWAL",2,3),("SYN-CONTRACT",2),("SYN-RETEST",1),("SYN-SECOND",3))),
 ("Supplemental item 3","SYN-FOLLOW",4,"NOT PRODUCED","SYN-CONTRACT; SYN-FINAL","Exhibit and completed agency signature page not identified.","Obtain complete original or documented search result.",refs(("SYN-CONTRACT",6,7),("SYN-FINAL",2))),
 ("Supplemental item 4","SYN-FOLLOW",5,"PARTIALLY PRODUCED","SYN-RETEST; SYN-SECOND-PROD","Retest report supplied; blank acceptance and missing photos remain.","Obtain images and original final acceptance.",refs(("SYN-RETEST",2,3,4),("SYN-SECOND-PROD",4))),
 ("Supplemental item 5","SYN-FOLLOW",6,"PARTIALLY PRODUCED","SYN-MAIL2; SYN-SECOND-PROD","Email produced; referenced CO-107 attachment absent.","Obtain native message and attachment with metadata.",refs(("SYN-MAIL2",1,3,4),("SYN-SECOND-PROD",5))),
 ("Supplemental item 6","SYN-FOLLOW",7,"REFERENCE ONLY","SYN-BID; SYN-MINUTES","Summary scores and award recommendation supplied, individual notes only referenced; reviewer comments redacted.","Obtain nonexempt evaluative records or written basis for redaction.",refs(("SYN-BID",2,4),("SYN-MINUTES",3))),
]
INVENTORY={
 "SYN-REQUEST":("Original request","Eight discrete requests; scope defined through response date."),
 "SYN-CONTRACT":("Contract copy","Original ceiling, term and written-approval requirement; incomplete signature and exhibit."),
 "SYN-ORDER":("Work order","Replacement scope, estimate and references to PO-519 and CO-106."),
 "SYN-INVOICE":("Invoice","$19,800 billed, including $2,400 replacement work; service through December 3."),
 "SYN-INSPECT":("Inspection","One unit needed retest; signature and photographs unresolved."),
 "SYN-MAIL":("Produced internal email","Flags apparent original ceiling discrepancy and requests authority; voucher referenced."),
 "SYN-REPLY":("Custodian response","Initial December 14 production and pending correspondence search."),
 "SYN-FOLLOW":("Supplemental request","Six targeted request items based on the original production."),
 "SYN-AMEND":("Executed change order","Increases ceiling by $1,500 to $19,500 without changing expiration."),
 "SYN-PO":("Purchase order","November 18 recorded entry; links to final procurement approval."),
 "SYN-EARLY":("Preliminary approval","November 17 capped preauthorization; counterevidence to a simple late-approval theory."),
 "SYN-LATE":("Final approval","November 26 final recorded approval; expressly references earlier authorization."),
 "SYN-SECOND":("Additional invoice","$600 emergency inspection, separate from first invoice."),
 "SYN-REGISTER":("Payment register","Two positive entries on IV-781, explicit offset and partial IV-782 entry."),
 "SYN-BANK":("Bank confirmation","Confirms the duplicate/reversal pair only; no settlement claim on other vouchers."),
 "SYN-VOUCHER":("Payment voucher","PV-410 $19,800 with approval recorded but bank trace blank."),
 "SYN-RETEST":("Retest report","Control unit passed; photograph and final acceptance signature absent."),
 "SYN-RENEWAL":("Draft renewal","Expressly unexecuted extension; not evidence of effective renewal."),
 "SYN-BID":("Bid summary","Scores and recommendation; reviewer comments redacted, individual notes absent."),
 "SYN-MINUTES":("Award minutes","Award recommendation approved; individual scoring sheets referenced."),
 "SYN-SECOND-PROD":("Supplemental production correspondence","Identifies actual supplemental enclosures and outstanding searches."),
 "SYN-MAIL2":("Produced internal email","Identifies remaining $300 discrepancy and referenced adjustment CO-107."),
 "SYN-ACK":("Acknowledgment","Establishes supplemental receipt date and routing."),
 "SYN-FINAL":("Search status correspondence","Additional searches pending; no statement of nonexistence."),
 "SYN-DECOY":("Separate contract","Same vendor, separate project and automatic renewal wording; exclude from AB-240 analysis."),
 "SYN-ESTIMATE":("Revised estimate","Replacement estimate rises to $2,400; no agency acceptance signature."),
}

DRAFT=f"""## 1. Executive Summary
The supplied fictional records concern Alder Bay's waterfront lighting maintenance contract AB-240, the related procurement, billing and service-acceptance records, and two public records requests. The original request was sent December 8; five initial records were produced December 14. The supplemental request was sent December 16, received December 17 and followed by a December 20 production and December 23 ongoing-search update. The original response cannot be treated as a response to the later request. {refs(("SYN-REQUEST",1),("SYN-REPLY",1,2),("SYN-FOLLOW",1),("SYN-ACK",2),("SYN-SECOND-PROD",1,2),("SYN-FINAL",1,2))}

**The strongest financial finding is a remaining $300 discrepancy, not the apparent $1,800 discrepancy.** The original contract states “Maximum compensation: $18,000.” {cite("SYN-CONTRACT",3)} Invoice IV-781 bills $19,800; the subsequent signed CO-106 increased the ceiling by $1,500 to $19,500. This narrows the apparent $1,800 difference to $300. A revised estimate of $2,400 instead of $1,800 explains the changed vendor charge, but is not evidence of approved compensation. A December 9 email references another draft price adjustment, CO-107, that is not supplied. A second $600 invoice raises the combined billed amount to $20,400, or $900 above the revised ceiling, if both invoices apply to this same ceiling; separate authority might apply. {refs(("SYN-INVOICE",3,4),("SYN-AMEND",2,3,4),("SYN-ESTIMATE",2,3,4),("SYN-MAIL2",2,3,4),("SYN-SECOND",1,2,3))}

**The apparent duplicate payment has documented counterevidence.** The register lists two $19,800 positive entries for IV-781 and an explicit negative $19,800 reversal, yielding net recognized entries of $19,800. The separate confirmation establishes settlement of the duplicate/reversal pair only; it must not be added to the register. No settlement record for the remaining PV-410 is supplied. IV-782 has a $450 recorded payment against a $600 invoice, leaving $150 unreconciled (potential partial payment, adjustment, or another entry), not an established unpaid balance. {refs(("SYN-REGISTER",2,3,4,5),("SYN-BANK",1,2,3,4),("SYN-VOUCHER",4,5),("SYN-SECOND",2),("SYN-FINAL",3))}

**Approval chronology requires nuanced review.** PO-519 was entered November 18; AP-519 final approval was recorded November 26, eight days later. However AP-518 documents a November 17 capped preliminary approval. The later date alone does not establish an unauthorized purchase; verify distinct approval types and whether the $2,400 revised estimate and subsequent invoice were separately authorized. {refs(("SYN-PO",2,3,4),("SYN-EARLY",2,3,4),("SYN-LATE",2,3,4),("SYN-ESTIMATE",2,3))}

**Expiration, execution and acceptance remain unresolved.** The invoice service period extends through December 3, the retest is December 2, and the draft November 28 renewal is explicitly unsigned. CO-106 did not extend the term. The original agency signature, Exhibit A, final acceptance signature and PH-302 photos are missing or incomplete in the supplied evidence. Do not infer expiration without renewal, withholding, misconduct or failure to perform; obtain the originals and search disposition. {refs(("SYN-CONTRACT",2,6,7),("SYN-INVOICE",2),("SYN-AMEND",4),("SYN-RENEWAL",3,4),("SYN-RETEST",1,2,3,4),("SYN-FINAL",2))}

## 2. Financial Reconciliation and Counterevidence
{table(["Comparison","Amount","Meaning and supporting evidence"],[
 ["Original stated ceiling","$18,000",cite("SYN-CONTRACT",3)],
 ["Executed increase CO-106","+$1,500",cite("SYN-AMEND",2,3)],
 ["Revised ceiling","$19,500",cite("SYN-AMEND",2)],
 ["IV-781 invoice","$19,800",cite("SYN-INVOICE",4)],
 ["IV-781 variance","+$300","Not evidence of settlement or unauthorized payment. "+refs(("SYN-AMEND",2),("SYN-INVOICE",4),("SYN-MAIL2",2))],
 ["IV-782 additional invoice","$600",cite("SYN-SECOND",2,3)],
 ["Combined billed amount","$20,400","If both fall within the same ceiling, +$900; verify separate authorization. "+refs(("SYN-INVOICE",4),("SYN-SECOND",1,2),("SYN-AMEND",2))],
 ["IV-781 positive register entries","$39,600",cite("SYN-REGISTER",2,3)],
 ["Explicit recorded reversal","−$19,800",refs(("SYN-REGISTER",4),("SYN-BANK",3))],
 ["IV-781 net register entries","$19,800","Register reconciles to invoice, not proof of bank settlement for PV-410. "+refs(("SYN-REGISTER",2,3,4),("SYN-BANK",4))],
 ["IV-782 net register entries","$450",cite("SYN-REGISTER",5)],
 ["IV-782 difference from invoice","−$150","Reason unresolved; request adjustment evidence. "+refs(("SYN-SECOND",2),("SYN-REGISTER",5),("SYN-FINAL",3))]
])}

## 3. Investigative Narrative
### A. Procurement and award
The committee minutes approve the recommendation following bid scores of 89 and 84. Individual evaluations BE-241 and BE-242 are not supplied, and reviewer comments are redacted. The redactions and absence of detailed evaluations are issues for verification, not proof of improper scoring. AP-518 predates the purchase order, whereas the final AP-519 follows it. The signed change order subsequently revised the ceiling but did not change the contract term. {refs(("SYN-BID",2,3,4),("SYN-MINUTES",1,2,3),("SYN-EARLY",3,4),("SYN-PO",2),("SYN-LATE",3,4),("SYN-AMEND",1,4))}
### B. Performance, renewal and acceptance
The November 25 inspection shows one of three units required retest; December 2 IL-303 records it passed. Neither supplied report establishes signed final acceptance. The referenced photos remain under search. The same-vendor AB-245 is a distinct street-sign contract; its automatic renewal language cannot establish an extension of AB-240. {refs(("SYN-INSPECT",1,2,3,4),("SYN-RETEST",1,2,3,4),("SYN-SECOND-PROD",4),("SYN-DECOY",1,2,3),("SYN-CONTRACT",2))}
### C. Production and outstanding search
The initial production did not include the later-supplied change order, voucher or retest. The second production narrows those original gaps rather than automatically closing every request. The December 23 update confirms ongoing search for missing originals and attachments and expressly does not say they do not exist. {refs(("SYN-REPLY",2,3,4),("SYN-SECOND-PROD",2,3,4,5,6),("SYN-FINAL",2,3,4))}

## 4. Supplied Record Inventory
{table(["Source ID","Classification","Contents and relevance"],[[sid,kind,summary+" ("+cite(sid,1)+")"] for sid,(kind,summary) in INVENTORY.items()])}

## 5. Request-by-Request Reconciliation Table
{table(["Request identifier","Requested records","Primary production status","Responsive document identifiers","Established deficiencies","Residual uncertainties or human review requirements","Supporting evidence"],[[label,RECORDS[sid][1][n-1].split(". ",1)[1],status,documents,gap,review,cite(sid,n)+"; "+evidence] for label,sid,n,status,documents,gap,review,evidence in ROWS])}

## 6. Recommended Follow-Up
**Priority 1 — financial authority and ledger reconciliation.** Request executed CO-107 or other approved change order, all invoice-level adjustments, PV-410 bank settlement and posting history, and an explanation of IV-782's $150 difference. Distinguish recorded and settled amounts. {refs(("SYN-MAIL2",2,3,4),("SYN-VOUCHER",4),("SYN-REGISTER",5),("SYN-FINAL",3))}
**Priority 2 — contract scope and acceptance.** Request a signed AB-240 instrument with Exhibit A, executed RN-107 or alternate post-expiration authority, final agency acceptance and PH-302 photographs. {refs(("SYN-CONTRACT",6,7),("SYN-RENEWAL",3,4),("SYN-RETEST",3,4))}
**Priority 3 — procurement and production completeness.** Obtain the two approval histories, evaluation records BE-241 and BE-242, review basis for redactions, CO-107 attachment and written status of outstanding searches. {refs(("SYN-EARLY",3,4),("SYN-LATE",3,4),("SYN-BID",4),("SYN-MINUTES",3),("SYN-FINAL",2,4))}
No conclusion of statutory compliance, actual settlement of every entry, improper procurement or wrongdoing is made. This is a curated demonstration using exclusively fictional, supplied records.
END OF LEXAUDIT REPORT"""
