Option Explicit

Dim swApp As SldWorks.SldWorks

' Change this to test a different equation.
Const EQUATION_TO_TEST As String = "Fillet"
Const NEW_VALUE As Double = 10   ' in whatever units Value() read back last time (mm here)

Sub main()

    Dim swModel As SldWorks.ModelDoc2
    Dim swEqMgr As SldWorks.EquationMgr
    Dim i As Long
    Dim targetIndex As Long
    Dim outPath As String
    Dim outFile As Integer
    Dim eqText As String
    Dim eqVal As Double
    Dim boolStatus As Boolean

    Set swApp = Application.SldWorks
    Set swModel = swApp.ActiveDoc

    If swModel Is Nothing Then
        MsgBox "No active document. Open the pillbox cavity part first."
        Exit Sub
    End If

    outPath = "C:\Users\dilly\AppData\Local\Temp\claude\C--rf-cavity-validation\d8feac71-d1a9-4d20-9f83-855008f8a2cc\scratchpad\sw_edit_test_output.txt"
    outFile = FreeFile
    Open outPath For Output As #outFile

    Set swEqMgr = swModel.GetEquationMgr

    targetIndex = -1
    For i = 0 To swEqMgr.GetCount - 1
        eqText = swEqMgr.Equation(i)
        If eqText Like """" & EQUATION_TO_TEST & """=*" Then
            targetIndex = i
            Exit For
        End If
    Next i

    If targetIndex = -1 Then
        Print #outFile, "Could not find equation named " & EQUATION_TO_TEST
        Close #outFile
        MsgBox "Equation not found -- see output file."
        Exit Sub
    End If

    eqVal = swEqMgr.Value(targetIndex)
    Print #outFile, "Before: [" & targetIndex & "] " & swEqMgr.Equation(targetIndex) & "   (value: " & eqVal & ")"

    On Error Resume Next
    swEqMgr.Value(targetIndex) = NEW_VALUE
    If Err.Number <> 0 Then
        Print #outFile, "ERROR setting value: " & Err.Description
        Close #outFile
        MsgBox "Edit failed -- see output file."
        Exit Sub
    End If
    On Error GoTo 0

    boolStatus = swModel.EditRebuild3

    Print #outFile, "Rebuild returned: " & boolStatus
    Print #outFile, "After:  [" & targetIndex & "] " & swEqMgr.Equation(targetIndex) & "   (value: " & swEqMgr.Value(targetIndex) & ")"

    Close #outFile

    MsgBox "Edit test done. Output written to:" & vbCrLf & outPath & vbCrLf & vbCrLf & "Check the geometry visually to confirm the fillet actually changed size."

End Sub
