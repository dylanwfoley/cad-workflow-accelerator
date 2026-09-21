"""RF cavity design rule checks."""
from . import checks  # noqa: F401  - registers rules via decorator
from .core import Finding, Severity, run_all, summarise, write_sidecar, ADVISORY_BANNER
