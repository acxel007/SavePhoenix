# Beta 08 candidata · Estado de validación

Esta candidata requiere una prueba con la distribución extraída en Windows x64, OAuth/Drive reales, renovación de la autorización y dos dispositivos. No se publica como alfa abierta hasta que se verifiquen esos flujos con datos ficticios. El autodiagnóstico de Windows no conecta una cuenta ni lee partidas. La guía de reproducción incluye el monitor con un perfil temporal y la migración de JSON a SQLite; no sustituye una prueba con juegos reales.

**Secuencia para habilitar una alfa pública:** arranque y autodiagnóstico en Windows; restaurar dos versiones ficticias; primero y segundo dispositivo con carpeta de Drive común; respaldar, desconectar, reconectar, detectar conflicto y recuperar sin tocar datos reales; confirmar la elección de destino y comprobar que el historial viejo permanece accesible. Revisá aparte los avisos del ejecutable sin firma y el alta del cliente OAuth.

---

## Evidencia histórica de Beta 07 (no resultados de Beta 08)

Se usaron partidas ficticias. Las verificaciones se hicieron en Windows 11 x64 26H2, compilación 26300. Esta es una beta para validar en dispositivos reales.

## Qué se comprobó

| Prueba | Entorno y resultado |
| --- | --- |
| Base Beta 06 | Pasaron las 25 pruebas originales antes de modificar el proyecto. |
| Regresión | Pasaron 33 pruebas de unittest, además de prueba.py y Demo.py. Incluyen historial, contenido alterado, modo de prueba, restauración y catálogo de mensajes en español, inglés y portugués. |
| Proceso externo | En Windows se abrió la interfaz real desde el código con un perfil temporal y dos procesos pythonw.exe de 6 y 14 segundos. El monitor usó la API real de procesos. Después del último cierre apareció un único ZIP verificado y se replicó en otra carpeta local. |
| Ventanas | Se observó el estado minimizado con --minimized. Se comprobó el paso a pantalla completa con F11 y la vuelta a una ventana de 1080 × 690 con Esc en un escritorio de 1280 × 800. Se verificó el comando de inicio y su eliminación con un registro simulado. |
| Trabajo durante el juego | Se instrumentaron el historial, el recorrido de partidas, la copia y el intercambio. Durante la muestra no se llamó a esas operaciones. |
| Cierre brusco | Procesos de prueba finalizaron con os._exit durante restauraciones de una carpeta y entre dos ubicaciones. Se verificó la recuperación posterior y la conservación de versiones completas. |
| Dos dispositivos y desconexión | Dos perfiles y carpetas temporales simulan PC y Legion Go. Se retiró el destino, se conservó el ZIP local y se reintentó al volver el destino. Se preservaron las ramas y se bloqueó aplicar una versión sobre cambios locales nuevos. |
| Drive | Respuestas simuladas de la API para paginación, cuenta equivocada, descarga interrumpida, subida por bloques y pérdida de confirmación. Se comprobó el reintento sin duplicación en esas condiciones. |
| Portable | El empaquetador comprueba SHA-256 de las dependencias, PE x64, Tcl/Tk, TLS y CRC del ZIP. El autodiagnóstico de SavePhoenix.exe comprobó la detección del proceso, Tk y la carga del backend Windows de keyring. No inició sesión. |

## Medición breve del monitor

Dos ejecuciones del script de Windows, con una muestra de 8,01 segundos por ejecución en modo minimizado y una o dos instancias ficticias activas. Se midió el proceso Python de la interfaz con instrumentación, sin incluir los procesos que simulaban el juego.

| Muestra | CPU respecto de un núcleo lógico | Memoria residente al final | E/S leída y escrita por el proceso |
| --- | ---: | ---: | ---: |
| 1 | 0,390 % | 44,46 MiB | 0 B y 0 B |
| 2 | 0,195 % | 41,05 MiB | 0 B y 0 B |

La CPU usa tiempo de proceso dividido por tiempo transcurrido. La RAM proviene de GetProcessMemoryInfo. GetProcessIoCounters mide bytes de E/S del proceso, no actividad física total del disco. La muestra excluye el arranque, el primer registro de la sesión y la compresión posterior. No permite estimar autonomía ni rendimiento general. Una transferencia iniciada antes de jugar puede terminar. La detección por sondeo puede perder procesos muy breves.

## Reproducción

Con el Python de desarrollo para Windows, Tcl/Tk y las dependencias de Drive instaladas, ejecutá desde el repositorio:

```powershell
python -m unittest discover -v
python prueba.py
python Demo.py
python build_windows/smoke_windows.py
```

La última prueba requiere una sesión de escritorio interactiva y ejecutables python.exe y pythonw.exe distintos. Usa el código del repositorio. Para comprobar la distribución extraída, ejecutá además `.\SavePhoenix.exe --self-test`.

## Pendiente de validación manual

- Windows 10 x64, arranque tras cerrar sesión y volver a entrar, pantalla de la Legion Go, escalado y controles táctiles.
- Steam, Epic y GOG con juegos reales que tengan procesos hijos, lanzadores o sistemas antitrampas.
- Dos equipos físicos, Google Drive para escritorio y una cuenta OAuth real, incluidos la renovación del token, la latencia del listado y la pérdida de red real. El ensayo de Drive simulado no garantiza la ausencia de duplicados con un listado remoto desactualizado.
- Cortes de energía físicos, carpetas grandes, disco casi lleno, carreras con servicios de sincronización y mediciones largas de consumo de disco y batería.

**English summary.** The 33 automated tests and sample scenarios passed. Windows testing used real process enumeration, two dummy game processes, a temporary profile and a local mirror. The monitor used 0.195–0.390% of one logical core across two short samples, with 41.05–44.46 MiB resident and no measured process I/O during those intervals. Physical disk activity was not isolated. Drive and cross-device scenarios were simulated. Real storefronts, sign-in startup, Windows 10, Legion Go hardware and live Google Drive remain unverified.
