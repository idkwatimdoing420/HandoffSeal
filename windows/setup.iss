[Setup]
AppId={{1CEEA898-A395-4588-8570-E9049AF926A7}
AppName=HandoffSeal
AppVersion=0.3.0
DefaultDirName={localappdata}\Programs\HandoffSeal
DefaultGroupName=HandoffSeal
DisableDirPage=yes
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
OutputDir=..\dist
OutputBaseFilename=HandoffSeal-Setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
UninstallDisplayIcon={app}\HandoffSeal.exe
CloseApplications=yes
RestartApplications=no

[Files]
Source: "..\dist\HandoffSeal\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\LICENSE"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\README.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\INTEGRATIONS.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\dist\notices\*"; DestDir: "{app}\notices"; Flags: ignoreversion recursesubdirs

[Icons]
Name: "{userprograms}\HandoffSeal"; Filename: "{app}\HandoffSeal.exe"
Name: "{userdesktop}\HandoffSeal Desktop"; Filename: "{app}\HandoffSeal.exe"

[Run]
Filename: "{app}\HandoffSeal.exe"; Description: "Open HandoffSeal"; Flags: nowait postinstall skipifsilent
