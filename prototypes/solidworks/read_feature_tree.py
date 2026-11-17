"""
Read a SolidWorks document's feature tree (with sub-features and suppression state)
and its equations, and write them to JSON. Read-only: opens the file read-only and
never saves.

    python read_feature_tree.py "C:\\path\\to\\part.SLDPRT" out.json

VERIFIED 2026-11-17 against a 65-node part (BC-DF-001-chamber-body), SolidWorks 2025.
"""

import json
import sys

from sw_connect import connect, open_readonly, typed

MAX_DEPTH = 3


def walk_children(mod, feat, depth):
    out = []
    if depth >= MAX_DEPTH:
        return out
    sub = feat.GetFirstSubFeature()
    while sub is not None:
        s = typed(mod, sub, "IFeature")
        out.append(node(mod, s, depth + 1))
        sub = s.GetNextSubFeature()
    return out


def node(mod, f, depth=0):
    return {
        "name": f.Name,
        "type": f.GetTypeName2(),
        "suppressed": bool(f.IsSuppressed()),
        "children": walk_children(mod, f, depth),
    }


def main(path, out_path):
    mod, sw_dynamic, sw = connect()
    model, opened_by_us = open_readonly(mod, sw_dynamic, sw, path)

    features = []
    f = model.FirstFeature()
    while f is not None:
        ft = typed(mod, f, "IFeature")
        features.append(node(mod, ft))
        f = ft.GetNextFeature()

    eq_mgr = typed(mod, model.GetEquationMgr(), "IEquationMgr")
    equations = [
        # Value() is in DOCUMENT DISPLAY UNITS, not meters
        {"text": eq_mgr.Equation(i), "value_display_units": eq_mgr.Value(i)}
        for i in range(eq_mgr.GetCount())
    ]

    with open(out_path, "w") as fh:
        json.dump(
            {"path": path, "opened_by_script": opened_by_us,
             "features": features, "equations": equations},
            fh, indent=1,
        )
    print(f"{len(features)} top-level nodes, {len(equations)} equations -> {out_path}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
