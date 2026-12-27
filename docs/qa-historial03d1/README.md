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
