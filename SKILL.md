---
name: rf-cavity-validation
description: Validate Siemens NX models of RF accelerating structures against manufacturability, cleanability, and RF-geometry design rules, writing findings back to the model as PMI notes. Use this skill whenever the user is checking, reviewing, or validating an NX part or assembly for an RF cavity, accelerating structure, resonator, RFQ, buncher, or beamline RF component — including requests like "check this cavity", "is this manufacturable", "review my resonator geometry", "run design rules on this .prt", or any mention of drainage, trapped volume, multipacting, wall thickness, weld access, or beam pipe cutoff. Also use when extending or debugging the NXOpen design-rule checks themselves.
---

# RF Cavity Design Rule Validation

Check NX models of RF structures against design rules and write findings back onto the
model as PMI notes so reviewers see them in context.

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

## Workflow

1. **Identify the structure type.** Ask if unclear — superconducting niobium and
   normal-conducting copper have largely disjoint rule sets. Do not guess from geometry.
2. **Load the matching reference.** `references/srf-niobium.md` or
   `references/normal-conducting-copper.md`. Read only the one that applies.
3. **Read `references/nxopen-patterns.md`** before writing or modifying any NXOpen code.
   It covers the session-versus-batch differences and the API signatures that vary by NX
   release. Skipping it is the most common cause of a script that works interactively and
   fails in batch.
4. **Run the checks.** Interactive: `scripts/check_active.py`. Batch:
   `scripts/check_batch.py`. Both delegate to `scripts/rules/`.
5. **Write PMI.** Findings attach to the offending face where one is identifiable.
6. **Report.** Summarise in chat, pointing to the PMI layer.

## Rule categories

Shared across structure types, implemented in `scripts/rules/checks.py`:

| Rule | Catches |
|---|---|
| `trapped_volume` | Pockets that won't drain during etch, rinse, or pumpdown |
| `min_fillet_radius` | Sharp edges, forming limits |
| `wall_thickness` | Sheet forming feasibility, pressure margin |
| `parallel_surfaces` | Multipacting-prone constant-gap geometry |
| `joint_access` | Weld or braze paths without line-of-sight |
| `beampipe_cutoff` | Fundamental containment and HOM propagation |
| `port_clearance` | Coupler, tuner, and flange interference |
| `units_and_material` | Wrong alloy, mm/inch mixups |

Structure-specific thresholds live in the reference files, not in code. The same rule runs
with different limits for niobium sheet than for OFE copper.

## Severity

Use three levels, and mean them:

- **BLOCK** — will fail fabrication, cleaning, or operation. Trapped volume in an SRF
  cavity is BLOCK: it survives every cleaning step and contaminates the surface.
- **REVIEW** — depends on process capability or intent the model doesn't capture. A 2 mm
  fillet might be fine or might not, depending on the vendor.
- **NOTE** — informational. Worth a reviewer's glance, not a hold.

Resist inflating severity. A report where everything is BLOCK gets ignored wholesale, which
is worse than no report.

## Output

PMI notes, prefixed `[RF-CHK]`, on a dedicated layer.

**Delete prior `[RF-CHK]` notes before writing new ones.** Reruns otherwise accumulate
duplicates and the model becomes unreadable within a few passes. `pmi_writer.py` handles
this; don't bypass it.

Also write a JSON sidecar next to the part. PMI alone can't be diffed between revisions,
can't feed a dashboard, and requires opening NX to read. The sidecar costs nothing and makes
the results usable outside the CAD seat.

Every report opens with:

```
[RF-CHK] ADVISORY — geometric design rule check only.
No RF, thermal, or structural performance is evaluated here.
Engineer review required. This is not a sign-off.
```

## Provenance

Every threshold in the reference files carries a source. See `references/SOURCES.md`.

Encode rules in your own words with numbers in structured form. Do not paste text or
figures from course notes, handbooks, or vendor catalogs — dimensional facts are free to
use, the prose explaining them is not. When a threshold has no traceable source, mark it
`UNSOURCED` rather than leaving it to look authoritative.

## Extending

New rules go in `scripts/rules/checks.py` as a function taking `(part, context)` and
returning `list[Finding]`. Register via the `@rule` decorator. Keep rules independent — no
rule should depend on another having run.

Thresholds belong in the reference files. If you find yourself hardcoding a number in
`checks.py`, it belongs in a reference file instead, with a source.
