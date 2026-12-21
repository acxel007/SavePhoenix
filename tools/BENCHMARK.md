# SavePhoenix · Medición del monitor en Linux

Base de Internacional 01 `546929705d4e50059d293ba9ca8084534acc1974`. Prueba de laboratorio con Tk, SQLite y ZIP reales, sin ejecutar un juego ni usar cuentas. El objetivo es comprobar cuándo se trabaja y cuánto consume el proceso Python en este escenario. Quedan fuera el lanzador de Windows, la enumeración Win32, el cliente OAuth real, el coste del juego y el consumo de batería de la Legion Go.

## Repetir

En Linux con /proc, Python 3.12 y Tk, desde la raíz del repositorio, en un escritorio de prueba con gestor de ventanas y sin interactuar con la ventana durante la medición:

```sh
python tools/bench_monitor.py --repeat 2 > resultados.jsonl
```

Para repetir en una pantalla virtual de 1024×576, si ya se dispone de Xvfb y xfwm4, usá un número de pantalla libre. Este ejemplo deja el registro del escritorio fuera del JSON.

```sh
dbus-run-session -- bash -c '
  export DISPLAY=:89
  Xvfb "$DISPLAY" -screen 0 1024x576x24 -nolisten tcp &
  x=$!
  trap "kill $x" EXIT
  sleep 0.5
  xfwm4 --compositor=off >/dev/null 2>&1 &
  sleep 1
  python tools/bench_monitor.py --repeat 2 > resultados.jsonl
'
```

Cada línea corresponde a un proceso nuevo y un directorio temporal aislado. Se requieren los archivos del repositorio, incluido el doble de Drive de `test_drive_folders.py`. El ensayo no forma parte del portable. Si falla una comprobación, revisá la excepción y descartá la serie incompleta.

## Método

- Se abre `Partidas.main()` con el bucle Tk real. Se mide desde la llamada hasta el primer `after_idle` de la ventana. No incluye iniciar Python, preparar los perfiles ni importar los módulos de instrumentación. El primer dibujo puede continuar durante el reposo visible.
- Cada proceso pasa 7 s visible y 7 s minimizado. Con cero perfiles termina ahí porque no hay ejecutable que vigilar. Con 1 o 10 perfiles observados se simula un solo juego activo durante 7 s, luego una imagen de proceso inaccesible durante 7 s y finalmente ausencia confirmada durante 12 s. El resto de los juegos permanece cerrado. Tk debe indicar `iconic` en las fases minimizadas.
- Cada juego tiene una ruta ficticia distinta y un archivo de 64 KiB. Al comenzar la fase activa se cambia el primero de A a B. Ese paso de la prueba cuenta en su CPU. El primer perfil tiene destino Drive en memoria, los demás son locales. Se usa la comparación real de rutas de `vigilancia._match` con observaciones sintéticas. El reloj, el sondeo, la espera de cierre y las comprobaciones de seguridad conservan los intervalos de producción.
- `cpu` mide segundos de CPU de todos los hilos del proceso mediante `process_time`. `wall` es tiempo transcurrido monotónico. CPU % equivale a 100 × suma CPU / suma de tiempo transcurrido para una fase, con un núcleo como referencia. El padre lee la RSS del hijo cada 50 ms desde `/proc/<pid>/statm`. Se informa la mediana y el p95 por rango más próximo en MiB. La RSS incluye páginas compartidas y los módulos de prueba. El arranque tiene pocas muestras y su p95 es orientativo.
- `poll` cuenta actualizaciones de Watcher. `snapshot` cuenta peticiones de enumeración, incluidas las guardas adicionales. `gaps` mide intervalos entre sondeos y `quiet` mide desde la primera ausencia confirmada hasta el comienzo de la escritura. Las claves de eventos ausentes equivalen a cero.
- Se cuentan llamadas de respaldo, escritura, apertura de ZIP, intercambio, copia por `copy_missing`, conexión y GET/POST del doble. Se bloquean y cuentan los intentos de conexión y resolución DNS de Python. El ensayo falla si antes de la fase de cierre hay alguna de esas operaciones. La app puede registrar en SQLite que un respaldo queda pendiente. No hay una unidad externa ni un espejo configurados en este escenario.
- Al terminar se exige una sola escritura tras al menos 7 s de ausencia confirmada, un solo ZIP local íntegro con el contenido B, el mismo ZIP en Drive simulado y el perfil sin subida pendiente. La lectura de verificación del ensayo ocurre fuera de las medidas.

## Resultados de referencia

[Seis registros sin rutas ni identificadores](monitor-linux.jsonl). Debian 13 x86-64, Python 3.12.14, Tcl/Tk 9, Xvfb y xfwm4 a 1024×576. Dos series consecutivas de 0, 1 y 10 perfiles en procesos separados. Tiempo medido total de 189.6 s. El entorno tenía una cuota de CPU equivalente a dos núcleos. El muestreador y el escritorio quedan fuera de la CPU del hijo.

