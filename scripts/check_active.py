"""Entry point: run design rule checks inside an interactive NX session.

Run via File > Execute > NX Open, or from the journal playback command.

Differences from batch mode, all confined to this file:
  - the work part is already set
  - the ListingWindow is visible to the user
  - the part is NOT saved; the user reviews and decides

The rule logic itself is identical to batch. If you find yourself adding a check
here, it belongs in rules/checks.py instead.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import NXOpen

import pmi_writer
from rules import run_all, summarise, write_sidecar, ADVISORY_BANNER
from config import load_context


RF_CHK_LAYER = 250   # confirm against your site's drafting standard


def main():
    session = NXOpen.Session.GetSession()
    lw = session.ListingWindow
    lw.Open()

    part = session.Parts.Work
    if part is None or part.Tag == 0:
        lw.WriteLine("No work part. Open a part and rerun.")
        return

    mark = session.SetUndoMark(NXOpen.Session.MarkVisibility.Visible,
                               "RF-CHK design rules")

    context = load_context(part)
    if context.get("structure_type") is None:
        lw.WriteLine("Structure type not set. Checks needing type-specific")
        lw.WriteLine("thresholds will be skipped. Set it in the config and rerun.")

    findings = run_all(part, context)

    lw.WriteLine(ADVISORY_BANNER)
    lw.WriteLine("")
    counts = summarise(findings)
    lw.WriteLine(f"BLOCK {counts['BLOCK']}  REVIEW {counts['REVIEW']}  "
                 f"NOTE {counts['NOTE']}")
    lw.WriteLine("")

    for f in findings:
        loc = f" [{f.body_name}]" if f.body_name else ""
        lw.WriteLine(f"{f.severity} {f.rule}{loc}: {f.message}")

    result = pmi_writer.write_findings(part, findings, layer=RF_CHK_LAYER)
    lw.WriteLine("")
    lw.WriteLine(f"PMI: {result['placed']} placed, {result['failed']} failed, "
                 f"{result['removed_stale']} stale notes removed.")
    if result["failed"]:
        lw.WriteLine("Failed notes are still in the JSON sidecar.")

    sidecar = _sidecar_path(part)
    if sidecar:
        write_sidecar(findings, sidecar, context)
        lw.WriteLine(f"Sidecar: {sidecar}")

    # Deliberately NOT saving. The user reviews the PMI and decides, and can
    # undo the whole check from the mark above.
    lw.WriteLine("")
    lw.WriteLine("Part not saved - review the PMI layer, then save or undo.")


def _sidecar_path(part):
    try:
        full = part.FullPath
    except Exception:
        return None
    if not full:
        return None
    base = os.path.splitext(full)[0]
    return base + "_rfchk.json"


if __name__ == "__main__":
    main()
