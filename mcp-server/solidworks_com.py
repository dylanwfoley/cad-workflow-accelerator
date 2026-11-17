"""
SolidWorks COM connection layer, via pywin32.

See references/solidworks-patterns.md for the full story of why this is written the
way it is. Short version: this is NOT the naive win32com.client.Dispatch() approach --
that hits two real bugs against SolidWorks specifically:

1. gencache.EnsureDispatch("SldWorks.Application") fails with "This COM object can not
   automate the makepy process" because the live object's GetTypeInfo() raises
   'Element not found'. Retrying does not help; this is a property of the COM server.
2. Even once you have a typed wrapper, methods SolidWorks declares as returning generic
   IDispatch (most of them) hand back an untyped win32com.client.CDispatch, which has
   the classic zero-arg method/property ambiguity bug (calling a zero-arg method that
   attribute access already auto-invoked raises "TypeError: 'str' object is not
   callable" or COM "Member not found").

The fix used here: connect with plain dynamic Dispatch (always works), pull the
generated module directly by LIBID via gencache.EnsureModule (sidesteps the ProgID/
GetTypeInfo resolution path entirely), then manually construct typed wrappers from
each dynamic object's raw OLE pointer (`obj._oleobj_`, not `obj` itself -- passing the
wrapper instead of the pointer compiles but fails on first call with
"AttributeError: <unknown>.InvokeTypes"). Re-wrap explicitly every time a method
hands back a generic, untyped object.

Verified against a real part on 2026-09-22: 20-feature tree read correctly typed, all
7 equations read back matching the earlier VBA-macro probe exactly.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

import win32com.client as win32
from win32com.client import gencache

# SolidWorks type library LIBID, generated via:
#   python -m win32com.client.makepy "C:\Program Files\SOLIDWORKS Corp\SOLIDWORKS\sldworks.tlb"
SLDWORKS_LIBID = "{83A33D31-27C5-11CE-BFD4-00400513BB57}"
SLDWORKS_LIBID_MAJOR = 33
SLDWORKS_LIBID_MINOR = 0


class NoActiveDocumentError(Exception):
    pass


class NoSuchEquationError(Exception):
    pass


class EquationReadOnlyValueError(Exception):
    """Raised if code mistakenly tries to write EquationMgr.Value directly.
    That property is read-only (COM error 61837) -- write Equation(i) text instead."""


def _typed(mod, obj, iface_name: str):
    """Re-wrap a generically-typed (win32com.client.CDispatch) return value as the
    specific interface we know it should be, using its raw OLE pointer."""
    if obj is None:
        return None
    return getattr(mod, iface_name)(obj._oleobj_)


@dataclass
class SolidWorksConnection:
    mod: object
    sw_dynamic: object
    model_dynamic: object
    model: object  # typed IModelDoc2

    def typed(self, obj, iface_name: str):
        return _typed(self.mod, obj, iface_name)


def connect() -> SolidWorksConnection:
    """Attach to the already-running SolidWorks instance and its active document.
    Does not launch SolidWorks -- there must already be one running with a part open."""
    mod = gencache.EnsureModule(SLDWORKS_LIBID, 0, SLDWORKS_LIBID_MAJOR, SLDWORKS_LIBID_MINOR)

    sw_dynamic = win32.Dispatch("SldWorks.Application")
    model_dynamic = sw_dynamic.ActiveDoc
    if model_dynamic is None:
        raise NoActiveDocumentError("No active document. Open the part in SolidWorks first.")

    model = mod.IModelDoc2(model_dynamic._oleobj_)
    return SolidWorksConnection(mod=mod, sw_dynamic=sw_dynamic, model_dynamic=model_dynamic, model=model)


def get_part_path(conn: SolidWorksConnection) -> str:
    path = conn.model.GetPathName()
    if not path:
        raise NoActiveDocumentError("The active document has never been saved. Save it first -- output is written next to the part file.")
    return path


def get_feature_tree(conn: SolidWorksConnection) -> list[dict]:
    """Every node in the feature tree, including non-geometric folders
    (CommentsFolder, EqnFolder, MaterialFolder, etc.) -- filter by type, not position."""
    out = []
    feat_generic = conn.model.FirstFeature()
    while feat_generic is not None:
        feat = conn.typed(feat_generic, "IFeature")
        out.append({"name": feat.Name, "type": feat.GetTypeName2()})
        feat_generic = feat.GetNextFeature()
    return out


@dataclass
class EquationInfo:
    index: int
    name: str  # e.g. "R" or "D1@Sketch2"
    rhs: str  # right-hand side text, units included, comment stripped
    comment: str  # trailing 'comment, empty if none
    text: str  # full original equation text
    value: float  # EquationMgr.Value() readback -- DOCUMENT DISPLAY UNITS, not meters. See references/solidworks-patterns.md.
    is_driven_dimension: bool  # True for "D1@Sketch2"-style names, False for named globals


_NAME_RE = re.compile(r'^"([^"]+)"\s*=\s*(.*)$')


def _parse_equation(text: str) -> tuple[str, str, str]:
    """Returns (name, rhs_without_comment, comment_including_quote)."""
    m = _NAME_RE.match(text.strip())
    if not m:
        return "", text, ""
    name, rest = m.group(1), m.group(2)
    comment_pos = rest.find("'")
    if comment_pos >= 0:
        return name, rest[:comment_pos].strip(), rest[comment_pos:]
    return name, rest.strip(), ""


def get_equations(conn: SolidWorksConnection) -> list[EquationInfo]:
    eq_mgr = conn.typed(conn.model.GetEquationMgr(), "IEquationMgr")
    out = []
    for i in range(eq_mgr.GetCount()):
        text = eq_mgr.Equation(i)
        name, rhs, comment = _parse_equation(text)
        value = eq_mgr.Value(i)
        out.append(
            EquationInfo(
                index=i,
                name=name,
                rhs=rhs,
                comment=comment,
                text=text,
                value=value,
                is_driven_dimension="@" in name,
            )
        )
    return out


def is_referenced(equations: list[EquationInfo], var_name: str) -> bool:
    """True if some other equation's right-hand side names this variable.
    An unreferenced global drives no geometry regardless of what its name suggests --
    do not treat it as a governing dimension for any check."""
    needle = f'"{var_name}"'
    return any(eq.rhs == needle or needle in eq.rhs for eq in equations if eq.name != var_name)


def find_equation(equations: list[EquationInfo], var_name: str) -> EquationInfo:
    for eq in equations:
        if eq.name == var_name:
            return eq
    raise NoSuchEquationError(f"No equation named '{var_name}'. Known names: {[e.name for e in equations]}")


def set_equation_value(conn: SolidWorksConnection, var_name: str, new_value_text: str) -> dict:
    """Writes the full equation text (Equation(i) = ...), NOT EquationMgr.Value, which
    is read-only (COM error 61837). Preserves any trailing 'comment. Rebuilds and reads
    back both text and value so the caller can confirm the edit actually took."""
    eq_mgr = conn.typed(conn.model.GetEquationMgr(), "IEquationMgr")
    equations = get_equations(conn)
    target = find_equation(equations, var_name)

    new_text = f'"{var_name}"= {new_value_text}'
    if target.comment:
        new_text += target.comment

    before_text, before_value = target.text, target.value

    eq_mgr.Equation(target.index, new_text)
    try:
        eq_mgr.EvaluateAll()
    except Exception:
        pass  # best-effort; EditRebuild3 below is the real correctness check

    rebuild_ok = conn.model.EditRebuild3()

    after_equations = get_equations(conn)
    after = find_equation(after_equations, var_name)

    return {
        "name": var_name,
        "before_text": before_text,
        "before_value": before_value,
        "after_text": after.text,
        "after_value": after.value,
        "rebuild_ok": bool(rebuild_ok),
    }
