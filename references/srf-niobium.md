# SRF niobium structures — rule profile

STATUS: outline. Thresholds not yet populated; see SOURCES.md.

## What dominates

For superconducting cavities the binding constraints are usually surface
cleanliness and cleanability rather than bulk strength. The RF surface is a few
tens of nanometres deep, so anything that contaminates or roughens it costs
gradient directly.

## Rules that matter most here

**Drainage — BLOCK when violated.** The cavity passes through chemical etch
(BCP or EP), high pressure rinse, and drying. A pocket that retains acid or
rinse water carries it into every subsequent step. This is the single rule most
worth getting right, and it is fully geometric, which makes it a good fit for
automated checking.

**HPR wand line-of-sight.** High pressure rinse only cleans what the jet reaches.
Geometry shadowed from every wand position stays dirty. Checkable as a visibility
problem from the wand axis.

**Weld access.** Electron beam welding needs line-of-sight to the joint and
clearance for the gun. Equator and iris welds in elliptical cavities constrain
the cell profile.

**Wall thickness.** Driven by sheet forming limits and by pressure vessel
requirements — cavities in a cryomodule are pressure vessels and fall under code.
Delegate the measurement to Check-Mate; the code question is an engineer's call,
not this skill's.

**Fillet radii.** Sharp features are emission-prone in high-field regions.
Whether a given feature sits in a high-field region needs a solve.

## Explicitly out of scope

Peak surface fields, Q₀, quench margin, Lorentz force detuning, df/dp,
multipacting confirmation. All require EM or thermal solves. Flag prone geometry,
report the quantity as unknown.

## To fill in

- [ ] Minimum fillet radius, from your forming spec
- [ ] Sheet thickness and tolerance
- [ ] Processing orientations actually used
- [ ] Flange and stiffening ring conventions
- [ ] Surface finish requirements