Tiempos medios por fase. Cada par de RSS muestra la primera y la segunda ejecución. La última columna indica sondeos / solicitudes de enumeración por ejecución. La ventana visible incluye el final del dibujo inicial y el intervalo minimizado incluye la transición.

| Perfiles | Fase | Pared (s) | CPU (ms) | CPU (%) | RSS mediana (MiB) | RSS p95 (MiB) | Sondeos / solicitudes |
|---:|:---|---:|---:|---:|---:|---:|---:|
| 0 | Arranque | 0.190 | 76.22 | 40.176 | 31.8 / 31.9 | 32.2 / 32.9 | 0 / 0 |
| 0 | Reposo visible | 7.015 | 29.81 | 0.425 | 33.4 / 33.4 | 33.4 / 33.4 | 2 / 0 |
| 0 | Minimizada | 7.014 | 22.94 | 0.327 | 33.4 / 33.4 | 33.4 / 33.4 | 2 / 0 |
| 1 | Arranque | 0.265 | 87.51 | 32.972 | 31.9 / 32.0 | 32.8 / 32.8 | 0 / 1 |
| 1 | Reposo visible | 7.010 | 25.20 | 0.360 | 33.2 / 33.1 | 33.2 / 33.1 | 2 / 2 |
| 1 | Minimizada | 7.016 | 19.60 | 0.279 | 33.2 / 33.1 | 33.2 / 33.1 | 2 / 2 |
| 1 | Activo | 7.008 | 50.50 | 0.721 | 33.2 / 33.1 | 33.2 / 33.1 | 2 / 2 |
| 1 | Incierto | 7.003 | 17.87 | 0.255 | 33.2 / 33.1 | 33.2 / 33.1 | 2 / 2 |
| 1 | Cierre y sincronización | 12.010 | 46.54 | 0.388 | 33.2 / 33.1 | 33.8 / 33.7 | 4 / 21 |
| 10 | Arranque | 0.230 | 100.25 | 43.637 | 32.0 / 31.9 | 32.7 / 32.7 | 0 / 1 |
| 10 | Reposo visible | 7.014 | 26.94 | 0.384 | 33.2 / 33.1 | 33.2 / 33.1 | 2 / 2 |
| 10 | Minimizada | 7.015 | 25.84 | 0.368 | 33.2 / 33.1 | 33.2 / 33.1 | 2 / 2 |
| 10 | Activo | 7.008 | 19.96 | 0.285 | 33.2 / 33.1 | 33.2 / 33.1 | 2 / 2 |
| 10 | Incierto | 7.014 | 19.19 | 0.274 | 33.2 / 33.1 | 33.2 / 33.1 | 2 / 2 |
| 10 | Cierre y sincronización | 12.013 | 49.39 | 0.411 | 33.2 / 33.1 | 33.9 / 33.8 | 4 / 21 |

Con un perfil activo, la CPU fue del 0,444 % y el 0,996 % de un núcleo en las dos repeticiones. Con diez perfiles y un juego activo fue del 0,288 % y el 0,281 %. La variación y la duración de la muestra impiden concluir que añadir perfiles reduzca el consumo.

Los 50 intervalos entre sondeos tuvieron una mediana de 3.511 s (mínimo 3.501, máximo 3.534). El primer sondeo se programa a los 500 ms y los siguientes 3500 ms después de terminar el anterior. Pasar de uno a diez perfiles mantuvo una consulta agrupada por sondeo durante el juego.

En los cuatro recorridos con juego, durante actividad e incertidumbre hubo **cero** operaciones de ZIP, respaldo, copia, intercambio, conexión y Drive. Tras el cierre, la escritura comenzó entre 7.019 y 7.035 s desde la primera ausencia observada. El intervalo desde que el juego se cierra en la práctica también depende de cuándo llegue el siguiente sondeo.

Cada fase de cierre incluyó cuatro sondeos y 17 consultas adicionales de seguridad. Se registraron diez aperturas de ZIP, **una sola versión escrita**, un intercambio, una conexión simulada y tres GET y un POST de Drive en memoria. No hubo conexiones de red reales. No se observó un cuello de botella que justifique cambiar los intervalos o reducir las guardas en este ensayo.

Estas muestras cortas con un historial inicialmente vacío y un archivo muy compresible no miden historiales grandes, sesiones largas ni picos instantáneos. Para validar el coste real, repetí las fases con el portable en Windows y un juego descartable, registrando CPU, memoria y enumeraciones Win32. Medí por separado el tiempo de cierre con una biblioteca extensa y unidades físicas antes de decidir si conviene optimizarlo.
