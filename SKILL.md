---
name: cad-workflow-accelerator
description: CAD Workflow Accelerator. Work with CAD models through their native APIs — open, inspect, and (within a user-set edit policy) change parts, assemblies, and drawings. Reads feature trees, sketches, equations and global variables, linked equation files, library features, file dependency and where-used trees, and suppression state. Changes are made on a test copy first, previewed as an animated 3D artifact, and committed to the real model only after approval; rebuild failures are traced to the feature and sketch geometry responsible. Target platform is SolidWorks via pywin32. Use whenever the user wants to read, audit, query, or change a CAD file or model programmatically — "read the feature tree", "what does this part depend on", "what drives this dimension", "change this parameter", "why won't this rebuild", "tap into the SolidWorks API", "purge the previews", "demo preview", or any .SLDPRT/.SLDASM/.SLDDRW path.
---

# CAD Workflow Accelerator

Speed up CAD work by driving the CAD software through its API: read, audit and change a
model from outside the CAD UI, with every change tried on a copy, previewed, and approved
first. Scripts live in `prototypes/solidworks/`; each takes a file path and writes JSON.
Before writing or changing any SolidWorks automation, read `references/solidworks-patterns.md`:
it marks every call VERIFIED or VERIFY and records the approaches that failed.

## Before touching SolidWorks

- **Check whether SolidWorks is running.** If it isn't, say so before connecting: connecting
  starts it, takes a while, and an API-started SolidWorks is **invisible** until you set
  `Visible = True`. Make it visible, or quit it when done. Never leave a hidden instance running.
- **Ask the user to keep their hands off SolidWorks while a script changes a model.** An open
  Edit Feature panel or other UI command makes API changes fail or act on a half-edited
  feature, and the failure looks like a geometry problem.
- Connect with the pattern in `sw_connect.py`: dynamic `Dispatch`, then
  `gencache.EnsureModule` by LIBID, then wrap every object from its raw pointer
  (`mod.IModelDoc2(obj._oleobj_)`). Naive `Dispatch` / `EnsureDispatch` don't work here.
- Open read-only unless making an approved change. Reuse a document the user already has open.

## Reading

| Need | Script | Status |
|---|---|---|
| Feature tree, sub-features, suppression, equations | `read_feature_tree.py` | VERIFIED |
| Every dimension and global, sorted into edit groups | `read_dimensions.py` | VERIFIED |
| Dependencies, linked equation file, library features, where used | `read_dependencies.py` | VERIFIED |

**A dependency tree has four sources** and `GetDocumentDependencies2` covers only one. Also
check `IEquationMgr.LinkToFile`/`FilePath`, `ILibraryFeatureData.LibraryPart` on every
`LibraryFeature`, and `ListExternalFileReferencesCount(True)`. Report the file each one actually
points at (a same-named copy next to the part is not evidence). If a source wasn't checked,
say so: "no dependencies" from a partial check is not a clean result.

## Edit permissions: ask first, then follow the policy

