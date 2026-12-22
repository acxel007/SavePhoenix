# SavePhoenix · Beta privada - Exportacion 01 · Prueba privada / Private test

[Guía en español](GUIA.md) · [English guide](GUIDE.en.md) · [Inicio](../README.md)

**Histórico · Preparacion 02 · base `6358443`**. Pasaron 213 pruebas en Linux con Tk y datos ficticios. Se verificaron la bienvenida en siete idiomas, el rechazo antes del selector con historial ocupado y la validación de entradas PG. Quedan pendientes el portable en Windows físico, PowerShell, USB y Drive real.

**Historical · Preparacion 02 · baseline `6358443`**. All 213 tests passed on Linux with Tk and synthetic data. Checks covered the welcome screen in seven languages, rejection before file selection with nonempty history and PG entry validation. The portable on physical Windows devices, PowerShell, USB and live Drive still need testing.

**Histórico · Preparacion 01 · base `c766185`**. Pasaron 210 pruebas en Linux con Tk. Se probaron el autodiagnóstico y la importación OAuth con datos ficticios, incluidos reintentos durante diálogos simulados. Faltan Windows físico, diálogos nativos y autorización real.

**Historical · Preparacion 01 · baseline `c766185`**. All 210 tests passed on Linux with Tk. Tests covered self-test reporting and OAuth imports with fixtures, including retries during simulated dialogs. Physical Windows devices, native dialogs and live authorization remain unverified.

**Histórico · Conservacion 02 · código `47b4e00`**. Pasaron 198 pruebas en Linux con Tk y datos ficticios. Se simularon errores del monitor y de persistencia del respaldo. Se comprobó el reintento sin duplicados y la liberación de las casillas de Biblioteca en el hilo de Tk. Quedan pendientes las [pruebas físicas con voluntarios](voluntarios/TESTERS-PRIVADOS.md).

**Historical · Conservacion 02 · application baseline `47b4e00`**. All 198 tests passed on Linux with Tk and fixtures. Tests simulated monitor and backup persistence failures, verified retries without duplicates and checked that Library checkbox variables were released on the Tk thread. [Volunteer hardware checks](voluntarios/TESTERS-PRIVADOS.en.md) are pending.

**Histórico · Conservacion 01 · base `d784a2f`**. Pasaron 196 pruebas en Linux con Tk y datos ficticios. Se probaron índices PG inválidos, falta de espacio simulada y recuperación con varias ubicaciones. Si la segunda copia previa era inválida, la primera ubicación quedó intacta. Tras un bloqueo simulado al mover archivos, el registro permitió reintentar. Falta el [recorrido de 10–15 minutos](PRUEBA-RAPIDA.md) en Windows físico, Legion Go, USB, Steam y Drive reales.

**Historical · Conservacion 01 · application baseline `d784a2f`**. All 196 tests passed on Linux with Tk and fixtures, including invalid PG indexes, simulated disk exhaustion and multi-location recovery. An invalid second prior copy left the first location untouched. A simulated move failure preserved the journal for retry. Physical Windows, Legion Go, USB, Steam and live Drive checks are pending.

**Histórico · Internacional 02 · base `8740768`**. Pasaron 184 pruebas en Linux con Tk y datos ficticios. En cada resolución (1024×576 y 1280×800) pasaron 33 comprobaciones focalizadas con fuentes CJK.

**Historical · Internacional 02 · application baseline `8740768`**. All 184 tests passed on Linux with Tk and fixtures. The 33 focused checks passed at each resolution with CJK fonts.

**Histórico · Internacional 01 · base `2ba6d5e`**. Dos corridas de 176 pruebas pasaron en Linux con Tk a 1024×576, datos ficticios y servicios simulados.

**Historical results · Internacional 01.** Two runs of 176 tests passed on the application baseline with Tk on Linux and simulated services. Windows hardware, USB volumes, Steam and live Drive still need hands-on checks for this edition.

**Histórico de Alfa 06 · `7b24d2bc` · 81 pruebas aprobadas en Code/Linux** con Tk real, archivos ficticios y unidades simuladas. **Pendiente** ejecutar el portable en Windows con un invitado, Drive real, Legion Go y dos unidades físicas. Registrá la versión del paquete y el rótulo visible por separado.

**Alpha 06 history · `7b24d2bc` · 81 tests passed in Code/Linux** using real Tk, fictional files and simulated drives. **Pending** private portable testing on Windows with a guest tester, live Drive, Legion Go and two physical drives. Record the package version and displayed label separately.

