; NewsRadar · Copyright (c) 2026 Batch-Li
[Setup]
AppId=io.github.batch-li.newsradar
AppName=NewsRadar
AppVersion={#Version}
AppPublisher=Batch-Li
AppPublisherURL=https://github.com/Batch-Li/NewsRadar
AppCopyright=Copyright (c) 2026 Batch-Li
VersionInfoCompany=Batch-Li
VersionInfoVersion={#Version}.0
DefaultDirName={localappdata}\Programs\NewsRadar
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
UninstallDisplayIcon={app}\NewsRadar.exe
DisableProgramGroupPage=yes
WizardStyle=modern
OutputBaseFilename=NewsRadar-Windows-x64-Setup
Compression=lzma2/fast
SetupIconFile={#InputDir}\icon.ico

[Files]
Source: "{#InputDir}\NewsRadar.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#InputDir}\Horizon-MIT.txt"; DestDir: "{app}"
Source: "{#InputDir}\COPYRIGHT.md"; DestDir: "{app}"

[Icons]
Name: "{autoprograms}\NewsRadar"; Filename: "{app}\NewsRadar.exe"
Name: "{autodesktop}\NewsRadar"; Filename: "{app}\NewsRadar.exe"; Tasks: desktopicon

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; Flags: unchecked

[Run]
Filename: "{app}\NewsRadar.exe"; Description: "NewsRadar"; Flags: postinstall nowait skipifsilent
