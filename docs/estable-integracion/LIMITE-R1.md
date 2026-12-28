# R1 · Candidato rechazado para integración

Motor probado en 3603fd49612ec85c9c003bd3a7550bda90d9795a. Desde la raíz, con pantalla Tk y los requisitos de desarrollo ya disponibles, ejecutar

```sh
python -B docs/estable-integracion/repro_r1_ui.py
python -B -m unittest test_restore_commit
```

El primer programa es un control negativo de esa revisión. Sus aserciones reproducen defectos. Usa un hijo que termina con os._exit(42), archivos y SQLite temporales, la ventana Tk real y el botón de recuperación. Sustituye las respuestas del diálogo y comprueba primero la cancelación con No predeterminado. El segundo programa contrasta el recorrido del motor. No certifica la decisión de la ventana.

| Ubicaciones | Interrupción y cambio | Activa al aceptar | Padre del respaldo siguiente |
|---|---|---|---|
| 1 y 2 | Antes del commit | first | latest |
| 1 y 2 | Antes del commit y avance externo | advanced | latest |
| 1 | Sin campos de versión ni evidencia de preparación | advanced | latest |
| 2 | Sin campos de versión ni evidencia de preparación | unrecorded | latest |
| 2 | Commit confirmado, avance, marcador sin campos y trasladado al alias | unrecorded | first |

Los ZIP originales sobrevivieron. En los dos últimos casos la recuperación desplazó el progreso externo. El caso de evidencia perdida simula la ausencia de la fila de preparación en SQLite. El alias conserva el mismo inode.

## Límite de la corrección local

El diálogo fuerza keep_active y retira el aviso aunque el perfil siga apuntando a la versión anterior. Quitar ese indicador vuelve a permitir que una ubicación avanzada sea desplazada. Una huella de la versión objetivo no prueba que una mezcla de avances externos proceda de ella. El marcador tampoco conserva qué pasos de una recuperación parcial ya se completaron. Cuando falta la previa de una ubicación, su ruta activa puede haber sido modificada antes del intercambio o después de revertirlo.

El nombre de archivo y la forma del registro anterior a R1 también son válidos para el registro experimental despojado de sus dos campos nuevos. Tras perder la fila de evidencia, ni el inode aislado ni comprobar todos los alias demuestra la procedencia. Reproducir automáticamente los registros antiguos en ese estado contradice el rechazo de registros degradados. Esta limitación afecta los registros existentes aunque se cambie el nombre de los futuros.

## Alternativa conservadora para revisión

Usar un único procedimiento de revisión que mantenga bloqueado solo el perfil afectado hasta una decisión comprobable.

1. Reservar para las nuevas operaciones un nombre de marcador y un espacio de nombres de previas exclusivos. Vincular la prueba durable al perfil y al conjunto canónico de ubicaciones, incluyendo todos sus alias. Rechazar duplicados. Los registros antiguos sin procedencia verificable solo permiten inspección y rescate independiente, nunca reproducción ni limpieza directa.
2. Con evidencia válida y coincidencia completa con la versión instalada, ofrecer volver a las previas verificadas. Si SQLite ya confirmó exactamente el destino, ofrecer retirar únicamente el aviso. Mostrar la decisión antes de escribir.
3. En cualquier otro caso conservar todas las activas, previas y desplazadas. Permitir copiar el conjunto a una carpeta nueva de rescate y verificar los archivos sin tocar historial ni nube. Exigir que la persona elija explícitamente una versión íntegra de referencia y revise el destino antes de reinstalarla y confirmar el perfil. Mantener la pausa si cancela o falla la verificación. No asignar un padre al progreso mixto por inferencia.

El tercer paso necesita un flujo de rescate revisable que pueda operar con la recuperación pendiente y demostrar que preservó todas las ubicaciones antes de reemplazar. El exportador actual de versiones no cubre datos activos sin respaldo. No se implementó un segundo protocolo durante esta corrección.
