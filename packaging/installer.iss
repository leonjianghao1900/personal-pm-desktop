; Inno Setup 6 script for 应龙桌面 (Yinglong) (per-user, non-admin install).
; Version is injected by CI: ISCC /DMyAppVersion=1.1.1 packaging\installer.iss
; AppId is unchanged from the PersonalPMDesktop builds so this installer upgrades them in place.

#ifndef MyAppVersion
  #define MyAppVersion "1.1.1"
#endif

#define MyAppName "应龙桌面"
#define MyAppExeName "Yinglong.exe"
#define MyAppPublisher "应龙（Yinglong）"
#define MyAppId "{{8F3C2A71-6B4E-4D19-9C50-A1B2C3D4E5F6}}"
#define LegacyInstallDir "{localappdata}\PersonalPMDesktop"

[Setup]
AppId={#MyAppId}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={localappdata}\Yinglong
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=..\dist
OutputBaseFilename=Yinglong-Setup-{#MyAppVersion}
Compression=lzma
SolidCompression=yes
WizardStyle=modern
UninstallDisplayIcon={app}\{#MyAppExeName}
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes
RestartIfNeededByRun=no
SetupLogging=yes
SetupIconFile=icons\yinglong.ico
UsePreviousAppDir=no
UninstallDisplayName={#MyAppName}

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a &desktop shortcut"; GroupDescription: "Additional shortcuts:"; Flags: unchecked

[Files]
Source: "..\dist\Yinglong\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Launch {#MyAppName}"; Flags: nowait postinstall skipifsilent

[InstallDelete]
Type: files; Name: "{autoprograms}\应龙桌面 (Yinglong).lnk"
Type: files; Name: "{autodesktop}\应龙桌面 (Yinglong).lnk"
Type: files; Name: "{autoprograms}\PersonalPMDesktop.lnk"
Type: files; Name: "{autodesktop}\PersonalPMDesktop.lnk"
Type: filesandordirs; Name: "{#LegacyInstallDir}"

[UninstallDelete]
Type: filesandordirs; Name: "{app}"
