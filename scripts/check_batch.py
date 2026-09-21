"""Entry point: run design rule checks headless via run_journal.

    run_journal.exe check_batch.py -args <part.prt> [<out.json>] [<config.json>]

Differences from interactive mode, all confined to this file:
  - the part must be opened explicitly; there is no work part on startup
  - no UI is available - any NXOpen.UI call will fail
  - the part MUST be saved or the PMI is lost when the process exits
  - exit code reflects findings so CI can gate on it

The rule logic is identical to interactive. Checks belong in rules/checks.py.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import NXOpen

import pmi_writer
from rules import run_all, summarise, write_sidecar, ADVISORY_BANNER
from config import load_context, load_config_file


RF_CHK_LAYER = 250

EXIT_OK = 0
EXIT_BLOCK = 2      # findings at BLOCK severity
EXIT_ERROR = 3      # could not run


def main(argv):
    if not argv:
        _err("usage: check_batch.py -args <part.prt> [out.json] [config.json]")
        return EXIT_ERROR

    part_path = argv[0]
    if not os.path.isfile(part_path):
        _err(f"part not found: {part_path}")
        return EXIT_ERROR

    out_path = argv[1] if len(argv) > 1 else os.path.splitext(part_path)[0] + "_rfchk.json"
    cfg_path = argv[2] if len(argv) > 2 else None

    session = NXOpen.Session.GetSession()

    # The trap: in batch there is no work part until we open one. Code that
    # starts from session.Parts.Work returns Null here and fails later with an
    # unhelpful message.
    try:
        session.Parts.OpenBaseDisplay(part_path)   # VERIFY return shape
    except Exception as exc:
        _err(f"could not open part: {exc}")
        return EXIT_ERROR

    part = session.Parts.Work
    if part is None or part.Tag == 0:
        _err("part opened but no work part set; check OpenBaseDisplay behaviour "
             "on this NX release")
        return EXIT_ERROR

    session.SetUndoMark(NXOpen.Session.MarkVisibility.Invisible, "RF-CHK batch")

    overrides = load_config_file(cfg_path) if cfg_path else {}
    context = load_context(part, overrides)

    findings = run_all(part, context)
    counts = summarise(findings)

    # stdout goes to the journal log; keep it parseable
    print(ADVISORY_BANNER)
    print(f"part={part_path}")
    print(f"BLOCK={counts['BLOCK']} REVIEW={counts['REVIEW']} NOTE={counts['NOTE']}")
    for f in findings:
        print(f"{f.severity}\t{f.rule}\t{f.body_name or '-'}\t{f.message}")

    result = pmi_writer.write_findings(part, findings, layer=RF_CHK_LAYER)
    print(f"pmi_placed={result['placed']} pmi_failed={result['failed']} "
          f"stale_removed={result['removed_stale']}")

    write_sidecar(findings, out_path, context)
    print(f"sidecar={out_path}")

    # Mandatory in batch - without this every note just written is discarded.
    try:
        part.Save(NXOpen.BasePart.SaveComponents.TrueValue,
                  NXOpen.BasePart.CloseAfterSave.FalseValue)
        print("saved=true")
    except Exception as exc:
        _err(f"SAVE FAILED - all PMI lost: {exc}")
        print("saved=false")
        return EXIT_ERROR

    return EXIT_BLOCK if counts["BLOCK"] else EXIT_OK


def _err(msg):
    sys.stderr.write(f"[RF-CHK ERROR] {msg}\n")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
