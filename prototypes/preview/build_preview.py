"""
Turn the output of preview_states.py into a publishable preview page.

    python build_preview.py <states dir> <page dir>

<page dir> gets one self-contained index.html with the geometry embedded. Publish it
with the Artifact tool (file_path=<page dir>/index.html), then record the link with
prototypes/solidworks/previews.py add.

The page follows the teardown skill's rules: one input (the parameter value) drives
everything, every readout comes from the same manifest as the geometry, the changed
geometry is the single accent, and an idle tour hands control to the viewer on touch.
It is a standalone page (three.js from a pinned CDN) so it runs inside an artifact.
"""

from __future__ import annotations

import base64
import html
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def build(states_dir: str, page_dir: str) -> str:
    with open(os.path.join(states_dir, "manifest.json")) as fh:
        manifest = json.load(fh)
    os.makedirs(page_dir, exist_ok=True)
    # Artifacts don't serve .glb files, so embed the geometry as data: URIs; the page
    # decodes them itself (the artifact's security policy blocks fetch() of data: URIs).
    # A state has either "file" or "files": [{"file": ..., "offset": [x, y, z] mm}], and the
    # same file used by several states is embedded once per use.
    def embed(name):
        with open(os.path.join(states_dir, name), "rb") as fh:
            return "data:model/gltf-binary;base64," + base64.b64encode(fh.read()).decode()

    for s in manifest["states"]:
        if "files" in s:
            for f in s["files"]:
                f["file"] = embed(f["file"])
        else:
            s["file"] = embed(s["file"])

    part = os.path.splitext(manifest["part"])[0]
    short = part.split("-chamber")[0] if part.startswith("BC-") else part
    title = manifest.get("title") or f"{short} {manifest['parameter'].split('@')[-1]} Change"

    with open(os.path.join(HERE, "template.html"), encoding="utf-8") as fh:
        page = fh.read()
    # </ in JSON would close the script tag
    data = json.dumps(manifest).replace("</", "<\\/")
    page = page.replace("__TITLE__", html.escape(title)).replace("__MANIFEST__", data)

    out = os.path.join(page_dir, "index.html")
    with open(out, "w", encoding="utf-8") as fh:
        fh.write(page)
    size_mb = os.path.getsize(out) / 1e6
    if size_mb > 14:
        raise SystemExit(f"{out} is {size_mb:.1f} MB; artifacts allow 16 MB. Use fewer --steps.")
    return out


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    print(build(sys.argv[1], sys.argv[2]))
