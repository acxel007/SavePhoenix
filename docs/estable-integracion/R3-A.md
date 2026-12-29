# R3-A · admisión experimental por juego

Sin activación en la beta. No hay tablas nuevas. Las llamadas antiguas siguen
operando sin esta barrera. Un resultado favorable solo supera este filtro de
metadatos. Siguen siendo obligatorios el consentimiento, la comprobación de juego
cerrado, el aislamiento del destino y las verificaciones de cada motor.

1. Obtener `view = db.review_game(nombre)` antes de ofrecer la acción. Mostrar
   impedimentos y pedir consentimiento fuera de cualquier bloqueo. `diagnose`
   solo permite consultar la vista, incluso ante error. Ante `busy` reintentar
   desde la lectura. SQLite espera hasta 50 ms por contención en cada conexión.
   El coste de consultar el sistema de archivos no tiene esa cota.
2. Tras confirmar, usar `with operations.admit(db, view, action) as check`.
   Orden fijo de exclusión no bloqueante, primero perfil R2 y luego retenciones
   de la base. Linux conserva archivos de coordinación. Revalidar con `check()`
   antes y después de cada frontera. Para cada entrada local ordinaria obtener
   `stamp = check(path)` **antes de abrir**, fijar el descriptor sin seguir
   enlaces, comparar identidad y atributos, validar formato/contenido y exigir
   `check(path) == stamp` al terminar. No usar un glob o abrir por nombre antes
   de filtrar. Una vista limpia sin enumerar el árbol no prueba que ningún
   residuo se haya trasladado dentro. Una discrepancia invalida el resultado.
3. `history`, `transfer`, `usb`, `restore` y `drive` comprueban entradas PG
   de caché. Drive requiere además vínculo local y raíz de cuenta coincidente,
   sin certificar la sesión remota. `backup` también permite verificar entradas
   activas. `rescue` admite revisar activas aun con recuperación pendiente,
   sin retirar avisos. Las previas, etapas, importaciones y destinos externos
   requieren sus validadores específicos y quedan fuera de esta API de archivo.
   RESERVED queda para revisión R2-B/C. Solo `reconcile` con `operation` exacta
   admite revisar PREPARED sin otros vetos. El motor debe verificar el candidato
   completo. Nunca se admite automatización ni se consume la decisión de padre.
4. El ámbito actual es una lectura estable. No anidar motores con exclusión
   propia ni hacer callbacks humanos dentro. Para integrar R2 habrá que compartir
   la adquisición con su sección interna, revalidar cada transición esperada
   y conservar su CAS. V2 usa además exclusión por operación. Un fallo tras
   efectos externos requiere nueva inspección. No hay atomicidad entre disco
   y SQLite ni protección absoluta ante sustituciones externas no cooperantes.

## Primer punto de persistencia y sustitución pendiente

`db.commit_game_edit(view, changes)` adquiere sus propios bloqueos. Solo admite
pausar observación o ajustar carpeta única manual sin id/base ni vínculo de
cuenta. Revalida el mapa prospectivo, reservas e identidades y actualiza una
fila mediante CAS. Adoptar el perfil devuelto únicamente tras el commit.
Si otra escritura ocurre durante la comprobación, releer. Un B disjunto ya
actualizado antes de iniciar la operación conserva su fila y posición.

`ProfileDB.save_games(games)` recibe solo la colección final. No puede distinguir
una eliminación deliberada ni inferir qué fila quedó obsoleta. No usarla como
fallback. Antes de activar la barrera hay que migrar cada llamada a un delta
explícito con vista anterior, preservar campos ajenos y separar alta, renombre,
baja y cambios de identidad. Reservar la escritura global para inicialización
controlada. Inventario de Partidas.py sobre 596eb49, con líneas orientativas:

| Entradas pendientes | Frontera que debe protegerse |
|---|---|
| history 397, local_inventory 649, worker 666, admit 1960 | Filtrar antes del primer acceso, invalidar selección y generación al cambiar contexto. |
| backup 418/473, write_snapshot 438, manual_job 3405, save_settings 1695/1982/3480 | Sustituir publicación y guardado global por la operación R2 del perfil elegido. |
| observed 1748, upload_in_background 4165, monitor_frame_tick 4194, watch_tick 4304 | CAS de pending_backup antes de asumir persistencia. Revisar al cerrar y en resultados de subida 4224/4240/4246/4268. |
| trial 2634, begin_trial 1350, prepare_to_play 1377, apply_ready 697, apply/choose/play 3597–3640 y 3864–3877 | Proteger prueba, aplicación y resolución de ramas sin heredar permisos de la lectura. |
| restore 1251, resume_restore 3788, recover 3830, transacciones 197/201 | Separar rescate de restauración. Coordinar commit_restore y commit_library_restore con la evidencia propia. |
| library 2778, inventory 1458, review/restore 1554/1573, repair 2939/2962, sync 2655 | Revalidar sesión, origen y destino al iniciar y al recibir resultado, incluido complete_drive_link. |
| export_library 843, portable_zip 994, import_preview 1145, import_existing 1203, configure_external 3644, transfer_zip 3672/3730 | Validar por juego y por archivo, incluidos destinos USB, importaciones y commit posterior. |
| configure_exe 2614, edit_game 3300/3367, alta/vínculo 2407 | Sustituir colección por CAS explícito de configuración y comprobar mapa prospectivo. |
| choose_cloud_root 2216, save_root 2300/2402, login/reconexión/logout/configure_client 2424–2580, remember_account 2434/2558/2676/4240 | Antes de cambiar dueño o raíz validar todos los perfiles afectados y sus reservas en la misma revisión. |

No habilitar estos flujos hasta que cada entrada, callback y escritor respete
los mismos vetos. Las pruebas son de laboratorio con SQLite y archivos locales.
