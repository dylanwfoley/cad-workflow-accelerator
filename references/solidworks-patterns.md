# SolidWorks API patterns

Read this before writing or changing any SolidWorks automation in this skill.

Confidence levels:
**VERIFIED** means it was executed successfully against a real part in this project and the
result observed. **VERIFY** means plausible but untested here — confirm before trusting it.
Nothing in this file is marked VERIFIED unless a run actually produced the stated behaviour.

## Contents

1. Transport: VBA macro vs. external Python
2. Application and document acquisition
3. Feature tree traversal
4. Equations and global variables
5. Editing parameters
6. Units
7. Output
8. Dependencies (pywin32)

---

## 1. Transport: VBA macro vs. external Python

Two ways to drive SolidWorks. Both work.

| | VBA macro (in-process) | Python + pywin32 (external) |
|---|---|---|
| Status | **VERIFIED** working | **VERIFIED** working since 2026-09-22 |
| Entry point | `Tools > Macro > New`, run with F5 | `win32com.client` |
| Type resolution | automatic, no setup | `gencache.EnsureModule` by LIBID + manual re-wrapping |
| Role | fallback | **primary** — runs outside the CAD seat |

**The working pywin32 pattern** (see `prototypes/solidworks/sw_connect.py` and
`mcp-server/solidworks_com.py`): connect with dynamic `Dispatch("SldWorks.Application")`, get
the generated module with `gencache.EnsureModule('{83A33D31-27C5-11CE-BFD4-00400513BB57}', 0, 33, 0)`,
and build typed wrappers from the raw pointer: `mod.IModelDoc2(obj._oleobj_)`. Passing `obj`
instead of `obj._oleobj_` fails on first call with `AttributeError: <unknown>.InvokeTypes`.
Re-wrap every generically typed return value the same way. **VERIFIED.**

What went wrong with the naive approaches (kept so nobody retries them):

- Plain `win32com.client.Dispatch` produces a late-bound object where **zero-argument methods
  are ambiguous with properties**. `model.GetPathName()` raised
  `TypeError: 'str' object is not callable` because attribute access had already invoked it.
  Guarding with "call it only if callable" worked for that member.
- `FirstFeature` then failed with COM `Member not found` even though it exists. SolidWorks
  implements overlapping incremental interfaces (`IModelDoc`, `IModelDoc2`, …) and pure late
  binding can resolve against the wrong one.
- `gencache.EnsureDispatch("SldWorks.Application")` failed with *"This COM object can not
  automate the makepy process"*, **even after** `python -m win32com.client.makepy` had
  successfully generated the wrapper from `sldworks.tlb` (LIBID
  `{83A33D31-27C5-11CE-BFD4-00400513BB57}`, v33.0). Clearing the `gen_py` cache did not help.

None of this is a licensing problem — COM connectivity itself worked, and a real call
(`GetPathName`) returned a correct result.

Practical note for either transport: **write results to a file**, not to a MsgBox or the
Immediate window. A file can be read back and diffed; a dialog cannot.

---

## 2. Application and document acquisition

```vb
Dim swApp As Object
Dim swModel As Object
Set swApp = Application.SldWorks        ' VERIFIED
Set swModel = swApp.ActiveDoc           ' VERIFIED, Nothing if no document open
Debug.Print swModel.GetPathName         ' VERIFIED
```

Declare as `Object` (late-bound) rather than `SldWorks.ModelDoc2`. Both work, but `Object`
removes any dependency on the type library reference being present in a freshly created
macro project — one less thing to fail on a new machine.

Always guard for no active document. `ActiveDoc` returns `Nothing`, and every subsequent
call then fails with an unhelpful error.

---

## 3. Feature tree traversal

```vb
Dim swFeat As Object
Set swFeat = swModel.FirstFeature                  ' VERIFIED
Do While Not swFeat Is Nothing
    Debug.Print swFeat.Name & " [" & swFeat.GetTypeName2 & "]"   ' VERIFIED
    Set swFeat = swFeat.GetNextFeature             ' VERIFIED
Loop
```

The traversal returns **everything**, including folders that are not geometry:
`CommentsFolder`, `FavoriteFolder`, `HistoryFolder`, `SelectionSetFolder`, `SensorFolder`,
`DocsFolder`, `DetailCabinet`, `SurfaceBodyFolder`, `SolidBodyFolder`, `EnvFolder`,
`InkMarkupFolder`, `EqnFolder`, `MaterialFolder`, plus `RefPlane` and
`OriginProfileFeature`. Filter by `GetTypeName2` rather than assuming position.

Type names observed on a simple revolved part: `ProfileFeature` (sketch), `Revolution`,
`Fillet`.

---

## 4. Equations and global variables

Equations are the most reliable handle on a
model's parameters. Drive sketch dimensions from named globals and the whole model becomes
scriptable.

```vb
Dim swEqMgr As Object
Set swEqMgr = swModel.GetEquationMgr     ' VERIFIED
n = swEqMgr.GetCount                     ' VERIFIED
s = swEqMgr.Equation(i)                  ' VERIFIED - full text, get and set
v = swEqMgr.Value(i)                     ' VERIFIED - evaluated number, GET ONLY
```

Equation text format, as observed:

```
"R"= 88mm'Pillbox Radius        <- named global, with trailing ' comment
"D1@Sketch2"="R"                <- driven dimension referencing a global
```

