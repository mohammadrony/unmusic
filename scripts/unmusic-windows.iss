#ifndef AppVersion
  #define AppVersion "1.0.0"
#endif

[Setup]
AppId={{8D6B50A1-4F2C-4E11-9E9B-7B6A2E5C1000}
AppName=UnMusic
AppVersion={#AppVersion}
AppPublisher=UnMusic Open Source
DefaultDirName={autopf}\UnMusic
DefaultGroupName=UnMusic
UninstallDisplayIcon={app}\UnMusic.exe
OutputDir=..\dist
OutputBaseFilename=UnMusic-{#AppVersion}-Setup
SetupIconFile=..\dist\unmusic.ico
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Additional icons:"
Name: "startup"; Description: "Start UnMusic automatically when Windows starts"; GroupDescription: "Startup:"; Flags: unchecked

[Files]
Source: "..\dist\UnMusic\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\UnMusic"; Filename: "{app}\UnMusic.exe"
Name: "{autodesktop}\UnMusic"; Filename: "{app}\UnMusic.exe"; Tasks: desktopicon
Name: "{userstartup}\UnMusic"; Filename: "{app}\UnMusic.exe"; Tasks: startup

[Run]
Filename: "{app}\UnMusic.exe"; Description: "Launch UnMusic"; Flags: nowait postinstall skipifsilent
