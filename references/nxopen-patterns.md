# NXOpen patterns for design rule checking

Read this before writing or changing any NXOpen code in this skill.

**Version caution.** NXOpen signatures change between NX releases, and the `NXOpen.UF`
layer is the least stable part. Every signature below is marked with a confidence level.
Anything marked VERIFY must be confirmed against the NX version actually installed before
being trusted — check the NXOpen reference docs shipped with your install
(`UGII_BASE_DIR/UGOPEN/`) rather than assuming.

## Contents

1. Session versus batch — the differences that bite
2. Part and body acquisition
3. Face interrogation
4. PMI notes
5. Layers
6. Saving

---

## 1. Session versus batch

This is the main reason the skill has two entry points rather than one.

| Concern | Interactive session | Headless batch |
|---|---|---|
| Part acquisition | `theSession.Parts.Work` already set | must `Parts.OpenBaseDisplay()` or `Parts.Open()` |
| UI available | yes | **no** — any `NXOpen.UI.GetUI()` call fails |
| Output channel | `ListingWindow` shows to user | `ListingWindow` goes to stdout / log |
| Persistence | user saves, or leave dirty for inspection | **must save explicitly or all PMI is lost** |
| Undo marks | useful, user may want to revert | still set them; cheap insurance |
| Display updates | needed for user to see PMI | skip — wasted time, sometimes errors |

Invocation for batch:

```
%UGII_BASE_DIR%\NXBIN\run_journal.exe check_batch.py -args <part.prt> <out.json>
```

Confidence: HIGH on `run_journal.exe -args`. Arguments land in `sys.argv[1:]`.

**The trap.** In batch there is no work part until you open one. Code written
interactively that starts from `theSession.Parts.Work` returns `NXOpen.Part.Null` in batch
and then fails with an unhelpful error several lines later. Acquire the part in the
adapter, pass it into the rules, and the rules stay identical between modes.

```python
# batch
base, status = theSession.Parts.OpenBaseDisplay(part_path)
# VERIFY: returns (BasePart, PartLoadStatus) on most releases
part = theSession.Parts.Work
```

`OpenBaseDisplay` loads without requiring a graphics display. `Parts.Open()` also exists
but behaves differently across releases regarding the work part. Confidence: MEDIUM —
verify which your install prefers.

---

## 2. Part and body acquisition

```python
import NXOpen

theSession = NXOpen.Session.GetSession()
part = theSession.Parts.Work          # HIGH confidence
for body in part.Bodies:              # HIGH
    if not body.IsSolidBody:          # HIGH
        continue
    faces = body.GetFaces()           # HIGH
    edges = body.GetEdges()           # HIGH
```

Units — check before interpreting any number:

```python
is_inches = (part.PartUnits == NXOpen.BasePart.Units.Inches)   # HIGH
```

Every threshold in this skill is metric. Convert the *measurement* to mm rather than
converting the threshold, so the reported value matches what the reference file states.

Mass properties and bounding box via the UF layer:

```python
ufs = NXOpen.UF.UFSession.GetUFSession()          # HIGH
box = ufs.Modl.AskBoundingBox(body.Tag)           # MEDIUM - returns 6 floats
mp = ufs.Modl.AskMassProps3d(
    [body.Tag], 1, 1, 1, 0.9, 1, 0.999)           # VERIFY - arg order varies
```

`AskMassProps3d` argument order and return shape differ noticeably between releases. If a
rule only needs volume, prefer `NXOpen.MeasureManager` which is more stable:

```python
mm = part.MeasureManager                                    # HIGH
mb = mm.NewMassProperties(unit_array, 0.999, [body])        # VERIFY
volume = mb.Volume
```

---

## 3. Face interrogation

Face type drives most geometric rules:

```python
ft = face.SolidFaceType      # HIGH
# NXOpen.Face.FaceType: Planar, Cylindrical, Conical, Spherical,
# Toroidal, Swept, Bsurface, ...
```

For radius and normal direction:

```python
ufs = NXOpen.UF.UFSession.GetUFSession()
data = ufs.Modl.AskFaceData(face.Tag)
# VERIFY - typically (type, point, dir, box, radius, rad_data, norm_dir)
# 'radius' is meaningful only for analytic face types. For Bsurface it is junk.
```

Confidence: MEDIUM on `AskFaceData`. This is the single most release-sensitive call in the
skill. Guard it:

```python
if face.SolidFaceType not in (NXOpen.Face.FaceType.Cylindrical,
                              NXOpen.Face.FaceType.Toroidal,
                              NXOpen.Face.FaceType.Spherical):
    return None   # radius not meaningful
```

**Consider Check-Mate instead.** NX ships its own design-rule framework (Check-Mate /
Requirements Validation) with built-in checks for wall thickness, draft, and geometry
quality, and it accepts user-defined checks. For thickness in particular, its checker is
better than anything reasonable to reimplement here, and its results land in a format your
reviewers may already know. Prefer calling Check-Mate and reading its results over
rebuilding equivalent geometry interrogation. Reimplement only what Check-Mate lacks —
drainage orientation analysis and beam pipe cutoff being the clear examples.

---

## 4. PMI notes

The least stable API in this skill. Expect to adjust.

```python
builder = part.Annotations.CreatePmiNoteBuilder(NXOpen.Annotations.PmiNote.Null)
builder.Text.TextBlock.SetText(lines)        # list[str]
builder.Origin.SetInferRelativeToGeometry(True)
# attach leader to the offending face
leader = builder.Leader.Leaders  # LeaderData collection
note = builder.Commit()
builder.Destroy()
```

Confidence: MEDIUM on the builder name and `SetText`. LOW on leader attachment — the
`LeaderData` setup varies most. VERIFY all of it.

Practical notes:

- PMI lives in model views. A note created with no view association may not display where
  expected.
- Attach to a face via its tag when available; fall back to a part-origin note rather than
  failing the whole run. A finding reported at the origin is still a finding.
- Keep text to three or four short lines. PMI does not wrap gracefully and long notes
  overlap each other into illegibility.

**Idempotency is not optional.** Delete prior `[RF-CHK]` notes before writing:

```python
stale = [a for a in part.Annotations.PmiNotes
         if a.GetText() and a.GetText()[0].startswith("[RF-CHK]")]
# VERIFY: collection name and GetText() shape
theSession.UpdateManager.AddToDeleteList(stale)
theSession.UpdateManager.DoUpdate(mark)
```

Without this, three check runs leave three overlapping copies of every finding and the
model becomes unusable. This is the most likely thing to make an engineer stop using the
tool.

---

## 5. Layers

Put PMI on a dedicated layer so reviewers can toggle findings off:

```python
part.Layers.WorkLayer = RF_CHK_LAYER      # HIGH
```

Pick a layer from your site's unused range — layer conventions are usually set by a
drafting standard, so confirm before hardcoding. Restore the previous work layer when
done; leaving it changed is a surprise the user did not ask for.

---

## 6. Saving

```python
# batch: mandatory
part.Save(NXOpen.BasePart.SaveComponents.TrueValue,
          NXOpen.BasePart.CloseAfterSave.FalseValue)   # HIGH
```

Interactive: **do not save.** Leave the part dirty so the user reviews and decides. Saving
someone's part without asking is destructive if they had unsaved work, and it removes their
ability to simply undo the PMI.

Set an undo mark at the start of either mode so the whole check can be rolled back:

```python
mark = theSession.SetUndoMark(NXOpen.Session.MarkVisibility.Visible, "RF-CHK")
```
