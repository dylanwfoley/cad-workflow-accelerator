"""
Snapshot sketch-based features before a change, find the ones that fail afterward, and
repair a failed extrude/cut by reselecting the sketch regions it used before.

Why this exists: changing an upstream dimension (e.g. a fillet that a loft and shell build
on) can make SolidWorks lose track of which sketch regions an extrude uses. The sketch
itself is fine, and reselecting the same regions by hand fixes it. This automates that
reselection, and then CHECKS the result against the snapshot. A clean rebuild alone
is not enough: reselecting only some regions also rebuilds cleanly, with missing geometry.

    snapshot = take_snapshot(mod, model)          # before the change
    ... make the change, rebuild ...
    failed = failed_features(mod, model)
    plan = plan_repair(mod, model, "Boss-Extrude8", snapshot)   # read-only
    result = apply_repair(mod, model, plan, snapshot)           # ONLY after user approval

Supported today: extrudes/cuts whose regions are bounded by circles (bosses, rings,
holes). Anything else is reported as unsupported rather than guessed at.
"""

from __future__ import annotations

import pythoncom
from win32com.client import VARIANT

from sw_connect import typed

POS_TOL_MM = 0.05
RAD_TOL_MM = 0.01
EXTRUDE_TYPES = {"Extrusion", "ICE", "Cut", "Boss", "BossThin", "CutThin"}


# ------------------------------------------------------------------ geometry helpers

def _circle(mod, edge):
    """(center xyz mm, axis xyz, radius mm) for a circular IEdge, else None."""
    curve = typed(mod, typed(mod, edge, "IEdge").GetCurve(), "ICurve")
    if not curve.IsCircle():
        return None
    p = curve.CircleParams  # center xyz, axis xyz, radius
    return (tuple(round(v * 1000, 3) for v in p[0:3]), tuple(p[3:6]), round(p[6] * 1000, 3))


def _region_loops(mod, region) -> list | None:
    """Circles bounding a sketch region or contour, or None if any edge isn't a circle."""
    obj = region
    for iface in ("ISketchRegion", "ISketchContour"):
        try:
            edges = typed(mod, obj, iface).GetEdges() or []
            break
        except Exception:
            continue
    else:
        return None
    circles = [_circle(mod, e) for e in edges]
    if not circles or any(c is None for c in circles):
        return None
    return sorted([list(c[0]), c[2]] for c in circles)


def _same_loops(a, b) -> bool:
    if len(a) != len(b):
        return False
    for (ca, ra), (cb, rb) in zip(sorted(a, key=lambda x: x[1]), sorted(b, key=lambda x: x[1])):
        if abs(ra - rb) > RAD_TOL_MM or max(abs(x - y) for x, y in zip(ca, cb)) > POS_TOL_MM:
            return False
    return True


def _contains(outer, inner) -> bool:
    (co, ro), (ci, ri) = outer, inner
    d = sum((x - y) ** 2 for x, y in zip(co, ci)) ** 0.5
    return ro > ri and d + ri <= ro + POS_TOL_MM


def _result_cylinders(mod, feat) -> list:
    """Cylindrical faces a feature produced: [axis point mm, axis dir, radius mm]."""
    out = []
    for f in feat.GetFaces() or []:
        s = typed(mod, typed(mod, f, "IFace2").GetSurface(), "ISurface")
        if s.IsCylinder():
            p = s.CylinderParams
            out.append([[round(v * 1000, 3) for v in p[0:3]], [round(v, 6) for v in p[3:6]],
                        round(p[6] * 1000, 3)])
    return sorted(out)


def _cyl_key(c):
    """Cylinder identity independent of where along its axis the axis point sits."""
    point, axis, r = c
    # drop the coordinate along the (axis-aligned) direction
    keep = [round(v, 1) for v, a in zip(point, axis) if abs(a) < 0.5]
    return (tuple(keep), r)


# ------------------------------------------------------------------ feature access

def _features(mod, model) -> dict:
    out = {}
    f = model.FirstFeature()
    while f is not None:
        ft = typed(mod, f, "IFeature")
        out[ft.Name] = ft
        f = ft.GetNextFeature()
    return out


def _sketch_of(mod, feat):
    for p in feat.GetParents() or []:
        pf = typed(mod, p, "IFeature")
        if pf.GetTypeName2() == "ProfileFeature":
            return pf, typed(mod, pf.GetSpecificFeature2(), "ISketch")
    return None, None


def _material_regions(mod, sketch) -> list | None:
    """Regions SolidWorks extrudes when the whole sketch is used: regions whose outer
    loop is nested inside an even number of other loops.

    Regions with a non-circular edge are skipped. On a sketch drawn on a model face,
    SolidWorks can report a region partly bounded by the FACE's edges (seen on
    BC-DF-001 Sketch27: B-spline + lines + R63 arc from the loft/shell face). Those
    aren't sketch regions the extrude uses. Returns None only if no region is circular."""
    regions = []
    for r in sketch.GetSketchRegions() or []:
        loops = _region_loops(mod, r)
        if loops is not None:
            regions.append(loops)
    if not regions:
        return None
    all_loops = {(tuple(c), rad) for loops in regions for c, rad in loops}
    out = []
    for loops in regions:
        outer = max(loops, key=lambda l: l[1])
        depth = sum(_contains((list(c), rad), outer) for c, rad in all_loops
                    if (tuple(c), rad) != (tuple(outer[0]), outer[1]))
        if depth % 2 == 0:
            out.append(loops)
    return out


