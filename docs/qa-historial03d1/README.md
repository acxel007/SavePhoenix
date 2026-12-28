# 3D1 · Respuesta de la ventana durante el respaldo local

Base `2915ec5b16920794a4dd428545f4ffdb2ce18acd`. Linux, Tk 8.6, Xvfb y xfwm4.
En una pantalla de pruebas aislada, desde la raíz del repositorio:

```sh
PYTHONPATH=. /usr/bin/python3 -X faulthandler docs/qa-historial03d1/benchmark.py
```

Para la comparación, copiar solo ese script a un árbol limpio de la base.
Repetir a 1024×576 y 1280×800. Con `SHOTS=1` e ImageMagick se capturan
las ventanas ficticias en un pase separado. Descartar tiempos de ese pase.

La prueba pulsa el botón Tk con `invoke()`. Para el cierre llama al temporizador
real del monitor con enumeración de procesos simulada y reloj del observador a
0 s (abierto), 1 s (cerrado) y 9 s (cierre estable). Verifica que no hay ZIP
antes de ese intervalo. El archivo sintético de 100 MiB es muy compresible.
Se agregan 400 ms a la primera lectura para hash. El cronómetro de la interfaz
es real, independiente del reloj del observador. Se programa un pulso cada
50 ms y se espera un único ZIP y su ID en SQLite.

| Resolución | Acción | Primer pulso base → cambio (ms) | Mayor intervalo con cambio (ms) | Tiempo total base → cambio (s) |
|---|---|---:|---:|---:|
| 1024×576 | Botón | 2238 → 55 | 90 | 2,24 → 2,52 |
| 1024×576 | Cierre | 2410 → 54 | 73 | 2,41 → 1,32 |
| 1280×800 | Botón | 2013 → 54 | 59 | 2,02 → 1,98 |
| 1280×800 | Cierre | 1890 → 125 | 125 | 1,89 → 1,28 |

Una ejecución por condición con carga variable de la suite concurrente. En la
base, la interfaz solo atendió el primer pulso tras el respaldo. Con el cambio
lo atendió mientras se realizaba la copia. No se deduce una mejora de velocidad
del disco ni un límite garantizado de latencia en Windows.

## Evidencia de ventana

| Pantalla | Botón | Monitor |
|---|---|---|
| 1024×576 | [Manual](manual-1024.png) | [Cierre](monitor-1024.png) |
| 1280×800 | [Manual](manual-1280.png) | [Cierre](monitor-1280.png) |

Las capturas se repitieron tras la corrección 1. El botón y el monitor
muestran el mismo estado «Respaldando…» mientras el trabajador está activo.
Cada disparo se capturó por separado. La X pide esperar sin interrumpir una
escritura. Sin ejecutable se conserva la confirmación de cierre.

## Corrección 1 · Persistencia y contención de SQLite

Base de la corrección: `78b4065ab4af65bd6564bf98cb5c66a360a482ad`.
Desde la raíz, en pantalla aislada:

```sh
python -X faulthandler -m unittest -v test_backup_restart test_main_window
```

Para repetir los fallos, copiar solo los dos archivos de prueba a un árbol
limpio de esa base. Usar las fases «fail» y «crash» para comparar duplicación.
La fase «stage» usa un punto de interrupción que solo existe en la corrección.
El proceso hijo usa un directorio temporal propio y pulsa el botón real de Tk.
La prueba detiene procesos de prueba con `os._exit(37)`. No ejecutar sobre
un directorio de trabajo personal.

| Comprobación | Base | Corrección |
|---|---|---|
| Progreso antiguo, luego nuevo, fallo al confirmar y reinicio | 3 ZIP | 2 ZIP, sin cambiar los bytes publicados |
| Bloqueo exclusivo al pulsar el botón, temporizador de 50 ms | 10 038 ms, dos errores | 50 ms, un aviso y reintento |
| Bloqueo al confirmar | Error no capturado en el refresco | 51 ms, copia conservada |
| Bloqueo al cerrar tras el intervalo estable | 5041 ms | 50 ms, una copia tras liberar SQLite |

Los intervalos se midieron en Linux con Xvfb y una segunda conexión SQLite
real. Los tiempos son muestras de laboratorio. El pase de 100 MiB durante
esta corrección dio primeros pulsos de 51–55 ms entre ambos tamaños.
La comprobación del ZIP añade una lectura para SHA-256 en el trabajador.

