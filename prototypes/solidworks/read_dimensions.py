"""
List every dimension and global variable in a SolidWorks document, sorted into edit-
permission groups, with the decision the project's policy gives each one. Read-only.

    python read_dimensions.py "C:\\path\\to\\part.SLDPRT" out.json

Prints a per-group summary; the full list goes to out.json. If no cad-edit-policy.json
is found, every decision shows as 'ask' and the output says so: the agent must then ask
the user to set up a policy (SKILL.md, "Edit permissions") before changing anything.
"""

import json
import sys

from cad_policy import classify, decide, load_policy, summarize
from sw_connect import connect, open_doc


def main(path, out_path):
    mod, sw_dynamic, sw = connect()
    model, opened_by_us = open_doc(mod, sw_dynamic, sw, path, readonly=True)
    policy = load_policy(path)
    c = classify(mod, model)
    for item in c["items"]:
        item["decision"] = decide(policy, item["group"], item["name"])

    result = {
        "path": path,
        "policy_file": policy["_path"] if policy else None,
        "linked_equation_file": c["linked_equation_file"],
        "linked_equation_file_decision": decide(policy, "linked_equation_file"),
        "other_changes_decision": decide(policy, "other_changes"),
        "summary": summarize(c, policy),
        "items": c["items"],
    }
    with open(out_path, "w") as fh:
        json.dump(result, fh, indent=1)

    print(f"policy: {result['policy_file'] or 'NONE FOUND -- ask the user to set one up'}")
    print(f"linked equation file: {c['linked_equation_file']}")
    for g, s in result["summary"].items():
        print(f"  {g:18} {s['count']:3}  {s['decision']:5}  e.g. {', '.join(s['examples'][:3])}")
    print(f"-> {out_path}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
