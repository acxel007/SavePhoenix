# SavePhoenix · Beta privada - Preparacion 01 · Compilar el portable de Windows x64

El paquete estándar `SavePhoenix-BetaPrivada-Preparacion01-Windows-x64.zip` se genera sin cliente de Google. Solo con `--google-desktop` y la configuración del propietario se genera `SavePhoenix-BetaPrivada-Preparacion01-Google-Test-Windows-x64.zip`. Esta variante es exclusiva del mantenedor autorizado y no se distribuye. Verificá que el ZIP estándar mida menos de 20 MiB (20 971 520 bytes).

**Voluntarios de la beta.** Usá copias locales o USB sin conectar Google. El paquete estándar no incluye cliente OAuth. No pidas ni compartas el JSON, tokens ni credenciales.

**Solo para el mantenedor autorizado.** Si falta el cliente, elegí **Configuración → Google Drive → Importar cliente OAuth de Google** y seleccioná el JSON original de escritorio sin renombrarlo. No lo incluyas en paquetes para terceros. Al actualizar en el mismo usuario de Windows se conservan los perfiles y el cliente local ya importado. Si cambiás de cliente, volvé a autorizar la misma cuenta y verificá el destino.

Para repetir el armado usá el runtime, las licencias y el lanzador verificados de Conservacion 02 (`7bd261c`) y un directorio de salida nuevo. No copies la carpeta de un portable usado. Conservá `Licencias/` y los avisos del runtime. Verificá el SHA-256 del nuevo ZIP y la presencia de las guías en `Guías/`. La prueba de recursos no ejecuta el binario en Windows.

El lanzador nativo se compila en Go, sin dependencias externas. Incluye un runtime relocatable de CPython con Tcl/Tk y los paquetes opcionales de OAuth.

1. Descargá Go 1.26.0 de https://go.dev/dl/ e instalalo en el equipo de compilación.
2. Descargá [CPython 3.13.18 Windows x64, release 20261215](https://github.com/astral-sh/python-build-standalone/releases/download/20261215/cpython-3.13.18%2B20261215-x86_64-pc-windows-msvc-install_only_stripped.tar.gz). El empaquetador verifica SHA-256 contra el digest publicado.
3. Obtené en https://pypi.org/ los archivos `.whl` exactos enumerados en `wheels-win-amd64.json`, juntos en un directorio. El empaquetador verifica todos los SHA-256.
4. Desde el repositorio, con Python 3.12 o posterior:

```bash
python build_windows/portable_build.py --runtime /ruta/python-windows-x64.tar.gz --wheels /ruta/wheels --go /ruta/go/bin/go --output dist
```

Se valida PE x64, el subsistema gráfico, los archivos de Tcl/Tk y TLS y los CRC del ZIP. Se genera un SHA-256 de la descarga. No se distribuye Wine ni credenciales. Los avisos se conservan dentro del ZIP.

## Prueba en Windows

Extraé todo el paquete. Seguí el [autodiagnóstico con PowerShell](../docs/PRUEBA-RAPIDA.md#autodiagnóstico-del-portable-de-desarrollo) y verificá salida, versión, hora UTC y PASS. Comprueba que el monitor de Windows detecta su propio proceso, migra un perfil JSON ficticio a SQLite sin tocar el JSON, abre un control Tk oculto y carga las dependencias de OAuth e inicializa WinVaultKeyring sin conectar una cuenta ni tocar partidas. Solo comprueba que el backend de Windows se inicializa y declara disponibles sus dependencias. No lee ni escribe credenciales ni confirma permisos de acceso al almacén. Luego abrí `SavePhoenix.exe` normalmente y usá carpetas ficticias para probar copia, restauración y una vuelta PC ↔ Legion Go. Para comprobar la detección externa, elegí el ejecutable real de un juego, vinculalo a carpetas de prueba, activá el respaldo externo, minimizá SavePhoenix, abrí el juego desde su tienda y cerralo. Confirmá luego que apareció una copia. Si activás el inicio con Windows, comprobá que vuelve a abrir minimizado en el siguiente inicio de sesión. La verificación estática del empaquetado no reemplaza esta prueba.

## Portable de prueba con Google para el propietario de SavePhoenix

Sin la opción `--google-desktop`, el empaquetador no incorpora ningún cliente. No publiques una edición con Google hasta verificar su funcionamiento en Windows.

1. En el proyecto de Google Cloud propiedad de SavePhoenix, habilitá Google Drive API. En [Google Auth Platform](https://developers.google.com/workspace/guides/configure-oauth-consent), configurá la marca SavePhoenix, el soporte y la audiencia. Para pruebas externas agregá solo testers autorizados. En Acceso a datos declará únicamente `https://www.googleapis.com/auth/drive.file`.
2. En [Clientes](https://developers.google.com/workspace/guides/create-credentials), creá un ID OAuth de tipo Aplicación de escritorio para SavePhoenix. Descargá su exportación original fuera del repositorio y de la salida. Comprobá que el ID de cliente corresponde al de la consola. El empaquetador contrasta el identificador del proyecto, pero no acredita la propiedad del cliente.
3. En una sesión privada de PowerShell, desde el repositorio y con los insumos indicados arriba, ejecutá lo siguiente. Usá un directorio de salida nuevo.

```powershell
$env:SAVEPHOENIX_DESKTOP_JSON = Read-Host 'Ruta absoluta del JSON Desktop'
$env:SAVEPHOENIX_PROJECT_ID = Read-Host 'ID del proyecto SavePhoenix en Google Cloud'
try {
    python build_windows/portable_build.py --runtime "$HOME\python-windows-x64.tar.gz" --wheels "$HOME\wheels" --output dist/google-test --google-desktop
} finally {
    Remove-Item Env:SAVEPHOENIX_DESKTOP_JSON, Env:SAVEPHOENIX_PROJECT_ID
}
```

El ZIP de prueba incluye solo `client_id` y el valor `client_secret` del [cliente público Desktop](https://developers.google.com/identity/protocols/oauth2/native-app) en `app/credentials.desktop.json`. Ambos son legibles por quien reciba el ZIP. Nunca uses un secreto confidencial, un cliente Web, credenciales de terceros ni tokens. No imprimas ni subas el JSON a Git. El inicio usa PKCE y retorno a 127.0.0.1 con puerto efímero.

4. Probá en un perfil limpio de Windows. Abrí SavePhoenix.exe, pulsá **Conectar con Google**, consentí en el navegador y comprobá el correo en la app. Reiniciá y verificá que no se abra el navegador. Elegí una carpeta de prueba desde **Configuración → Google Drive**. Usá un archivo ficticio para respaldar, sincronizar y restaurar. Repetí cancelando el consentimiento y sin red, verificando que **Respaldar ahora** funciona localmente. Un cliente personal previo mantiene prioridad. Si cambia el cliente, volvé a autorizar y comprobá la carpeta antes de aceptar cualquier cambio de destino.
