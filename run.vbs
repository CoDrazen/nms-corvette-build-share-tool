Option Explicit
Dim shell, files, root, quote, pythonw, pythonCheck, command
Set shell = CreateObject("WScript.Shell")
Set files = CreateObject("Scripting.FileSystemObject")
root = files.GetParentFolderName(WScript.ScriptFullName)
shell.CurrentDirectory = root
quote = Chr(34)

If Not files.FileExists(root & "\libNOM\Windows\libNOM.io.cli.exe") Then
    MsgBox "The Windows converter is missing. See the Git clone setup in README.md.", vbExclamation, "NMS Corvette Build Share Tool"
    WScript.Quit 1
End If

If files.FileExists(root & "\python\Windows\pythonw.exe") Then
    pythonw = quote & root & "\python\Windows\pythonw.exe" & quote
    pythonCheck = quote & root & "\python\Windows\python.exe" & quote
ElseIf files.FileExists(root & "\.venv\Scripts\pythonw.exe") Then
    pythonw = quote & root & "\.venv\Scripts\pythonw.exe" & quote
    pythonCheck = quote & root & "\.venv\Scripts\python.exe" & quote
ElseIf shell.Run("cmd.exe /d /c where pyw.exe >nul 2>&1", 0, True) = 0 Then
    pythonw = "pyw.exe -3"
    pythonCheck = "py.exe -3"
ElseIf shell.Run("cmd.exe /d /c where pythonw.exe >nul 2>&1", 0, True) = 0 Then
    pythonw = "pythonw.exe"
    pythonCheck = "python.exe"
Else
    MsgBox "Python 3 was not found. See the Git clone setup in README.md.", vbExclamation, "NMS Corvette Build Share Tool"
    WScript.Quit 1
End If

If shell.Run(pythonCheck & " -c " & quote & "import tkinter" & quote, 0, True) <> 0 Then
    MsgBox "Python could not load Tkinter. See the Git clone setup in README.md.", vbExclamation, "NMS Corvette Build Share Tool"
    WScript.Quit 1
End If
command = pythonw & " -B " & quote & root & "\ship_viewer.py" & quote
shell.Run command, 0, False
