"""Conditional calendar arithmetic, not a determination of legal timeliness."""
from datetime import date,timedelta

RULES={"44:32(D)":5,"44:33(B)(1)":3,"44:35(A)":5}

def calculate(authority,trigger_date,legal_holidays,*,calendar_verified=False,trigger_verified=False):
    if authority not in RULES:
        raise ValueError("Unsupported statutory timing provision")
    if calendar_verified is not True or trigger_verified is not True:
        raise ValueError("Human verification of trigger and applicable holiday calendar required")
    if type(trigger_date) is not date or not isinstance(legal_holidays,(list,tuple,set,frozenset)):
        raise ValueError("Supply an actual date and explicit holiday dates")
    if any(type(h) is not date for h in legal_holidays):
        raise ValueError("Holiday values must be dates")
    holidays=set(legal_holidays)
    n=RULES[authority]
    cursor=trigger_date
    counted=[]; excluded=[]
    while len(counted)<n:
        cursor+=timedelta(days=1)
        if cursor.weekday()>=5 or cursor in holidays:
            excluded.append(cursor.isoformat())
        else:
            counted.append(cursor.isoformat())
    return {"authority":"La. R.S. "+authority,"trigger_date":trigger_date.isoformat(),
            "qualifying_days":counted,"excluded_days":excluded,"calculated_date":cursor.isoformat(),
            "status":"CONDITIONAL CALENDAR CALCULATION ONLY",
            "limitation":"Assumes the trigger day is excluded and the supplied holiday calendar is complete. Does not determine statutory applicability, historical law, receipt, timeliness, violation or entitlement to relief. Not a general production deadline."}

def calculate_from_payload(payload):
    import re
    def iso(value):
        if not isinstance(value,str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}",value):
            raise ValueError("Use YYYY-MM-DD dates")
        return date.fromisoformat(value)
    holidays=payload.get("holidays")
    if not isinstance(holidays,list) or len(holidays)>366:
        raise ValueError("Supply at most 366 verified holiday dates")
    return calculate(payload["authority"],iso(payload["trigger_date"]),[iso(h) for h in holidays],calendar_verified=payload.get("calendar_verified"),trigger_verified=payload.get("trigger_verified"))
