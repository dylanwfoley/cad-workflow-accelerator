"""
Edit-permission policy: sort a model's dimensions and equations into groups, and decide
for each one whether the agent may change it freely, must ask first, or must not touch it.

The policy lives in a JSON file the USER controls, `cad-edit-policy.json`, found by looking
in the model's folder and then each parent folder. If there is none, the agent must ask the
user to set one up before making any change (see SKILL.md, "Edit permissions").

Groups (each dimension or equation gets exactly one, first match wins):

  linked_globals        globals defined in the linked equation .txt file
  bound_to_linked       driven by an equation that uses a linked global, directly or
                        through other equations
  library_feature       belongs to a feature inserted from a .SLDLFP library feature
  local_globals         globals defined in the model itself
  bound_to_local        driven by an equation that only uses local globals or constants
  unbound               a plain dimension no equation drives
  reference             a driven (reference) dimension; never editable, it has no value
                        of its own

Plus two non-dimension entries in the policy:
  linked_equation_file  editing the linked .txt file itself
  other_changes         anything else: adding, deleting, or suppressing features, material,
                        saving the file
"""

from __future__ import annotations

import json
import os
import re

from sw_connect import typed

POLICY_FILENAME = "cad-edit-policy.json"
DECISIONS = ("allow", "ask", "deny")
GROUPS = (
    "linked_globals", "bound_to_linked", "library_feature", "local_globals",
    "bound_to_local", "unbound", "reference",
)
# Missing entries in a policy fall back to these. Nothing is "allow" unless the user says so.
DEFAULTS = {g: "ask" for g in GROUPS} | {
    "reference": "deny",
    "linked_equation_file": "ask",
    "other_changes": "ask",
}

_EQ_RE = re.compile(r'^\s*"([^"]+)"\s*=\s*(.*)$')
_REF_RE = re.compile(r'"([^"]+)"')


# ---------------------------------------------------------------- policy file

def find_policy(model_path: str) -> str | None:
    d = os.path.dirname(os.path.abspath(model_path))
    while True:
        p = os.path.join(d, POLICY_FILENAME)
        if os.path.isfile(p):
            return p
        parent = os.path.dirname(d)
        if parent == d:
            return None
        d = parent


def load_policy(model_path: str) -> dict | None:
    p = find_policy(model_path)
    if p is None:
        return None
    with open(p, encoding="utf-8") as fh:
        policy = json.load(fh)
    for key, val in list(policy.get("groups", {}).items()) + list(policy.get("overrides", {}).items()):
        if val not in DECISIONS:
            raise ValueError(f"{p}: '{key}' is '{val}', must be one of {DECISIONS}")
    policy["_path"] = p
    return policy


def decide(policy: dict | None, group: str, name: str | None = None) -> str:
    """'allow', 'ask', or 'deny'. With no policy, everything is 'ask'."""
    if policy is None:
        return "ask"
    if name and name in policy.get("overrides", {}):
        return policy["overrides"][name]
    return policy.get("groups", {}).get(group, DEFAULTS.get(group, "ask"))


# ---------------------------------------------------------------- classification

def _short(full_name: str) -> str:
    """'D1@Sketch1@Part.Part' -> 'D1@Sketch1' (the form equations use)."""
    parts = full_name.split("@")
    return "@".join(parts[:2]) if len(parts) >= 3 else full_name


def _parse_eq(text: str):
    m = _EQ_RE.match(text)
    if not m:
        return None, []
    rhs = m.group(2).split("'", 1)[0]  # drop trailing comment
    return m.group(1), _REF_RE.findall(rhs)


def _linked_names(eq_mgr) -> tuple[str | None, set[str]]:
    if not eq_mgr.LinkToFile:
        return None, set()
    path = eq_mgr.FilePath
    names = set()
    if os.path.isfile(path):
        with open(path, encoding="utf-8-sig") as fh:
            for line in fh:
                name, _ = _parse_eq(line)
                if name:
                    names.add(name)
    return path, names


def classify(mod, model) -> dict:
    eq_mgr = typed(mod, model.GetEquationMgr(), "IEquationMgr")
    linked_file, linked = _linked_names(eq_mgr)

    equations = {}  # lhs -> list of names used on the rhs
    eq_text = {}
    for i in range(eq_mgr.GetCount()):
        text = eq_mgr.Equation(i)
        lhs, refs = _parse_eq(text)
        if lhs:
            equations[lhs] = refs
            eq_text[lhs] = text

    # Which equation left-hand sides depend on a linked global, directly or transitively
    uses_linked: dict[str, bool] = {}

    def depends_on_linked(name, seen=()):
        if name in linked:
            return True
        if name in uses_linked:
            return uses_linked[name]
        if name in seen:
            return False
        r = any(depends_on_linked(x, seen + (name,)) for x in equations.get(name, []))
        uses_linked[name] = r
        return r

    # Features inserted by library features
    lib_owned: dict[str, str] = {}
    f = model.FirstFeature()
    while f is not None:
        ft = typed(mod, f, "IFeature")
        if ft.GetTypeName2() == "LibraryFeature":
            sub = ft.GetFirstSubFeature()
            while sub is not None:
                s = typed(mod, sub, "IFeature")
                lib_owned[s.Name] = ft.Name
                sub = s.GetNextSubFeature()
        f = ft.GetNextFeature()

    items: dict[str, dict] = {}

    # Globals (equations whose left side is not a dimension)
    for lhs in equations:
        if "@" in lhs:
            continue
        group = "linked_globals" if lhs in linked else (
            "bound_to_linked" if depends_on_linked(lhs) else "local_globals")
        items[lhs] = {"name": lhs, "kind": "global", "group": group, "equation": eq_text[lhs]}

    # Dimensions
    f = model.FirstFeature()
    while f is not None:
        ft = typed(mod, f, "IFeature")
        dd = ft.GetFirstDisplayDimension()
        while dd is not None:
            disp = typed(mod, dd, "IDisplayDimension")
            dim = typed(mod, disp.GetDimension2(0), "IDimension")
            name = _short(dim.FullName)
            if name not in items:
                owner = name.split("@")[1] if "@" in name else ""
                if name in equations:
                    group = "bound_to_linked" if depends_on_linked(name) else (
                        "library_feature" if owner in lib_owned else "bound_to_local")
                elif dim.DrivenState == 1:  # swDimensionDriven: a reference dimension
                    group = "reference"
                elif owner in lib_owned:
                    group = "library_feature"
                else:
                    group = "unbound"
                items[name] = {
                    "name": name,
                    "kind": "dimension",
                    "group": group,
                    "feature": owner,
                    "value_display_units": dim.Value,
                    "value_system": dim.SystemValue,  # meters or radians
                    "dimension_type": disp.Type2,  # swDimensionType_e
                    "equation": eq_text.get(name),
                    "library_feature": lib_owned.get(owner),
                }
            dd = ft.GetNextDisplayDimension(dd)
        f = ft.GetNextFeature()

    return {"linked_equation_file": linked_file, "items": list(items.values())}


def summarize(classified: dict, policy: dict | None) -> dict:
    """Counts and decisions per group: what the agent shows the user when asking them
    to set up or confirm a policy."""
    out = {}
    for g in GROUPS:
        members = [i["name"] for i in classified["items"] if i["group"] == g]
        out[g] = {"count": len(members), "decision": decide(policy, g), "examples": members[:6]}
    return out
