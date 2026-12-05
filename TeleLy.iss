; Script do Inno Setup para gerar o instalador oficial do TeleLy (Windows)
; Requisito: gerar antes o build com PyInstaller (dist\TeleLy\ ou dist\TeleLy.exe)

#define MyAppName "TeleLy"
#define MyAppVersion "0.1.0"
#define MyAppPublisher "Miquéias Teles"
#define MyAppExeName "TeleLy.exe"

[Setup]
; GUID fixo do aplicativo: garante que atualizações futuras substituam a versão anterior corretamente
AppId={{B4E7C1F2-8D9A-4E63-9C4A-7F12E8A5B310}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
AllowNoIcons=yes
; Permite escolher entre instalar para todos os usuários (Admin) ou apenas usuário atual
PrivilegesRequired=admin
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=installer_output
OutputBaseFilename=TeleLy_Setup_{#MyAppVersion}
SetupIconFile=resources\icons\logo.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
UninstallDisplayName={#MyAppName}
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
DisableProgramGroupPage=yes

[Languages]
Name: "brazilianportuguese"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Tasks]
Name: "desktopicon"; Description: "Criar atalho na Área de Trabalho"; GroupDescription: "Atalhos adicionais:"; Flags: checkedonce

[InstallDelete]
; Remove bibliotecas antigas de versões anteriores (ex.: QtWebEngine/QML) sem afetar dados em %APPDATA%\TeleLy
Type: filesandordirs; Name: "{app}\_internal"

[Files]
; Detecta automaticamente se o build do PyInstaller foi --onedir (dist\TeleLy\) ou --onefile (dist\TeleLy.exe)
#if FileExists("dist\TeleLy\TeleLy.exe")
Source: "dist\TeleLy\{#MyAppExeName}"; DestDir: "{app}"; Flags: ignoreversion
Source: "dist\TeleLy\*"; DestDir: "{app}"; Excludes: "{#MyAppExeName}"; Flags: ignoreversion recursesubdirs createallsubdirs
#else
Source: "dist\TeleLy.exe"; DestDir: "{app}"; Flags: ignoreversion
#endif

[Icons]
Name: "{autoprograms}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\{#MyAppExeName}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Iniciar {#MyAppName} agora"; Flags: nowait postinstall skipifsilent
