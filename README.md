# CAD Workflow Accelerator

A Claude skill that speeds up CAD work by driving SolidWorks through its API. Claude can
read a model's structure, explain what drives what, and make changes. Every change runs on a
test copy first, is previewed as an interactive 3D page, and reaches the real model only after
you approve it.

`SKILL.md` is what Claude reads. This file is for people.

## What it does

| Area | What you get | Status |
|---|---|---|
| Read | Feature tree with sub-features and suppression, equations and global variables | Working |
| Dependencies | Linked equation files, library features, assembly components, and which assemblies use a part | Working |
| Edit permissions | A per-project policy saying which groups of dimensions Claude may change freely, must ask about, or must never touch | Working |
| Changes | Applied on a test copy, rebuild checked, broken changes put back automatically | Working |
| Troubleshooting | Failing features named and traced to the change; lost contour references found and reselected where possible | Working |
| Previews | A sweep of real SolidWorks exports from current to proposed value, shown with a surface deviation map, published as a private artifact | Working |
| Applying an approved change to the real model | Same change, result checked against the copy, saving only on request | Built, not yet run on a real part |

## Requirements

- Windows with SolidWorks (tested on SolidWorks 2025)
- Python 3.12 with `pywin32`
- For previews: nothing extra. For checking previews locally, the `teardown` skill's packages
  and a Chrome or Chromium binary in the `CHROMIUM` environment variable.

## How it's used

You talk to Claude; Claude runs the scripts. The flow for a change:

1. **Policy.** If the project has no `cad-edit-policy.json`, Claude shows you the groups of
   dimensions in the part and asks which are allow / ask / deny. Only you change that file.
2. **Test copy.** The change runs on a copy, stepped from the current value to the proposed one,
   with real geometry exported at each step.
3. **Troubleshoot or preview.** A broken rebuild gets traced to the feature and sketch
   geometry responsible. A good one becomes a preview page you can open on any device.
4. **Approve.** Only then is the change applied to the real part. Saving is a separate yes.

Previews are listed in `cad-previews.json` in the project folder. Ask Claude to "purge the
previews" to delete them.

## Layout

| Path | Contents |
|---|---|
| `SKILL.md` | The skill: workflow, rules, gotchas |
| `prototypes/solidworks/` | Python scripts (connection, reading, policy, edits, troubleshooting, previews) and VBA macro fallbacks |
| `prototypes/preview/` | The preview page template and builder |
| `mcp-server/` | MCP tools for the active SolidWorks document |
| `references/solidworks-patterns.md` | Verified API calls and the approaches that failed |

## Notes

- Model files (`*.SLDPRT`, `*.SLDASM`, `*.SLDDRW`) and the per-project policy and preview
  files are git-ignored. Keep real parts out of this repo.
- There is no LICENSE file, so default copyright applies. Add one before making the repo public.
