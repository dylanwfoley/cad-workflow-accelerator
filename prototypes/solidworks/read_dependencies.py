"""
Read a SolidWorks document's file dependency tree, and find which documents in its
folder reference it ("where used"). Read-only.

    python read_dependencies.py "C:\\path\\to\\part.SLDPRT" out.json

- Forward dependencies: ISldWorks.GetDocumentDependencies2 -- works on files that are
  not open, returns a flat [name0, path0, name1, path1, ...] array.
- In-model external references: IModelDoc2.ListExternalFileReferencesCount(True) --
  needs the document open; the bool argument (UseSearchRules) is REQUIRED, omitting
  it raises 'Type mismatch'.
- Where used: SolidWorks has no reverse lookup without PDM, so scan sibling documents
  and keep the ones whose dependencies include the target. Only as complete as the
  folder you scan.

VERIFIED 2026-11-17 against BC-DF-001-chamber-body and its sibling assembly.
"""

import glob
import json
import os
import sys

from sw_connect import connect, open_readonly, typed


def dependencies(sw, path, traverse=True):
    raw = sw.GetDocumentDependencies2(path, traverse, True, False)
    if not raw:
        return []
    raw = list(raw)
    return [
        {"name": raw[i], "path": raw[i + 1], "exists": os.path.exists(raw[i + 1])}
        for i in range(0, len(raw), 2)
    ]


def linked_equation_file(mod, model):
    """Equations linked to an external .txt (Tools > Equations > Link to external file).
    Not reported by GetDocumentDependencies2 or ListExternalFileReferencesCount."""
    em = typed(mod, model.GetEquationMgr(), "IEquationMgr")
    if not em.LinkToFile:
        return None
    return {"path": em.FilePath, "exists": os.path.exists(em.FilePath)}


def library_features(mod, model):
    """Library features and the .SLDLFP each came from. Also not reported by
    GetDocumentDependencies2. LinkToLibraryPart=False means the geometry was copied in
    and later edits to the .SLDLFP do not propagate."""
    out = []
    f = model.FirstFeature()
    while f is not None:
        ft = typed(mod, f, "IFeature")
        if ft.GetTypeName2() == "LibraryFeature":
            lf = typed(mod, ft.GetDefinition(), "ILibraryFeatureData")
            src = lf.LibraryPart
            out.append({
                "feature": ft.Name,
                "library_part": src,
                "exists": bool(src) and os.path.exists(src),
                "configuration": lf.ConfigurationName,
                "linked_to_library_part": bool(lf.LinkToLibraryPart),
            })
        f = ft.GetNextFeature()
    return out


def main(path, out_path):
    mod, sw_dynamic, sw = connect()
    model, opened_by_us = open_readonly(mod, sw_dynamic, sw, path)

    folder = os.path.dirname(path)
    where_used = []
    for p in glob.glob(os.path.join(folder, "*.SLD*")):
        if os.path.normcase(p) == os.path.normcase(path):
            continue
        deps = dependencies(sw, p)
        if any(os.path.normcase(d["path"]) == os.path.normcase(path) for d in deps):
            where_used.append(p)

    result = {
        "path": path,
        "opened_by_script": opened_by_us,
        "dependencies": dependencies(sw, path),
        "linked_equation_file": linked_equation_file(mod, model),
        "library_features": library_features(mod, model),
        "external_reference_count": model.ListExternalFileReferencesCount(True),
        "where_used_in_folder": where_used,
    }
    with open(out_path, "w") as fh:
        json.dump(result, fh, indent=1)
    print(f"{len(result['dependencies'])} dependencies, used by {len(where_used)} -> {out_path}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
