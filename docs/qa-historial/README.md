# Historial local · verificación de solo lectura

Base de comparación `3a67c066c261595caa1443c3147bec46d2540be0`. Las pruebas usan perfiles temporales, archivos ficticios y procesos simulados. No se usó una cuenta real.

## Qué comprobar en la interfaz

1. En **Mis partidas**, elegir un juego con versiones locales. Revisar fechas, seleccionar una anterior y cambiar de juego. La selección no sincroniza ni aplica una versión. Las fechas proceden del índice o de la fecha local disponible. Se lee el índice y se comprueba la estructura del ZIP y su correspondencia con el perfil. La comprobación del contenido de la partida sigue en el proceso de restauración.
2. Con el juego abierto se pueden consultar las filas. No debe aparecer una recuperación automática. La detección normal del cierre del juego sigue siendo independiente de la navegación.
3. Ante una restauración interrumpida, el historial sigue visible. Las acciones que cambiarían el perfil quedan bloqueadas. Cerrar el juego y pulsar **Recuperar operación interrumpida**. Revisar los destinos. La opción predeterminada es **No**. Cancelar conserva los archivos y el registro.
4. Confirmar solo con datos de prueba. Para una carpeta se conserva la actual o se devuelve la anterior si la actual falta. Para el registro de varias ubicaciones o un archivo se recupera el estado anterior, conservando aparte los archivos desplazados. Un registro inválido o un cambio detectado durante la confirmación debe impedir la recuperación. Conservar los archivos y el registro para revisión si no se puede verificar el estado.

## Reproducción automática

En un entorno gráfico con las dependencias del proyecto, ejecutar desde la raíz:

```sh
python -X faulthandler -m unittest -v test_restore test_locations test_sidebar test_languages test_main_window test_library_restore.LibraryRestore.test_manual_repair_newer_in_tk
python -X faulthandler -m unittest discover -v
```

En la base, los casos nuevos `test_browse_pending`, `test_browse_open` y `test_browse_legacy_pending` fallaron. Abrir consumía el marcador y movía la carpeta previa, un juego abierto ocultaba la fila y consultar el grafo de varias ubicaciones retiraba el registro. En la rama, los 62 casos focalizados pasaron tanto a 1024 × 576 como a 1280 × 800 en Linux con Xvfb y Tk 8.6. Incluyen siete idiomas, perfiles anteriores, interrupción de proceso, cambio de perfil y registro durante la confirmación, cruce de la carpeta previa con otro perfil, monitor y navegación entre 31 juegos. Se comparan archivos, membresía de carpetas y SQLite, y se vigilan las llamadas a respaldo, restauración e intercambio.

## Coste observado en Linux

Mediciones locales de `local_inventory(g)` con `time.perf_counter`, caché del sistema caliente, un ZIP PG STORED por historial y datos repetidos ficticios. El índice se generó con SHA-256 de cada archivo y sin versión padre. Las cifras no incluyen el dibujo de widgets ni predicen la velocidad en Windows.

| Datos por ZIP | Un archivo, 21 lecturas, mediana / p95 | 5.000 archivos, 7 lecturas, mediana / máximo |
| --- | --- | --- |
| 100 MiB | 0,41 / 0,75 ms | 44,08 / 89,62 ms |
| 250 MiB | 0,58 / 2,27 ms | 31,68 / 46,58 ms |

Con un archivo se registraron 21 aperturas de `index.json` por tamaño y ninguna del contenido. La cantidad de entradas y versiones importa. El inventario sigue siendo síncrono y puede demorar la interfaz con muchos índices o discos lentos. Evaluar ese caso en 3B. La recuperación explícita también comprueba el contenido de los directorios afectados y puede tardar.

Quedan pendientes Windows y Legion Go físicos, archivos bloqueados por otros programas, pérdida real de energía y el comportamiento de almacenamiento redirigido. El bloqueo de instancia y las comprobaciones de identidad no equivalen a un bloqueo exclusivo del sistema de archivos contra otros procesos.

## Primera entrega (5b172b5, rechazada por QA)

La suite completa con Tk 9 y faulthandler a 1024 × 576, TZ=America/Costa_Rica, pasó 280/280 en 214,288 s. Tcl emitió 16 avisos de callbacks pendientes al destruir ventanas de prueba (9 watch_tick, 6 refresh y 1 lambda). Revisar la cancelación de temporizadores en integración. La primera corrida falló al ubicar la nota de QA entre las guías del portable. Se trasladó a este subdirectorio sin cambiar el constructor. La prueba de recursos volvió a pasar con las capturas presentes.

## Corrección 1 · control de cambios durante la recuperación

