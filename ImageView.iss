; ImageView installer (Inno Setup 6)
; Build: "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" ImageView.iss

#define MyAppName "ImageView"
#define MyAppVersion "1.2.1"
#define MyAppPublisher "ImageView"
#define MyAppExeName "ImageView.exe"

[Setup]
AppId={{B42CA7A1-878C-47A0-98DE-A49753A02417}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppComments=轻量 RAW 选片浏览器
DefaultDirName={code:GetDefaultInstallDir}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
DisableDirPage=no
UsePreviousAppDir=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
UsedUserAreasWarning=no
OutputDir=release
OutputBaseFilename=ImageView-{#MyAppVersion}-Setup
SetupIconFile=assets\app.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
UninstallDisplayName={#MyAppName}
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
ShowLanguageDialog=no
LicenseFile=LICENSE
ChangesAssociations=yes
CloseApplications=yes
RestartApplications=no
SetupLogging=yes
MinVersion=10.0
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
VersionInfoVersion=1.2.1.0
VersionInfoCompany=ImageView
VersionInfoDescription=ImageView 安装程序
VersionInfoProductName=ImageView
VersionInfoProductVersion={#MyAppVersion}

[Languages]
Name: "chinesesimplified"; MessagesFile: "assets\ChineseSimplified.isl"

[Tasks]
Name: "desktopicon"; Description: "创建桌面快捷方式"; GroupDescription: "附加任务："; Flags: checkedonce
Name: "registeropenwith"; Description: "把 ImageView 加入图片右键“打开方式”"; GroupDescription: "附加任务："; Flags: checkedonce

[Files]
Source: "dist\ImageView\ImageView.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "dist\ImageView\_internal\*"; DestDir: "{app}\_internal"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "dist\ImageView\README.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "dist\ImageView\LICENSE"; DestDir: "{app}"; Flags: ignoreversion
Source: "dist\ImageView\THIRD_PARTY_NOTICES.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "dist\ImageView\docs\*"; DestDir: "{app}\docs"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\ImageView"; Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"; IconFilename: "{app}\{#MyAppExeName}"; Comment: "ImageView RAW 选片浏览器"
Name: "{group}\卸载 ImageView"; Filename: "{uninstallexe}"; IconFilename: "{app}\{#MyAppExeName}"
Name: "{autodesktop}\ImageView"; Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"; IconFilename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "启动 ImageView"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "{app}\{#MyAppExeName}"; Parameters: "--unregister"; Flags: runhidden; RunOnceId: "UnregisterImageView"

[UninstallDelete]
Type: filesandordirs; Name: "{localappdata}\ImageView\cache"
Type: filesandordirs; Name: "{localappdata}\ImageView\logs"

[Code]
function GetDefaultInstallDir(Param: String): String;
begin
  if DirExists('D:\Code\Tools\ImageView') then
    Result := 'D:\Code\Tools\ImageView\App'
  else
    Result := ExpandConstant('{localappdata}\Programs\ImageView');
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  ExePath: String;
  ResultCode: Integer;
begin
  if CurStep = ssPostInstall then
  begin
    ExePath := ExpandConstant('{app}\ImageView.exe');
    if WizardIsTaskSelected('registeropenwith') then
    begin
      Exec(ExePath, '--register', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
      RegWriteStringValue(HKEY_CURRENT_USER, 'Software\ImageView\ImageView\assoc', 'enabled', 'true');
      RegWriteStringValue(HKEY_CURRENT_USER, 'Software\ImageView\ImageView\assoc', 'path', ExePath);
    end
    else
    begin
      Exec(ExePath, '--unregister', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
      RegWriteStringValue(HKEY_CURRENT_USER, 'Software\ImageView\ImageView\assoc', 'enabled', 'false');
    end;
  end;
end;
