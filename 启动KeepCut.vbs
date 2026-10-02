Option Explicit
Dim ws, fso, currentDir, pythonwPath, mainScript
Set ws = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
currentDir = fso.GetParentFolderName(WScript.ScriptFullName)
ws.CurrentDirectory = currentDir
pythonwPath = currentDir & "\.venv\Scripts\pythonw.exe"
mainScript = currentDir & "\main.py"
If fso.FileExists(pythonwPath) Then
    ws.Run chr(34) & pythonwPath & chr(34) & " " & chr(34) & mainScript & chr(34), 0, False
Else
    ws.Run "pythonw.exe " & chr(34) & mainScript & chr(34), 0, False
End If