# ------------------------------------------------------------------ public API

def take_snapshot(mod, model) -> dict:
    """Record, for every extrude/cut, which regions it uses and the faces it produces.
    Call BEFORE a change. Read-only."""
    snap = {}
    for name, ft in _features(mod, model).items():
        if ft.GetTypeName2() not in EXTRUDE_TYPES:
            continue
        sk_feat, sketch = _sketch_of(mod, ft)
        entry = {"type": ft.GetTypeName2(), "sketch": sk_feat.Name if sk_feat else None,
                 "error": list(ft.GetErrorCode2()), "cylinders": _result_cylinders(mod, ft),
                 "face_count": len(ft.GetFaces() or [])}
        try:
            ed = typed(mod, ft.GetDefinition(), "IExtrudeFeatureData2")
            n = ed.GetContoursCount()
        except Exception:
            n = None
        if n == 0 and sketch is not None:
            entry["selection"] = "whole_sketch"
            entry["regions"] = _material_regions(mod, sketch)
        elif n:
            entry["selection"] = "contours"
            ed.AccessSelections(model, None)
            entry["regions"] = [_region_loops(mod, c) for c in (ed.Contours or [])]
            ed.ReleaseSelectionAccess()
        else:
            entry["selection"] = "unknown"
            entry["regions"] = None
        snap[name] = entry
    return snap


def failed_features(mod, model) -> list[dict]:
    out = []
    for name, ft in _features(mod, model).items():
        code, is_warning = ft.GetErrorCode2()
        if code != 0:
            out.append({"name": name, "type": ft.GetTypeName2(), "error_code": code,
                        "is_warning": bool(is_warning)})
    return out


def plan_repair(mod, model, name: str, snapshot: dict) -> dict:
    """Read-only: which current sketch regions match what the feature used before."""
    before = snapshot.get(name)
    if before is None:
        return {"feature": name, "ok": False, "reason": "not in snapshot"}
    if not before.get("regions") or any(r is None for r in before["regions"]):
        return {"feature": name, "ok": False,
                "reason": "regions were not circle-bounded or unreadable; repair unsupported"}
    ft = _features(mod, model)[name]
    _, sketch = _sketch_of(mod, ft)
    current = []
    for r in sketch.GetSketchRegions() or []:
        current.append((r, _region_loops(mod, r)))
    picks, missing = [], []
    for want in before["regions"]:
        hit = [r for r, loops in current if loops and _same_loops(loops, want)]
        if len(hit) == 1:
            picks.append(hit[0])
        else:
            missing.append({"wanted": want, "matches": len(hit)})
    return {"feature": name, "ok": not missing, "regions_wanted": len(before["regions"]),
            "regions_matched": len(picks), "unmatched": missing,
            "current_region_count": len(current), "_picks": picks}


def apply_repair(mod, model, plan: dict, snapshot: dict) -> dict:
    """Reselect the planned regions, rebuild, and compare the result with the snapshot.
    MODIFIES THE FEATURE. Only call after the user approved this repair."""
    if not plan.get("ok"):
        return {"feature": plan["feature"], "applied": False, "reason": "plan not ok"}
    name = plan["feature"]
    ft = _features(mod, model)[name]
    ed = typed(mod, ft.GetDefinition(), "IExtrudeFeatureData2")
    ed.AccessSelections(model, None)
    # Must be an explicit VT_ARRAY|VT_DISPATCH of raw pointers; verified this sets
    # GetContoursCount() to the right number. A plain Python list is not verified.
    ed.Contours = VARIANT(pythoncom.VT_ARRAY | pythoncom.VT_DISPATCH,
                          [p._oleobj_ for p in plan["_picks"]])
    modified = ft.ModifyDefinition(ed, model, None)
    if not modified:
        ed.ReleaseSelectionAccess()
        # SolidWorks refused the selection: the geometry can't be built with these
        # regions. Reselecting is not the fix; report it instead of trying others.
        return {"feature": name, "applied": False,
                "reason": "SolidWorks could not build the feature with the original "
                          "regions. Reselection alone will not fix it; the upstream "
                          "change likely made some of that geometry unbuildable."}
    rebuilt = model.EditRebuild3()

    ft = _features(mod, model)[name]
    after = _result_cylinders(mod, ft)
    want = snapshot[name]["cylinders"]
    geometry_matches = sorted(map(_cyl_key, after)) == sorted(map(_cyl_key, want))
    return {"feature": name, "applied": bool(modified), "rebuild_ok": bool(rebuilt),
            "error_after": list(ft.GetErrorCode2()),
            "cylinders_before_change": len(want), "cylinders_after_repair": len(after),
            "geometry_matches_snapshot": geometry_matches,
            "face_count_before_change": snapshot[name]["face_count"],
            "face_count_after_repair": len(ft.GetFaces() or [])}
