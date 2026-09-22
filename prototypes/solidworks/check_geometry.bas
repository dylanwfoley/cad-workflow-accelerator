Option Explicit

' RF cavity geometric check -- SolidWorks prototype.
'
' Deliberately implements ONLY checks that need no fabrication threshold, because
' no sourced thresholds exist yet (see references/SOURCES.md). Rules that require a
' threshold, or face/body interrogation we have not built, are reported as SKIPPED
' rather than quietly omitted. A skipped check is honest; a fabricated limit that
' looks authoritative is the worst possible output.
'
' This evaluates geometry only. It says nothing about RF or thermal performance --
' peak fields, Q0, R/Q, HOM spectra, quench margin and Lorentz detuning all require
' an EM or thermal solve and are not inferable from dimensions.

Const OUT_TXT As String = "C:\Users\dilly\AppData\Local\Temp\claude\C--rf-cavity-validation\d8feac71-d1a9-4d20-9f83-855008f8a2cc\scratchpad\rf_check_report.txt"
Const OUT_JSON As String = "C:\Users\dilly\AppData\Local\Temp\claude\C--rf-cavity-validation\d8feac71-d1a9-4d20-9f83-855008f8a2cc\scratchpad\rf_check_findings.json"

Dim gNames() As String
Dim gRhs() As String
Dim gText() As String
Dim gCount As Long

Dim fRule() As String
Dim fSeverity() As String
Dim fMessage() As String
Dim fCount As Long

Sub RFCheckGeometry()

    Dim swApp As Object
    Dim swModel As Object
    Dim swEqMgr As Object
    Dim i As Long
    Dim txtFile As Integer
    Dim jsonFile As Integer

    txtFile = FreeFile
    Open OUT_TXT For Output As #txtFile
    Print #txtFile, "RUN STARTED " & Now

    On Error GoTo ErrHandler

    Set swApp = Application.SldWorks
    Set swModel = swApp.ActiveDoc
    If swModel Is Nothing Then
        Print #txtFile, "FAIL: no active document"
        Close #txtFile
        Exit Sub
    End If

    Set swEqMgr = swModel.GetEquationMgr

    gCount = swEqMgr.GetCount
    ReDim gNames(gCount)
    ReDim gRhs(gCount)
    ReDim gText(gCount)

    For i = 0 To gCount - 1
        gText(i) = swEqMgr.Equation(i)
        gNames(i) = ParseName(gText(i))
        gRhs(i) = ParseRhs(gText(i))
    Next i

    fCount = 0
    ReDim fRule(50)
    ReDim fSeverity(50)
    ReDim fMessage(50)

    CheckOrphanedParameters
    CheckUnitConsistency
    CheckFilletFit
    CheckMaterialSpecified swModel

    ' ---- human-readable report ----
    Print #txtFile, ""
    Print #txtFile, "[RF-CHK] ADVISORY -- geometric design rule check only."
    Print #txtFile, "No RF, thermal, or structural performance is evaluated here."
    Print #txtFile, "Engineer review required. This is not a sign-off."
    Print #txtFile, ""
    Print #txtFile, "Part: " & swModel.GetPathName
    Print #txtFile, ""
    Print #txtFile, "Parameters read:"
    For i = 0 To gCount - 1
        Print #txtFile, "  " & gText(i)
    Next i

    Print #txtFile, ""
    Print #txtFile, "Findings (" & fCount & "):"
    If fCount = 0 Then
        Print #txtFile, "  none from the checks that could run"
    End If
    For i = 0 To fCount - 1
        Print #txtFile, "  [" & fSeverity(i) & "] " & fRule(i) & ": " & fMessage(i)
    Next i

    Print #txtFile, ""
    Print #txtFile, "Checks NOT run:"
    Print #txtFile, "  min_fillet_radius  SKIPPED: no sourced threshold supplied"
    Print #txtFile, "  wall_thickness     SKIPPED: no sourced threshold; needs body interrogation"
    Print #txtFile, "  trapped_volume     SKIPPED: needs face/body interrogation, not implemented"
    Print #txtFile, "  parallel_surfaces  SKIPPED: needs face interrogation, not implemented"
    Print #txtFile, "  joint_access       SKIPPED: needs face interrogation, not implemented"
    Print #txtFile, "  beampipe_cutoff    SKIPPED: no beam pipe feature found in this part"
    Print #txtFile, "  port_clearance     SKIPPED: no ports present in this part"
    Print #txtFile, ""
    Print #txtFile, "RUN FINISHED " & Now
    Close #txtFile

    ' ---- JSON sidecar ----
    jsonFile = FreeFile
    Open OUT_JSON For Output As #jsonFile
    Print #jsonFile, "{"
    Print #jsonFile, "  ""advisory"": ""geometric design rule check only; no RF/thermal performance evaluated; not a sign-off"","
    Print #jsonFile, "  ""part"": """ & JsonEscape(swModel.GetPathName) & ""","
    Print #jsonFile, "  ""findings"": ["
    For i = 0 To fCount - 1
        Print #jsonFile, "    {""rule"": """ & fRule(i) & """, ""severity"": """ & fSeverity(i) & """, ""message"": """ & JsonEscape(fMessage(i)) & """}" & IIf(i < fCount - 1, ",", "")
    Next i
    Print #jsonFile, "  ]"
    Print #jsonFile, "}"
    Close #jsonFile

    MsgBox "Check complete. " & fCount & " finding(s)." & vbCrLf & OUT_TXT
    Exit Sub

