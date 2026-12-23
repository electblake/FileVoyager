#define MyAppName "FileVoyager"
#define MyAppId "FileVoyager.Desktop"
#define IconSource "..\filevoyager\FileVoyager.ico"
; Give changed artwork a new Shell cache key, including same-version builds.
#define IconName "FileVoyager-" + GetSHA256OfFile(SourcePath + IconSource) + ".ico"
#define IconPath "{app}\" + IconName
#define MyStageDir "..\build\installer"

[Setup]
AppId={#MyAppId}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
DefaultDirName={localappdata}\Programs\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64os
ArchitecturesInstallIn64BitMode=x64os
OutputDir=..\dist\installer
OutputBaseFilename=FileVoyager-Windows-x64-Setup-{#MyAppVersion}
SetupIconFile={#IconSource}
UninstallDisplayIcon={#IconPath}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
SetupLogging=yes
ArchiveExtraction=full

[Files]
Source: "{#IconSource}"; DestDir: "{app}"; DestName: "{#IconName}"; Flags: ignoreversion
Source: "https://api.nuget.org/v3-flatcontainer/python/3.12.10/python.3.12.10.nupkg"; DestDir: "{app}\runtime"; DestName: "python.zip"; ExternalSize: 39200793; Hash: "0eb85c2dfccccf1b17352de4c397f69194035b7d37149eacc16f1147d93de3b8"; Flags: external download extractarchive ignoreversion recursesubdirs createallsubdirs
Source: "{#MyStageDir}\bootstrap.pyz"; DestDir: "{app}"; Flags: ignoreversion
Source: "https://github.com/GyanD/codexffmpeg/releases/download/9.0.2/ffmpeg-9.0.2-full_build-shared.zip"; DestDir: "{app}"; DestName: "ffmpeg.zip"; ExternalSize: 99899672; Hash: "8d31e162f1616e37aab3fa2db991b97e1b8dbeb1c8465fd81a81be16ff91b328"; Flags: external download ignoreversion deleteafterinstall
Source: "{#MyStageDir}\requirements.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#MyStageDir}\app-wheel.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#MyStageDir}\filevoyager-{#MyAppVersion}-py3-none-any.whl"; DestDir: "{app}"; Flags: ignoreversion
Source: "OPEN-SOURCE-NOTICES.md"; DestDir: "{app}"; Flags: ignoreversion; AfterInstall: InstallFileVoyager

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked
Name: "explorer"; Description: "Install in File Explorer"; GroupDescription: "Context menus:"; Flags: unchecked checkedonce

[Icons]
Name: "{autoprograms}\{#MyAppName}"; IconFilename: "{#IconPath}"; Filename: "{app}\runtime\tools\pythonw.exe"; Parameters: "-I ""{app}\bootstrap.pyz"" run"; WorkingDir: "{app}"
Name: "{autodesktop}\{#MyAppName}"; IconFilename: "{#IconPath}"; Filename: "{app}\runtime\tools\pythonw.exe"; Parameters: "-I ""{app}\bootstrap.pyz"" run"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\runtime\tools\pythonw.exe"; Parameters: "-I ""{app}\bootstrap.pyz"" run"; Description: "{cm:LaunchProgram,{#MyAppName}}"; Flags: nowait postinstall skipifsilent; Check: BootstrapSucceeded

[UninstallDelete]
Type: filesandordirs; Name: "{app}\runtime"

[Code]
const
  SHCNE_UPDATEITEM = $00002000;
  SHCNF_PATHW = $0005;

var
  BootstrapExitCode: Integer;

procedure SHChangeNotify(EventID, Flags: LongWord; Path: String; Reserved: LongWord);
  external 'SHChangeNotify@shell32.dll stdcall';

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then
  begin
    SHChangeNotify(SHCNE_UPDATEITEM, SHCNF_PATHW, ExpandConstant('{autoprograms}\{#MyAppName}.lnk'), 0);
    if WizardIsTaskSelected('desktopicon') then
      SHChangeNotify(SHCNE_UPDATEITEM, SHCNF_PATHW, ExpandConstant('{autodesktop}\{#MyAppName}.lnk'), 0);
  end;
end;

procedure RunBootstrap(const Action: String);
begin
  if not ExecAndLogOutput(ExpandConstant('{app}\runtime\tools\python.exe'),
    '-I "' + ExpandConstant('{app}\bootstrap.pyz') + '" ' + Action,
    ExpandConstant('{app}'), SW_SHOWNORMAL, ewWaitUntilTerminated, BootstrapExitCode, nil) then
    RaiseException(SysErrorMessage(BootstrapExitCode));
  if BootstrapExitCode <> 0 then
    RaiseException(Format('FileVoyager %s exited with code %d. See the setup log for the original output.', [Action, BootstrapExitCode]));
end;

procedure InstallFileVoyager;
begin
  if WizardIsTaskSelected('explorer') or
     RegKeyExists(HKCU, 'Software\Classes\Directory\shell\{#MyAppName}\command') then
    RunBootstrap('install --install-in-explorer')
  else
    RunBootstrap('install');
end;

function BootstrapSucceeded: Boolean;
begin
  Result := BootstrapExitCode = 0;
end;

function GetCustomSetupExitCode: Integer;
begin
  Result := BootstrapExitCode;
end;

procedure CurPageChanged(CurPageID: Integer);
begin
  if (CurPageID = wpFinished) and (BootstrapExitCode <> 0) then
  begin
    WizardForm.FinishedHeadingLabel.Caption := 'FileVoyager installation failed';
    WizardForm.FinishedLabel.Caption := 'The application environment could not be installed. See the setup log for details. You can remove the incomplete installation using the uninstaller.';
  end;
end;

function InitializeUninstall: Boolean;
begin
  RunBootstrap('uninstall');
  Result := True;
end;
