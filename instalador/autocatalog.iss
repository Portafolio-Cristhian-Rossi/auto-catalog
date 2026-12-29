; Instalador de AutoCatalog. No se compila a mano: lo arma instalador\armar.py,
; que pasa Armado (la carpeta con la app), Salida (entrega\) y Version.

#define Nombre "AutoCatalog"
; El mismo nombre que en escritorio\instancia.py: existe mientras la app está abierta.
#define Mutex "AutoCatalog"

[Setup]
; No cambiar nunca: así cada versión se instala encima de la anterior.
AppId={{29DDB015-E2FB-4316-AC98-6D5B8B4B4210}
AppName={#Nombre}
AppVersion={#Version}
AppVerName={#Nombre} {#Version}
AppPublisher=Cristhian Rossi
AppPublisherURL=https://github.com/Portafolio-Cristhian-Rossi/auto-catalog
; En la carpeta del usuario y sin pedir permisos de administrador: la app escribe su
; base, fotos y backups en su propia carpeta, y en Archivos de programa no podría.
DefaultDirName={localappdata}\{#Nombre}
PrivilegesRequired=lowest
; La app lo mira al abrir, para no arrancar con los archivos a medio copiar.
SetupMutex=AutoCatalogSetup
DisableProgramGroupPage=yes
OutputDir={#Salida}
OutputBaseFilename={#Nombre}-Setup-{#Version}
SetupIconFile={#Armado}\app\autocatalog.ico
UninstallDisplayIcon={app}\autocatalog.ico
UninstallDisplayName={#Nombre}
LicenseFile={#Armado}\app\LICENSE
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern

[Languages]
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"

[InstallDelete]
; Al actualizar, el código viejo no se mezcla con el nuevo. Solo carpetas de código:
; data\ y backups\ son del negocio y no se tocan nunca, tampoco al desinstalar.
Type: filesandordirs; Name: "{app}\python"
Type: filesandordirs; Name: "{app}\config"
Type: filesandordirs; Name: "{app}\inventario"
Type: filesandordirs; Name: "{app}\catalogos"
Type: filesandordirs; Name: "{app}\respaldos"
Type: filesandordirs; Name: "{app}\panel"
Type: filesandordirs; Name: "{app}\escritorio"
Type: filesandordirs; Name: "{app}\templates"

[UninstallDelete]
; Los archivos que Python crea al andar.
Type: filesandordirs; Name: "{app}\python"
Type: filesandordirs; Name: "{app}\config"
Type: filesandordirs; Name: "{app}\inventario"
Type: filesandordirs; Name: "{app}\catalogos"
Type: filesandordirs; Name: "{app}\respaldos"
Type: filesandordirs; Name: "{app}\panel"
Type: filesandordirs; Name: "{app}\escritorio"

[Files]
Source: "{#Armado}\app\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{autodesktop}\{#Nombre}"; Filename: "{app}\python\pythonw.exe"; Parameters: "-m escritorio"; WorkingDir: "{app}"; IconFilename: "{app}\autocatalog.ico"
Name: "{autoprograms}\{#Nombre}"; Filename: "{app}\python\pythonw.exe"; Parameters: "-m escritorio"; WorkingDir: "{app}"; IconFilename: "{app}\autocatalog.ico"

[Run]
Filename: "{app}\python\pythonw.exe"; Parameters: "-m escritorio --recien-instalada"; Description: "Abrir {#Nombre} ahora"; WorkingDir: "{app}"; Flags: postinstall nowait skipifsilent
; "Reiniciar y actualizar": la app pide que se la vuelva a abrir.
Filename: "{app}\python\pythonw.exe"; Parameters: "-m escritorio --recien-instalada"; WorkingDir: "{app}"; Flags: nowait; Check: HayQueReabrir

[Code]
function HayQueReabrir: Boolean;
begin
  Result := ExpandConstant('{param:REABRIR|0}') = '1';
end;

{ Actualizando sola, la app recién se está cerrando: se la espera hasta 30 segundos. }
function SeCerro: Boolean;
var
  Vueltas: Integer;
begin
  Vueltas := 0;
  while CheckForMutexes('{#Mutex}') and (Vueltas < 60) do
  begin
    Sleep(500);
    Vueltas := Vueltas + 1;
  end;
  Result := not CheckForMutexes('{#Mutex}');
  if Result and (Vueltas > 0) then
    Sleep(1000);
end;

function InitializeSetup: Boolean;
begin
  if WizardSilent then
    Result := SeCerro
  else
  begin
    Result := True;
    while Result and CheckForMutexes('{#Mutex}') do
      Result := MsgBox('{#Nombre} está abierto. Cerralo y tocá Reintentar.', mbError, MB_RETRYCANCEL) = IDRETRY;
  end;
end;

function InitializeUninstall: Boolean;
begin
  Result := True;
  while Result and CheckForMutexes('{#Mutex}') do
    Result := MsgBox('{#Nombre} está abierto. Cerralo y tocá Reintentar.', mbError, MB_RETRYCANCEL) = IDRETRY;
end;
