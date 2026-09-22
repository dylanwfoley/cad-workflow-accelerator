# SolidWorks API patterns for design rule checking

Read this before writing or changing any SolidWorks automation in this skill.

Confidence levels follow the same convention as `nxopen-patterns.md`:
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

---

## 1. Transport: VBA macro vs. external Python

Two ways to drive SolidWorks. Only one of them currently works here.

| | VBA macro (in-process) | Python + pywin32 (external) |
|---|---|---|
| Status | **VERIFIED** working | **blocked**, see below |
| Entry point | `Tools > Macro > New`, run with F5 | `win32com.client` |
| Type resolution | automatic, no setup | requires makepy/gencache, unreliable here |
| Long-term intent | stopgap | **the goal** — more robust, scriptable outside the CAD seat |

**VBA is a compromise, not the destination.** The intent is for automation to run externally
via pywin32 so checks can be driven without a human in the SolidWorks UI. That path is not
working yet; the failures are recorded here so the next attempt starts informed.

What went wrong with pywin32:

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
(`GetPathName`) returned a correct result. Contrast with NX on the same machine, where the
NXOpen entitlement is genuinely absent and `Journal > Play` fails before any code runs.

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

Equations are the SolidWorks analogue of NX expressions, and the most reliable handle on a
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

The JSON sidecar is the portable output and works today. **VERIFIED**: writing both a
human-readable report and a JSON file from VBA with `Open`/`Print #`/`Close`.

There is no SolidWorks equivalent of NX PMI notes implemented here. Annotating findings back
onto the model — the in-CAD half of what this skill is meant to do — is **not implemented and
the API path is unverified**. Do not describe the tool as writing findings into the model
until that is actually built and run.
