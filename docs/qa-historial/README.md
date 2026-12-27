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

## Resultado de integración

La suite completa con Tk 9 y faulthandler a 1024 × 576, TZ=America/Costa_Rica, pasó 280/280 en 214,288 s. Tcl emitió 16 avisos de callbacks pendientes al destruir ventanas de prueba (9 watch_tick, 6 refresh y 1 lambda). Revisar la cancelación de temporizadores en integración. La primera corrida falló al ubicar la nota de QA entre las guías del portable. Se trasladó a este subdirectorio sin cambiar el constructor. La prueba de recursos volvió a pasar con las capturas presentes.

Capturas de Tk 8.6 con datos ficticios en [1024 × 576](pendiente-1024.png) y [1280 × 800](pendiente-1280.png).