SQLite registra la intención antes de publicar. El comprobante local liga
la identidad física y SHA-256 del archivo al contexto del perfil, cuenta,
ubicaciones e inventario. Al reintentar, la aplicación comprueba también el
índice y los hashes del progreso activo. El cambio del perfil y la retirada
del comprobante comparten una transacción. El reinicio por sí solo no
restaura partidas. Una copia interrumpida antes de registrar la intención
puede dejar un temporal sin publicar que no se adopta.

Si el contexto cambió o falta el archivo, se conserva el comprobante. Revisar
el perfil original y el historial antes de reintentar. No eliminar registros ni
archivos manualmente. El procedimiento no atribuye copias de versiones previas
sin comprobante ni repara divergencias automáticamente. Un cambio permanente
puede requerir revisión manual. La protección presupone una base local fiable.

## Corrección 2 · Primera detección, relectura y progreso posterior

Base `48d9f998fc463fd63979004f43e90821dca4c2ef`. En una pantalla aislada,
con directorios temporales, ejecutar estas pruebas tanto en la rama como
en un árbol de esa base con solo los dos archivos de prueba actualizados.

```sh
python -X faulthandler -m unittest -v \
  test_main_window.MainWindow.test_first_observation_locked \
  test_main_window.MainWindow.test_retry_inventory_under_lock \
  test_backup_restart.Restart.test_new_progress_after_crash
```

| Prueba | Base | Corrección |
|---|---|---|
| Primera observación con otra conexión en `BEGIN EXCLUSIVE` | Pulso de 50 ms en 5008–5009 ms | 50–51 ms. Se reintenta al observar otra vez, incluso si ya cerró el proceso. |
| Dos clics en Reintentar lectura durante el bloqueo | Carga sin solicitud activa | Termina cada intento, mantiene el botón y permite releer al desbloquear. |
| Nivel 2 sin confirmar, nivel 3 activo | El reintento da error | Se confirma el 2 y se respalda el 3. Dos reintentos conservan los tres ZIP. |

El monitor mantiene en memoria la intención durante el bloqueo. Una vez
libre SQLite, compara el perfil y la cuenta antes de registrar el pendiente
de ese juego. Al salir intenta persistirlo de nuevo. Si todavía no puede,
avisa antes de permitir salir. Un cierre forzado mientras la base sigue
bloqueada puede perder esa intención. En una prueba adicional con tres
procesos Tk consecutivos se liberó el bloqueo justo antes de pulsar X,
se retomó el pendiente al reiniciar y se comprobó que el segundo reinicio
mantuvo una sola copia.

El comprobante permite confirmar el nivel 2 aunque se haya seguido jugando.
Se verifican sus bytes, índice y archivos internos sin extraerlos sobre la
partida. Si el contenido activo es diferente, la misma operación lanza el
respaldo del nivel 3 con el 2 como padre. No hay restauración implícita.
En caso de duda sobre la identidad o integridad se detiene el reintento.
Conservar copias separadas de la partida y del historial, volver al perfil,
cuenta y ubicaciones originales y solicitar revisión si persiste el problema.

## Regresión

`python -X faulthandler -m unittest -v test_main_window test_external_ui test_external_backup`
prueba exclusión, cierre, reintentos, perfil, proceso, cuenta y sustitución
de carpeta durante el respaldo. La prueba de carrera de SQLite cambia otro
ajuste del perfil antes de confirmar y comprueba que se conserva.
Ejecutar la suite en pantalla aislada con
`python -X faulthandler -m unittest discover -v`.

Quedan pendientes Windows y Legion Go físicos, hardware USB y procesos reales.
La sincronización manual, las restauraciones y el modo de prueba avanzado
no forman parte de la medición. La interfaz todavía realiza comprobaciones
de estado y la confirmación breve de metadatos. No se simularon fallos
de alimentación ni se usaron cuentas reales.

# Intenciones de cierre por juego

En c81ce2b, Tk 8.6 y SQLite temporal, test_edit_during_observation_lock cambió save por replacement tras observar apertura y cierre con BEGIN EXCLUSIVE. test_observation_logout_other_game dejó cero ZIP en B (se esperaba uno) al salir de A antes de la siguiente muestra.