So a global is "live" only if some other equation's right-hand side names it. A global that
nothing references drives no geometry, whatever its name suggests. This is worth checking —
it is a real defect class and needs no threshold to detect.

---

## 5. Editing parameters

**`EquationMgr.Value` is read-only.** Assigning to it raises:

```
Error 61837: Unable to write read-only property.
```

Set the full equation text instead:

```vb
swEqMgr.Equation(i) = """Fillet""= 10mm"   ' VERIFIED
swEqMgr.EvaluateAll                         ' VERIFY - harmless, guard it
ok = swModel.EditRebuild3                   ' VERIFIED - returned True
```

Two things this buys you:

- **Units become explicit.** Writing `10mm` into the text removes all ambiguity about what
  the number means, which matters given the read-path gotcha in section 6.
- **Comments survive if you preserve them.** The text carries any trailing `'comment`.
  Rebuild the string without it and you silently delete the user's annotation. Splice it
  back on.

Always read the value back after editing rather than assuming the write took.

---

## 6. Units

**`EquationMgr.Value` returns the document's display units, not SI.** On a part configured in
millimetres it returned `88`, `40`, `20`, `16` — not `0.088` etc. This contradicts the usual
SolidWorks API convention of metres for length, so do not reflexively divide by 1000.

Confidence: **VERIFIED** for a mm document. Behaviour on an inch document is **VERIFY** —
untested. Until that is confirmed, prefer parsing units from the equation text, which states
them explicitly, over trusting `Value` to mean anything in particular.

---

## 7. Output

Write results to a JSON file, then summarise. **VERIFIED** from VBA (`Open`/`Print #`/`Close`)
and Python. Writing notes or annotations back onto the model is **not implemented** and the
API path is unverified.

---

## 8. Dependencies (pywin32)

All **VERIFIED** 2026-11-17 against a part with a linked equation file and a library
feature, and against its parent assembly.

**No single call returns the full dependency tree.** On that part `GetDocumentDependencies2`
returned nothing and `ListExternalFileReferencesCount(True)` returned 0, yet the part was
driven by an external equation file and contained a library feature. Check all four:

```python
sw.GetDocumentDependencies2(path, True, True, False)   # flat [name, path, name, path, ...]
                                                       # works on unopened files
em.LinkToFile, em.FilePath                             # IEquationMgr: linked .txt equations
mod.ILibraryFeatureData(feat.GetDefinition()._oleobj_).LibraryPart   # on each LibraryFeature
model.ListExternalFileReferencesCount(True)           # bool arg REQUIRED, else 'Type mismatch'
```

- `ILibraryFeatureData` has no `Path` property; the source file is `LibraryPart`.
  `LinkToLibraryPart = False` means the geometry was copied in, so edits to the .SLDLFP do
  not propagate to the part.
- The linked equation file path is absolute and may be nowhere near the part. A same-named
  `.txt` next to the part is not evidence of what the part uses — read `FilePath`.
- **Where used** has no API without PDM. Run `GetDocumentDependencies2` on candidate parent
  documents and keep the ones that list the target. The answer only covers the folders scanned.
- `GetDocumentDependencies2` lists dependency paths whether or not the file exists there;
  check existence yourself.

---

## 9. Building features and checking fit (pywin32)

All **VERIFIED** 2026-11-17 building the Arduino tray rails on a BC-DF-001 test copy and a
new tray part (`prototypes/solidworks/feature_ops.py`).

- **Draw sketches in model coordinates.** Get `ISketch.ModelToSketchTransform` from the active
  sketch and push each model point through it (`IMathUtility.CreatePoint` →
  `MultiplyTransform`). Then the plane's own sketch axes never matter. Set
  `SketchManager.AddToDB = True` while drawing so nothing snaps or gains relations.
- **`InsertRefPlane` returns the `IRefPlane`, not the feature.** Rename the plane through
  `FeatureByPositionReverse(0)`; setting `.Name` on the return value fails with Type mismatch.
- **Cut direction:** an unreversed `FeatureCut4` from a plane offset along +Z cut **toward −Z**.
  Don't assume it: measure the removed volume against what you expect, as `build_tray.py` does.
- **Don't use SolidWorks' glTF export from the API.** It writes the ACTIVE document whatever
  document `Extension.SaveAs` is called on, only the selection if anything is selected, and at
  unpredictable moments an empty mesh (no primitives) because the model hasn't been drawn yet;
  activation, redraws, retries and message pumping didn't make it reliable. STL export is reliable
  but shifts geometry into positive space. `preview_states.export_glb` instead writes the GLB
  itself from `IFace2.GetTessTriangles(True)` (metres, part coordinates) and checks the mesh
  against `GetBodyBox`.
- **Interference:** `IBody2.Operations2(15901, tool, 0)` is intersect in this version (the
  `150xx` values return nothing). The **tool body is consumed**, so intersect fresh `Copy()`s
  every time, and move the copy with `ApplyTransform` for slide positions. Always run a sanity
  case that must overlap (a shifted copy of the same body) before trusting a zero.
- **Sketch outlines must not share edges.** Two rectangles touching along a line make the
  sketch invalid and the extrude fails; draw one closed outline (e.g. a U for three walls).
- **New parts:** `sw.GetUserPreferenceStringValue(8)` gives the default part template (here
  SOLIDWORKS 2026's `Part.prtdot`); `NewDocument(template, 0, 0, 0)`.
