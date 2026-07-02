' 无控制台启动器
' 在桌面创建本文件的快捷方式即可双击启动
Set WshShell = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
scriptDir = fso.GetParentFolderName(WScript.ScriptFullName)
WshShell.CurrentDirectory = scriptDir
WshShell.Run "cmd /c .venv\Scripts\python.exe main.py", 0, False
Set WshShell = Nothing
Set fso = Nothing
