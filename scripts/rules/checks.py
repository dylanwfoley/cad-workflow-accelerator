"""Design rule implementations.

Each rule takes (part, context) and returns list[Finding]. Rules are independent
- never assume another has run.

Thresholds arrive via context, loaded from the structure-type reference file.
Do not hardcode limits here; a number in this file with no source is a bug.
"""

from .core import Finding, Severity, rule
from . import geometry as geo


def _thr(context: dict, key: str, default=None):
    return context.get("thresholds", {}).get(key, default)


def _src(context: dict, key: str) -> str:
    return context.get("sources", {}).get(key, "UNSOURCED")


# ---------------------------------------------------------------------------

@rule("units_and_material")
def units_and_material(part, context) -> list[Finding]:
    """Catch the mixups that silently invalidate every other rule.

    Runs first in spirit even though rule order is not guaranteed - if units are
    wrong, every measured value in the report is wrong by 25.4x.
    """
    out = []
    expected = context.get("expected_units", "mm")
    actual = "in" if geo.part_scale(part) != 1.0 else "mm"
    if actual != expected:
        out.append(Finding(
            rule="units_and_material",
            severity=Severity.REVIEW,
            message=(f"Part units are {actual}, expected {expected}. Measurements below "
                     "are converted, but check the model was built in intended units."),
        ))

    expected_mat = context.get("expected_material")
    if expected_mat:
        # Material assignment lives in part attributes; name varies by site
        # template, so check the attribute the caller nominates.
        attr = context.get("material_attribute", "MATERIAL")
        try:
            found = part.GetStringAttribute(attr)
        except Exception:
            found = None
        if not found:
            out.append(Finding(
                rule="units_and_material",
                severity=Severity.REVIEW,
                message=f"No '{attr}' attribute found; material unverified.",
            ))
        elif expected_mat.lower() not in found.lower():
            out.append(Finding(
                rule="units_and_material",
                severity=Severity.BLOCK,
                message=(f"Material is '{found}', expected {expected_mat}. Wrong alloy "
                         "invalidates forming, thermal, and RF surface assumptions."),
                source=_src(context, "material"),
            ))
    return out


# ---------------------------------------------------------------------------

@rule("min_fillet_radius")
def min_fillet_radius(part, context) -> list[Finding]:
    """Flag analytic faces below the minimum radius for the process.

    Sharp internal features are emission-prone in high-field regions and may be
    outside forming or machining capability. Whether a given radius sits in a
    high-field region cannot be determined here - that needs a solve.
    """
    limit = _thr(context, "min_fillet_radius_mm")
    if limit is None:
        return [Finding("min_fillet_radius", Severity.NOTE,
                        "Skipped: no min_fillet_radius_mm threshold supplied.")]
    scale = geo.part_scale(part)
    out = []
    for body in geo.solid_bodies(part):
        for face in body.GetFaces():
            fd = geo.face_data(face)
            if not fd or fd[3] is None:
                continue
            r_mm = fd[3] * scale
            if 0 < r_mm < limit:
                out.append(Finding(
                    rule="min_fillet_radius",
                    severity=Severity.REVIEW,
                    message=("Radius below process minimum. If this face sits in a "
                             "high-field region it is emission-prone; a solve is "
                             "required to determine that."),
                    face_tag=face.Tag,
                    body_name=body.Name or None,
                    measured=r_mm,
                    threshold=limit,
                    units="mm",
                    source=_src(context, "min_fillet_radius"),
                    requires_solve=True,
                ))
    return out


# ---------------------------------------------------------------------------

@rule("parallel_surfaces")
def parallel_surfaces(part, context) -> list[Finding]:
    """Multipacting proxy: opposed planar faces at a near-constant small gap.

    This is a geometry screen only. Multipacting depends on field strength,
    frequency, and secondary emission yield of the actual surface. Geometry can
    say 'this is the shape where it happens', never 'this will multipact'.
    """
    gap_max = _thr(context, "parallel_gap_max_mm")
    if gap_max is None:
        return []
    scale = geo.part_scale(part)
    out = []
    for body in geo.solid_bodies(part):
        planes = geo.planar_faces(body)
        for i, f1 in enumerate(planes):
            d1 = geo.face_data(f1)
            if not d1:
                continue
            for f2 in planes[i + 1:]:
                d2 = geo.face_data(f2)
                if not d2:
                    continue
                if not geo.antiparallel(d1[2], d2[2]):
                    continue
                gap = geo.plane_separation(d1[1], d1[2], d2[1]) * scale
                if 0 < gap <= gap_max:
                    out.append(Finding(
                        rule="parallel_surfaces",
                        severity=Severity.NOTE,
                        message=("Opposed parallel faces form a constant gap - the "
                                 "geometry class associated with multipacting. Whether "
                                 "resonance occurs depends on field and surface "
                                 "condition; a solve is required."),
                        face_tag=f1.Tag,
                        body_name=body.Name or None,
                        measured=gap,
                        threshold=gap_max,
                        units="mm",
                        source=_src(context, "parallel_gap"),
                        requires_solve=True,
                    ))
    return out


