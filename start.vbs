Set shell = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
base = fso.GetParentFolderName(WScript.ScriptFullName)
app = fso.BuildPath(base, "GlassDesktopApp.pyw")

If Not fso.FileExists(app) Then
    MsgBox "Desktop app not found:" & vbCrLf & app, vbExclamation, "Launch failed"
    WScript.Quit 1
End If

shell.CurrentDirectory = base
shell.Run "pythonw.exe " & Chr(34) & app & Chr(34), 1, False
