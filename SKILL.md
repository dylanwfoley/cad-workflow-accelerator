---
name: rf-cavity-validation
description: Validate CAD models of RF accelerating structures against manufacturability, cleanability, and RF-geometry design rules, reporting findings with severity and a JSON sidecar. Primary target is SolidWorks (via VBA macro today, pywin32 intended); Siemens NX/NXOpen support exists but is dormant. Use this skill whenever the user is checking, reviewing, or validating a part or assembly for an RF cavity, accelerating structure, resonator, RFQ, buncher, or beamline RF component — including requests like "check this cavity", "is this manufacturable", "review my resonator geometry", "run design rules on this part", or any mention of drainage, trapped volume, multipacting, wall thickness, weld access, or beam pipe cutoff. Also use when extending or debugging the design-rule checks themselves.
---

# RF Cavity Design Rule Validation

Check CAD models of RF structures against geometric design rules and report findings with
severity, so a reviewer sees what needs attention and why.

## Platform status

Read this first — it determines which half of the repo is live.

| Platform | Status |
|---|---|
| **SolidWorks** | **Primary target.** Automation via VBA macro is working and verified. See `references/solidworks-patterns.md`. |
| SolidWorks via pywin32 | **The intended destination**, not yet working. Failures documented in the same reference. |
| Siemens NX / NXOpen | **Dormant.** `scripts/` targets it, but has never run — the available NX seat has no NXOpen entitlement. Do not assume it works. |

Working code for SolidWorks lives in `prototypes/solidworks/` as `.bas` macros. It is
prototype quality and does not yet cover most of the rule table below.

## The boundary you must not cross

This skill checks **geometry**. It cannot evaluate RF or thermal performance.

Never state or imply a conclusion about any of the following from geometry alone:

- Peak surface electric field, peak surface magnetic field
- Q₀, R/Q, shunt impedance, geometry factor
- HOM spectrum, trapped mode identification, damping adequacy
- Thermal gradients, quench margin, cryogenic heat load
- Lorentz force detuning, df/dp pressure sensitivity, microphonic response

These require an EM or thermal solve. If asked about them without solver output present,
say the quantity is unknown and explain what solve would produce it. Do not estimate from
similar cavities, do not scale from published designs, and do not describe a geometry as
having "acceptable fields" or "low multipacting risk."

The reason this matters more than anything else in the skill: a plausible-sounding field
estimate is indistinguishable from a real one in a review meeting, and the person reading
it may not have the background to catch it. Geometric findings are verifiable. Invented
field numbers are not. Unsolved means unknown.

What the skill *can* do is flag geometry that is **prone** to a problem — parallel wall
pairs are multipacting-prone, small radii in a high-field region are emission-prone — and
say explicitly that confirming it requires a solve.

## Advisory status

Output flags candidates for engineer review. It never clears a design. These are cryogenic
pressure vessels or high-power structures; sign-off is a human responsibility and often a
code-compliance one. Every report carries the advisory banner (see Output below) and no
finding is ever phrased as approval.

## Changing the model requires permission

Reading a model is free. **Changing one is not.** When a finding suggests a parameter should
change, propose the change and wait for an explicit yes before applying it. State:

- the exact parameter and its current value
- the proposed new value, with units
- why the finding motivates it
- whether it is reversible

Apply exactly what was approved and nothing else, then read the value back to confirm the
edit took rather than assuming it did. Never bundle an unrequested "while I was in there"
change alongside an approved one.

## Workflow

1. **Identify the structure type.** Ask if unclear — superconducting niobium and
   normal-conducting copper have largely disjoint rule sets. Do not guess from geometry, and
   do not infer it from an assigned CAD material, which is frequently just a template default.
2. **Load the matching reference.** `references/srf-niobium.md` or
   `references/normal-conducting-copper.md`. Read only the one that applies.
3. **Read the platform reference** before writing or modifying automation code:
   `references/solidworks-patterns.md` for SolidWorks, `references/nxopen-patterns.md` for NX.
   Both mark every signature with a confidence level. The SolidWorks one also records which
   approaches have already been tried and failed, so a new attempt starts informed.
