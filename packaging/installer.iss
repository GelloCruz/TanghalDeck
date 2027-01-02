; Inno Setup script for Tanghal Deck  (compiled by build_exe.bat)
#define AppName "TanghalDeck"
#ifndef AppVersion
#define AppVersion "1.0"
#endif
#define AppExe "TanghalDeck.exe"

[Setup]
SourceDir=..
AppId={{8C1B3A52-5E0F-4D6B-9A44-DC2026D15B1A}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=Tanghal Deck
DefaultDirName={localappdata}\Programs\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
UsePreviousAppDir=no
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=installer_output
OutputBaseFilename=TanghalDeck_Setup
SetupIconFile=assets\icon.ico
UninstallDisplayIcon={app}\{#AppExe}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
RestartApplications=no
ArchitecturesInstallIn64BitMode=x64compatible

[Tasks]
Name: "desktopicon"; Description: "Create a &desktop shortcut"; GroupDescription: "Shortcuts:"
Name: "firewall"; Description: "Allow phone remote access over Tailscale (asks for admin permission)"; GroupDescription: "Remote access:"

[Files]
Source: "dist\TanghalDeck\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[InstallDelete]
; remove the shortcuts that used the old name
Type: files; Name: "{autoprograms}\Display Control.lnk"
Type: files; Name: "{autodesktop}\Display Control.lnk"

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Run]
; port 8765, Tailscale addresses only; any older copy of the rule is removed first so it is never doubled
Filename: "{cmd}"; Parameters: "/c netsh advfirewall firewall delete rule name=""TanghalDeck Remote"" & netsh advfirewall firewall add rule name=""TanghalDeck Remote"" dir=in action=allow protocol=TCP localport=8765 remoteip=100.64.0.0/10 profile=any"; Verb: "runas"; Flags: shellexec runhidden waituntilterminated skipifsilent; Tasks: firewall; StatusMsg: "Allowing remote access through Windows Firewall..."
Filename: "{app}\{#AppExe}"; Description: "Launch {#AppName}"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "{cmd}"; Parameters: "/c netsh advfirewall firewall delete rule name=""TanghalDeck Remote"""; Verb: "runas"; Flags: shellexec runhidden waituntilterminated; RunOnceId: "RemoveRemoteFirewallRule"

[UninstallDelete]
Type: files; Name: "{app}\settings.json"
Type: files; Name: "{app}\display_names.json"
Type: files; Name: "{app}\error_log.txt"


[Code]
function NormalizePath(Path: string): string;
begin
  Result := Path;
  while Length(Result) > 0 do
  begin
    if Result[Length(Result)] <> '\' then
      Break;
    SetLength(Result, Length(Result) - 1);
  end;
end;

function PrepareToInstall(var NeedsRestart: Boolean): string;
var
  OldInstallDir: string;
  RegisteredDir: string;
  OldUninstaller: string;
  UninstallKey: string;
  ResultCode: Integer;
begin
  Result := '';

  OldInstallDir := ExpandConstant('{localappdata}\Programs\Display Control');
  OldUninstaller := OldInstallDir + '\unins000.exe';

  UninstallKey :=
    'Software\Microsoft\Windows\CurrentVersion\Uninstall\' +
    '{8C1B3A52-5E0F-4D6B-9A44-DC2026D15B1A}_is1';

  if RegKeyExists(HKCU, UninstallKey) then
  begin
    if not RegQueryStringValue(
      HKCU, UninstallKey, 'InstallLocation', RegisteredDir
    ) then
    begin
      Result := 'The old installation path could not be verified. Setup will stop.';
      Exit;
    end;

    if CompareText(
      NormalizePath(RegisteredDir),
      NormalizePath(OldInstallDir)
    ) <> 0 then
    begin
      Result := 'The registered installation path does not match the expected old folder. Setup will stop.';
      Exit;
    end;

    if not DirExists(OldInstallDir) or not FileExists(OldUninstaller) then
    begin
      Result := 'The old installation folder or uninstaller is missing. Please repair the old installation first.';
      Exit;
    end;

    if MsgBox(
      'The previous installation has been verified.' + Chr(13) + Chr(10) +
      'The old program will now be uninstalled before installing TanghalDeck 1.1.41.' +
      Chr(13) + Chr(10) + Chr(13) + Chr(10) +
      'Your user data in AppData\DisplayControl will be preserved.' +
      Chr(13) + Chr(10) + 'Continue?',
      mbConfirmation, MB_YESNO
    ) <> IDYES then
    begin
      Result := 'Installation cancelled. Your existing application was not removed.';
      Exit;
    end;

    if not Exec(
      OldUninstaller,
      '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /SP-',
      '',
      SW_HIDE,
      ewWaitUntilTerminated,
      ResultCode
    ) then
    begin
      Result := 'Could not start the previous uninstaller. Setup will stop.';
      Exit;
    end;

    if ResultCode <> 0 then
    begin
      Result := 'The previous uninstaller returned an error (' +
        IntToStr(ResultCode) + '). Setup will stop.';
      Exit;
    end;
  end
  else if DirExists(OldInstallDir) then
  begin
    Result := 'An old Display Control folder exists without a matching uninstall registration. Setup will stop.';
    Exit;
  end;
end;