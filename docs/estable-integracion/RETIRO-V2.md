# Retiro V2 tras confirmación durable · propuesta sin activar

**Decisión.** Mantener el bloqueo y el rescate manual es la alternativa más
simple, pero deja ocupada la próxima reserva. Proponer solo **archivo local
con consentimiento explícito** para [committed](REGISTRO-V2.md) íntegro.
Sin retiro automático. Cada previa se conserva como objeto independiente
en el mismo volumen, fuera del nombre de trabajo reutilizable. Esto no protege
contra pérdida del disco. El aviso también se archiva. Nunca se toca la
partida activa, el ZIP, el historial, la base del juego ni su filiación.

| Frontera | Prueba durable y comportamiento al reiniciar |
|---|---|
| Antes de mover | Exigir dictamen nuevo `review-notice-only`, juego cerrado, fuente y perfil exactos, sin otro aviso, staging ni solapamiento. Mostrar destinos y pedir confirmación (No). En CAS corto insertar un recibo único por operación, conservando intacta la fila committed. Sin recibo confirmado no mover nada. |
| Una previa por vez | Derivar hermana exclusiva `.savephoenix-v2-archive-<operación>-<clave de raíz>` del slot canónico. Verificar identidad, tipo y `classifier.state` contra prior. Renombrar sin reemplazo, sincronizar directorio y verificar de nuevo. Si prior era nulo exigir ambos nombres ausentes. |
| Aviso al final | Con todas las previas archivadas verificadas, conservar el aviso exacto mediante igual rename a hermana exclusiva con rol notice. Verificar identidad física y bytes canónicos contra operación y registro. La fila sigue vetando aunque falte el aviso original. |
| Cierre SQLite | Releer todo el archivo y contexto. En una sola transacción CAS, sellar el recibo como retirado permanente (tombstone) y quitar solo la fila committed exacta. Exigir una fila por cambio o rollback. Si se desconoce el resultado, reabrir y consultar ambas pruebas antes de actuar. |
| Después | Recibo final y ausencia de la fila de esa operación impiden repetirla. No volver a mover ni limpiar. Una nueva operación requiere otro ID y admisión completa. Contradicción, reserva reaparecida o prueba no verificable implican revisión. |

**Un recibo, sin contador de pasos.** Fijar versión, fila completa sellada,
dispositivo/perfil, cuenta, slots y padres físicos, enlace a fuente y contexto
posterior, identidades y huellas por rol, nombres relativos derivados y sello
final. Nunca tomar rutas del aviso. Reservar los archivos también frente a
cambios de configuración futuros. Rechazar reutilización del ID en `prepare`.
Adaptar explícitamente el esquema admitido por [pending](PENDIENTES-V2.md)
y consultar recibos incluso sin fila. Un recibo abierto veta el perfil.

Tras un corte con recibo abierto, revisar nuevamente con consentimiento.
El clasificador normal deja de bastar al mover la primera previa. Para cada
objeto esperado aceptar exclusivamente origen íntegro y destino ausente
(pendiente), o destino íntegro y origen ausente (ya archivado), en el orden
previsto. Verificar solo nombres derivados. Si ambos existen, faltan, cambian
o no se garantiza rename exclusivo y persistencia, detener y ofrecer rescate
explícito de ambos lados. Igual para legado, prepared o evidencia ambigua.
No reconstruir padre ni deshacer avances posteriores. Sin atomicidad FS/SQLite,
serializar por perfil, revalidar antes y después de cada paso, hacer hashes
fuera del lock y contrastar dentro del CAS contexto, filas y pins recientes.

## Enganches futuros sobre 5ece431e

- Antes de cambiar RAM, usar `inspect(expected=…, expected_owner=…, proposed=…, owner=…)`
  en Partidas.py, `edit_game.accept`, `option.update`, `configure_external`,
  `choose_executable`, `finish_login`, `logout`, `choose_cloud_root` y
  `prepare_pending`. Incluir bajas y renombres. Revisar cada perfil vinculado
  antes de cambiar raíz Drive.
- Consultar `blocked(name)` al admitir y antes de publicar en `require_clear`,
  `clear_guard`, `guard_restore`, `save`, `sync`, `play`, `manual_job`,
  `transfer_zip`, `monitor_frame_tick` y `upload_in_background`. Revalidar
  tras confirmaciones y en `finish_import`, `repair.finish`, `restore_selected`
  y sus callbacks, incluida la recepción de subidas. Mantener lectura y rescate.
- En perfil_db.py comparar dentro de la transacción en `save_games`,
  `remember_account`, `save_root`, `complete_drive_link`, `commit_restore`
  y `commit_library_restore`. Ningún guard previo sustituye ese CAS.
  Solo el retiro revisado puede avanzar su propio recibo.

**Aceptación futura.** Cortar antes y después de cada CAS, rename y sincronización
en uno y varios volúmenes. Reabrir, repetir y comparar bytes, IDs, avisos y
perfil B independiente. Inyectar fallo SQL, desconexión, alias, destino ocupado,
cambio de cuenta y progreso posterior. Nunca anunciar éxito parcial, reabrir
una operación retirada ni reactivar tareas por el mero retiro.