4. **Run the checks.** SolidWorks: the `.bas` macros in `prototypes/solidworks/` — currently
   `check_geometry.bas` to evaluate, `apply_change.bas` to apply one approved edit.
5. **Report.** Summarise in chat and point to the written report and JSON sidecar.

## Rule categories

The rules are geometric concepts and are platform-independent. Implementation status is not.

| Rule | Catches | SolidWorks status |
|---|---|---|
| `units_and_material` | Wrong alloy, mm/inch mixups | partial — unit consistency and material-family scope |
| `orphaned_parameter` | Globals that drive no geometry | implemented |
| `fillet_fit` | Fillet larger than the material envelope | implemented, arithmetic cases only |
| `min_fillet_radius` | Sharp edges, forming limits | **no sourced threshold** |
| `wall_thickness` | Sheet forming feasibility, pressure margin | not implemented |
| `trapped_volume` | Pockets that won't drain during etch, rinse, or pumpdown | not implemented |
| `parallel_surfaces` | Multipacting-prone constant-gap geometry | not implemented |
| `joint_access` | Weld or braze paths without line-of-sight | not implemented |
| `beampipe_cutoff` | Fundamental containment and HOM propagation | not implemented |
| `port_clearance` | Coupler, tuner, and flange interference | not implemented |

Structure-specific thresholds live in the reference files, not in code. The same rule runs
with different limits for niobium sheet than for OFE copper.

**A check that cannot run must say so.** Report it as SKIPPED with the reason — "no sourced
threshold supplied", "needs face interrogation, not implemented" — rather than omitting it.
Silence reads as a pass.

## Severity

Use three levels, and mean them:

- **BLOCK** — will fail fabrication, cleaning, or operation. Trapped volume in an SRF
  cavity is BLOCK: it survives every cleaning step and contaminates the surface.
- **REVIEW** — depends on process capability or intent the model doesn't capture. A 2 mm
  fillet might be fine or might not, depending on the vendor.
- **NOTE** — informational. Worth a reviewer's glance, not a hold.

Resist inflating severity. A report where everything is BLOCK gets ignored wholesale, which
is worse than no report.

A corollary that bites in practice: only grade something BLOCK when you can defend it from
arithmetic or a sourced limit. "This fillet is 50% of the wall thickness" is data, not a
verdict — reporting the ratio is honest, calling it a failure without a forming limit is not.

## Output

A human-readable report and a **JSON sidecar** next to the part. JSON because a report alone
can't be diffed between revisions, can't feed a dashboard, and requires a CAD seat to read.

Every report opens with:

```
[RF-CHK] ADVISORY — geometric design rule check only.
No RF, thermal, or structural performance is evaluated here.
Engineer review required. This is not a sign-off.
```

**Writing findings back into the model is not implemented for SolidWorks.** The NX design
used PMI notes on a dedicated layer, prefixed `[RF-CHK]`, deleting prior notes before each
run so reruns don't accumulate duplicates. No equivalent exists on the SolidWorks side yet
and the API path is unverified — do not describe the tool as annotating the model until it
actually does.

## Provenance

Every threshold in the reference files carries a source. See `references/SOURCES.md`.

Encode rules in your own words with numbers in structured form. Do not paste text or
figures from course notes, handbooks, or vendor catalogs — dimensional facts are free to
use, the prose explaining them is not. When a threshold has no traceable source, mark it
`UNSOURCED` rather than leaving it to look authoritative.

## Extending

For SolidWorks, add a check as a `Private Sub` in `check_geometry.bas` that calls
`AddFinding rule, severity, message`. Keep checks independent — no check should depend on
another having run. Prefer checks that need no threshold (reference analysis, unit
consistency, arithmetic feasibility) since those can be trusted today.

The NX path in `scripts/rules/checks.py` takes `(part, context)` and returns `list[Finding]`,
registered via the `@rule` decorator. It is dormant; see Platform status.

Thresholds belong in the reference files, never hardcoded in a check. If you find yourself
typing a number into check code, it belongs in a reference file instead, with a source.
