"""Core types and rule registry for RF cavity design rule checks.

This module is deliberately free of NXOpen imports so the rule registry and
Finding type can be unit-tested off a CAD seat.
"""

from dataclasses import dataclass, field, asdict
from enum import Enum
from typing import Callable, Optional, Any
import json
import datetime


ADVISORY_BANNER = (
    "[RF-CHK] ADVISORY - geometric design rule check only.\n"
    "No RF, thermal, or structural performance is evaluated here.\n"
    "Engineer review required. This is not a sign-off."
)

NOTE_PREFIX = "[RF-CHK]"

# Quantities this skill must never report from geometry. Used by the reporting
# layer as a guard: if a finding message mentions one of these, it is a bug.
FORBIDDEN_CLAIMS = (
    "peak surface field",
    "peak electric field",
    "peak magnetic field",
    "q0",
    "r/q",
    "shunt impedance",
    "quench",
    "lorentz detuning",
    "df/dp",
)


class Severity(Enum):
    BLOCK = "BLOCK"    # will fail fabrication, cleaning, or operation
    REVIEW = "REVIEW"  # depends on process capability or undocumented intent
    NOTE = "NOTE"      # informational

    def __str__(self):
        return self.value


@dataclass
class Finding:
    """A single design rule finding.

    face_tag is the NX tag of the offending face when one is identifiable, used
    to attach the PMI leader. None means the finding is part-level and the note
    gets placed at the part origin.
    """
    rule: str
    severity: Severity
    message: str
    face_tag: Optional[int] = None
    body_name: Optional[str] = None
    measured: Optional[float] = None
    threshold: Optional[float] = None
    units: Optional[str] = None
    source: Optional[str] = None
    requires_solve: bool = False

    def pmi_text(self) -> list[str]:
        """Text lines for the PMI note. Keep short - PMI notes clutter fast."""
        lines = [f"{NOTE_PREFIX} {self.severity} {self.rule}"]
        lines.append(self.message)
        if self.measured is not None and self.threshold is not None:
            u = self.units or ""
            lines.append(f"measured {self.measured:.3g}{u} / limit {self.threshold:.3g}{u}")
        if self.requires_solve:
            lines.append("Confirmation requires EM/thermal solve.")
        return lines

    def to_dict(self) -> dict:
        d = asdict(self)
        d["severity"] = str(self.severity)
        return d

    def validate(self) -> None:
        """Guard against the failure mode this skill exists to prevent."""
        low = self.message.lower()
        for claim in FORBIDDEN_CLAIMS:
            if claim in low and not self.requires_solve:
                raise ValueError(
                    f"Finding for rule '{self.rule}' references '{claim}' without "
                    "requires_solve=True. Geometric checks cannot evaluate this."
                )


# ---------------------------------------------------------------------------
# Rule registry
# ---------------------------------------------------------------------------

_REGISTRY: dict[str, Callable] = {}


def rule(name: str):
    """Register a rule function.

    The function takes (part, context) and returns list[Finding]. Rules must be
    independent - never assume another rule has already run.
    """
    def wrap(fn):
        if name in _REGISTRY:
            raise ValueError(f"duplicate rule name: {name}")
        _REGISTRY[name] = fn
        fn._rule_name = name
        return fn
    return wrap


def registered_rules() -> dict[str, Callable]:
    return dict(_REGISTRY)


def run_all(part, context: dict, only: Optional[list[str]] = None) -> list[Finding]:
    """Run every registered rule, or a named subset.

    A rule that raises is reported as a NOTE rather than aborting the run - a
    partial report is more useful than none, but the failure must be visible.
    """
    findings: list[Finding] = []
    for name, fn in _REGISTRY.items():
        if only and name not in only:
            continue
        try:
            result = fn(part, context) or []
            for f in result:
                f.validate()
            findings.extend(result)
        except Exception as exc:  # noqa: BLE001 - deliberate
            findings.append(Finding(
                rule=name,
                severity=Severity.NOTE,
                message=f"Rule did not complete: {type(exc).__name__}: {exc}",
            ))
    return findings


# ---------------------------------------------------------------------------
# Reporting
# ---------------------------------------------------------------------------

def summarise(findings: list[Finding]) -> dict[str, int]:
    counts = {str(s): 0 for s in Severity}
    for f in findings:
        counts[str(f.severity)] += 1
    return counts


def write_sidecar(findings: list[Finding], path: str, context: dict) -> None:
    """JSON sidecar. PMI can't be diffed between revisions; this can."""
    payload = {
        "advisory": ADVISORY_BANNER,
        "generated": datetime.datetime.now().isoformat(timespec="seconds"),
        "context": {k: v for k, v in context.items() if isinstance(v, (str, int, float, bool))},
        "summary": summarise(findings),
        "findings": [f.to_dict() for f in findings],
    }
    with open(path, "w") as fh:
        json.dump(payload, fh, indent=2)