# ---------------------------------------------------------------------------

@rule("beampipe_cutoff")
def beampipe_cutoff(part, context) -> list[Finding]:
    """Check beam pipe radii against fundamental containment.

    Two competing requirements: the pipe must be small enough that the
    fundamental stays trapped in the cavity, and often large enough that HOMs
    propagate out to dampers. Both are geometric consequences of radius, not
    performance claims.
    """
    f0 = context.get("fundamental_ghz")
    if f0 is None:
        return [Finding("beampipe_cutoff", Severity.NOTE,
                        "Skipped: no fundamental_ghz supplied in context.")]
    pipe_radii = context.get("beampipe_radii_mm")
    if not pipe_radii:
        return [Finding("beampipe_cutoff", Severity.NOTE,
                        "Skipped: identify beam pipe faces and supply "
                        "beampipe_radii_mm. Auto-detection of which cylindrical "
                        "face is the beam pipe is unreliable; ask the user.")]

    r_crit = geo.cutoff_radius_mm(f0, "TE11")
    out = []
    for r in pipe_radii:
        fc = geo.circular_cutoff_ghz(r, "TE11")
        if r >= r_crit:
            out.append(Finding(
                rule="beampipe_cutoff",
                severity=Severity.BLOCK,
                message=(f"Beam pipe radius {r:.2f} mm has TE11 cutoff {fc:.3f} GHz, "
                         f"at or below the {f0:.3f} GHz fundamental. The accelerating "
                         "mode can propagate out of the cavity."),
                measured=r,
                threshold=r_crit,
                units="mm",
                source=_src(context, "beampipe_cutoff"),
            ))
        else:
            margin = (r_crit - r) / r_crit * 100.0
            sev = Severity.REVIEW if margin < 5.0 else Severity.NOTE
            out.append(Finding(
                rule="beampipe_cutoff",
                severity=sev,
                message=(f"TE11 cutoff {fc:.3f} GHz vs {f0:.3f} GHz fundamental "
                         f"({margin:.1f}% radius margin). HOM extraction above cutoff "
                         "requires a mode spectrum from a solve."),
                measured=r,
                threshold=r_crit,
                units="mm",
                source=_src(context, "beampipe_cutoff"),
            ))
    return out


# ---------------------------------------------------------------------------

@rule("drainage")
def drainage(part, context) -> list[Finding]:
    """Screen for internal surfaces that will not drain.

    Critical for SRF: a pocket that holds acid or rinse water survives every
    subsequent cleaning step and contaminates the RF surface.

    This implementation screens for horizontal upward-facing internal planar
    faces in the nominated orientations. It does NOT do full trapped-volume
    detection - that needs a proper cavity/void analysis. Treat a clean result
    as 'no obvious flat puddle surface', not 'drains completely'.
    """
    orientations = context.get("drain_orientations")
    if not orientations:
        return [Finding("drainage", Severity.NOTE,
                        "Skipped: no drain_orientations supplied. Supply the gravity "
                        "vectors for each orientation used during processing.")]
    out = []
    for body in geo.solid_bodies(part):
        for face in geo.planar_faces(body):
            fd = geo.face_data(face)
            if not fd:
                continue
            trapping = [o for o in orientations if geo.downward_facing(fd[2], o)]
            if len(trapping) == len(orientations):
                out.append(Finding(
                    rule="drainage",
                    severity=Severity.BLOCK,
                    message=("Planar face holds liquid in every nominated processing "
                             "orientation. Will not drain during etch or rinse."),
                    face_tag=face.Tag,
                    body_name=body.Name or None,
                    source=_src(context, "drainage"),
                ))
            elif trapping:
                out.append(Finding(
                    rule="drainage",
                    severity=Severity.REVIEW,
                    message=(f"Planar face traps liquid in {len(trapping)} of "
                             f"{len(orientations)} orientations. Confirm the process "
                             "sequence avoids those."),
                    face_tag=face.Tag,
                    body_name=body.Name or None,
                    source=_src(context, "drainage"),
                ))
    if not out:
        out.append(Finding(
            rule="drainage",
            severity=Severity.NOTE,
            message=("No flat trapping faces found. This is a screen only - full "
                     "trapped-volume detection requires void analysis, so this is not "
                     "evidence the part drains completely."),
        ))
    return out


# ---------------------------------------------------------------------------

@rule("wall_thickness")
def wall_thickness(part, context) -> list[Finding]:
    """Delegate to NX Check-Mate rather than reimplementing.

    Check-Mate's thickness checker handles the hard cases (curved walls, local
    minima on Bsurface faces) far better than face-pair distance heuristics.
    See references/nxopen-patterns.md section 3.
    """
    return [Finding(
        rule="wall_thickness",
        severity=Severity.NOTE,
        message=("Not implemented here by design. Run NX Check-Mate's wall thickness "
                 "check and import its results; face-pair heuristics give false "
                 "confidence on curved cavity walls."),
    )]
