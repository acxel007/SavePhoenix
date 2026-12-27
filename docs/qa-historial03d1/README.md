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

En las capturas manuales aún no ocurrió el primer muestreo periódico.
El trabajador comprueba el proceso por separado. La X durante la tarea pide
esperar, sin interrumpir una escritura. Sin ejecutable se conserva la
confirmación de cierre antes de iniciar. Un fallo al registrar la copia
puede dejar el ZIP verificado en disco. El reintento en la misma sesión
puede reutilizarlo si sigue intacto y el contexto coincide.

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
