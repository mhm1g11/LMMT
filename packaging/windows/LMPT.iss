; Inno Setup 6 script for the Let Me PDF This! (LMPT!) Windows installer.
;
; Build the folder app first (python -m PyInstaller --noconfirm "LMPT!.spec"),
; then run: python tools/build_windows_installer.py
; which calls ISCC with /DAppVersion taken from pyproject.toml.
;
; Installs per user into %LOCALAPPDATA%\Programs\LMPT without administrator
; rights (an all-users install can be chosen in the setup dialog). Paths below are
; relative to this file.

#ifndef AppVersion
  #define AppVersion "2.0.0"
#endif
#ifndef NumericVersion
  #define NumericVersion "2.0.0.0"
#endif
#define AppName "Let Me PDF This!"
#define AppShortName "LMPT!"
#define AppExe "LMPT!.exe"
#define AppUserModelID "LMPT.DocumentWorkspace.2"

[Setup]
; Never change AppId: Windows uses it to recognise upgrades and the uninstaller.
AppId={{678A68CA-8CC7-4E09-9361-8E031D022BC1}
AppName={#AppName}
AppVersion={#AppVersion}
VersionInfoVersion={#NumericVersion}
VersionInfoProductName={#AppName}
AppVerName={#AppName} {#AppVersion}
DefaultDirName={autopf}\LMPT
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\..\dist\installer
OutputBaseFilename=LMPT-Setup-{#AppVersion}
SetupIconFile=..\..\src\lmmt\ui\assets\app.ico
UninstallDisplayIcon={app}\{#AppExe}
UninstallDisplayName={#AppName}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[InstallDelete]
; Upgrades replace the bundled runtime completely so no stale libraries remain.
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\..\dist\LMPT\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"; AppUserModelID: "{#AppUserModelID}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; AppUserModelID: "{#AppUserModelID}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchProgram,{#AppShortName}}"; Flags: nowait postinstall skipifsilent
