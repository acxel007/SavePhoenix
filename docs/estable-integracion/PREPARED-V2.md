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

## Continuación experimental aislada

Sólo el coordinador de confianza puede invocar `continuation.resume(db, name, reviewed, guard=..., confirm=...)`. Debe presentar el plan exacto de `prepared.plan`, con perfil, versión, destinos y estado de cada ubicación. El consentimiento vence a los 120 segundos desde la emisión del plan para iniciar la continuación. Sin confirmación se rechaza. Ambas funciones deben devolver exactamente `True`. La guardia comprueba sesión, exclusión del coordinador y juego cerrado. El coordinador debe mantener esas condiciones durante toda la operación.

La exclusión compartida con archivo y cierre usa el inode del aviso en Linux y el nombre de operación en la sesión Windows. Se verifica el plan a ambos lados de las consultas al coordinador y de cada transición. Se publica el aviso temporal, se desplaza únicamente cada original pendiente a su previa y se instala sólo su etapa verificada. Los pasos ya demostrados se omiten. El registro confirma mediante CAS sólo tras verificar la instalación completa. Se devuelve el identificador tras releer COMMITTED. No se retira el aviso ni se reanuda la automatización.

Ante `UnverifiedRestore` se conserva lo existente, incluso si SQLite confirmó pero se perdió la respuesta. Nunca repetir a ciegas. Consultar primero la fase durable. COMMITTED requiere revisión por separado. PREPARED exige nueva inspección y consentimiento. Cualquier contradicción queda para rescate.

Linux usa renameat2 sin reemplazo y fsync del directorio hermano, repetido antes del CAS para cubrir interrupciones. Windows usa MoveFileExW con WRITE_THROUGH sin reemplazo, pendiente de prueba física. Se presuponen etapas y aviso ya persistidos. No se garantiza resistencia a cortes eléctricos, procesos externos que ignoren la exclusión o cambios en el intervalo entre comprobación y syscall. No hay transacción única de disco y SQLite. Las comprobaciones releen contenidos completos y pueden ser costosas.
