"""
Run a proposed change on a TEST COPY of a model and export real geometry at several
points between the current and proposed value, for the change preview. Never touches
the real model: it copies it, works on the copy, closes the copy without saving and
deletes it.

    python preview_states.py <model> <name> <value with units> <out dir> [--steps 4] [--approved]

Writes to <out dir>:
    state_0.glb ... state_N.glb   geometry at each step (state_0 = current value)
    manifest.json                 what changed, each step's value, and which features
                                  newly fail (errors) or warn at each step

Policy is checked first, exactly as in edit_dimension.py: deny -> exit 3, ask without
--approved -> exit 2. --approved means the user approved making a PREVIEW of this change;
committing it to the real model is a separate approval.

Every step is real SolidWorks geometry. If a step breaks the rebuild, its GLB shows what
SolidWorks actually produced (failed features drop out) and the manifest marks it.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import shutil
import sys

from cad_policy import classify, decide, load_policy
from contour_repair import failed_features
from edit_dimension import SET_THIS_CONFIGURATION, UNIT_TO_SI, parse_value
from sw_connect import connect, open_doc, typed


def export_glb(mod, model, path: str) -> None:
    ext = typed(mod, model.Extension, "IModelDocExtension")
    ok, err, warn = ext.SaveAs(path, 0, 1 | 2, None, 0, 0)  # Silent | Copy: export only
    if not ok or not os.path.isfile(path):
        raise RuntimeError(f"GLB export failed: error={err} warning={warn}")


def set_value(mod, model, item, value_si: float, number: float, unit: str) -> None:
    if item["kind"] == "global":
        em = typed(mod, model.GetEquationMgr(), "IEquationMgr")
        idx = next(i for i in range(em.GetCount())
                   if em.Equation(i).lstrip().startswith(f'"{item["name"]}"'))
        old = em.Equation(idx)
        comment = "'" + old.split("'", 1)[1] if "'" in old else ""
        em.SetEquation(idx, f'"{item["name"]}"= {number:g}{unit}{comment}')
    else:
        dim = typed(mod, model.Parameter(item["name"]), "IDimension")
        status = dim.SetSystemValue3(value_si, SET_THIS_CONFIGURATION, None)
        if status != 0:
            raise RuntimeError(f"SetSystemValue3 returned {status}")
    model.EditRebuild3()


def current_si(mod, model, item) -> float:
    if item["kind"] == "global":
        em = typed(mod, model.GetEquationMgr(), "IEquationMgr")
        idx = next(i for i in range(em.GetCount())
                   if em.Equation(i).lstrip().startswith(f'"{item["name"]}"'))
        # Equation values come back in display units; this skill's parts are mm
        return em.Value(idx) * 1e-3
    return typed(mod, model.Parameter(item["name"]), "IDimension").SystemValue


def main(model_path, name, value_text, out_dir, steps, approved):
    number, unit = parse_value(value_text)
    target_si = number * UNIT_TO_SI[unit]
    os.makedirs(out_dir, exist_ok=True)

    mod, sw_dynamic, sw = connect()
    policy = load_policy(model_path)

    # Classify on the real model, read-only
    real, _ = open_doc(mod, sw_dynamic, sw, model_path, readonly=True)
    items = {i["name"]: i for i in classify(mod, real)["items"]}
    if name not in items:
        sys.exit(json.dumps({"status": "not_found", "name": name}))
    item = items[name]
    decision = decide(policy, item["group"], name)
    if decision == "deny":
        print(json.dumps({"status": "denied_by_policy", "name": name, "group": item["group"]}))
        sys.exit(3)
    if item.get("equation") and item["kind"] == "dimension":
        print(json.dumps({"status": "driven_by_equation", "name": name,
                          "equation": item["equation"]}))
        sys.exit(5)
    if decision == "ask" and not approved:
        print(json.dumps({"status": "needs_approval", "name": name, "group": item["group"],
                          "current": item.get("equation") or item.get("value_display_units"),
                          "proposed": value_text}))
        sys.exit(2)

    # Work on a uniquely named copy (SolidWorks can't open two files with the same name)
    stem, ext = os.path.splitext(os.path.basename(model_path))
    copy_path = os.path.join(out_dir, f"{stem}__preview{ext}")
    shutil.copy2(model_path, copy_path)
    model, _ = open_doc(mod, sw_dynamic, sw, copy_path, readonly=False)

    try:
        failing_before = {f["name"] for f in failed_features(mod, model)}
        start_si = current_si(mod, model, item)
        states = []
        for i in range(steps + 1):
            frac = i / steps
            v_si = start_si + (target_si - start_si) * frac
            v_num = v_si / UNIT_TO_SI[unit]
            if i > 0:
                set_value(mod, model, item, v_si, v_num, unit)
            now = failed_features(mod, model)
            glb = f"state_{i}.glb"
            export_glb(mod, model, os.path.join(out_dir, glb))
            states.append({
                "index": i, "fraction": frac, "value": round(v_num, 6), "file": glb,
                "errors": [f["name"] for f in now
                           if f["name"] not in failing_before and not f["is_warning"]],
                "warnings": [f["name"] for f in now
                             if f["name"] not in failing_before and f["is_warning"]],
            })
    finally:
        title = model.GetTitle()
        sw.CloseDoc(title)  # closes without saving
        for p in (copy_path, os.path.join(out_dir, "~$" + os.path.basename(copy_path))):
            try:
                os.remove(p)
            except OSError:
                pass

    manifest = {
        "part": os.path.basename(model_path),
        "parameter": name,
        "group": item["group"],
        "decision": decision,
        "feature": item.get("feature"),
        "unit": unit,
        "from": states[0]["value"],
        "to": number,
        "states": states,
        "result": "fails" if states[-1]["errors"] else (
            "warnings" if states[-1]["warnings"] else "clean"),
        "policy_file": policy["_path"] if policy else None,
        "made": dt.datetime.now().isoformat(timespec="seconds"),
        "note": "Each state is real SolidWorks geometry from a test copy. "
                "The real model was not changed.",
    }
    with open(os.path.join(out_dir, "manifest.json"), "w") as fh:
        json.dump(manifest, fh, indent=1)
    print(json.dumps({"status": "ok", "result": manifest["result"], "out": out_dir,
                      "steps": [(s["value"], s["errors"], s["warnings"]) for s in states]}))


if __name__ == "__main__":
    argv = sys.argv[1:]
    approved = "--approved" in argv
    steps = 4
    if "--steps" in argv:
        k = argv.index("--steps")
        steps = int(argv[k + 1])
        del argv[k:k + 2]
    args = [a for a in argv if a != "--approved"]
    if len(args) != 4:
        sys.exit(__doc__)
    main(*args, steps=steps, approved=approved)