## Primer módulo experimental · solo apertura

`recovery_protocol.retirement.install_schema(db)` requiere ProfileDB confiable,
inicializado para el dispositivo, y el registro V2 ya instalado. Solo crea
`retirement_v2`. No reconstruir la base ni inferir autenticidad por el esquema.
El llamador mantiene fijada la base y serializa las operaciones del perfil.

1. `reviewed = plan(db, name)` es de lectura. Mostrar cada entrada de
   `reviewed.objects` (origen, destino, presencia), incluidas las ausencias.
   La previa nula reserva ambos nombres libres. El aviso figura al final.
2. `begin(db, name, reviewed, confirm=confirm, guard=guard)` exige un plan de
   hasta 120 segundos. Solo la decisión explícita `confirm(reviewed) is True`
   autoriza solicitar la apertura. La interfaz futura deberá ofrecer No por
   defecto. El guard de lectura devuelve True solo con juego cerrado y sesión
   vigente. Se consulta antes, tras consentimiento y antes de repetir la prueba
   íntegra. El consentimiento vence a los 120 segundos. No reutilizar callbacks
   para dar consentimiento automático en reintentos.
3. El retorno es el ID del recibo abierto. No hay movimiento, cierre ni permiso
   de reanudación. Ante error volver a inspeccionar. No sustituir recibos.
   Un recibo abierto sin fila coincidente obliga a revisión global. El estado
   retired solo existe en el contrato y en pruebas sintéticas. Impide reutilizar
   la operación sin exigir acceso perpetuo a los archivos históricos.

Se guarda la fila committed íntegra, su sello, huellas de contexto, identificadores
físicos y nombres hermanos derivados. La lectura de árboles y ZIP ocurre fuera
del bloqueo de escritura. Se compara la revisión SQLite desde la misma conexión
observadora y se vuelven a comprobar fila, perfil, avisos, identidad y metadatos
en la transacción corta. Un cambio interno posterior al último hash que no
altere metadatos de raíz puede escapar al sondeo. No usar esta prueba como
permiso futuro para mover. Volver a verificar cada objeto antes de archivarlo.

El índice limita también los recibos a 512 entradas y al presupuesto agregado
de lectura de PENDIENTES-V2. Antes de activar el retiro habrá que dimensionar
o paginar el histórico sin perder el veto por operación. Nunca purgar para
eludir esos límites. Las pruebas usan archivos y SQLite temporales.

### Veto común de metadatos

El índice y las escrituras de preparación y confirmación validan la misma
instantánea SQL en `metadata.py`. Una contradicción en cualquier recibo veta
ambas escrituras, aunque afecten a otro juego. Un recibo abierto coherente
reserva su perfil, ubicaciones y operación. Uno retirado válido solo reserva
la operación. No se consulta su carpeta histórica. Se admite el esquema
anterior sin tabla de retiro, pero una tabla desconocida exige revisión.

El registro valida antes del bloqueo y conserva la conexión observadora.
Dentro de BEGIN IMMEDIATE exige la misma revisión de SQLite (data_version)
y vuelve a comparar perfil, cuenta y evidencia objetivo. Una escritura
concurrente incluso independiente puede requerir repetir la revisión.

## Segundo módulo experimental · archivado reanudable

`recovery_protocol.archive.plan(db, nombre)` exige recibo abierto y fila committed
exactos. Devuelve en orden lógico pares de rutas hermanas derivadas del perfil,
con el aviso al final. Cada par se clasifica como `origin` (por mover),
`archived` (ya movido) o `absent` (previa originalmente nula). Ignorando las
ausencias justificadas, solo se acepta un prefijo archivado seguido de orígenes.
Se verifican identidad, contenido, PG y base. Las activas mantienen su tipo
y ubicación segura, sin leer su contenido ni atribuirles la versión del PG.

`archive(db, nombre, plan_revisado, confirm=confirmar, guard=comprobar)` exige
revisión reciente (120 s), decisión explícita True sobre el plan actualizado
(predeterminar No) y guard True de sesión y juego cerrado. El llamador debe
serializar las operaciones de la aplicación y mantener estas condiciones.
Se repite la inspección completa antes y después de cada movimiento. El coste
puede ser alto. Ningún hash de árbol ni callback necesita un bloqueo SQLite.

- Linux usa flock no bloqueante del aviso, que conserva su inode al renombrar,
  renameat2 con NOREPLACE y fsync del directorio. Se repite el vaciado de los
  directorios archivados al reintentar incluso si no quedan movimientos.
- Windows propone un objeto de exclusión con nombre local a la sesión y a la
  operación, y MoveFileExW con WRITE_THROUGH sin reemplazo ni copia entre
  volúmenes. No equivale a fsync de directorio. No se ha probado en Windows
  físico ni ante pérdida eléctrica. No hay alternativa que sobrescriba.
