"""Deterministic cross-group identifier index; candidate evidence, not legal findings."""
import re
from collections import defaultdict
from evidence_batching import terms

def build_index(requests,batches):
    production=[e for b in batches for e in b]
    # Explicit mixed letter/digit identifiers only; avoid treating ordinary words as IDs.
    def identifiers(text):
        return {v.casefold() for v in re.findall(r"\b[A-Za-z0-9]+(?:[-_/][A-Za-z0-9]+)+\b",text) if any(c.isdigit() for c in v) and any(c.isalpha() for c in v)}
    requested=defaultdict(list)
    for e in requests:
        for token in identifiers(e.text):
            requested[token].append({"source_id":e.source_id,"locator":e.locator})
    hits=defaultdict(list)
    for n,b in enumerate(batches,1):
        for e in b:
            for token in identifiers(e.text)|identifiers(str(e.source_id)):
                hits[token].append({"source_id":e.source_id,"locator":e.locator,"batch":n})
    return {"requested_identifiers":[{"identifier":k,"requests":v,"candidate_locations":hits[k],"status":"CANDIDATES FOUND" if hits[k] else "NO EXACT MATCH - REVIEW REQUIRED"} for k,v in sorted(requested.items())],"cross_batch_identifiers":[{"identifier":k,"locations":v} for k,v in sorted(hits.items()) if len({x["batch"] for x in v})>1],"production_units_indexed":len(production),"limitation":"Exact identifier candidates only; mentions do not establish document identity, responsiveness, completeness or absence."}
