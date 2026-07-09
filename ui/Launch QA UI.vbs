' Double-click this file to launch the QA Pipeline UI in a visible terminal window.
Set shell = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
scriptDir = fso.GetParentFolderName(WScript.ScriptFullName)
projectDir = fso.GetParentFolderName(scriptDir)
batPath = Chr(34) & scriptDir & "\start-ui.bat" & Chr(34)
shell.CurrentDirectory = projectDir
shell.Run "cmd /k " & batPath, 1, False