Each project has a `cad-edit-policy.json` (looked up from the model's folder upward) that
says which **groups** of dimensions the agent may change freely, must ask about, or must never
touch. `read_dimensions.py` sorts every dimension into one group:

| Group | What it is |
|---|---|
| `linked_globals` | globals from the linked equation .txt (often shared, decided by a team) |
| `bound_to_linked` | dimensions driven by those globals |
| `library_feature` | geometry inserted from a .SLDLFP |
| `local_globals` | globals defined in the model |
| `bound_to_local` | dimensions driven by local globals |
| `unbound` | plain dimensions no equation drives |
| `reference` | driven reference dimensions (never editable) |

plus `linked_equation_file` (editing the .txt itself) and `other_changes` (features,
suppression, material, contour selections, saving). Each gets `allow`, `ask` or `deny`;
`overrides` can set a single name.

**If no policy file exists, stop before any change and ask the user to set one.** Run
`read_dimensions.py`, show the groups with their counts and examples, and ask which are
allow / ask / deny. Write their answer to `cad-edit-policy.json` in the project folder with a
`set_by` note. Never pick the decisions yourself, never mark anything `allow` they didn't, and
never edit an existing policy file — only the user changes it. Until a policy exists,
everything is `ask`.

`deny` means refuse and say only the user can change the policy. `ask` means show the
current and proposed value and wait for a yes. `allow` still goes through the workflow below.

## Making a change

Every change, including `allow` ones, goes through a test copy first.

1. **Policy check.** `deny` → stop here.
2. **Test copy.** Copy the model to a scratch folder under a new name (SolidWorks can't open
   two files with the same name), open it writable, and take a snapshot
   (`contour_repair.take_snapshot`). The copy still links to the real equation file and
   library parts: never write to those from the copy.
3. **Apply on the copy** (`edit_dimension.py` checks the policy), rebuild, and run
   `contour_repair.failed_features`. Never treat a rebuild as successful just because the
   value changed.
4. **If anything fails, troubleshoot before reporting** (next section).
5. **If it rebuilds, preview it** (see Previews). Publish it, record it with
   `previews.py add`, and give the user the link.
6. **Ask for approval** with the preview link, the exact change, its group, and what depends
   on it.
7. **Commit.** On a yes, apply the same change to the real model, rebuild, and check that the
   result matches the copy (same failing-feature list, i.e. none; same values read back).
   Saving is a separate yes.
8. **Clean up.** Close the copy without saving and delete it.

**Adding features or new parts** (an `other_changes` ask): build them on the test copy with
`feature_ops.Builder` (offset planes, sketches drawn in model coordinates, extrudes, cuts).
Check every feature by its position and its added or removed volume, not just a clean rebuild.
For parts that move or fit together, check interference with `IBody2.Operations2(15901, …)` on
fresh body copies, including a sanity case that must collide. Model a new part in the host
part's coordinates so the preview can place it directly; see the patterns reference, section 9.

## Troubleshooting a failed rebuild

Work down this ladder and report what each step found:

1. **Which features fail:** name, type, error code, and whether it's a warning.
2. **Why them:** trace parents from the changed dimension to each failing feature
   (`GetParents`) — e.g. Fillet1 → Loft1 → Shell1 → Sketch27 → Boss-Extrude8.
3. **Lost references:** for an extrude/cut, try reselecting the regions it used before
   (`contour_repair.plan_repair` then `apply_repair`, on the copy only). The plan matches
   regions by position and size; regions bounded by the sketch face's own edges are skipped.
4. **Isolate the geometry:** if SolidWorks refuses the reselection, try each region alone to
   find exactly which ones can't be built.
5. **Report:** the failing feature, its sketch, the exact entities that won't build, and the
   likely cause. Do not redesign anything to make it pass; offer options and let the user
   decide.

Reselection only fixes lost references. If SolidWorks refuses a region on its own, the
upstream change made that geometry unbuildable (BC-DF-001: at Fillet1 = 6 mm, three of
Boss-Extrude8's four rings fail alone) and no selection will fix it.

## Previews

Change previews are published artifacts, so the user can open them on any device signed in
to their account and share them if they choose.

```
python prototypes/solidworks/preview_states.py <model> <name> <value+units> <states dir> [--steps 4] [--approved]
python prototypes/preview/build_preview.py <states dir> <page dir>
```

`preview_states.py` checks the policy, copies the model, steps the value from current to
proposed, rebuilds and exports a GLB at every step, records which features newly fail or
warn at each step, then closes and deletes the copy. Every state is real SolidWorks geometry;
nothing is interpolated. The sweep also finds *where* a change starts to break (Fillet1 on
BC-DF-001 fails from 5.5 mm, not just at 6).

`build_preview.py` makes one self-contained page (geometry embedded; artifacts don't serve
.glb files): a value scrubber over the real states, a rebuild status per state, and a
**deviation map** shading each surface by how far it moved from the current part. Publish
`<page dir>/index.html` with the Artifact tool (icon `cube`), then `previews.py add`.

The page follows the **teardown** skill's rules (one input drives everything, readouts and
geometry from the same manifest, one accent, an idle tour that hands control over on touch).
Those rules are already built into `prototypes/preview/template.html`, so a normal preview
does not load teardown. Invoke the teardown skill when:

- changing the preview page's design, or
- the user asks for a film, a video, or a full teardown-style simulator of a change.

Use **anatomy** only for explanatory figures (e.g. a troubleshooting diagram), never for a
faithful picture of the user's part, and never run its `publish.mjs`: that pushes to a public
gallery. Teardown's own renders and screenshots need `CHROMIUM` set to a Chrome or Chromium
binary (set in the user's settings).

## External skills and licences

The user relies on several external skills, installed in `~/.claude/skills`: teardown (MIT),
anatomy (MIT), Emil Kowalski's skills (MIT), arena (MIT) and impeccable (Apache 2.0). Use them
freely: reading their instructions, following their design advice and running their installed
tools copies nothing into the user's work. Their code is another matter:

- **Never copy an external skill's files or code into this repo** unless its copyright and
  licence notice comes with it. For Apache 2.0 code, also note any changes made to it.
- **Outputs that inline a skill's code carry its notice.** Teardown's build inlines its runtime
  kit into the pages it makes, and anatomy's pages can inline anatomy's kit. Any such page that
  is published, shared or committed must include that skill's MIT notice (copyright line plus
  licence text, from the skill's `LICENSE` file). The accelerator's own previews use neither
  kit and need no notice.
- **Using a skill's installed tools at runtime is fine** (e.g. `check_page.cjs` loading the
  Playwright that teardown installed). Don't vendor those packages into the repo.

When unsure whether something counts as copying, say so and ask the user rather than guessing.

Before publishing geometry from a project you haven't published from before, ask: some
designs are confidential or export-controlled, and a preview carries the part's shape.

**Demo preview.** When the user says "demo preview", open the demo with the Artifact tool
(`action: "open"`, the `artifact` URL in `prototypes/preview/demo/expected.json`): BC-DF-001
Fillet1 5 → 4 mm. Don't rebuild or republish it unless asked. To check that the preview
pipeline still works (after changing any preview code, or when asked to validate it), run
`python prototypes/preview/validate_demo.py`. It re-runs the demo on a test copy, compares
every step with the recorded run, and loads the page under an artifact-like security policy.
Report each PASS/FAIL; a mismatch means either the code or the demo part changed, so say
which you think it is rather than updating `expected.json` on your own.

**Purging.** The demo is never purged: `previews.py list` shows it apart from the purgeable
ones and `previews.py purged` refuses it. When the user asks to purge previews: `previews.py list <model>` → show them →
for each one they pick, call the Artifact tool with `action: "delete"` and the URL (the user
confirms each) → `previews.py purged <model> <url>`. A deleted preview can't be recovered. Only
delete previews the user named or asked to purge.

## Gotchas

- **Units:** `IEquationMgr.Value(i)` and `IDimension.Value` are in **document display units**;
  `SystemValue` is meters/radians. Always write units explicitly when setting values.
- **`EquationMgr.Value` is read-only.** Write the full `Equation(i)` text, keeping any
  trailing `'comment`.
- **Methods live on specific interfaces** (`FeatureByName` is on `IPartDoc`). An
  `AttributeError` on a typed wrapper usually means the wrong interface.
- **An omitted required argument fails as `Type mismatch`.**
- **Region and contour edges are `IEdge`s** (model-space curves), not sketch segments.
- **Selections passed to the API** (e.g. `IExtrudeFeatureData2.Contours`) must be a
  `VARIANT(VT_ARRAY | VT_DISPATCH, [obj._oleobj_, …])`.
- **The feature tree includes non-geometry folders.** Filter by `GetTypeName2`.
- **`~$` files** next to a document mean it's open somewhere. Don't write to it.

## Other files

- `references/solidworks-patterns.md`: verified SolidWorks API calls and the approaches that
  failed. Read before writing new automation.
- `mcp-server/`: MCP tools for the active document (feature tree, equations, a
  policy-free equation edit that requires `confirmed=True`). `test_direct.py` there edits an
  equation named "Fillet" on the active document: never run it against a real part.
- `prototypes/solidworks/*.bas`: VBA macro fallback, for machines without Python.
