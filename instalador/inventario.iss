; Instalador de AutoCatalog. No se compila a mano: lo arma instalador\armar.py,
; que pasa Armado (la carpeta con la app), Salida (entrega\) y Version.

#define Nombre "AutoCatalog"

[Setup]
AppId={{29DDB015-E2FB-4316-AC98-6D5B8B4B4210}
AppName={#Nombre}
AppVersion={#Version}
AppPublisher=Mi bicicletería
; En la carpeta del usuario y sin pedir permisos de administrador: la app escribe su
; base, fotos y backups en su propia carpeta, y en Archivos de programa no podría.
DefaultDirName={localappdata}\AutoCatalog
PrivilegesRequired=lowest
DisableProgramGroupPage=yes
OutputDir={#Salida}
OutputBaseFilename=Instalar AutoCatalog
SetupIconFile={#Armado}\app\inventario.ico
UninstallDisplayIcon={app}\inventario.ico
UninstallDisplayName={#Nombre}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern

[Languages]
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"

[Files]
Source: "{#Armado}\app\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[InstallDelete]
; Al actualizar, los paquetes viejos no se mezclan con los nuevos.
Type: filesandordirs; Name: "{app}\python"

[Icons]
Name: "{autodesktop}\{#Nombre}"; Filename: "{app}\iniciar.bat"; WorkingDir: "{app}"; IconFilename: "{app}\inventario.ico"
Name: "{autoprograms}\{#Nombre}\{#Nombre}"; Filename: "{app}\iniciar.bat"; WorkingDir: "{app}"; IconFilename: "{app}\inventario.ico"
Name: "{autoprograms}\{#Nombre}\Manual de usuario"; Filename: "{app}\Manual de usuario.pdf"

[Run]
Filename: "{app}\Manual de usuario.pdf"; Description: "Abrir el manual de usuario"; Flags: postinstall shellexec skipifsilent unchecked
Filename: "{app}\iniciar.bat"; Description: "Abrir {#Nombre} ahora"; WorkingDir: "{app}"; Flags: postinstall shellexec nowait skipifsilent

; Al desinstalar quedan data\ y backups\: son los datos del negocio y no se borran nunca solos.
