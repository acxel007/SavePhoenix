# R2-A experimental · Respaldo local secuencial

`recovery_protocol.local_backup.backup(db, name, expected=..., guard=...)`
recibe la vista de `ProfileDB.restore_context(name)` revisada y una guardia
que devuelve exactamente True con juego cerrado y sesión vigente. El llamador
debe serializar el uso de la aplicación y volver a consultar SQLite al salir.
El módulo añade exclusión cooperativa por dispositivo y nombre. Usa caché ya
existente, perfil con game_key y sin trabajo automático o recuperación pendiente.
Un dictamen de padre nunca levanta el veto.

| Último punto durable | Acción ante corte |
|---|---|
| Antes de reservar | Volver a revisar. Aún no se creó un temporal. |
| reserved en meta local-backup/v1 | Conservar incluso temporales parciales. Parar para revisión independiente. |
| prepared con huella del PG completo | Solo admitir ese temporal o ese ZIP final, nunca ambos. Comprobar contexto, historial y bytes de nuevo. |
| Rename exclusivo y sincronización del directorio | Reintentar la confirmación de ese ZIP, aunque haya progreso posterior. |
| UPDATE del perfil y DELETE exacto de la intención en un commit | Releer perfil e historial. Sin cambios se devuelve unchanged. Un avance requiere otra petición. |

La clave incluye huellas de dispositivo/perfil, caché y raíces. El valor vincula
operación, identidad física, dueño, base y perfil anterior, historial, padre y
contenido. La versión deriva de fecha UTC e ID aleatorio. La base nueva sale del
PG íntegro. Se conserva pending_upload para cuenta o espejo. El resultado
reconciled solo confirma la versión identificada. No afirma que la activa siga
igual. Un error tras intentar commit exige inspección desde conexión nueva.

Se rechazan ramas, grafos incompletos y padre normal distinto de la cabeza.
Para datos manuales se sigue la cabeza única aunque se haya restaurado una
versión anterior. No se elige por fecha. Se conserva la colección vecina.
Un cambio SQL durante la última inspección puede exigir una nueva revisión.
No se hacen hashes de archivos ni callbacks bajo BEGIN IMMEDIATE.

## Límites antes de integrar

La reserva incompleta, daño o identidad dudosa exigen conservar evidencia y
revisar fuera de este módulo. No hay aquí acción para descartar o recuperar
parciales. Antes de activar se debe conectar el veto de intención a edición,
restauración, transferencias y monitor. Esos flujos siguen sin conocer R2-A.
No se ejecutan colas externas ni se procesa el cierre automático.

Se verifica el historial completo varias veces. No se ha optimizado la latencia.
SQLite y el volumen no comparten transacción. Se presupone almacén confiable,
sin falsificación coordinada de pruebas ni escritores externos arbitrarios.
Linux usa fsync y renameat2 sin reemplazo. En Windows se delega a MoveFileExW
con escritura directa. Faltan pruebas físicas de Windows y cortes eléctricos.

## C1 · Reservas y comprobación final

Cada reserva conserva, por ubicación y caché, la secuencia de huellas de
nombres canónicos y de identidades físicas de sus prefijos. Se contrasta con
los extremos y ancestros de las ubicaciones, caché, espejo y destino externo
configurados antes de leer el historial o las partidas. Sigue vigente aunque
se quite el perfil. Una reserva experimental anterior sin estas pruebas o con
sello inválido obliga a revisar, incluso si se desconoce el alcance del cruce.
No se navega a rutas guardadas en la reserva.

Cada ubicación explícita debe estar presente al iniciar y durante la preparación.
Un PG ya publicado se confirma por su evidencia aunque haya cambiado o falte
el archivo de progreso posterior. Se comprueban las identidades y ausencias
de avisos, previas, marcadores y etapas retiradas antes de publicar y en ambos
extremos del CAS. Dentro del bloqueo se consultan metadatos de nombres conocidos,
sin enumerar directorios ni leer el contenido de las partidas.

La exclusión es cooperativa. Las huellas no permiten localizar descendientes
trasladados de forma independiente fuera del árbol ni observar un cambio externo
después del último control. No hay atomicidad entre el volumen y SQLite.

## C2 · Archivo directo después de PREPARED

Hasta confirmar PREPARED se exige la hoja original de cada archivo obligatorio.
Desde esa confirmación, tanto el temporal como el PG publicado deben coincidir
con la misma prueba durable. Se admite que el juego haya sustituido o retirado
una hoja directa entre intentos. Se fijan sus ancestros, se rechazan enlaces,
tipos inesperados y cambios durante la inspección. Se consultan metadatos de
la hoja sin leer su progreso. Las carpetas configuradas mantienen su identidad.
La siguiente copia nueva vuelve a exigir todos los archivos obligatorios.
