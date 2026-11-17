Option Explicit

' Applies a single approved change to a named equation, rebuilds, and verifies.
' Deliberately NOT named "main" -- a second module also defining Sub main() in the
' same VBA project raises "Ambiguous name detected" and the run dies before anything
' visible happens.
'
' Late-bound (As Object) on purpose: removes any dependency on the SolidWorks type
' library reference being present in a freshly created macro project.

' Units are written explicitly into the equation text ("10mm"), which avoids the
' mm-vs-meters ambiguity that affects the read path -- EquationMgr.Value returns
' document display units, not the meters most of the SolidWorks API uses.
Const TARGET_EQUATION As String = "Fillet"
Const NEW_VALUE_TEXT As String = "10mm"

' Log is written next to the part as <partname>_cadapply.txt. Do not hardcode an
' absolute path -- that makes the macro non-portable to another machine.

Sub CADApplyChange()

    Dim swApp As Object
    Dim swModel As Object
    Dim swEqMgr As Object
    Dim i As Long
    Dim targetIndex As Long
    Dim outFile As Integer
    Dim eqText As String
    Dim newEqText As String
    Dim commentPos As Long
    Dim rebuildOK As Boolean
    Dim partPath As String
    Dim outPath As String

    Set swApp = Application.SldWorks

    Set swModel = swApp.ActiveDoc
    If swModel Is Nothing Then
        MsgBox "No active document. Open the part first."
        Exit Sub
    End If

    partPath = swModel.GetPathName
    If Len(partPath) = 0 Then
        MsgBox "Save the part before running -- the log is written next to it."
        Exit Sub
    End If
    outPath = StripExt(partPath) & "_cadapply.txt"

    ' Open the log before doing any real work so a later failure still leaves
    ' evidence on disk rather than a silent non-event.
    outFile = FreeFile
    Open outPath For Output As #outFile
    Print #outFile, "RUN STARTED " & Now
    Print #outFile, "Active doc: " & partPath

    On Error GoTo ErrHandler

    Set swEqMgr = swModel.GetEquationMgr
    Print #outFile, "Equation count: " & swEqMgr.GetCount

    targetIndex = -1
    For i = 0 To swEqMgr.GetCount - 1
        eqText = swEqMgr.Equation(i)
        Print #outFile, "  scan [" & i & "] " & eqText
        If InStr(1, eqText, """" & TARGET_EQUATION & """", vbTextCompare) = 1 Then
            targetIndex = i
            Exit For
        End If
    Next i

    If targetIndex = -1 Then
        Print #outFile, "FAIL: no equation named " & TARGET_EQUATION
        GoTo Finish
    End If

    Print #outFile, ""
    Print #outFile, "BEFORE text : " & swEqMgr.Equation(targetIndex)
    Print #outFile, "BEFORE value: " & swEqMgr.Value(targetIndex)

    ' EquationMgr.Value is READ-ONLY (setting it raises error 61837). The writable
    ' property is Equation(i), which takes the whole equation string.
    newEqText = """" & TARGET_EQUATION & """= " & NEW_VALUE_TEXT

    ' Preserve any trailing ' comment so we don't silently destroy the user's notes.
    commentPos = InStr(1, eqText, "'")
    If commentPos > 0 Then
        newEqText = newEqText & Mid(eqText, commentPos)
    End If

    Print #outFile, "Writing text: " & newEqText
    swEqMgr.Equation(targetIndex) = newEqText
    Print #outFile, "Equation set (no error raised)"

    On Error Resume Next
    swEqMgr.EvaluateAll
    On Error GoTo ErrHandler

    rebuildOK = swModel.EditRebuild3
    Print #outFile, "EditRebuild3 returned: " & rebuildOK

    ' Read back both text and value. The text carries explicit units, which is how we
    ' confirm whether the setter interpreted NEW_VALUE as mm or as meters.
    Print #outFile, ""
    Print #outFile, "AFTER text  : " & swEqMgr.Equation(targetIndex)
    Print #outFile, "AFTER value : " & swEqMgr.Value(targetIndex)

Finish:
    Print #outFile, ""
    Print #outFile, "RUN FINISHED " & Now
    Close #outFile
    MsgBox "Done. Wrote:" & vbCrLf & outPath
    Exit Sub

ErrHandler:
    Print #outFile, "ERROR " & Err.Number & ": " & Err.Description
    Print #outFile, "RUN ABORTED " & Now
    Close #outFile
    MsgBox "Error logged to:" & vbCrLf & outPath

End Sub

' Path without its extension, for building sidecar filenames.
Private Function StripExt(p As String) As String
    Dim dot As Long
    dot = InStrRev(p, ".")
    If dot > 0 Then
        StripExt = Left(p, dot - 1)
    Else
        StripExt = p
    End If
End Function
