; Inno Setup script for the Raonix Windows installer.
; Build with: ISCC.exe /DMyAppVersion=1.1.0 packaging\raonix.iss
#ifndef MyAppVersion
  #define MyAppVersion "1.1.0"
#endif

#define MyAppName "Raonix"
#define MyAppPublisher "Mehrsam Jafarian (Mehrsam-6767)"
#define MyAppURL "https://github.com/Mehrsam-6767/raonix"
#define MyAppExeName "Raonix.exe"

[Setup]
AppId={{8F2B6C1E-4A57-4E4D-9C1B-4D2A0C7E5F31}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}
AppUpdatesURL={#MyAppURL}
DefaultDirName={autopf}\Raonix
DefaultGroupName=Raonix
DisableProgramGroupPage=yes
OutputDir=..\dist
OutputBaseFilename=Raonix-{#MyAppVersion}-Setup
SetupIconFile=..\assets\raonix.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Shortcuts:"; Flags: checkedonce

[Files]
Source: "..\dist\Raonix\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{autoprograms}\Raonix"; Filename: "{app}\{#MyAppExeName}"
Name: "{autodesktop}\Raonix"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Launch Raonix"; Flags: nowait postinstall skipifsilent
