"""A tiny deterministic check for a fictional tenant-side playbook."""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
POLICY = json.loads((HERE / "lease_repair_playbook.json").read_text())


def evaluate(inputs, policy=POLICY):
    """Return a typed disposition and the rule that triggered it."""
    for key, allowed in policy["inputs"].items():
        value = inputs.get(key)
        if not any(type(value) is type(option) and value == option for option in allowed):
            return {"action": "ASK_CONTEXT", "rule": "invalid_input", "reason": f"Unrecognized value for {key}."}
    for rule in policy["ordered_rules"]:
        if "when" in rule and not all(inputs.get(k) == v for k, v in rule["when"].items()):
            continue
        if "when_any_missing" in rule and not any(inputs.get(k) is None for k in rule["when_any_missing"]):
            continue
        if "action" in rule:
            return {"action": rule["action"], "rule": rule["id"], "reason": rule["reason"]}
        expected = rule["expected_payer"]
        match = inputs.get("proposed_payer") == expected
        return {
            "action": policy["comparison"]["matches" if match else "differs"],
            "rule": rule["id"],
            "expected_payer": expected,
            "reason": "Preserve accepted wording." if match else "Review only the repair allocation; leave unrelated language unchanged."
        }
    return {"action": "ESCALATE", "rule": "no_matching_rule", "reason": "No defined policy applies."}


if __name__ == "__main__":
    cases = json.loads((HERE / "cases.json").read_text())
    for case in cases:
        result = evaluate(case["input"])
        assert (result["action"], result["rule"]) == (case["expected"], case["rule"]), (case["id"], result)
        print(f"PASS {case['id']}: {result['action']} ({result['rule']})")
    print(f"{len(cases)} / {len(cases)} cases passed.")