- La exclusión cubre escritores cooperantes. Un cambio externo entre la última
  comprobación y el rename no se puede excluir atómicamente. La verificación
  posterior puede detectar el cambio cuando ya se movió un objeto.

Cualquier error deja la recuperación pendiente. Tras intentar mover, se informa
`UnverifiedArchive`. No deshacer, borrar ni repetir automáticamente. Revisar
ambos lados y ofrecer rescate independiente si no hay prueba inequívoca.
Incluso con todos los objetos archivados siguen vigentes OPEN y committed.
El futuro CAS de retiro necesitará otra validación integral y su propio
consentimiento. Esta etapa no escribe SQLite ni habilita tareas automáticas.

Pruebas reproducibles con `python -B -m unittest test_recovery_archive`.
Los cortes terminan procesos de prueba antes y después del rename real,
incluido el intervalo anterior a sincronizar el directorio.

## Tercer módulo experimental · cierre SQLite independiente

`recovery_protocol.closure.close(db, nombre, revisado, confirm=…, guard=…)`
recibe un plan de archivado de hasta 120 s sin objetos por mover. Requiere
otra decisión explícita (No por defecto) y comprobación del juego cerrado
y la sesión. Bajo la misma exclusión cooperante del archivado se vuelven a
verificar los pares, el PG, el contexto y los nombres libres. Se sincronizan
los directorios en Linux. En Windows se depende de WRITE_THROUGH al mover.
No se mueve, elimina ni reescribe ningún objeto del rescate.

La última inspección recoge metadatos durante el hash de las previas.
La transacción inmediata compara revisión SQLite, base física, propietario,
perfiles, fila y recibo exactos. Revisa los nombres ya identificados mediante
stat y lee el aviso pequeño. Sin enumeración ni hash de contenidos durante
el bloqueo. Se exige un único cambio OPEN → retired con sello nuevo y la
eliminación de la fila committed exacta, dos cambios totales y relectura
antes del commit. La espera SQLite es de 50 ms. Si los controles en la
transacción superan 150 ms se aborta conservadoramente. Un dispositivo lento
o muchos archivos pueden impedir el cierre. Un syscall bloqueado no queda
interrumpido por ese presupuesto.

Ante `UncertainClose`, consultar `outcome(db, operación)` tras reabrir la base
confiable. La excepción incluye el resultado de una consulta independiente
(open, retired o unknown). No repetir escrituras automáticamente. Si persiste
open hace falta nueva revisión y consentimiento. Si es unknown se mantiene
la revisión. Tras un corte SQLite puede necesitar su apertura normal de
lectura y escritura para recuperar el journal antes de la consulta de lectura.

Retired certifica solo el resultado histórico en SQLite. Impide reutilizar
el ID sin exigir que el archivo permanezca en su destino ni que el perfil
conserve su configuración. Consultar además pending para el estado actual.
Reapariciones de avisos, previas o temporales de esa operación en el conjunto
de ubicaciones conocido requieren revisión. El cierre no reactiva tareas.
La exclusión cooperante sigue siendo imprescindible. Los controles de
metadatos no hacen atómicos SQLite y el disco frente a escritores externos.

Pruebas con `python -B -m unittest test_recovery_closure`. Los dos cortes
terminan un proceso antes y después del commit SQLite real, sin simular
pérdida eléctrica ni verificar Windows físico.

### Reaparición de temporales tras el retiro

El índice y el registro comparten los nombres derivados de staging y su
comprobación con lstat. La clave de ubicaciones canónicas mantiene el veto
aunque se renombre el perfil. Solo se consultan los identificadores retirados
para ese conjunto. No se enumeran directorios ni se requiere conservar el
archivo histórico en su ubicación inicial.

Una propuesta, preparación o confirmación nueva se rechaza antes de leer
contenido si reaparece el aviso temporal o cualquier raíz temporal retirada.
El registro compara de nuevo el conjunto de IDs con la lectura validada de
SQLite. Dentro de la transacción comprueba la revisión, los padres fijados
y la ausencia de los nombres precalculados antes y después de escribir.
La reaparición detectada revierte la escritura SQL y conserva el temporal
para revisión. Otro conjunto independiente sigue disponible si las pruebas
durables son coherentes. Sigue siendo necesaria la exclusión cooperante.

El índice numérico de cada temporal corresponde al orden original del recibo.
Para el mismo conjunto canónico, la revisión valida el sello y la estructura
del recibo y enlaza cada nombre de previa a una única raíz vigente mediante
su clave canónica. Reconstruye así el orden histórico aunque hayan cambiado
las etiquetas o el nombre del perfil. El aviso sigue la raíz canónica.
Una clave sin correspondencia exige revisión del conjunto afectado.
No se interpreta una ruta del recibo ni se prueban combinaciones de índices.
El CAS compara también el orden y el sello revisados. Esto no autentica una
reescritura coordinada de toda la evidencia en una base no confiable.
