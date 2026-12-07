; Inno Setup-script voor de DeskBuddy Agent (optioneel naast de portable exe)
#ifndef AppVersion
  #define AppVersion "1.0.0"
#endif

[Setup]
AppId={{8C1B2E4A-5D2F-4B7E-9E61-3D5B0DD1E001}
AppName=DeskBuddy Agent
AppVersion={#AppVersion}
AppPublisher=DeskBuddy
DefaultDirName={localappdata}\Programs\DeskBuddy Agent
DefaultGroupName=DeskBuddy
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=DeskBuddyAgent-setup
SetupIconFile=..\build\deskbuddy.ico
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
UninstallDisplayIcon={app}\DeskBuddyAgent.exe

[Languages]
Name: "dutch"; MessagesFile: "compiler:Languages\Dutch.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "autostart"; Description: "Start DeskBuddy automatisch met Windows"; GroupDescription: "Extra:"
Name: "desktopicon"; Description: "Snelkoppeling op het bureaublad"; GroupDescription: "Extra:"; Flags: unchecked

[Files]
Source: "..\dist\DeskBuddyAgent-portable.exe"; DestDir: "{app}"; DestName: "DeskBuddyAgent.exe"; Flags: ignoreversion

[Icons]
Name: "{group}\DeskBuddy Agent"; Filename: "{app}\DeskBuddyAgent.exe"
Name: "{group}\DeskBuddy verwijderen"; Filename: "{uninstallexe}"
Name: "{userdesktop}\DeskBuddy Agent"; Filename: "{app}\DeskBuddyAgent.exe"; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "DeskBuddyAgent"; ValueData: """{app}\DeskBuddyAgent.exe"" --minimized"; Tasks: autostart; Flags: uninsdeletevalue

[Run]
Filename: "{app}\DeskBuddyAgent.exe"; Description: "DeskBuddy nu starten"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "taskkill"; Parameters: "/F /IM DeskBuddyAgent.exe"; Flags: runhidden; RunOnceId: "KillAgent"
