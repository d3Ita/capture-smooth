; One-click installer for Capture Smooth: a single small CaptureSmooth-Setup.exe (same name in every release, so the
; site's link never changes). It looks at the graphics card, downloads the matching installer from this version's
; GitHub release, checks it (SHA-256 fixed at build time), installs it silently and opens the app.
;   ISCC installer\Setup.iss        -> dist\installer\CaptureSmooth-Setup.exe  (build both editions first: build.ps1 -Zip)
;   ISCC /DTestUrl=http://127.0.0.1:8800/ installer\Setup.iss   local test build, files taken from that address
#ifndef AppVer
  #define AppVer "1.6.0"
#endif
#define Dist AddBackslash(SourcePath) + "..\dist\installer\"
#define DmlExe "CaptureSmooth-" + AppVer + "-DirectML-Setup.exe"
#define NvExe "CaptureSmooth-" + AppVer + "-NVIDIA-Setup.exe"
#define NvBin1 "CaptureSmooth-" + AppVer + "-NVIDIA-Setup-1.bin"
#define NvBin2 "CaptureSmooth-" + AppVer + "-NVIDIA-Setup-2.bin"
#define NvBin3 "CaptureSmooth-" + AppVer + "-NVIDIA-Setup-3.bin"
#if FileExists(Dist + NvBin3)
  #error The NVIDIA installer now has more than two .bin parts: add them below.
#endif
#ifdef TestUrl
  #define BaseUrl TestUrl
  #define OutName "CaptureSmooth-Setup-test"
#else
  #define BaseUrl "https://github.com/d3Ita/capture-smooth/releases/download/v" + AppVer + "/"
  #define OutName "CaptureSmooth-Setup"
#endif

[Setup]
AppId={{6E3C2B1A-4F0D-4C55-9C21-5A7E0B9D1A03}
AppName=Capture Smooth
AppVersion={#AppVer}
AppVerName=Capture Smooth {#AppVer}
AppPublisher=Capture Smooth (open source)
AppPublisherURL=https://d3ita.github.io/capture-smooth/
VersionInfoVersion={#AppVer}
; This program installs nothing itself: the edition's own installer does, and adds the uninstall entry.
CreateAppDir=no
Uninstallable=no
PrivilegesRequired=lowest
DisableWelcomePage=yes
DisableReadyPage=yes
DisableProgramGroupPage=yes
DisableFinishedPage=yes
ShowLanguageDialog=no
OutputDir=..\dist\installer
OutputBaseFilename={#OutName}
SetupIconFile=..\assets\icon.ico
Compression=lzma2
WizardStyle=modern dark
WizardSmallImageFile=..\docs\media\icon.png
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=no

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "french"; MessagesFile: "compiler:Languages\French.isl"

[CustomMessages]
english.PageTitle=Install Capture Smooth
french.PageTitle=Installer Capture Smooth
english.PageSub=Everything is chosen for your PC. Click Install.
french.PageSub=Tout est choisi pour ton PC. Clique sur Installer.
english.CardFound=Your graphics card: %1
french.CardFound=Ta carte graphique : %1
english.CardUnknown=No graphics card recognised
french.CardUnknown=Carte graphique non reconnue
english.Nv=NVIDIA: GeForce RTX 20 to 50, GTX 16 (2.8 GB)
french.Nv=NVIDIA : GeForce RTX 20 à 50, GTX 16 (2,8 Go)
english.Dml=Other cards: AMD, Intel, older NVIDIA (115 MB)
french.Dml=Autres cartes : AMD, Intel, anciennes NVIDIA (115 Mo)
english.Recommended=  - recommended
french.Recommended=  - conseillée
english.BtnInstall=&Install
french.BtnInstall=&Installer
english.Note=The right version is already selected. It is downloaded from this project's GitHub page and checked before it is installed. No administrator rights needed. Free and open source (MIT licence).
french.Note=La bonne version est déjà choisie. Elle est téléchargée depuis la page GitHub du projet et vérifiée avant l'installation. Aucun droit administrateur nécessaire. Gratuit et open source (licence MIT).
english.DlTitle=Downloading Capture Smooth
french.DlTitle=Téléchargement de Capture Smooth
english.DlSub=Nothing to do: the installation starts by itself.
french.DlSub=Rien à faire : l'installation se lance toute seule.
english.InsTitle=Installing Capture Smooth
french.InsTitle=Installation de Capture Smooth
english.InsSub=One to three minutes. The app opens when it is done.
french.InsSub=Une à trois minutes. L'appli s'ouvre à la fin.
english.InsMsg=Copying files...
french.InsMsg=Copie des fichiers...
english.Running=Capture Smooth is open. Close it (Esc key in game), then click Retry.
french.Running=Capture Smooth est ouvert. Ferme-le (touche Échap en jeu), puis clique sur Réessayer.
english.NoSpace=Not enough free disk space: about %1 GB are needed on drive %2 (%3 GB free).
french.NoSpace=Pas assez de place sur le disque : il faut environ %1 Go sur le disque %2 (%3 Go libres).
english.DlError=The download failed. Check your Internet connection, then click Retry: files already complete are kept.
french.DlError=Le téléchargement a échoué. Vérifie ta connexion Internet, puis clique sur Réessayer : les fichiers déjà complets sont gardés.
english.InsError=The installation failed (code %1). Try again, or get help at https://github.com/d3Ita/capture-smooth/issues
french.InsError=L'installation a échoué (code %1). Réessaie, ou demande de l'aide sur https://github.com/d3Ita/capture-smooth/issues

[Code]
var
  Choice: TInputOptionWizardPage;
  Down: TDownloadWizardPage;
  Busy: TOutputMarqueeProgressWizardPage;
  Gpu: String;
  NvSupported: Boolean;

{ Graphics cards known to Windows (display class in the registry). An NVIDIA card wins over an integrated one. }
procedure FindGpu;
var
  Root, Name, Up: String;
  Keys: TArrayOfString;
  I: Integer;
begin
  Root := 'SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}';
  if not RegGetSubkeyNames(HKLM64, Root, Keys) then Exit;
  for I := 0 to GetArrayLength(Keys) - 1 do
    if RegQueryStringValue(HKLM64, Root + '\' + Keys[I], 'DriverDesc', Name) and (Name <> '') then begin
      Up := Uppercase(Name);
      if (Pos('NVIDIA', Up) > 0) and ((Pos('RTX', Up) > 0) or (Pos('GTX 16', Up) > 0)) then begin
        Gpu := Name;
        NvSupported := True;
        Exit;
      end;
      if (Gpu = '') and (Pos('BASIC', Up) = 0) and (Pos('VIRTUAL', Up) = 0) then
        Gpu := Name;
    end;
end;

function Nvidia: Boolean;
begin
  Result := Choice.SelectedValueIndex = 0;
end;

procedure InitializeWizard;
var
  Found, Nv, Dml: String;
  Note: TNewStaticText;
begin
  FindGpu;
  if Gpu <> '' then Found := FmtMessage(CustomMessage('CardFound'), [Gpu]) else Found := CustomMessage('CardUnknown');
  Nv := CustomMessage('Nv');
  Dml := CustomMessage('Dml');
  if NvSupported then Nv := Nv + CustomMessage('Recommended') else Dml := Dml + CustomMessage('Recommended');
  Choice := CreateInputOptionPage(wpWelcome, CustomMessage('PageTitle'), CustomMessage('PageSub'), Found, True, False);
  Choice.Add(Nv);
  Choice.Add(Dml);
  if NvSupported then Choice.SelectedValueIndex := 0 else Choice.SelectedValueIndex := 1;
  { /EDITION=nvidia or directml, to choose from the command line }
  if CompareText(ExpandConstant('{param:edition|}'), 'nvidia') = 0 then Choice.SelectedValueIndex := 0;
  if CompareText(ExpandConstant('{param:edition|}'), 'directml') = 0 then Choice.SelectedValueIndex := 1;
  Choice.CheckListBox.Height := ScaleY(72);
  Note := TNewStaticText.Create(Choice);
  Note.Parent := Choice.Surface;
  Note.AutoSize := False;
  Note.WordWrap := True;
  Note.Top := Choice.CheckListBox.Top + Choice.CheckListBox.Height + ScaleY(16);
  Note.Width := Choice.SurfaceWidth;
  Note.Height := ScaleY(60);
  Note.Caption := CustomMessage('Note');
  Down := CreateDownloadPage(CustomMessage('DlTitle'), CustomMessage('DlSub'), nil);
  Down.ShowBaseNameInsteadOfUrl := True;
  Busy := CreateOutputMarqueeProgressPage(CustomMessage('InsTitle'), CustomMessage('InsSub'));
end;

procedure CurPageChanged(Id: Integer);
begin
  if Id = Choice.ID then
    WizardForm.NextButton.Caption := CustomMessage('BtnInstall');
end;

function AppRunning: Boolean;
var
  Locator, Wmi, Found: Variant;
begin
  Result := False;
  try
    Locator := CreateOleObject('WbemScripting.SWbemLocator');
    Wmi := Locator.ConnectServer('.', 'root\cimv2');
    Found := Wmi.ExecQuery('SELECT ProcessId FROM Win32_Process WHERE Name = "CaptureSmooth-NVIDIA.exe" ' +
                           'OR Name = "CaptureSmooth-DirectML.exe"');
    Result := Found.Count > 0;
  except
    Log('WMI: ' + GetExceptionMessage);
  end;
end;

function AppClosed: Boolean;
begin
  Result := False;
  while AppRunning do
    if SuppressibleMsgBox(CustomMessage('Running'), mbInformation, MB_RETRYCANCEL, IDCANCEL) <> IDRETRY then Exit;
  Result := True;
end;

function EnoughSpace(Gb: Integer): Boolean;
var
  Free, Total: Int64;
  Drive: String;
begin
  Result := True;
  Drive := ExtractFileDrive(ExpandConstant('{localappdata}'));
  if GetSpaceOnDisk64(Drive + '\', Free, Total) and (Free < Int64(Gb) * 1073741824) then begin
    SuppressibleMsgBox(FmtMessage(CustomMessage('NoSpace'), [IntToStr(Gb), Drive,
      IntToStr(Free div 1073741824)]), mbError, MB_OK, IDOK);
    Result := False;
  end;
end;

{ Files already complete in the temporary folder (right SHA-256) are not downloaded again. }
function Download: Boolean;
var
  Error: String;
begin
  Result := False;
  while True do begin
    Down.Clear;
    if Nvidia then begin
      Down.Add('{#BaseUrl + NvExe}', '{#NvExe}', '{#GetSHA256OfFile(Dist + NvExe)}');
      Down.Add('{#BaseUrl + NvBin1}', '{#NvBin1}', '{#GetSHA256OfFile(Dist + NvBin1)}');
      Down.Add('{#BaseUrl + NvBin2}', '{#NvBin2}', '{#GetSHA256OfFile(Dist + NvBin2)}');
    end else
      Down.Add('{#BaseUrl + DmlExe}', '{#DmlExe}', '{#GetSHA256OfFile(Dist + DmlExe)}');
    Error := '';
    Down.Show;
    try
      try
        Down.Download;
        Result := True;
      except
        Error := GetExceptionMessage;
        Log('Download: ' + Error);
      end;
    finally
      Down.Hide;
    end;
    if Result or Down.AbortedByUser then Exit;
    if SuppressibleMsgBox(CustomMessage('DlError') + #13#10#13#10 + Error, mbError, MB_RETRYCANCEL, IDCANCEL) <> IDRETRY then
      Exit;
  end;
end;

function InstalledExe: String;
var
  Dir, Id, Exe: String;
begin
  if Nvidia then begin
    Id := '6E3C2B1A-4F0D-4C55-9C21-5A7E0B9D1A01';
    Exe := 'CaptureSmooth-NVIDIA.exe';
  end else begin
    Id := '6E3C2B1A-4F0D-4C55-9C21-5A7E0B9D1A02';
    Exe := 'CaptureSmooth-DirectML.exe';
  end;
  Result := '';
  if RegQueryStringValue(HKCU, 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{' + Id + '}_is1',
                         'InstallLocation', Dir) then
    Result := AddBackslash(Dir) + Exe;
end;

function Install: Boolean;
var
  Code: Integer;
  Exe: String;
begin
  if Nvidia then Exe := '{#NvExe}' else Exe := '{#DmlExe}';
  Code := -1;
  Busy.SetText(CustomMessage('InsMsg'), '');
  Busy.Show;
  try
    Busy.Animate;
    if not Exec(ExpandConstant('{tmp}\') + Exe, '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /SP- /LANG=' + ActiveLanguage,
                '', SW_SHOW, ewWaitUntilTerminated, Code) then
      Log('Exec: ' + SysErrorMessage(Code));
  finally
    Busy.Hide;
  end;
  Result := (Code = 0) and FileExists(InstalledExe);
  if not Result then
    SuppressibleMsgBox(FmtMessage(CustomMessage('InsError'), [IntToStr(Code)]), mbError, MB_OK, IDOK);
end;

function NextButtonClick(Id: Integer): Boolean;
var
  Gb, Code: Integer;
begin
  Result := True;
  if Id <> Choice.ID then Exit;
  Result := False;
  if Nvidia then Gb := 9 else Gb := 1;  { download and program }
  if not EnoughSpace(Gb) then Exit;
  if not AppClosed then Exit;
  if not Download then Exit;
  if not AppClosed then Exit;  { the download is long: the app may have been opened meanwhile }
  if not Install then Exit;
  if not WizardSilent then
    Exec(InstalledExe, '', ExtractFileDir(InstalledExe), SW_SHOWNORMAL, ewNoWait, Code);
  Result := True;
end;
