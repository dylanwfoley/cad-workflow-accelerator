"""Geometry interrogation helpers.

Every release-sensitive NXOpen call is isolated here so that when a signature
changes between NX versions there is exactly one place to fix it. Rules in
checks.py call these helpers and never touch NXOpen.UF directly.

All returned lengths are millimetres regardless of part units.
"""

import math

try:
    import NXOpen
    import NXOpen.UF
    _HAVE_NX = True
except ImportError:          # allows unit testing off a CAD seat
    NXOpen = None
    _HAVE_NX = False


IN_TO_MM = 25.4
ANALYTIC_RADIUS_TYPES = ("Cylindrical", "Toroidal", "Spherical")


def session():
    return NXOpen.Session.GetSession()


def uf():
    return NXOpen.UF.UFSession.GetUFSession()


def part_scale(part) -> float:
    """Multiplier converting part units to mm."""
    if part.PartUnits == NXOpen.BasePart.Units.Inches:
        return IN_TO_MM
    return 1.0


def solid_bodies(part):
    return [b for b in part.Bodies if b.IsSolidBody]


def face_type_name(face) -> str:
    return str(face.SolidFaceType).split(".")[-1]


def face_data(face):
    """Return (type_name, point, direction, radius_mm) or None on failure.

    radius is None unless the face is an analytic type where it is meaningful.
    Bsurface faces report garbage radii, hence the guard.
    """
    tname = face_type_name(face)
    try:
        data = uf().Modl.AskFaceData(face.Tag)
    except Exception:
        return None
    # VERIFY tuple shape on your NX release; see references/nxopen-patterns.md
    try:
        point = data[1]
        direction = data[2]
        radius = data[4]
    except (IndexError, TypeError):
        return None
    if tname not in ANALYTIC_RADIUS_TYPES:
        radius = None
    return (tname, point, direction, radius)


def planar_faces(body):
    return [f for f in body.GetFaces() if face_type_name(f) == "Planar"]


def normalise(v):
    n = math.sqrt(sum(c * c for c in v))
    if n == 0:
        return (0.0, 0.0, 0.0)
    return tuple(c / n for c in v)


def dot(a, b) -> float:
    return sum(x * y for x, y in zip(a, b))


def antiparallel(n1, n2, tol_deg: float = 2.0) -> bool:
    """True if two face normals face each other within tolerance.

    Used by the multipacting proxy: two planar faces whose normals oppose form
    a constant-gap region.
    """
    d = dot(normalise(n1), normalise(n2))
    return d < -math.cos(math.radians(tol_deg))


def plane_separation(p1, n1, p2) -> float:
    """Perpendicular distance from plane 1 to a point on plane 2."""
    n = normalise(n1)
    return abs(dot((p2[0] - p1[0], p2[1] - p1[1], p2[2] - p1[2]), n))


def bounding_box(body):
    """Six floats: xmin, ymin, zmin, xmax, ymax, zmax (part units)."""
    try:
        return uf().Modl.AskBoundingBox(body.Tag)
    except Exception:
        return None


# ---------------------------------------------------------------------------
# Beam pipe cutoff
# ---------------------------------------------------------------------------

C_MM_GHZ = 299.792458   # speed of light in mm*GHz

# First-root Bessel constants for circular waveguide cutoff.
# TE11 is the lowest propagating mode; TM01 is the lowest TM mode.
BESSEL_TE11 = 1.8411838   # first root of J1'
BESSEL_TM01 = 2.4048256   # first root of J0


def circular_cutoff_ghz(radius_mm: float, mode: str = "TE11") -> float:
    """Cutoff frequency of a circular waveguide of given radius.

    f_c = p * c / (2 * pi * a), where p is the relevant Bessel root.

    This is exact for an ideal circular pipe in vacuum. It is a geometric
    property, not an RF performance claim - it says what a pipe of this radius
    can carry, not what the cavity does.
    """
    if radius_mm <= 0:
        raise ValueError("radius must be positive")
    p = BESSEL_TE11 if mode.upper() == "TE11" else BESSEL_TM01
    return p * C_MM_GHZ / (2.0 * math.pi * radius_mm)


def cutoff_radius_mm(freq_ghz: float, mode: str = "TE11") -> float:
    """Inverse of circular_cutoff_ghz - radius at which a mode starts to propagate."""
    if freq_ghz <= 0:
        raise ValueError("frequency must be positive")
    p = BESSEL_TE11 if mode.upper() == "TE11" else BESSEL_TM01
    return p * C_MM_GHZ / (2.0 * math.pi * freq_ghz)


# ---------------------------------------------------------------------------
# Drainage
# ---------------------------------------------------------------------------

def downward_facing(normal, gravity=(0.0, 0.0, -1.0), tol_deg: float = 5.0) -> bool:
    """True if a face normal points with gravity, i.e. it can hold liquid above it.

    Used for drainage screening. A truly horizontal upward-facing internal
    surface will not drain in that orientation.
    """
    return dot(normalise(normal), normalise(gravity)) > math.cos(math.radians(tol_deg))
