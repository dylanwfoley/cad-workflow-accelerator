"""
Re-run the demo preview from scratch and check the whole pipeline still works.

    python validate_demo.py [work dir]

1. Runs preview_states.py for the demo change in demo/expected.json (on a test copy;
   the real part is never changed).
2. Compares each step's value and its new errors and warnings with the recorded run.
3. Builds the page and loads it in headless Chrome under an artifact-like security
   policy (check_page.cjs), in light, dark and phone views.

Prints PASS or FAIL for each check and exits 1 if anything failed. It does not publish:
the demo artifact stays as it is.

Needs SolidWorks, the demo part, Playwright (see check_page.cjs) and CHROMIUM.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SW = os.path.join(HERE, "..", "solidworks")
sys.path.insert(0, HERE)
from build_preview import build  # noqa: E402


def check(name, ok, detail=""):
    print(f"{'PASS' if ok else 'FAIL'}  {name}{('  ' + detail) if detail else ''}")
    return ok


def main(work):
    with open(os.path.join(HERE, "demo", "expected.json")) as fh:
        demo = json.load(fh)
    states_dir, page_dir = os.path.join(work, "states"), os.path.join(work, "page")
    results = []

    run = subprocess.run(
        [sys.executable, "preview_states.py", demo["model"], demo["parameter"], demo["value"],
         states_dir, "--steps", str(demo["steps"]), "--approved"],
        cwd=SW, capture_output=True, text=True)
    if not check("test-copy sweep ran", run.returncode == 0, run.stdout.strip()[-300:] + run.stderr.strip()[-300:]):
        return 1

    with open(os.path.join(states_dir, "manifest.json")) as fh:
        got = json.load(fh)
    want = demo["expected"]
    results.append(check("overall result", got["result"] == want["result"],
                         f"got {got['result']}, expected {want['result']}"))
    results.append(check("edit group", got["group"] == want["group"], got["group"]))
    for g, w in zip(got["states"], want["states"]):
        same = (abs(g["value"] - w["value"]) < 1e-6 and sorted(g["errors"]) == sorted(w["errors"])
                and sorted(g["warnings"]) == sorted(w["warnings"]))
        results.append(check(f"step at {w['value']:g}", same,
                             "" if same else f"got errors={g['errors']} warnings={g['warnings']}"))
    results.append(check("step count", len(got["states"]) == len(want["states"])))

    build(states_dir, page_dir)
    page = subprocess.run(["node", os.path.join(HERE, "check_page.cjs"), page_dir, work],
                          capture_output=True, text=True)
    detail = page.stdout.strip() or page.stderr.strip()[-400:]
    results.append(check("page loads under artifact security policy", page.returncode == 0,
                         "" if page.returncode == 0 else detail))

    print(f"\n{sum(results)}/{len(results)} checks passed. Screenshots and output: {work}")
    return 0 if all(results) else 1


if __name__ == "__main__":
    work = sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp(prefix="demo-preview-")
    os.makedirs(work, exist_ok=True)
    sys.exit(main(work))
