# Revisión experimental de PREPARED

`recovery_protocol.prepared.plan(db, name)` exige el ProfileDB confiable y el nombre local vigente. Devuelve una descripción inmutable para revisión humana. No autoriza continuar, revertir, limpiar ni asignar linaje. Incluso con todas las ubicaciones instaladas, la operación sigue pendiente. Ante `ReviewRequired`, conservar todo y ofrecer rescate independiente.

El aviso temporal y el definitivo son excluyentes. Se comprueban su contenido exacto y su identidad frente a la fila. Los nombres salen de las raíces configuradas y del identificador validado. El temporal sólo admite ubicaciones iniciales.

| Estado | Activa | Previa | Preparada |
|---|---|---|---|
| origin | original | ausente | exacta |
| prior-null | ausente | ausente | exacta |
| displaced | ausente | original | exacta |
| installed | instalada | original si existía | ausente |

En orden de registro se admite un prefijo instalado, a lo sumo una desplazada y el resto inicial. Se comprueban identidades y contenidos, incluido el conjunto instalado o preparado frente al PG. Un avance de juego también exige revisión.

Las lecturas SQLite son cortas. Se vuelven a contrastar contexto, avisos, cambios de base e identidades y metadatos de archivos tras verificar contenidos. No existe instantánea atómica entre disco y SQLite. El llamador futuro deberá volver a revisar bajo exclusión cooperante y pedir consentimiento explícito. Se presupone una base de confianza. Los sellos no autentican una falsificación integral. No hay integración con la aplicación.
