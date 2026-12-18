# Compilar el portátil de Windows x64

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

Extraé todo el paquete. Desde la terminal, ejecutá `.\SavePhoenix.exe --self-test`. Al terminar, revisá `%LOCALAPPDATA%\SavePhoenix\self-test.txt`. Comprueba que el monitor de Windows detecta su propio proceso, migra un perfil JSON ficticio a SQLite sin tocar el JSON, abre un control Tk oculto y carga las dependencias de OAuth y el almacén local de credenciales sin conectar una cuenta ni tocar partidas. Luego abrí `SavePhoenix.exe` normalmente y usá carpetas ficticias para probar copia, restauración y una vuelta PC ↔ Legion Go. Para comprobar la detección externa, elegí el ejecutable real de un juego, vinculalo a carpetas de prueba, activá el respaldo externo, minimizá SavePhoenix, abrí el juego desde su tienda y cerralo. Confirmá luego que apareció una copia. Si activás el inicio con Windows, comprobá que vuelve a abrir minimizado en el siguiente inicio de sesión. La verificación estática del empaquetado no reemplaza esta prueba.
