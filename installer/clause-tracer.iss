; The Windows installer (S12C-M3-T1, ADR 0009). Run from the repo root, after PyInstaller:
; ISCC.exe /DAppVersion=0.9.0 installer\clause-tracer.iss
; It asks for no admin rights, carries nothing from the network and never goes online.
#ifndef AppVersion
  #error Give the version: /DAppVersion=x.y.z
#endif

[Setup]
AppId={{6E0B8C52-6B1C-4E0B-9C0F-6B6B8E1D3A57}
AppName=Clause Tracer
AppVersion={#AppVersion}
AppPublisher=Clause Tracer
AppMutex=ClauseTracerIsRunning
DefaultDirName={autopf}\Clause Tracer
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
SourceDir=..
OutputDir=dist
OutputBaseFilename=clause-tracer-{#AppVersion}-windows-setup
LicenseFile=LICENSE
Compression=lzma2
SolidCompression=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
UninstallDisplayIcon={app}\clause-tracer.exe
WizardStyle=modern

[Files]
Source: "dist\clause-tracer\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[InstallDelete]
; An older version may hold files that this one does not.
Type: filesandordirs; Name: "{app}\_internal"

[Icons]
Name: "{autoprograms}\Clause Tracer"; Filename: "{app}\clause-tracer.exe"

[CustomMessages]
OldWindows=Clause Tracer needs Windows 11. This computer runs an older version of Windows.%n%nNothing was installed.
NoWebView2=Clause Tracer needs Microsoft Edge WebView2, the part of Windows that shows its window. This computer doesn't have it.%n%nOpen Microsoft's page, install WebView2, then run this installer again. Nothing was installed.
OpenPage=Open Microsoft's page
CloseSetup=Close
DeleteTitle=Delete your reviews too?
DeleteText=Your reviews, playbooks, customers, settings and key are still on this computer. If you keep them, they are there when you install Clause Tracer again.%n%nIf you delete them, this can't be undone.
KeepData=Keep them
DeleteData=Delete everything
DeleteFailed=Not everything was deleted, so Clause Tracer is still installed.%n%nOpen Clause Tracer, go to Settings and choose Delete everything. Then uninstall it again.

[Code]
const
  WebView2Page = 'https://developer.microsoft.com/microsoft-edge/webview2/';
  WebView2Key = 'Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}';
  FirstWindows11Build = 22000;

function HasVersion(Root: Integer; Key: String): Boolean;
var
  Version: String;
begin
  Result := RegQueryStringValue(Root, Key, 'pv', Version)
    and (Version <> '') and (Version <> '0.0.0.0');
end;

{ The two places that Microsoft names: for every user, and for this user. }
function HasWebView2: Boolean;
begin
  Result := HasVersion(HKLM32, 'SOFTWARE\' + WebView2Key)
    or HasVersion(HKCU, 'Software\' + WebView2Key);
end;

function IsWindows11: Boolean;
var
  Version: TWindowsVersion;
begin
  GetWindowsVersionEx(Version);
  Result := (Version.Major > 10)
    or ((Version.Major = 10) and (Version.Build >= FirstWindows11Build));
end;

function InitializeSetup: Boolean;
var
  ErrorCode: Integer;
begin
  Result := False;
  if not IsWindows11 then begin
    Log('Refused: older than Windows 11.');
    SuppressibleMsgBox(CustomMessage('OldWindows'), mbError, MB_OK, IDOK);
    Exit;
  end;
  if not HasWebView2 then begin
    Log('Refused: no WebView2.');
    if SuppressibleTaskDialogMsgBox(SetupMessage(msgSetupAppTitle), CustomMessage('NoWebView2'),
      mbError, MB_OKCANCEL, [CustomMessage('OpenPage'), CustomMessage('CloseSetup')], 0,
      IDCANCEL) = IDOK then
      ShellExecAsOriginalUser('open', WebView2Page, '', '', SW_SHOWNORMAL, ewNoWait, ErrorCode);
    Exit;
  end;
  Result := True;
end;

{ The app itself deletes the data, because only the app knows every place of it. This step runs
  after the uninstaller saw that the app is closed, and before it removes any file. "Keep them"
  is the first button, so it is the default. A silent uninstall asks nothing and keeps the data. }
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Code: Integer;
  IsDone: Boolean;
begin
  if (CurUninstallStep <> usUninstall) or UninstallSilent then
    Exit;
  if SuppressibleTaskDialogMsgBox(CustomMessage('DeleteTitle'), CustomMessage('DeleteText'),
    mbConfirmation, MB_YESNO, [CustomMessage('KeepData'), CustomMessage('DeleteData')], 0,
    IDYES) <> IDNO then
    Exit;
  IsDone := Exec(ExpandConstant('{app}\clause-tracer.exe'), 'delete-everything --yes', '',
    SW_HIDE, ewWaitUntilTerminated, Code) and (Code = 0);
  if not IsDone then begin
    SuppressibleMsgBox(CustomMessage('DeleteFailed'), mbError, MB_OK, IDOK);
    Abort;
  end;
end;
