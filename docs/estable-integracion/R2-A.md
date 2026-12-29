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
