#define MyAppName "MoJing"
#ifndef MyAppVersion
  #define MyAppVersion "7.0.0"
#endif
#ifndef SourceDir
  #define SourceDir "..\release\staging\MoJing-7.0.0"
#endif

[Setup]
AppId={{EFB4F495-34B0-49F5-A324-D70D7EA2A055}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher=MoJing
DefaultDirName={localappdata}\Programs\MoJing\versions\{#MyAppVersion}
DefaultGroupName=MoJing
OutputDir=..\release\installer
OutputBaseFilename=MoJing-{#MyAppVersion}-win-x64-setup
Compression=lzma2/ultra64
SolidCompression=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
DisableProgramGroupPage=yes
CloseApplications=yes
RestartApplications=no
UsePreviousAppDir=no
UninstallDisplayIcon={app}\MoJing.exe
WizardStyle=modern

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\MoJing"; Filename: "{app}\MoJing.exe"; WorkingDir: "{app}"
Name: "{autodesktop}\MoJing"; Filename: "{app}\MoJing.exe"; WorkingDir: "{app}"; Tasks: desktopicon

[Tasks]
Name: "desktopicon"; Description: "创建桌面快捷方式"; GroupDescription: "快捷方式："

[Run]
Filename: "{app}\MoJing.exe"; Description: "启动 MoJing"; Flags: nowait postinstall skipifsilent