Se aislaron los archivos de la base `5b172b51a06a523f2b90708a9a584a04b0507d4e` con `git archive` en un directorio temporal. Se copiaron solo las pruebas modificadas y se ejecutó la misma selección con Tk 8.6 y Xvfb a 1024 × 576 en ambos árboles. **12 fallos en la base, 12 aprobadas en la corrección.** La prueba adicional `test_occupied_displacement` necesita el plan nuevo, por lo que se ejecutó solo en la rama corregida.

```sh
python -X faulthandler -m unittest -v \
  test_locations.Locations.test_after_last_guard \
  test_locations.Locations.test_between_moves \
  test_locations.Locations.test_reviewed_marker_replaced_after_first_move \
  test_restore.RestoreSafety.test_marker_during_backup \
  test_restore.RestoreWindow.test_manual_monitor_selection \
  test_restore.RestoreWindow.test_pending_game_open_and_corrupt \
  test_restore.RestoreWindow.test_changed_account_and_root \
  test_restore.RestoreWindow.test_manual_sync_pending \
  test_restore.RestoreWindow.test_queued_upload_pending \
  test_restore.RestoreWindow.test_false_hash_checked_only_at_restore \
  test_main_window.MainWindow.test_marker_before_automatic_persistence \
  test_drive.DriveTests.test_guard_after_transfer_before_publication
```

### Evidencia que debe repetir QA

- **Recuperación.** La base aceptó el cambio de contenido en la segunda comprobación, la sustitución de una ubicación por otra de bytes idénticos entre movimientos y el cambio del registro por otro de contenido idéntico. Ahora se comparan el plan, los destinos de desplazamiento, la identidad física y los hashes. Una interrupción entre movimientos puede dejar una ubicación temporalmente ausente. Conservar el registro, las copias previas y los datos desplazados. Revisar los cambios antes de volver a pulsar **Recuperar operación interrumpida**. El test de sustitución entre movimientos confirma que una nueva revisión permite completar la recuperación sin perder los datos apartados.
- **Perfil.** Cambiar la cuenta, la raíz guardada o el perfil durante la confirmación impide aplicar el plan. La recuperación no fuerza una subida ni crea una pausa permanente. Cuando desaparece el registro, el monitor puede reanudar los respaldos o envíos automáticos ya configurados. Si hace falta revisar los datos sin sincronización, mantener el equipo desconectado.
- **Publicación.** Inyectar un marcador desde la guarda del respaldo impide publicar el ZIP. Si aparece después de una copia válida pero antes de persistir el cierre automático, se conserva esa copia y el estado pendiente. La sincronización manual comprueba la guarda antes de transferir. La descarga simulada detenida antes de publicación limpia el temporal. Un resultado de subida en cola no debe despejar pendientes ni guardar éxito si apareció el registro. No se pueden retirar solicitudes que ya recibió un servidor.
- **Interfaz.** Con detección automática desactivada, simular cerrado → abierto → incierto → cerrado. Se mantienen visibles el historial y la selección. Comprobar los botones y la pestaña de automatización, incluido el bloqueo de recuperación mientras el cierre sea incierto. En otra prueba, cambiar el proceso después del último muestreo y antes del clic comprueba la protección independiente del botón.
- **Integridad.** Un ZIP con índice válido y contenido alterado se puede listar. La prueba registra aperturas de `index.json` únicamente durante la consulta y verifica rechazo al restaurar antes de cambiar el destino. Un ZIP ilegible no habilita la aplicación de una versión nueva. Las mediciones anteriores son del inventario, no de la recuperación, que vuelve a leer el contenido antes de cada movimiento.

Capturas actualizadas de Tk 8.6 con datos ficticios en [1024 × 576](pendiente-1024.png) y [1280 × 800](pendiente-1280.png). El juego está cerrado y hay recuperación pendiente.

### Regresión de la corrección 1

Con Xvfb y Tk 8.6 pasaron las 81 pruebas focalizadas tanto a 1024 × 576 (24,791 s) como a 1280 × 800 (23,943 s). Para repetirlas, agregar `test_drive test_external_backup` a la orden focalizada anterior. Se verificó por separado que el constructor sigue excluyendo este material de QA.

La primera suite completa de la corrección dio 291/292. En `test_close_and_automatic_retry_from_tk` el segundo clic ya no abría otro error porque el botón estaba deshabilitado. La prueba ahora muestrea un juego cerrado antes de **cada** transición a abierto o incierto y exige que el clic vuelva a rechazar el respaldo en los dos casos. Cuando el monitor ya conoce el bloqueo se comprueba directamente que los controles estén inactivos.

En la revisión final pasaron **292/292** en 231,154 s con Tk 9, Xvfb, 1024 × 576, TZ=America/Costa_Rica y faulthandler. Se registraron 17 avisos Tcl de callbacks pendientes (9 watch_tick, 7 refresh y 1 lambda) para integración. No se probó Windows físico, Legion Go, Drive real ni cortes eléctricos.
