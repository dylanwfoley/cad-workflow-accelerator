# rf-cavity-validation

A Claude skill for checking Siemens NX models of RF accelerating structures
against geometric design rules, writing findings back to the model as PMI notes.

**Status: untested draft.** Nothing in `scripts/` touching NXOpen has ever been
executed against a real NX installation. Treat every API call as unverified until
you have run it on a throwaway copy of a part. See
`references/nxopen-patterns.md`, which marks each signature HIGH, MEDIUM, or
VERIFY confidence.

## What it does

Six geometric rules, run either inside an interactive NX session or headless via
`run_journal`:

| Rule | Status |
|---|---|
| `units_and_material` | implemented |
| `min_fillet_radius` | implemented, threshold unset |
| `parallel_surfaces` | implemented, threshold unset |
| `beampipe_cutoff` | implemented and unit-tested |
| `drainage` | screen only, orientations unset |
| `wall_thickness` | deliberately delegated to NX Check-Mate |

## What it does not do

It checks geometry. It cannot evaluate RF or thermal performance — peak surface
fields, Q₀, R/Q, HOM spectra, thermal gradients, quench margin, Lorentz force
detuning, and pressure sensitivity all require an EM or thermal solve.

`scripts/rules/core.py` enforces this in code rather than in prose: constructing a
finding that references one of those quantities without `requires_solve=True`
raises a `ValueError`. Do not remove that guard. A plausible-sounding fabricated
field number is indistinguishable from a real one in a review meeting, and that is
the specific failure this project exists to prevent.

## Advisory only

Output flags candidates for engineer review. It never clears a design. These are
cryogenic pressure vessels or high-power structures; sign-off is a human
responsibility and frequently a code-compliance one.

## Running

Interactive, inside NX:

```
File > Execute > NX Open  ->  scripts/check_active.py
```

Leaves the part dirty on purpose. Review the PMI layer, then save or undo.

Headless:

```
%UGII_BASE_DIR%\NXBIN\run_journal.exe scripts/check_batch.py \
    -args <part.prt> [out.json] [config.json]
```

Saves the part — mandatory, or the PMI is discarded when the process exits.
Exit code 2 on any BLOCK finding, so it can gate a CI job.

## Thresholds are intentionally empty

Every limit in `scripts/config.py` is `None`. Rules report "skipped: no threshold
supplied" rather than inventing a value. Populate from your own fabrication
specifications and record each one in `references/SOURCES.md`.

A skipped check is honest. A fabricated limit that looks authoritative is the
worst possible output.

## Licensing — read before pushing

There is deliberately **no LICENSE file**. Absent one, default copyright applies
and all rights are reserved, which is the correct posture for a private repo.

Before adding a license or making this public, note that the two halves of the
repo have different situations:

- `scripts/` — your own code. License however you like.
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