Invariantes antes de modificar el monitor:

* El nombre localiza una fila, nunca autoriza por sí solo. Congelar instalación, cuenta de la sesión, vínculo, rutas, configuración y versión observadas. No conservar referencias al diccionario mutable.
* Espera en memoria durante contención. Un cierre normal vuelve a intentar y pide permiso explícito si no puede guardar. Un cierre forzado antes de liberar SQLite puede perder el aviso.
* En una transacción sin espera, comparar la fila y el dueño. Solo la coincidencia habilita el respaldo. Conservar por separado el conflicto, incluso al reiniciar. Resolver desde Configurar juego, nunca reasignar.
* Una intención bloquea únicamente su juego. Las barreras de proceso abierto y transferencia se mantienen. Consumir el pendiente con el commit del respaldo, no al iniciar la compresión.

## Revisión 3D1-R

La tabla local observations se crea al abrir perfiles, después de la aceptación. Guarda la clave de instalación y el nombre del juego ya presentes en games, dos huellas de contexto y el estado. No incluye rutas en claro, credenciales ni datos de partidas. El alias visual del dispositivo puede regenerarse en perfiles antiguos y no es la identidad. Las marcas de transferencia no identifican el juego. El comprobante de publicación del ZIP sigue siendo independiente.

* WAITING permanece en memoria mientras SQLite no admite la transacción. Se vuelve a intentar en la muestra siguiente y al salir. La salida voluntaria con pérdida del aviso requiere confirmación.
* READY y pending_backup se escriben juntos con BEGIN IMMEDIATE sin esperar un bloqueo. El cierre estable y las protecciones del respaldo siguen siendo necesarios. Si se confirma primero un ZIP anterior, la intención se actualiza al nuevo padre hasta confirmar el progreso actual.
* REVIEW queda en SQLite sin modificar el juego sustituido. Al volver al contexto original, seleccionar el juego y abrir Configurar juego para confirmar la reanudación. Si se sustituyó el perfil, reabrir la aplicación para cargar la configuración durable. Solo la cuenta original puede descartar explícitamente el aviso desvinculado, sin tocar el perfil nuevo. No se descartan comprobantes ni pendientes durables de otro perfil.

Reproducción con perfiles temporales, Tk y gestor de ventanas en Xvfb:

    python -X faulthandler -m unittest -v test_observations test_main_window test_languages test_external_ui
    python -X faulthandler -m unittest discover -v

Se simulan el proceso de juego, el cambio de sesión y la transferencia Drive. SQLite, archivos, ZIP y controles Tk son reales. El cierre bajo bloqueo comprueba la llamada a destroy mediante un doble y vuelve a abrir la base. test_backup_restart verifica por separado la recuperación del comprobante entre procesos. No se evaluaron Windows, Legion Go ni una cuenta real.

Resultado Linux/Xvfb con datos ficticios: 29/29 focalizadas a 1280×800 y 335/335 en la suite a 1024×576 (228,739 s). El pulso programado a 50 ms con 13 observaciones bajo bloqueo llegó en 50 ms en ambos tamaños. Una primera corrida detectó que se omitía el aviso de juego abierto al pedir restauración. Se restableció la comprobación del proceso antes de informar del pendiente y se repitió la suite. Siguen siete avisos Tcl de callbacks diferidos al destruir ventanas en la suite, sin fallos de pruebas.

## Corrección 1 de aislamiento

Reproducido sobre 87cb5cd con SQLite temporal y Tk. Para repetir, ejecutar los siguientes casos con los tests de la corrección y, por separado, con los mismos tests sobre la base.

