; Inno Setup script for BoltSetup.exe
; Build with .\build.ps1 (it passes /DAppVersion=... from version.py).
; Per-user install (no admin prompt) into %LOCALAPPDATA%\Programs\Bolt.
; Your settings, messages and voice models live in %APPDATA%\Bolt and are kept on uninstall.
; Bolt updates itself by running this installer with /VERYSILENT /update=1.

#define AppName "Bolt"
#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
AppId={{6B0F2C7E-6E1B-4C55-9A3D-B07D3E5A11C1}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=Bolt
AppComments=Your desktop buddy that lives on the taskbar
DefaultDirName={localappdata}\Programs\Bolt
DefaultGroupName=Bolt
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=BoltSetup
SetupIconFile=..\bolt.ico
UninstallDisplayIcon={app}\Bolt.exe
UninstallDisplayName=Bolt (desktop buddy)
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=force
RestartApplications=no

[Tasks]
Name: "desktopicon"; Description: "Put a shortcut on the desktop"; GroupDescription: "Shortcuts:"; Flags: unchecked

[Files]
Source: "..\dist\Bolt\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[InstallDelete]
; an update replaces the whole program folder (your data is elsewhere)
Type: filesandordirs; Name: "{app}\_internal"

[Icons]
Name: "{autoprograms}\Bolt"; Filename: "{app}\Bolt.exe"
Name: "{autoprograms}\Bolt setup"; Filename: "{app}\Bolt.exe"; Parameters: "--setup"
Name: "{autodesktop}\Bolt"; Filename: "{app}\Bolt.exe"; Tasks: desktopicon

[Run]
; starts Bolt; on a first install that opens the setup wizard (make your buddy, pick a brain, extras)
Filename: "{app}\Bolt.exe"; Description: "Start Bolt now"; Flags: nowait postinstall skipifsilent
; self-update: start the new version, which drops back in through the portal
Filename: "{app}\Bolt.exe"; Parameters: "--updated"; Flags: nowait; Check: IsUpdate

[UninstallRun]
Filename: "{sys}\taskkill.exe"; Parameters: "/f /im Bolt.exe"; Flags: runhidden; RunOnceId: "StopBolt"
Filename: "{app}\Bolt.exe"; Parameters: "--cleanup"; Flags: runhidden waituntilterminated; RunOnceId: "Cleanup"

[Code]
function IsUpdate: Boolean;
begin
  Result := ExpandConstant('{param:update|0}') = '1';
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usPostUninstall then
    RemoveDir(ExpandConstant('{userappdata}\Bolt'));    { only if it's empty }
  if CurUninstallStep = usPostUninstall then
    if DirExists(ExpandConstant('{userappdata}\Bolt')) then
      if SuppressibleMsgBox('Also delete your buddy''s settings, messages and downloaded voice models?' + #13#10 +
                '(' + ExpandConstant('{userappdata}\Bolt') + ')', mbConfirmation, MB_YESNO or MB_DEFBUTTON2, IDNO) = IDYES then
        DelTree(ExpandConstant('{userappdata}\Bolt'), True, True, True);
end;