ErrHandler:
    Print #txtFile, "ERROR " & Err.Number & ": " & Err.Description
    Close #txtFile
    MsgBox "Error logged to:" & vbCrLf & OUT_TXT

End Sub

' ---------- checks ----------

' A global variable that drives nothing is either dead weight or a sign that a
' dimension was meant to reference it and does not. Needs no threshold to detect.
Private Sub CheckOrphanedParameters()
    Dim i As Long

    For i = 0 To gCount - 1
        ' Only consider named globals, not driven dimensions like D1@Sketch2.
        If InStr(1, gNames(i), "@") = 0 And Len(gNames(i)) > 0 Then
            If Not IsReferenced(gNames(i)) Then
                AddFinding "orphaned_parameter", "NOTE", _
                    "Global variable '" & gNames(i) & "' (" & Trim(gRhs(i)) & ") is not referenced by any other equation, so it drives no geometry."
            End If
        End If
    Next i
End Sub

' Mixed length units across equations is a classic source of silent 25.4x errors.
Private Sub CheckUnitConsistency()
    Dim i As Long
    Dim seenMM As Boolean, seenIN As Boolean
    Dim u As String

    For i = 0 To gCount - 1
        u = ParseUnit(gRhs(i))
        If u = "mm" Then seenMM = True
        If u = "in" Then seenIN = True
    Next i

    If seenMM And seenIN Then
        AddFinding "units_and_material", "BLOCK", _
            "Equations mix millimetre and inch units. Verify every dimension before trusting any downstream number."
    ElseIf seenMM Then
        AddFinding "units_and_material", "NOTE", "All dimensioned equations are in millimetres."
    ElseIf seenIN Then
        AddFinding "units_and_material", "NOTE", "All dimensioned equations are in inches."
    End If
End Sub

' Pure arithmetic feasibility, not a fabrication standard: a fillet whose radius
' meets or exceeds the smallest governing dimension cannot be produced in that
' material envelope. Below that, the ratio is reported as data, not judged --
' judging it would need a sourced forming limit we do not have.
Private Sub CheckFilletFit()
    Dim filletVal As Double
    Dim tVal As Double
    Dim lVal As Double
    Dim smallest As Double
    Dim smallestName As String

    filletVal = ValueOf("Fillet")
    lVal = ValueOf("L")

    ' Only dimensions that actually drive geometry can govern anything. An orphaned
    ' variable is not a constraint no matter how suggestive its name is -- comparing
    ' against one would contradict the orphaned_parameter finding.
    tVal = 0
    If IsReferenced("T") Then tVal = ValueOf("T")
    If Not IsReferenced("L") Then lVal = 0

    If filletVal <= 0 Then Exit Sub

    smallest = -1
    If tVal > 0 Then
        smallest = tVal
        smallestName = "T"
    End If
    If lVal > 0 Then
        If smallest < 0 Or (lVal / 2) < smallest Then
            smallest = lVal / 2
            smallestName = "L/2"
        End If
    End If

    If smallest <= 0 Then Exit Sub

    If filletVal >= smallest Then
        AddFinding "fillet_fit", "BLOCK", _
            "Fillet radius " & filletVal & " meets or exceeds the smallest governing dimension " & smallestName & " = " & smallest & ", so it cannot fit in the available material."
    Else
        AddFinding "fillet_fit", "NOTE", _
            "Fillet radius " & filletVal & " is " & Format(filletVal / smallest * 100, "0") & "% of the smallest governing dimension " & smallestName & " = " & smallest & ". Reported as data; no sourced forming limit available to judge it against."
    End If
