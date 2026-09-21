Option Explicit

Dim swApp As SldWorks.SldWorks

Sub main()

    Dim swModel As SldWorks.ModelDoc2
    Dim swFeat As SldWorks.Feature
    Dim swEqMgr As SldWorks.EquationMgr
    Dim i As Long
    Dim outPath As String
    Dim outFile As Integer
    Dim eqText As String
    Dim eqVal As Double

    Set swApp = Application.SldWorks
    Set swModel = swApp.ActiveDoc

    If swModel Is Nothing Then
        MsgBox "No active document. Open the pillbox cavity part first."
        Exit Sub
    End If

    outPath = "C:\Users\dilly\AppData\Local\Temp\claude\C--rf-cavity-validation\d8feac71-d1a9-4d20-9f83-855008f8a2cc\scratchpad\sw_probe_output.txt"
    outFile = FreeFile
    Open outPath For Output As #outFile

    Print #outFile, "Active doc: " & swModel.GetPathName

    Print #outFile, ""
    Print #outFile, "=== Feature tree ==="
    Set swFeat = swModel.FirstFeature
    Do While Not swFeat Is Nothing
        Print #outFile, "  " & swFeat.Name & "   [" & swFeat.GetTypeName2 & "]"
        Set swFeat = swFeat.GetNextFeature
    Loop

    Print #outFile, ""
    Print #outFile, "=== Equations / global variables ==="
    Set swEqMgr = swModel.GetEquationMgr
    For i = 0 To swEqMgr.GetCount - 1
        eqText = swEqMgr.Equation(i)
        eqVal = -1
        On Error Resume Next
        eqVal = swEqMgr.Value(i)
        On Error GoTo 0
        Print #outFile, "  [" & i & "] " & eqText & "   (system value: " & eqVal & ")"
    Next i

    Close #outFile

    MsgBox "Done. Output written to:" & vbCrLf & outPath

End Sub
