"""
Minimal SolidWorks connection + document access for the standalone prototype scripts.

Same pattern as mcp-server/solidworks_com.py (see references/solidworks-patterns.md):
dynamic Dispatch to connect, gencache.EnsureModule by LIBID for the typed wrappers,
and re-wrap every generic return value from its raw `_oleobj_` pointer.

Unlike mcp-server/solidworks_com.connect(), this opens a document by path instead of
requiring it to already be the active document, and opens it READ-ONLY.
"""

from __future__ import annotations

import pythoncom
import win32com.client as win32
from win32com.client import VARIANT, gencache

SLDWORKS_LIBID = "{83A33D31-27C5-11CE-BFD4-00400513BB57}"

# swDocumentTypes_e
DOC_TYPES = {".sldprt": 1, ".sldasm": 2, ".slddrw": 3}
# swOpenDocOptions_e
OPEN_SILENT = 1
OPEN_READONLY = 2


def connect():
    """Return (mod, sw_dynamic, sw_typed). Starts SolidWorks if it is not running."""
    mod = gencache.EnsureModule(SLDWORKS_LIBID, 0, 33, 0)
    sw_dynamic = win32.Dispatch("SldWorks.Application")
    return mod, sw_dynamic, mod.ISldWorks(sw_dynamic._oleobj_)


def typed(mod, obj, iface: str):
    return None if obj is None else getattr(mod, iface)(obj._oleobj_)


def open_doc(mod, sw_dynamic, sw, path: str, readonly: bool = True):
    """Return (typed IModelDoc2, opened_by_us). Reuses the document if already open
    (in whatever mode it was opened). Read-only unless the caller is about to make an
    approved change."""
    existing = sw.GetOpenDocumentByName(path)
    if existing is not None:
        return typed(mod, existing, "IModelDoc2"), False

    ext = "." + path.rsplit(".", 1)[-1].lower()
    if ext not in DOC_TYPES:
        raise ValueError(f"Not a SolidWorks document: {path}")
    err = VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)
    warn = VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)
    opts = OPEN_SILENT | (OPEN_READONLY if readonly else 0)
    doc = sw_dynamic.OpenDoc6(path, DOC_TYPES[ext], opts, "", err, warn)
    if doc is None:
        raise RuntimeError(f"OpenDoc6 failed for {path}: error={err.value} warning={warn.value}")
    return typed(mod, doc, "IModelDoc2"), True


def open_readonly(mod, sw_dynamic, sw, path: str):
    return open_doc(mod, sw_dynamic, sw, path, readonly=True)
