# Normal-conducting copper structures — rule profile

STATUS: outline. Thresholds not yet populated; see SOURCES.md.

## What dominates

For copper structures the binding constraints are usually thermal management and
joining. Average power dissipation has to leave through the wall, and the
structure is typically assembled by brazing, which imposes its own geometry rules.

## Rules that matter most here

**Cooling channel geometry.** Wall thickness between channel and RF surface,
channel routing, manifold access. Thermal adequacy needs a solve; the geometry
that makes it possible does not.

**Braze joint design.** Clearance for filler, filler placement and flow path,
and sequencing when a part sees multiple braze cycles at descending temperatures.
A joint that cannot be brazed in a valid order is a geometric finding.

**Vacuum pumping.** Slot and port conductance, pumping path from the beam
aperture out.

**Tuner and coupler access.** Port clearance, wrench and adjustment access.

**Material.** OFE copper specification matters; contamination from machining
lubricant is a process rule rather than a geometric one, but the alloy
assignment is checkable.

## Explicitly out of scope

Surface field limits, pulsed surface heating, breakdown rate, thermal gradients,
frequency detuning under load. All need solves.

## To fill in

- [ ] Minimum wall between cooling channel and RF surface
- [ ] Braze clearance range
- [ ] Minimum machining radii
- [ ] Copper grade and surface finish spec
