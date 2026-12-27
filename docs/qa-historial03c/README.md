# 3C · Lectura del historial local

Base de comparación `fa0c73a0ba93a6eff105494a6e7f3152ea4c12a7`. Linux, Tk 8.6, Xvfb y xfwm4. Datos sintéticos en directorios temporales. Sin credenciales ni acceso real a Drive.

| Pantalla | Mientras lee | Inventario disponible |
| --- | --- | --- |
| 1024 × 576 | [Carga](carga-1024.png) | [Resultado](resultado-1024.png) |
| 1280 × 800 | [Carga](carga-1280.png) | [Resultado](resultado-1280.png) |

## Qué se midió

Un clic en la segunda fila inicia la lectura de 120 ZIP enlazados. Un ZIP contiene un archivo de 100 MiB sin comprimir, otro contiene 8192 archivos pequeños y cada uno de los otros 118 contiene 128. Se intercepta la apertura de miembros durante la lectura y se exige exactamente una apertura de `index.json` por ZIP y ninguna del contenido de las partidas. La restauración y la exportación conservan su propia verificación.

Se programa un callback de Tk para 50 ms justo antes del clic. Cada fila corresponde a una ejecución sin capturas durante la medición. La demora opcional se introduce una sola vez por consulta. El tiempo final incluye la presentación de la lista. Hay carga concurrente del laboratorio y caché del sistema, por lo que no debe interpretarse como rendimiento de Windows.

| Versión | Pantalla | Demora añadida (ms) | Callback (ms) | Lista visible (ms) |
| --- | --- | ---: | ---: | ---: |
| Base | 1024 | 0 | 154 | 158 |
| Base | 1024 | 400 | 549 | 553 |
| 3C | 1024 | 0 | 50 | 580 |
| 3C | 1024 | 400 | 51 | 913 |
| 3C | 1280 | 0 | 56 | 623 |
| 3C | 1280 | 400 | 51 | 1022 |

La ventana pudo procesar el evento antes del fin de la lectura. La lista tardó más en estar completamente disponible en estas mediciones. En la prueba separada de cambios rápidos con lectura simulada de 400 ms, la base tardó 403 ms en atender el callback y falló el límite de 250 ms.

## Reproducción

Con una pantalla de prueba activa y desde la raíz del repositorio, guardar la ruta absoluta de esta carpeta en la variable de entorno indicada. Para comparar la base, ejecutar la misma prueba desde una copia limpia de esa revisión manteniendo la ruta al benchmark de 3C.

```sh
QA="$PWD/docs/qa-historial03c"
PYTHONPATH=".:$QA" python -X faulthandler -m unittest -v benchmark.Bench.test_bench
python -X faulthandler -m unittest -v test_sidebar test_restore test_main_window test_languages test_existing_save test_portable_zip test_manual_data
```

Para sacar capturas en una ejecución independiente, definir `SHOTS` como carpeta vacía y tener disponible el comando de laboratorio `import` de ImageMagick. Este paso afecta la medición. No forma parte de la aplicación.

## Revisión de seguridad y alcance

- Cambiar rápidamente A → B → A. Solo se conserva una solicitud pendiente detrás de la lectura en curso. La lista se vacía al cambiar y las acciones sobre versiones quedan bloqueadas mientras carga. Cambiar la carpeta o la cuenta antes de recibir el resultado descarta la lectura previa.
- Conservar la selección por ruta al refrescar. Sustituir el ZIP por otro con los mismos bytes durante una confirmación debe abortar la operación. Una partida abierta o con estado incierto permite consultar la lista, con las protecciones de 3A. Un registro de recuperación pendiente conserva prioridad.
- Al cerrar, se retiran los temporizadores de esta lectura y del monitor. La operación de lectura que ya está en curso puede terminar en segundo plano sin invocar Tk. Los demás diálogos tienen temporizadores propios.
- Ya trabajan en segundo plano las transferencias ZIP, la preparación de importaciones antiguas, las tareas manuales de documentos y aplicaciones, las tareas de Biblioteca Drive y las subidas del monitor. En 3D conviene medir por separado el respaldo de juegos, la sincronización manual, la vista previa y restauración locales, la resolución de conflictos y la recuperación explícita de operaciones interrumpidas. Las comprobaciones de estado, SQLite, ordenación y presentación todavía pueden consumir tiempo en el hilo principal.
- Pendientes Windows y Legion Go físicos, disco extraíble, suspensión y rutas de proveedores reales. No se añadió descarga ni sincronización al navegar.

## Regresión final

- Tk 8.6 con Xvfb y xfwm4, 94/94 a 1024 × 576 y 94/94 a 1280 × 800. En una corrida anterior, dos pruebas adelantaban el monitor invocando el comando Tcl sin sacar el evento de la cola. Ahora se programa ese mismo evento una sola vez a demora cero. El monitor deja a Tk liberar el comando al retornar.
- Tk 9 a 1024 × 576 con TZ=America/Costa_Rica, `python -X faulthandler -m unittest discover -v`, 306/306 en 237,687 s. Durante el cierre quedaron seis avisos Tcl de `refresh` y uno de `<lambda>`. Hay un temporizador `refresh` de la exportación en Biblioteca Drive. El registro no identifica de manera concluyente el origen de cada aviso. Ninguno menciona `watch_tick` ni `poll_inventory`.

## Corrección 1 · Conservar el ZIP revisado

Base `0148b96d01a81324e908b166d3d9c7a15e8fd3ea`. En esa revisión fallaron los seis casos iniciales de sustitución al restaurar, aplicar la versión nueva, resolver un conflicto, exportar y preparar la restauración, y de lectura fallida con cero filas. La prueba sustituye el origen de manera intencional con otro ZIP sintético válido del mismo juego.

Con la corrección, los comandos de versión conservan la identidad y metadatos de la fila y comprueban el descriptor abierto. Al cambiar de selección o regenerar la lista se invalida la operación anterior. La preparación y la publicación vuelven a verificar el origen. Si ya se publicó un registro de recuperación, se conservan las protecciones del registro y la recuperación explícita.

Para comprobar en Tk, ejecutar desde la raíz con una pantalla de prueba activa

```sh
python -X faulthandler -m unittest -v test_restore.RestoreWindow -k pin_ -k retry_inventory
```

También se simulan un descriptor distinto con la ruta original intacta, una exportación interrumpida antes de publicar, un perfil heredado, una sustitución durante sincronización y el regreso a la misma selección después de cambiar de fila. **Reintentar lectura** aparece al fallar la consulta y vuelve a cargar el inventario local. Restaurar y exportar requieren una selección válida, incluso después de un reintento exitoso.

Resultados en Linux con Xvfb y datos ficticios

- Tk 9, 316/316 durante la ejecución completa con `python -X faulthandler -m unittest discover -v` en 315,514 s. La prueba añadida después para sustituir una rama durante la sincronización se ejecutó aparte. Los once casos anteriores pasaron juntos en 10,985 s al reanudar. Persistieron seis avisos Tcl de `refresh` y uno de `<lambda>` en la suite completa.
- Tk 8.6, 1024 × 576 con 107/107 y el caso adicional de sincronización por separado, 1280 × 800 con 108/108. La prueba de reintento recorre los siete idiomas y comprueba que se pueda pulsar el botón tras el fallo sin guardar cambios.
- Sin pruebas físicas de Windows, Legion Go ni USB. No se usaron cuentas ni partidas reales.