## Medición simulada / Simulated benchmark

En Linux con Tk, sobre la base histórica `5469297`, se hicieron dos repeticiones por configuración. Con un juego simulado activo, las medias de CPU del proceso fueron 0,72 % de un núcleo con un perfil y 0,29 % con diez. La memoria residente fue de unos 33 MiB. Con el juego activo o en estado incierto hubo cero operaciones de ZIP, respaldo, copia, intercambio, conexión o Drive. Tras el cierre estable se escribió una versión por recorrido. La muestra es breve y no permite concluir que más perfiles reduzcan el consumo.

The Linux/Tk benchmark used simulated game states on `5469297`, twice per configuration. With one active game, mean process CPU was 0.72% of one core with one profile and 0.29% with ten. Resident memory was about 33 MiB. No ZIP, backup, copy, exchange, connection or Drive operations occurred while active or uncertain. Each stable exit produced one version. These short runs do not measure Windows or Legion Go performance.

Método y registros en el repositorio / Method and logs in the repository: `tools/BENCHMARK.md`, `tools/monitor-linux.jsonl`.

## 10–15 min · PC ↔ Legion Go via USB

[Pasos en español con datos ficticios](PRUEBA-RAPIDA.md). Con los dos equipos preparados, verificá que importar conserve el archivo local y que solo la restauración confirmada lo sustituya.

1. **PC.** Use a fresh manual local game profile named Demo. Back up a disposable text file twice, first with “Level 1” and then “Level 2”. Close the editor before each backup. Restore the first version and verify “Level 1”.
2. **USB.** Export the second version from History to an empty folder on the drive. Wait for success before ejecting. The PC file should still read “Level 1”.
3. **Legion Go.** Set up Demo with a single test folder containing the same filename and “Start”. Match the folder ID from the PC. Keep the profile local and manual with empty history. Import the PG ZIP and verify “Start”. With the editor closed, confirm restoration of the imported version and check for “Level 2”. Keep the original USB copy.
4. **Optional return.** Back up “Level 3” on the Legion Go and export it to a different USB folder. On the PC, use a second Windows test account with a fresh local manual profile named Demo and the same folder ID. Import and explicitly restore “Level 3”. Leave the first account’s history intact.

## PC → Legion Go → PC

1. **Preparación.** Solo el mantenedor autorizado usa Drive en esta prueba. Usá un perfil limpio de Windows en cada equipo y el portable privado extraído. Verificá primero una copia local sin Google. Usá un juego de prueba con una partida descartable, alias «PC Demo» y «Go Demo» y sin otra nube activa. Desactivá la restauración automática. Seguí la [preparación de Drive](GUIA.md) solo si tenés la configuración local autorizada. Conectá la misma cuenta de prueba y elegí la misma carpeta «Órbita DEMO» en ambos equipos.
2. **PC.** Configurá el ejecutable real, los guardados de prueba, Drive directo y la detección al cerrar. Dejá SavePhoenix abierto. Iniciá desde el acceso habitual, guardá nivel 2 y cerrá todas las instancias. Esperá la copia local y la confirmación de sincronización antes de cambiar de equipo.
3. **Legion Go.** Con el juego cerrado, elegí el respaldo en **Biblioteca de Drive**. Vinculá el ejecutable y las ubicaciones locales con los mismos tipos e ID. Pulsá **Sincronizar y actualizar historial**. Si hay cambios locales o ramas divergentes, detenete, respaldá el progreso por separado y revisá ambas versiones. No fuerces la restauración. En un destino vacío o sin cambios, revisá **Versión nueva lista** y confirmá **Aplicar versión nueva**. Abrí el juego y comprobá nivel 2.
4. **Regreso.** Activá la detección en la Legion Go antes de jugar la siguiente sesión. Guardá nivel 3, cerrá y esperá la sincronización. En la PC, con el juego cerrado, sincronizá, revisá y aplicá explícitamente. Abrí el juego y verificá nivel 3.

![Ejemplo simulado de la acción Aplicar versión nueva en la segunda PC / Simulated Apply new version action on the second PC](drive-ready.png)

## USB físico

