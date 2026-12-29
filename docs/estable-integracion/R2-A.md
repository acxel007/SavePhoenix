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

## R2-B experimental · Cancelación de una reserva vacía

`empty_backup.review(db, nombre)` solo consulta. Comprueba el contexto, el
grafo local y el padre íntegros. Deriva el temporal y el PG final de la
operación y fecha en la caché verificada. Ambos deben faltar. Cualquier resto,
enlace, PREPARED o duda requiere revisión separada. No hay limpieza. La partida
puede haber avanzado mientras tanto. Se comprueban tipos e identidades sin
leer su contenido y se admite la ausencia de una hoja directa con padre intacto.

`empty_backup.cancel(db, vista, guard=..., confirm=...)` vuelve a inspeccionar
bajo la misma exclusión por perfil de R2-A. Requiere sesión vigente, juego
cerrado y confirmación explícita sobre esa vista (por defecto No). El CAS
inserta en meta el recibo sellado `local-backup-empty/v1/<operación>` y retira
solo la reserva exacta. No mueve archivos ni cambia el perfil. Puede escribir
el archivo de coordinación. Tras un corte antes del commit hay que revisar
otra vez. Tras una respuesta incierta, `recorded(db, vista)` contrasta el
recibo con la vista conservada. Una excepción exige revisión, nunca repetir
la retirada a ciegas.

R2-A comprueba los nombres retirados y rechaza reutilizar el ID. Si reaparece
algún archivo se conserva y se bloquea ese ámbito. Un recibo dañado que impide
determinar el ámbito requiere revisión conservadora. La caché asociada debe
seguir siendo identificable. No se admite reubicarla por esta vía. Se confía
en la base local y en escritores cooperantes. Un sello no demuestra ausencia
de falsificación coordinada. El recibo no certifica el padre de una futura copia
ni levanta vetos. Toda copia nueva empieza con una revisión completa.

## R2-C experimental · Conservar un residuo sin abrirlo

Solo para una reserva RESERVED con el temporal exacto presente y el PG final
ausente. `empty_backup.review_partial(db, nombre)` ofrece una vista distinta
de la de cancelación vacía. El coordinador deberá presentar ruta y advertencia
«Residuo no verificado. No es un respaldo.» y pedir confirmación expresa.
`empty_backup.retain(db, vista, guard=..., confirm=...)` comparte la exclusión,
la revisión nueva y el CAS de R2-B. La operación no acepta PREPARED, siquiera
si el archivo parece incompleto. No interpreta el objeto ni certifica su origen.
La reserva se retira junto con la inserción de un recibo de formato
`retained-partial-v1` en el mismo espacio de claves por operación de R2-B.
Ante respuesta incierta se puede consultar `recorded` con la vista original.

El temporal queda en su sitio. Se exige identidad física, archivo regular,
un solo enlace, modo, tamaño y tiempos de modificación y cambio estables.
La prueba compara metadatos sin leer los bytes. Si el objeto desaparece,
incluso por decisión del usuario, se exige revisión. No se recomienda borrarlo
ni se autoriza sustituirlo. Una reaparición con identidad o metadatos distintos
tampoco resuelve el bloqueo. El ID y el nombre del PG final quedan reservados.

R2-A comprueba los recibos antes de una copia nueva y excluye identidades
retenidas de las fuentes y del inventario PG, también en otro perfil. No se
incorpora material a Drive o exportaciones. Esos flujos siguen sin integrar y
deberán respetar la misma exclusión antes de activarse. No hay detección de
copias externas con otra identidad, alteraciones que dejen idéntica evidencia
observable ni garantías frente a escritores que no respeten la exclusión.
La semántica de tiempos e identidad depende del sistema de archivos. Falta
validación física en Windows.

## C1 · Exclusión concurrente de residuos

Se adquiere primero la exclusión del perfil y después la común de la base
física, siempre sin esperar. La retención toma la segunda únicamente para la
revisión fresca y la confirmación durable, después de la decisión humana.
R2-A la mantiene durante la lectura, la preparación y la publicación. Un
segundo escritor ocupado debe reintentar con una revisión nueva. Una reserva
pendiente por sí sola no ocupa la exclusión común. Esto serializa también
copias disjuntas mientras hay trabajo en curso.

Cada fase vuelve a validar los recibos y contrasta las exclusiones con las
identidades de origen. La copia usa los archivos inventariados, comprueba sus
metadatos y conserva en PREPARED los identificadores físicos resumidos de las
fuentes para volver a contrastarlos tras un reinicio. Un PREPARED anterior
sin esa prueba y con residuos retenidos requiere revisión. No se intenta
reconstruir su procedencia a partir del progreso actual.

R2-A libera la exclusión común antes del último CAS de perfil. Si otro recibo
se confirma en esa ventana, el cambio de versión de la conexión observadora
impide confirmar con la revisión anterior. Se preservan ZIP e intención.
No se garantiza atomicidad frente a movimientos externos tras el último
control físico. El bloqueo se probó con procesos Linux. Windows físico sigue
pendiente.
