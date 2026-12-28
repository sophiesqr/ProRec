"""Current statutory issue spotting, separate from fictional facts and legal conclusions.
Official Louisiana Legislature pages reviewed 2026-12-28. Historical applicability unverified.
"""
import re

RULES=[
("LA-31","44:31(A), (B)","99688","Access and burden","Review access, applicable exceptions and custodian's burden to justify nondisclosure.",r"\b(denied|withheld|refus\w*|exempt\w*)\b"),
("LA-32-A","44:32(A)","99691","Request narrowing and access","Review identity or specificity inquiries and whether reasonable narrowing was attempted before denial for substantial operational disruption.",r"\b(narrow\w*|burden\w*|disrupt\w*|specificity|identification)\b"),
("LA-32-B","44:32(B)","99691","Segregation and redaction","Review separation of nonpublic material from accessible public material.",r"\b(redact\w*|segregat\w*|nonpublic|confidential)\b"),
("LA-32-C","44:32(C)","99691","Copies and fees","Review applicable agency fee rules, prior notice and unpaid balances; distinguish copying from examination charges.",r"\b(?:cop(?:y|ies|ying)|records? production|reproduction|certification)\b.{0,80}\b(?:fees?|costs?|charges?|payment|balance)\b|\b(?:fees?|costs?|charges?|payment|balance)\b.{0,80}\b(?:cop(?:y|ies|ying)|records? production|reproduction|certification)\b"),
("LA-32-D","44:32(D)","99691","Written exemption determination","If public-record status is questioned, review written determination, reasons, legal basis and five-day notification period excluding weekends and legal public holidays.",r"\b(exempt\w*|withheld|privileg\w*|denied|redact\w*)\b"),
("LA-33-A","44:33(A)","99701","Segregation or location notice","Review segregation and written location notice; check the statutory exceptions for court clerks and Orleans notarial records custodians.",r"\b(segregat\w*|burden\w*|location)\b"),
("LA-33-B","44:33(B)","99701","Availability and active use","Review immediate availability; if in active use, check prompt written certification and appointment within three days excluding weekends and legal public holidays.",r"\b(active use|audit\w*|unavailable|appointment)\b"),
("LA-33.1","44:33.1(A), (B)","1017760","Custodian information and public notice","Review whether custodian contact information is publicly available and whether reasonable notice is given regarding submitted information becoming public records.",r"\b(custodian|contact information|public notice)\b"),
("LA-34","44:34","99702","Absence from custody or control","If outside custody or control, review prompt written certification explaining absence, location, current custodian and how and when custody ended, to best of knowledge and belief.",r"\b(not in (?:our |the )?(?:custody|control|possession)|no longer (?:hold|maintain|possess)\w*|transferred|absence|not maintained)\b"),
("LA-35","44:35(A), (B)","99703","Potential enforcement review","Review denial or passage of five qualifying days without written determination or reasonable processing estimate. This is not a universal production deadline.",r"\b(denied|refus\w*|estimate\w*|delay\w*|pending|extension)\b"),
]

def screen(requests,production):
    checks=[]
    for key,cite,doc,title,rule,pattern in RULES:
        candidates=[]
        for e in production:
            if re.search(pattern,e.text,re.I):
                candidates.append({"source_id":e.source_id,"locator":e.locator})
        checks.append({"id":key,"authority":"La. R.S. "+cite,"url":"https://www.legis.la.gov/legis/LawPrint.aspx?d="+doc,
            "title":title,"review_question":rule,"candidate_count":len(candidates),"candidate_locations":candidates,
            "status":"CANDIDATES FOR HUMAN REVIEW" if candidates else "NO KEYWORD CANDIDATE - NOT ASSESSED"})
    return {"authority_review_date":"2026-12-28","jurisdiction":"Louisiana","scope":"Current statutory issue spotting only; applicability not established.",
            "request_units":len(requests),"production_units_screened":len(production),"checks":checks,
            "limitations":"No compliance or violation determination. Keyword candidates may be unrelated. No deadline computation, historical-version selection, holiday calendar, exception validation, or case-law analysis. Verify request dates, receipt, public-body status and completeness of correspondence."}
