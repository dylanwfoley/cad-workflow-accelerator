"""
Change one dimension or local global variable, after checking the project's edit policy.
Rebuilds and reads the value back. NEVER saves -- saving is a separate decision.

    python edit_dimension.py <model path> <name> <value with units> [--approved]

    name   as equations write it: "D1@Fillet1" or "120FanBoltHole"
    value  with units: 6mm, 0.25in, 1.5cm, 30deg. A bare number is refused.

Policy decision for the item's group (see cad_policy.py):
    deny   refused, exit 3. Only the user can change cad-edit-policy.json.
    ask    refused unless --approved, exit 2. Pass --approved ONLY after the user said yes
           to this exact change in chat.
    allow  applied. Still report it to the user afterward.

Exit 0 = applied and read back. Exit 7 = it broke the rebuild and was put back. Output is one JSON object on stdout.
"""

from __future__ import annotations

import json
import math
import re
import sys

from cad_policy import classify, decide, load_policy
from contour_repair import failed_features
from sw_connect import connect, open_doc, typed

UNIT_TO_SI = {"mm": 1e-3, "cm": 1e-2, "m": 1.0, "in": 0.0254, "ft": 0.3048,
              "deg": math.pi / 180, "rad": 1.0}
SET_THIS_CONFIGURATION = 1  # swSetValueInConfiguration_e
_VAL_RE = re.compile(r"^\s*([-+]?\d*\.?\d+(?:[eE][-+]?\d+)?)\s*(mm|cm|m|in|ft|deg|rad)\s*$")


def parse_value(text: str) -> tuple[float, str]:
    m = _VAL_RE.match(text)
    if not m:
        raise ValueError(f"'{text}': give a number with units ({', '.join(UNIT_TO_SI)})")
    return float(m.group(1)), m.group(2)


def newly_failed(mod, model, failing_before: set, warnings: bool = False) -> list:
    """Features newly in error (or, with warnings=True, newly warning) since the change.
    Errors make the edit revert; warnings are reported so the preview and approval
    step can show them."""
    return [f for f in failed_features(mod, model)
            if f["name"] not in failing_before and f["is_warning"] == warnings]


def done(code: int, **payload):
    print(json.dumps(payload, indent=1))
    sys.exit(code)


def main(path, name, value_text, approved):
    number, unit = parse_value(value_text)

    mod, sw_dynamic, sw = connect()
    model, _ = open_doc(mod, sw_dynamic, sw, path, readonly=False)
    policy = load_policy(path)

    items = {i["name"]: i for i in classify(mod, model)["items"]}
    if name not in items:
        done(1, status="not_found", name=name, hint="run read_dimensions.py for valid names")
    item = items[name]
    decision = decide(policy, item["group"], name)
    base = {"name": name, "group": item["group"], "decision": decision,
            "policy_file": policy["_path"] if policy else None,
            "current": item.get("equation") or item.get("value_display_units"),
            "proposed": value_text}

    if decision == "deny":
        done(3, status="denied_by_policy", **base,
             message="The project's edit policy forbids changing this. Only the user can "
                     "change that, by editing the policy file.")
    if decision == "ask" and not approved:
        done(2, status="needs_approval", **base,
             message="Show the user the current and proposed value and get an explicit yes, "
                     "then rerun with --approved.")
    failing_before = {f["name"] for f in failed_features(mod, model)}  # errors and warnings
    if model.IsOpenedReadOnly():
        done(4, status="read_only", **base,
             message="The document is open read-only. Close it in SolidWorks, then rerun.")

    if item["kind"] == "global":
        eq_mgr = typed(mod, model.GetEquationMgr(), "IEquationMgr")
        idx = next(i for i in range(eq_mgr.GetCount())
                   if eq_mgr.Equation(i).lstrip().startswith(f'"{name}"'))
        old = eq_mgr.Equation(idx)
        comment = "'" + old.split("'", 1)[1] if "'" in old else ""
        # The typed wrapper's Equation() only reads; SetEquation writes.
        eq_mgr.SetEquation(idx, f'"{name}"= {number}{unit}{comment}')
        model.EditRebuild3()
        broken = newly_failed(mod, model, failing_before)
        if broken:
            eq_mgr.SetEquation(idx, old)
            model.EditRebuild3()
            done(7, status="rebuild_failed_reverted", **base, failed_features=broken,
                 reverted_ok=not newly_failed(mod, model, failing_before),
                 message="The change broke the rebuild, so it was put back. Troubleshoot "
                         "on a test copy (SKILL.md, 'Troubleshooting a failed rebuild').")
        after = typed(mod, model.GetEquationMgr(), "IEquationMgr").Equation(idx)
        done(0, status="applied", **base, after=after, saved=False,
             new_warnings=newly_failed(mod, model, failing_before, warnings=True))

    if item.get("equation"):
        done(5, status="driven_by_equation", **base,
             message=f"This dimension is set by the equation {item['equation']}. "
                     "Change the value that drives it instead, if the policy allows that.")

    dim = typed(mod, model.Parameter(name), "IDimension")
    if dim is None:
        done(1, status="not_found", **base, message="Parameter() returned nothing")
    before, before_sys = dim.Value, dim.SystemValue
    status = dim.SetSystemValue3(number * UNIT_TO_SI[unit], SET_THIS_CONFIGURATION, None)
    if status != 0:
        done(6, status="set_failed", **base, set_status=status)
    model.EditRebuild3()
    broken = newly_failed(mod, model, failing_before)
    if broken:
        typed(mod, model.Parameter(name), "IDimension").SetSystemValue3(
            before_sys, SET_THIS_CONFIGURATION, None)
        model.EditRebuild3()
        done(7, status="rebuild_failed_reverted", **base, failed_features=broken,
             reverted_ok=not newly_failed(mod, model, failing_before),
             message="The change broke the rebuild, so it was put back. Troubleshoot "
                     "on a test copy (SKILL.md, 'Troubleshooting a failed rebuild').")
    dim = typed(mod, model.Parameter(name), "IDimension")
    done(0, status="applied", **base, before_display_units=before,
         after_display_units=dim.Value, saved=False,
         new_warnings=newly_failed(mod, model, failing_before, warnings=True))


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a != "--approved"]
    if len(args) != 3:
        sys.exit(__doc__)
    main(*args, approved="--approved" in sys.argv)