* test_main_window.MainWindow.test_parallel_editor. Una segunda conexión registra READY mientras está abierto el editor. La base mostró «Configuración guardada». Ahora Ver rutas conserva el destino anterior y SQLite conserva también la fila agregada por la otra instancia. El formulario debe volver a abrirse con datos actuales si el perfil cambió.
* test_library_restore.LibraryRestore.test_cached_manual_tk. Insertar REVIEW al confirmar una versión local de NFS con Drive simulado. La base mostró «Aplicados: 1». Ahora se detiene antes de crear Previa, mantiene los bytes y la fila, y al reintentar se deshabilita la selección mientras siga la observación. test_review_blocks_commit_and_link comprueba también el rechazo dentro de las dos transacciones.
* test_observations.Observations.test_orphan. Al quitar la fila antes de persistir y reabrir SQLite, la base lanzaba PermissionError incluso con el propietario original. Ahora Configuración permite descartar un aviso sin juego con confirmación negativa predeterminada. Se comprueban otra vez propietario, evidencia, ausencia de perfil y de recibo. Si hay varios avisos, se muestra uno por vez. Una fila que reaparece o una evidencia que cambia cancela el descarte. La prueba test_orphan_settings cubre cancelar y confirmar.

La comparación del perfil admite la representación persistida exacta y los valores predeterminados del editor para perfiles antiguos. El guardado de una edición afecta solo esa fila. La validación del sistema de archivos y la confirmación SQLite siguen siendo operaciones separadas. Si falla la persistencia tras sustituir una partida en Biblioteca, se conserva la copia previa y se mantiene el bloqueo de la interfaz hasta reiniciar.

Linux/Xvfb con fixtures. 341/341 a 1024×576 en 262,812 s y 37/37 focalizadas a 1280×800 en 29,146 s. Pulso de 50 ms con 13 observaciones en ambos tamaños. Seis avisos Tcl de callbacks diferidos en la suite. Pendientes Windows físico y Drive real.

## Corrección 2 · publicación de la restauración

Sobre 3b68bf5, las inyecciones de test_library_restore en el primer rename manual y en unlink admitieron la observación. En el rename de publicación, la comprobación falló después de mover la partida. test_other_observed rechazó B al marcar A. test_new_progress_after_crash permitió editar el destino con recibo pendiente en las tres fases.

La interfaz usa el registro de recuperación existente como reserva visible entre procesos. Una vez publicado el registro y antes de mover el primer destino, se compara el perfil bajo BEGIN IMMEDIATE sin espera. Si otro escritor ya está dentro, la restauración se detiene sin mover la partida. En el orden opuesto, mark_observed comprueba el registro bajo el mismo bloqueo y aplaza la intención. El bloqueo SQLite no cubre la copia, la verificación del contenido ni la espera de Tk. La ruta local confirma el perfil antes de retirar el registro. Biblioteca lo conserva hasta que su callback confirma el lote para ese juego. Si falla la confirmación, quedan el registro y la partida anterior para revisión explícita. Una caída tras confirmar SQLite y antes de retirar el registro también requiere revisión.

La excepción de concurrencia entre juegos admite exclusivamente agregar pending_backup verdadero a otra fila, conservando orden y demás campos. Un recibo protege el juego y la clave de caché, sin impedir reconciliar el propio respaldo. Las pruebas de corrupción externa escriben directamente en la base temporal porque la API ya protege las filas con recibos. Se completó el campo kind de la ubicación ficticia del test de observaciones.

Casos reproducibles con SQLite temporal y archivos reales de prueba:

* test_library_restore.LibraryRestore.test_interlock_manual, test_interlock_stage y test_interlock_unlink interponen otra conexión justo en las operaciones de sistema de archivos.
* test_selection_in_tk registra A al confirmar B. test_callback_path_race y test_callback_account_race mantienen los bloqueos por cambios de ruta y cuenta.
* test_cached_manual_tk fuerza el fallo de persistencia sin observación, reabre el perfil y conserva los cambios posteriores junto con la carpeta anterior. test_locations.Locations.test_failed_commit_preserves_set verifica la recuperación explícita de dos ubicaciones.
* test_backup_restart.Restart.test_new_progress_after_crash comprueba que el recibo sin observación impide mover el perfil o reutilizar la caché y permite otro juego y los tres niveles de progreso.

Límites: las garantías de coordinación requieren instancias que usen este protocolo. El sistema de archivos y SQLite no comparten una transacción atómica. No se probó corte eléctrico, Windows físico ni Google real.

Resultado final en Linux/Xvfb: 346/346 a 1024×576 (258,747 s) y 147/147 a 1280×800 (94,859 s). Con 13 observaciones, el pulso de 50 ms llegó a los 62 y 50 ms respectivamente. Siete avisos de callbacks Tcl en la suite completa.
