# rf-cavity-validation

A Claude skill for checking CAD models of RF accelerating structures against geometric
design rules, reporting findings with severity and a JSON sidecar.

**Status: working prototype on SolidWorks; NX path unrun.** The SolidWorks macros in
`prototypes/solidworks/` have been executed against a real part and do what this file says
they do. Everything in `scripts/` targets NXOpen and has **never been executed** — see
Platform below.

## Platform

| Platform | Status |
|---|---|
| **SolidWorks via VBA macro** | Working. Feature tree read, equation read, equation edit + rebuild, report + JSON output all verified against a real part. |
| **SolidWorks via pywin32** | The intended destination. Not working yet; the specific failures are documented in `references/solidworks-patterns.md` so the next attempt starts informed. |
| **Siemens NX / NXOpen** | Dormant. The available NX seat is a trial with no NXOpen entitlement — `Tools > Journal > Play` fails with a license-layer error before any script code runs. |

VBA is a compromise that unblocked progress, not the long-term plan. The goal is automation
that runs outside the CAD seat.

## What it does

Checks implemented for SolidWorks, in `prototypes/solidworks/check_geometry.bas`:

| Rule | Status |
|---|---|
| `orphaned_parameter` | implemented — flags globals that drive no geometry |
| `units_and_material` | partial — unit consistency, and whether the material is within the skill's rule-set scope |
| `fillet_fit` | implemented for the arithmetic case only |
| `min_fillet_radius` | **no sourced threshold**, reports as SKIPPED |
| `wall_thickness`, `trapped_volume`, `parallel_surfaces`, `joint_access`, `beampipe_cutoff`, `port_clearance` | not implemented — need face/body interrogation |

Checks that cannot run are reported as SKIPPED with a reason rather than omitted, because
silence reads as a pass.

`apply_change.bas` applies a single approved parameter edit and reads the value back to
confirm it took.

## What it does not do

It checks geometry. It cannot evaluate RF or thermal performance — peak surface fields, Q₀,
R/Q, HOM spectra, thermal gradients, quench margin, Lorentz force detuning, and pressure
sensitivity all require an EM or thermal solve.

`scripts/rules/core.py` enforces this in code rather than in prose: constructing a finding
that references one of those quantities without `requires_solve=True` raises a `ValueError`.
Do not remove that guard. A plausible-sounding fabricated field number is indistinguishable
from a real one in a review meeting, and that is the specific failure this project exists to
prevent.

It also does not write findings back into the model. The NX design called for PMI notes; no
SolidWorks equivalent is implemented and the API path is unverified.

## Advisory only

Output flags candidates for engineer review. It never clears a design. These are cryogenic
pressure vessels or high-power structures; sign-off is a human responsibility and frequently
a code-compliance one.

Changing a model is gated on explicit approval: the tool proposes a parameter change with
its current value, proposed value, and rationale, and applies it only after a yes.

## Running

SolidWorks, interactive:

```
Tools > Macro > New  ->  paste prototypes/solidworks/check_geometry.bas  ->  F5
```

Each macro uses a uniquely named `Sub` (`RFCheckGeometry`, `RFApplyChange`) rather than
`main`, because two modules both defining `Sub main()` in one VBA project raises "Ambiguous
name detected" and the run dies before anything visible happens.

Output paths are constants at the top of each `.bas`. Both macros write a log immediately on
entry, so a failed run still leaves evidence on disk.

NX, headless — **untested, entitlement missing**:

```
%UGII_BASE_DIR%\NXBIN\run_journal.exe scripts/check_batch.py \
    -args <part.prt> [out.json] [config.json]
```

## Thresholds are intentionally empty

Every limit in `scripts/config.py` is `None`. Rules report "skipped: no threshold supplied"
rather than inventing a value. Populate from your own fabrication specifications and record
each one in `references/SOURCES.md`.

A skipped check is honest. A fabricated limit that looks authoritative is the worst possible
output. The same rule applies to the SolidWorks checks: the ones implemented so far are
deliberately limited to reference analysis, unit consistency, and arithmetic feasibility —
none of which require a threshold anyone has to defend.

## Licensing — read before pushing

There is deliberately **no LICENSE file**. Absent one, default copyright applies
and all rights are reserved, which is the correct posture for a private repo.

Before adding a license or making this public, note that the two halves of the
repo have different situations:

- `scripts/`, `prototypes/` — your own code. License however you like.
- `references/` — engineering knowledge with mixed provenance. Facts, formulas,
  and dimensional data are not copyrightable. Prose, figures, and tables copied
  from course notes, handbooks, or vendor catalogs are protected expression.

Dropping a permissive license over the whole repo asserts you can grant rights to
everything in it. If any reference content was copied rather than written, that
assertion is false. USPAS material specifically carries a
do-not-reproduce-without-permission notice.

Keep `references/SOURCES.md` current. It is what makes this auditable.

## Export control

Particle accelerator technology can fall under EAR or DOE Part 810 depending on
energy, application, and destination. Before making this repository public, adding
outside collaborators, or syncing it to a third-party service, check with your
institution's export control office. Detailed fabrication parameters for
accelerator components are exactly the kind of content that gets reviewed.

This is also a reason not to commit real `.prt` files or site fabrication specs —
`.gitignore` excludes part files for this reason as well as size.