Con el juego cerrado, elegí una carpeta de la unidad A en **Automatización → Copia externa al cerrar**. Confirmá y expulsá A cuando esté inactiva. Jugá, guardá nivel 4 y cerrá. Comprobá copia local y **Copia externa pendiente**. Conectá B con la misma letra y una carpeta de igual nombre. Tras un reintento debe seguir pendiente y B debe quedar intacta. Expulsá B y reconectá A, idealmente con otra letra. Dejá la app abierta y el juego cerrado. Esperá el reintento (unos 30 segundos) y la confirmación de exportación verificada antes de retirar A. Comprobá un único ZIP nuevo y las versiones anteriores intactas.

## English walkthrough

1. **Setup.** Only the authorized maintainer should run this Drive test. Use a clean Windows profile on each device. Extract the private portable and check local backup without Google first. Use disposable game progress, aliases “PC Demo” and “Go Demo”, and disable competing cloud sync and automatic restore. Follow the [Drive setup](GUIDE.en.md) only with authorized local configuration. Connect the same test account and select the same “Órbita DEMO” folder on both devices.
2. **PC.** Configure the actual game executable, test saves, direct Drive and detection on exit. Keep SavePhoenix running. Open the game from the usual shortcut, save level 2 and close every instance. Wait for local backup and confirmed sync before switching.
3. **Legion Go.** With the game closed, select the backup in **Drive library**. Link the local executable and save locations with matching types and IDs. Select **Sync and refresh history**. If local progress changed or versions diverged, stop, back up separately and review both versions. Never force a restore. For an empty or unchanged destination, review **New version ready** and confirm **Apply new version**. Launch and verify level 2.
4. **Return.** Enable detection on Legion Go before the next session. Save level 3, exit and wait for sync. With the game closed on PC, sync, review and explicitly apply. Launch and verify level 3.
5. **Physical USB.** With the game closed, select a folder on drive A under **Automation → External backup on exit**. Confirm and safely eject A while idle. Play, save level 4 and exit. Verify local backup and **External backup pending**. Attach B with the same letter and folder name. After a retry, expect pending status and no writes to B. Eject B and reconnect A, ideally with a different letter. Keep the app running and the game closed. Wait for retry (about 30 seconds) and verified export confirmation before ejecting A. Check for one new ZIP and intact earlier versions.

## Registro privado / Private report

| Paquete y rótulo / Build and label | Windows y equipo / Windows and device | Paso / Step | Esperado / Expected | Observado / Observed | Resultado / Status |
|---|---|---|---|---|---|
| Exportacion 01 · ____ | ____ | USB B | Sin escrituras / No writes | ____ | Pendiente / Pending |

Sin rutas personales, correos, tokens ni archivos de configuración. / Omit personal paths, emails, tokens and configuration files.

**Antes de la beta abierta** completá ambos recorridos, probá reconexión al reiniciar, revocación, pérdida de red y conflictos con datos ficticios. Revisá la versión visible, los avisos de Windows, el alta de OAuth y la información de privacidad antes de distribuir.

**Before open beta** complete both runs and test reconnect after restart, revoked access, offline use and conflicts with disposable data. Review the displayed version, Windows warnings, OAuth onboarding and privacy information before distribution.

## Evidencia histórica de Beta 07 (anterior a Alfa 06)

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

La última prueba requiere una sesión de escritorio interactiva y ejecutables python.exe y pythonw.exe distintos. Usa el código del repositorio. Para comprobar la distribución extraída, seguí el [autodiagnóstico con espera y verificación de fecha](PRUEBA-RAPIDA.md#autodiagnóstico-del-portable-de-desarrollo).

## Pendiente de validación manual

- Windows 10 x64, arranque tras cerrar sesión y volver a entrar, pantalla de la Legion Go, escalado y controles táctiles.
- Steam, Epic y GOG con juegos reales que tengan procesos hijos, lanzadores o sistemas antitrampas.
- Dos equipos físicos, Google Drive para escritorio y una cuenta OAuth real, incluidos la renovación del token, la latencia del listado y la pérdida de red real. El ensayo de Drive simulado no garantiza la ausencia de duplicados con un listado remoto desactualizado.
- Cortes de energía físicos, carpetas grandes, disco casi lleno, carreras con servicios de sincronización y mediciones largas de consumo de disco y batería.

**English summary.** The 33 automated tests and sample scenarios passed. Windows testing used real process enumeration, two dummy game processes, a temporary profile and a local mirror. The monitor used 0.195–0.390% of one logical core across two short samples, with 41.05–44.46 MiB resident and no measured process I/O during those intervals. Physical disk activity was not isolated. Drive and cross-device scenarios were simulated. Real storefronts, sign-in startup, Windows 10, Legion Go hardware and live Google Drive remain unverified.
