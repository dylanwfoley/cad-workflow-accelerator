"""Write findings onto the model as PMI notes.

The PMI API is the least stable part of NXOpen. Signatures marked VERIFY in
references/nxopen-patterns.md need confirming against your NX release.

Design priority: never lose a finding. If a note cannot be attached to its face,
fall back to a part-origin note. If PMI creation fails entirely, the caller still
has the JSON sidecar.
"""

import NXOpen

from rules.core import NOTE_PREFIX, Severity

SEVERITY_ORDER = {Severity.BLOCK: 0, Severity.REVIEW: 1, Severity.NOTE: 2}


def clear_prior_notes(part, mark) -> int:
    """Delete existing [RF-CHK] PMI notes.

    Without this, repeat runs stack duplicate notes until the model is
    unreadable. This is the difference between a tool engineers keep using and
    one they disable after the third run.
    """
    session = NXOpen.Session.GetSession()
    stale = []
    try:
        for note in part.Annotations.PmiNotes:   # VERIFY collection name
            try:
                text = note.GetText()
            except Exception:
                continue
            if text and str(text[0]).startswith(NOTE_PREFIX):
                stale.append(note)
    except AttributeError:
        return 0
    if not stale:
        return 0
    session.UpdateManager.AddToDeleteList(stale)
    session.UpdateManager.DoUpdate(mark)
    return len(stale)


def _face_point(face):
    """A point on the face to anchor the leader, or None."""
    try:
        ufs = NXOpen.UF.UFSession.GetUFSession()
        data = ufs.Modl.AskFaceData(face.Tag)
        return data[1]
    except Exception:
        return None


def write_findings(part, findings, layer: int = None) -> dict:
    """Create one PMI note per finding. Returns counts of placed and failed."""
    session = NXOpen.Session.GetSession()
    mark = session.SetUndoMark(NXOpen.Session.MarkVisibility.Visible, "RF-CHK PMI")

    removed = clear_prior_notes(part, mark)

    prior_layer = part.Layers.WorkLayer
    if layer is not None:
        part.Layers.WorkLayer = layer

    placed, failed = 0, 0
    ordered = sorted(findings, key=lambda f: SEVERITY_ORDER.get(f.severity, 9))

    try:
        for finding in ordered:
            if _create_note(part, finding):
                placed += 1
            else:
                failed += 1
    finally:
        if layer is not None:
            # Restore what the user had. Leaving the work layer changed is a
            # surprise they did not ask for.
            part.Layers.WorkLayer = prior_layer

    return {"placed": placed, "failed": failed, "removed_stale": removed}


def _create_note(part, finding) -> bool:
    builder = None
    try:
        builder = part.Annotations.CreatePmiNoteBuilder(
            NXOpen.Annotations.PmiNote.Null)
        builder.Text.TextBlock.SetText(finding.pmi_text())

        anchor = None
        if finding.face_tag:
            try:
                face = NXOpen.TaggedObjectManager.GetTaggedObject(finding.face_tag)
                anchor = _face_point(face)
            except Exception:
                anchor = None

        builder.Origin.SetInferRelativeToGeometry(True)
        if anchor is not None:
            point = NXOpen.Point3d(anchor[0], anchor[1], anchor[2])
            builder.Origin.Origin.SetValue(None, NXOpen.View.Null, point)
        # else: leave at default origin rather than dropping the finding

        builder.Commit()
        return True
    except Exception:
        return False
    finally:
        if builder is not None:
            try:
                builder.Destroy()
            except Exception:
                pass