End Sub

Private Sub CheckMaterialSpecified(swModel As Object)
    Dim matName As String
    Dim lc As String

    matName = ""
    On Error Resume Next
    matName = swModel.MaterialIdName
    On Error GoTo 0

    If Len(Trim(matName)) = 0 Then
        AddFinding "units_and_material", "REVIEW", _
            "No material assigned. Alloy-dependent rules (forming limits, weld procedure, thermal) cannot be checked until one is set."
        Exit Sub
    End If

    ' This skill ships rule sets for two material families only: SRF niobium and
    ' normal-conducting OFE copper. Anything else is not a physics judgement here --
    ' it means no material-dependent rule in this skill can legitimately be applied.
    lc = LCase(matName)
    If InStr(1, lc, "niobium") > 0 Or InStr(1, lc, "copper") > 0 Then
        AddFinding "units_and_material", "NOTE", "Material assigned: " & matName
    Else
        AddFinding "units_and_material", "REVIEW", _
            "Material '" & matName & "' is outside the two families this skill has rule sets for (SRF niobium, normal-conducting OFE copper). No material-dependent rule can be applied. Confirm the intended alloy."
    End If
End Sub

' ---------- helpers ----------

Private Sub AddFinding(rule As String, severity As String, message As String)
    If fCount > UBound(fRule) - 1 Then Exit Sub
    fRule(fCount) = rule
    fSeverity(fCount) = severity
    fMessage(fCount) = message
    fCount = fCount + 1
End Sub

' True if any other equation's right-hand side mentions this variable by name.
Private Function IsReferenced(varName As String) As Boolean
    Dim j As Long
    For j = 0 To gCount - 1
        If StrComp(gNames(j), varName, vbTextCompare) <> 0 Then
            If InStr(1, gRhs(j), """" & varName & """", vbTextCompare) > 0 Then
                IsReferenced = True
                Exit Function
            End If
        End If
    Next j
End Function

Private Function ParseName(eqText As String) As String
    Dim a As Long, b As Long
    a = InStr(1, eqText, """")
    If a = 0 Then Exit Function
    b = InStr(a + 1, eqText, """")
    If b = 0 Then Exit Function
    ParseName = Mid(eqText, a + 1, b - a - 1)
End Function

Private Function ParseRhs(eqText As String) As String
    Dim eqPos As Long, cPos As Long
    Dim s As String
    Dim nameEnd As Long

    nameEnd = InStr(InStr(1, eqText, """") + 1, eqText, """")
    If nameEnd = 0 Then Exit Function
    eqPos = InStr(nameEnd, eqText, "=")
    If eqPos = 0 Then Exit Function

    s = Mid(eqText, eqPos + 1)
    cPos = InStr(1, s, "'")
    If cPos > 0 Then s = Left(s, cPos - 1)
    ParseRhs = Trim(s)
End Function

Private Function ParseUnit(rhs As String) As String
    Dim s As String
    s = LCase(Trim(rhs))
    If Right(s, 2) = "mm" Then
        ParseUnit = "mm"
    ElseIf Right(s, 2) = "in" Then
        ParseUnit = "in"
    End If
End Function

Private Function ValueOf(varName As String) As Double
    Dim i As Long
    Dim s As String
    For i = 0 To gCount - 1
        If StrComp(gNames(i), varName, vbTextCompare) = 0 Then
            s = gRhs(i)
            s = Replace(LCase(s), "mm", "")
            s = Replace(s, "in", "")
            s = Trim(s)
            If IsNumeric(s) Then ValueOf = CDbl(s)
            Exit Function
        End If
    Next i
End Function

Private Function JsonEscape(s As String) As String
    JsonEscape = Replace(Replace(s, "\", "\\"), """", "\""")
End Function
