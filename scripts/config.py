"""Build the context dict the rules consume.

Thresholds live in structure-type profiles, not in rule code. A rule that
hardcodes a limit cannot be reviewed against a source.

Profiles here are DRAFT and several values are UNSOURCED placeholders. Do not
run this against a real design review until the profile for your structure type
has been filled in and each number traced in references/SOURCES.md.
"""

import json
import os


# Gravity vectors for typical SRF processing orientations. Supply the ones your
# process actually uses - vertical etch and horizontal HPR are not the same.
ORIENTATION_VERTICAL = (0.0, 0.0, -1.0)
ORIENTATION_INVERTED = (0.0, 0.0, 1.0)
ORIENTATION_HORIZONTAL = (0.0, -1.0, 0.0)


PROFILES = {
    "srf_niobium": {
        "expected_units": "mm",
        "expected_material": "Nb",
        "thresholds": {
            # DRAFT - verify all against your fabrication spec
            "min_fillet_radius_mm": None,      # UNSOURCED
            "parallel_gap_max_mm": None,       # UNSOURCED
        },
        "drain_orientations": [ORIENTATION_VERTICAL, ORIENTATION_INVERTED],
        "sources": {},
    },
    "normal_conducting_copper": {
        "expected_units": "mm",
        "expected_material": "OFE",
        "thresholds": {
            "min_fillet_radius_mm": None,      # UNSOURCED
            "parallel_gap_max_mm": None,       # UNSOURCED
        },
        "drain_orientations": [ORIENTATION_VERTICAL],
        "sources": {},
    },
}


def load_config_file(path: str) -> dict:
    if not path or not os.path.isfile(path):
        return {}
    with open(path) as fh:
        return json.load(fh)


def load_context(part, overrides: dict = None) -> dict:
    """Assemble context: profile defaults, then part attributes, then overrides.

    Part attributes let a model carry its own fundamental frequency and beam pipe
    radii so a batch run needs no external config.
    """
    overrides = overrides or {}
    stype = overrides.get("structure_type") or _part_attr(part, "RF_STRUCTURE_TYPE")

    context = {"structure_type": stype}
    if stype in PROFILES:
        context.update(json.loads(json.dumps(PROFILES[stype])))
    else:
        context["thresholds"] = {}
        context["sources"] = {}

    f0 = overrides.get("fundamental_ghz") or _part_attr(part, "RF_FUNDAMENTAL_GHZ")
    if f0:
        try:
            context["fundamental_ghz"] = float(f0)
        except (TypeError, ValueError):
            pass

    radii = overrides.get("beampipe_radii_mm")
    if radii:
        context["beampipe_radii_mm"] = [float(r) for r in radii]

    for key, value in overrides.items():
        if key == "thresholds" and isinstance(value, dict):
            context.setdefault("thresholds", {}).update(value)
        else:
            context[key] = value

    return context


def _part_attr(part, name: str):
    try:
        return part.GetStringAttribute(name)
    except Exception:
        return None
