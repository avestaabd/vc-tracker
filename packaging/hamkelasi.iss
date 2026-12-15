; Windows installer: one Hamkelasi-Setup.exe, installs for the current user (no admin).
; Build after PyInstaller:  iscc /DMyVersion=2.0 packaging\hamkelasi.iss
#ifndef MyVersion
  #define MyVersion "0.0"
#endif

[Setup]
AppId={{6E1B2C55-8D0B-4C9F-9C3A-48A0B7F0A2E1}
AppName=Hamkelasi
AppVerName=Hamkelasi {#MyVersion}
AppVersion={#MyVersion}
AppPublisher=Avesta Abdolhosseinpour
AppPublisherURL=https://github.com/avestaabd/vc-tracker
DefaultDirName={localappdata}\Programs\Hamkelasi
DefaultGroupName=Hamkelasi
DisableProgramGroupPage=yes
DisableDirPage=yes
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=Hamkelasi-Setup
SetupIconFile=icon.ico
UninstallDisplayIcon={app}\Hamkelasi.exe
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Desktop shortcut"; GroupDescription: "Shortcuts:"

[Files]
Source: "..\dist\Hamkelasi\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{group}\Hamkelasi"; Filename: "{app}\Hamkelasi.exe"
Name: "{userdesktop}\Hamkelasi"; Filename: "{app}\Hamkelasi.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\Hamkelasi.exe"; Description: "Open Hamkelasi"; Flags: nowait postinstall skipifsilent

[UninstallRun]
; remove the app's scheduled tasks (only the packaged app's "Hamkelasi - *" tasks)
Filename: "powershell.exe"; Parameters: "-NoProfile -Command ""Get-ScheduledTask -TaskName 'Hamkelasi - *' -ErrorAction SilentlyContinue | Unregister-ScheduledTask -Confirm:$false"""; Flags: runhidden; RunOnceId: "RemoveTasks"
