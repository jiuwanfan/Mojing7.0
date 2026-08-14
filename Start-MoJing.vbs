Option Explicit

Dim shell, fso, root, launcher
Set shell = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")

root = fso.GetParentFolderName(WScript.ScriptFullName)
launcher = fso.BuildPath(root, "MoJing.exe")

If Not fso.FileExists(launcher) Then
  MsgBox "MoJing launcher not found:" & vbCrLf & launcher, vbCritical, "MoJing"
  WScript.Quit 1
End If

shell.CurrentDirectory = root
shell.Run Chr(34) & launcher & Chr(34), 1, False
WScript.Quit 0
