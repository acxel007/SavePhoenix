# Piloto privado · Revisión local de métricas / Offline metrics review

## Español

El mantenedor puede ejecutar [la herramienta](../../tools/feedback_summary.py) desde la raíz del repositorio con Python 3.12 y su biblioteca estándar. Se distribuye aparte del portable. Los nombres de ejemplo son ficticios.

1. Aceptá solo un JSON final de métricas por sesión, revisado y compartido voluntariamente por el participante. Las exportaciones son acumulativas hasta el borrado. Si hay dudas sobre el origen o solapamientos, revisá cada resumen por separado y no los combines hasta aclararlo. No solicites ZIP de diagnóstico, secretos, cuentas, rutas ni partidas.
2. Usá copias locales en una carpeta privada estable, fuera de sincronizadores y unidades de red. Evitá comodines. Los argumentos pueden quedar en el historial del terminal. Usá nombres neutros.
3. Ejecutá primero cada archivo por separado. Para sesiones ya revisadas e independientes, podés combinar archivos explícitos.

```sh
python -I tools/feedback_summary.py a.json
python -I tools/feedback_summary.py a.json b.json c.json
```

Se aceptan únicamente los resúmenes de [Session.preview](../../metricas.py) de Preparacion 01 y 02 en UTF-8, hasta 64 KiB, 90 filas distintas y 1000 intentos por archivo. El programa solo imprime resultados en la terminal. No recorre carpetas ni envía datos. No puede reconocer todos los montajes remotos ni controlar cambios concurrentes en la carpeta.

- Código 0 indica que se calcularon los totales. Cada tasa divide el resultado por todos los intentos de esa operación y versión, incluidas las cancelaciones. Las cinco columnas finales son conteos por banda en segundos. Los cortes 1, 5, 30 y 120 pertenecen a la banda que empieza allí. No permiten estimar una duración exacta ni contar personas.
- Código 2 indica entrada rechazada. Código 3 señala resúmenes idénticos, incluso si cambia el orden. Ambos detienen el lote sin totales. Dos sesiones distintas pueden coincidir. Sin identificadores tampoco se detectan todos los solapamientos parciales.
- Los datos ausentes y la participación rechazada no cuentan como éxitos. Los conteos voluntarios no representan a todos los participantes.

**Decisión del piloto.** P1 ante pérdida de progreso o exposición de datos, detener el piloto y proteger las copias. P2 ante un bloqueo, pausar el flujo afectado y reproducirlo con datos ficticios. P3 ante una dificultad de uso, registrar el paso y probar una mejora. Confirmá el impacto antes de clasificarlo. Una cancelación o una banda lenta por sí solas no demuestran un fallo.

## English

Run the [maintainer tool](../../tools/feedback_summary.py) from the repository root with Python 3.12 and its standard library. It stays outside the portable. The example names are fictional.

1. Accept one final metrics JSON per session, voluntarily reviewed and shared. Exports accumulate until cleared. Review uncertain or overlapping exports separately before combining. Never request diagnostic ZIPs, secrets, accounts, paths or saves.
2. Use stable private local copies outside sync folders and network mounts. Avoid wildcards. Use neutral names because shell history may retain arguments.
3. Check each file separately first. Combine explicitly named files only after confirming independent sessions.

```sh
python -I tools/feedback_summary.py --en a.json
python -I tools/feedback_summary.py --en a.json b.json c.json
```

Only UTF-8 [Session.preview](../../metricas.py) exports from Preparacion 01 and 02 are supported, up to 64 KiB, 90 distinct rows and 1000 attempts per file. The tool prints to the terminal only, with no directory scans or transmission. It cannot detect every remote mount or prevent concurrent folder changes.

- Exit 0 indicates calculated totals. Rates divide each outcome by all attempts for that operation and version, including cancellations. The last five columns count attempts by duration band in seconds. Boundaries 1, 5, 30 and 120 belong to the band starting there. Exact times and unique people cannot be inferred.
- Exit 2 rejects input. Exit 3 flags identical summaries even in a different order. Both stop the batch without totals. Independent sessions can match. Without identifiers, partial overlap may go undetected.
- Missing data and opting out never imply success. Voluntary counts cannot represent every participant.

**Pilot decisions.** P1 for progress loss or privacy exposure, stop the pilot and preserve backups. P2 for a blocker, pause that workflow and reproduce with fictional data. P3 for usability friction, record the step and test an improvement. Confirm impact before assigning priority. A cancellation or a slow band alone cannot establish a defect.
