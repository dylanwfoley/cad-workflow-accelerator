"""
Registry of published change-preview artifacts for a CAD project, so they can be listed
and purged later.

The registry is `cad-previews.json`, kept next to the project's `cad-edit-policy.json`
(or in the model's folder if there is no policy). It holds only links and labels -- no
geometry.

    python previews.py add    <model path> <artifact url> "<what the change was>"
    python previews.py list   <model path> [--all]
    python previews.py purged <model path> <artifact url>
    python previews.py demo   <model path> <artifact url>   mark as the protected demo

A preview marked demo is the one opened when the user says "demo preview". Purging never
offers it, and `purged` refuses it.

This script CANNOT delete an artifact. Deleting happens through Claude's Artifact tool
(action "delete"), which asks the user to confirm each one. The purge flow in SKILL.md is:
list -> user picks -> Artifact delete per URL (user confirms) -> `purged` here.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import sys

from cad_policy import find_policy

REGISTRY = "cad-previews.json"


def registry_path(model_path: str) -> str:
    policy = find_policy(model_path)
    folder = os.path.dirname(policy) if policy else os.path.dirname(os.path.abspath(model_path))
    return os.path.join(folder, REGISTRY)


def load(model_path: str) -> tuple[str, list]:
    p = registry_path(model_path)
    if os.path.isfile(p):
        with open(p, encoding="utf-8") as fh:
            return p, json.load(fh)
    return p, []


def save(p: str, entries: list) -> None:
    with open(p, "w", encoding="utf-8") as fh:
        json.dump(entries, fh, indent=1)


def main(argv):
    if len(argv) < 2:
        sys.exit(__doc__)
    cmd, model = argv[0], argv[1]
    p, entries = load(model)
    now = dt.datetime.now().isoformat(timespec="seconds")

    if cmd == "add" and len(argv) == 4:
        entries.append({"url": argv[2], "part": os.path.basename(model), "change": argv[3],
                        "published": now, "status": "live"})
        save(p, entries)
        print(f"recorded in {p}")
    elif cmd == "list":
        show = entries if "--all" in argv else [e for e in entries if e["status"] == "live"]
        print(json.dumps({"registry": p,
                          "demo": [e for e in show if e.get("demo")],
                          "purgeable": [e for e in show if not e.get("demo")]}, indent=1))
    elif cmd == "demo" and len(argv) == 3:
        hit = [e for e in entries if e["url"] == argv[2]]
        if not hit:
            sys.exit(f"{argv[2]} is not in {p}")
        for e in entries:
            e.pop("demo", None)
        for e in hit:
            e["demo"] = True
        save(p, entries)
        print(f"marked as the demo preview in {p}")
    elif cmd == "purged" and len(argv) == 3:
        hit = [e for e in entries if e["url"] == argv[2]]
        if not hit:
            sys.exit(f"{argv[2]} is not in {p}")
        if any(e.get("demo") for e in hit):
            sys.exit("That is the demo preview; it is never purged. Unmark it first by "
                     "marking a different preview as the demo.")
        for e in hit:
            e["status"], e["purged"] = "purged", now
        save(p, entries)
        print(f"marked purged in {p}")
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
