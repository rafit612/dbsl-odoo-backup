; Inno Setup script for Odoo Companion (Windows installer wizard).
; Compile with:  iscc installer.iss   (Inno Setup 6+: https://jrsoftware.org/isdl.php)
; Produces:      dist\OdooCompanionSetup.exe
;
; The wizard lets the user choose the install folder (default: Program Files),
; creates a Start Menu entry, optionally a desktop shortcut, optionally adds the
; app to Windows startup, and registers a proper uninstaller in
; "Apps & features" / "Programs and Features".

#define MyAppName "Odoo Companion"
#define MyAppVersion "2.22.0"
#define MyAppPublisher "DotBD Solutions Limited"
#define MyAppDeveloper "Rafiur Rahman Rafit"
#define MyAppURL "https://github.com/rafit612/odoo-companion-linux"
#define MyAppExeName "OdooCompanion.exe"

[Setup]
AppId={{24931567-C9D4-407D-BE65-CDCB249257A3}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}
AppUpdatesURL={#MyAppURL}
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
UninstallDisplayIcon={app}\{#MyAppExeName}
UninstallDisplayName={#MyAppName}
AppCopyright=Copyright (C) 2026 {#MyAppPublisher}
OutputDir=dist
OutputBaseFilename=OdooCompanionSetup
SetupIconFile=odoo_companion_win\odoo-companion.ico
VersionInfoVersion={#MyAppVersion}
VersionInfoCompany={#MyAppPublisher}
VersionInfoProductName={#MyAppName}
VersionInfoDescription={#MyAppName} Setup
VersionInfoCopyright=Copyright (C) 2026 {#MyAppPublisher}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
; If the app is running during a reinstall/upgrade, detect it (Restart Manager)
; and close it automatically so its files can be replaced, then don't relaunch
; it (it autostarts / the user launches it).
CloseApplications=yes
RestartApplications=no
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
; Default to a per-machine install in Program Files, but let the user pick.
PrivilegesRequired=admin
PrivilegesRequiredOverridesAllowed=dialog commandline

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Messages]
WelcomeLabel2=This will install {#MyAppName} {#MyAppVersion} on your computer.%n%nDeveloped by {#MyAppDeveloper} for {#MyAppPublisher}.%n%nIt is recommended that you close all other applications before continuing.

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"
Name: "startupicon"; Description: "Start {#MyAppName} automatically when Windows starts"; GroupDescription: "Startup options:"

[Files]
; Package the whole PyInstaller one-folder build.
Source: "dist\OdooCompanion\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\{cm:UninstallProgram,{#MyAppName}}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Registry]
; Add to Windows startup (HKCU Run) only if the user ticked the startup task.
; This matches the value name the app itself manages, so the in-app
; "Start automatically after login" toggle stays consistent.
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; \
    ValueType: string; ValueName: "OdooCompanion"; \
    ValueData: """{app}\{#MyAppExeName}"""; \
    Flags: uninsdeletevalue; Tasks: startupicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#MyAppName}}"; \
    Flags: nowait postinstall skipifsilent

[UninstallDelete]
Type: filesandordirs; Name: "{app}"
