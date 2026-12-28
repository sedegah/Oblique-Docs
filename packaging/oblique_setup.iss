; Oblique Docs — Windows Desktop Installation Wizard (Inno Setup 6)

#define MyAppName "Oblique Docs"
#define MyAppVersion "0.1.1"
#define MyAppPublisher "Oblique Docs"
#define MyAppExeName "ObliqueDocs.exe"

[Setup]
AppId={{7B2E4C9A-3F81-4D2B-9A6E-1E5D8C0F4A21}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
AllowNoIcons=yes
LicenseFile=LICENSE.txt
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=..\dist
OutputBaseFilename=ObliqueDocs-Setup-{#MyAppVersion}
SetupIconFile=..\oblique\assets\logo.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
ChangesAssociations=yes
CloseApplications=yes
CloseApplicationsFilter=*.exe
RestartApplications=yes

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"
Name: "openwithpdf"; Description: "Add 'Open with Oblique Docs' to PDF files"; GroupDescription: "File integration"

[Files]
Source: "..\dist\ObliqueDocs\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\Uninstall {#MyAppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Registry]
; Register 'Open with Oblique Docs' in user context menu for .pdf files
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.pdf\shell\ObliqueDocs"; ValueType: string; ValueName: ""; ValueData: "Open with Oblique Docs"; Flags: uninsdeletekey; Tasks: openwithpdf
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.pdf\shell\ObliqueDocs"; ValueType: string; ValueName: "Icon"; ValueData: """{app}\{#MyAppExeName}"",0"; Tasks: openwithpdf
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.pdf\shell\ObliqueDocs\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#MyAppExeName}"" ""%1"""; Tasks: openwithpdf

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent
