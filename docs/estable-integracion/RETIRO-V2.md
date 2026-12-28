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
