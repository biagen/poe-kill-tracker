' PoE Kill Tracker Auto-Starter
' Watches for Path of Exile process and auto-launches tracker when detected.
' Put a shortcut to this in shell:startup to run on Windows boot.

Set WshShell = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")

scriptDir = fso.GetParentFolderName(WScript.ScriptFullName)
loaderPath = scriptDir & "\ExileApi\StartLoader.vbs"
serverScript = scriptDir & "\server.py"
trackerApp = scriptDir & "\tracker_app.py"

trackerStarted = False
dismissCount = 0

Do While True
    Set objWMI = GetObject("winmgmts:\\.\root\cimv2")

    poeRunning = False
    Set processes = objWMI.ExecQuery("SELECT Name FROM Win32_Process WHERE Name='PathOfExileSteam.exe' OR Name='PathOfExile.exe' OR Name='PathOfExile_x64.exe' OR Name='PathOfExileSteam_x64.exe'")
    If processes.Count > 0 Then poeRunning = True

    If poeRunning And Not trackerStarted Then
        ' Start ExileApi
        Set loaders = objWMI.ExecQuery("SELECT Name FROM Win32_Process WHERE Name='Loader.exe'")
        If loaders.Count = 0 Then
            WshShell.Run "wscript """ & loaderPath & """", 0, False
        End If

        ' Start server
        Set pythons = objWMI.ExecQuery("SELECT CommandLine FROM Win32_Process WHERE Name='python.exe'")
        serverRunning = False
        For Each p In pythons
            If InStr(LCase(p.CommandLine), "server.py") > 0 Then serverRunning = True
        Next
        If Not serverRunning Then
            WshShell.Run "python """ & serverScript & """", 0, False
        End If

        ' Start tracker app
        Set apps = objWMI.ExecQuery("SELECT Name FROM Win32_Process WHERE Name='pythonw.exe'")
        If apps.Count = 0 Then
            WScript.Sleep 3000
            WshShell.Run "pythonw """ & trackerApp & """", 1, False
        End If

        trackerStarted = True
        dismissCount = 0
    End If

    If Not poeRunning And trackerStarted Then
        trackerStarted = False
    End If

    ' Auto-dismiss ExileApi SDK dialog
    If trackerStarted And dismissCount < 6 Then
        DismissDialogs
        dismissCount = dismissCount + 1
    End If

    WScript.Sleep 5000
Loop

Sub DismissDialogs()
    On Error Resume Next
    If WshShell.AppActivate("Missing compiler dependencies") Then
        WScript.Sleep 500
        WshShell.SendKeys "{TAB}{ENTER}"
        WScript.Sleep 500
    End If
    If WshShell.AppActivate("Error") Then
        WScript.Sleep 500
        WshShell.SendKeys "{ENTER}"
        WScript.Sleep 500
    End If
    On Error GoTo 0
End Sub
