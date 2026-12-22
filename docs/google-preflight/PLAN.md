# SavePhoenix · Google Drive · Evaluación interna / Internal review

[Base fcebac7b](https://github.com/acxel007/SavePhoenix/tree/fcebac7ba3180695701e6c776d443a9a68625790) · [Consulta sin enviar / Unsent inquiry](DRAFT-REQUEST.md)

## Español

**Decisión provisional — mantener Drive directo en pausa.** El uso propuesto es respaldar archivos locales de juegos en Drive del propio usuario y recuperarlos en otro equipo. Los términos [1] exigen consentimiento expreso previo por escrito para la categoría de respaldo indicada. Tratar este diseño como sujeto a esa restricción. La categoría de sincronizar o respaldar archivos que ya están en Drive [2, 3] no resuelve el caso inverso. Ni el consentimiento OAuth del usuario, ni la clasificación de un permiso, ni la verificación de marca equivalen a ese consentimiento de Google.

No se ha identificado un canal garantizado. Tras autorización del responsable, consultar por la vía oficial que Google indique. El proceso de verificación [4] puede servir para preguntar por el canal adecuado. Solicitar respuesta escrita sobre alcance, pruebas y condiciones. Conservar la respuesta y su fecha bajo acceso restringido. Ante silencio, negativa o ambigüedad, no habilitar el uso. Este expediente no constituye una solicitud presentada ni una política legal.

### Mapa de datos de la implementación

- **Equipo.** [ProfileDB](../../perfil_db.py#L11) guarda en SQLite local perfiles, rutas, identificadores de cuenta y carpetas, selección de raíz, relaciones de juego, estado de sincronización y preferencias. El correo se recibe en sesión para mostrar la identidad. Los nombres y rutas que introduzca el usuario pueden identificarlo. Los originales, historial local, perfiles manuales de aplicaciones/documentos e importaciones separadas no se envían como base de datos. Al respaldar un juego sí se copian los archivos de las ubicaciones seleccionadas.
- **Autorización.** [Cliente Desktop](../../nube.py#L33), navegador del sistema, PKCE, estado y retorno a `127.0.0.1` con puerto efímero [5]. [Conexión](../../nube.py#L232) solicita solo `https://www.googleapis.com/auth/drive.file`. La sesión usa el token de acceso en memoria. El de renovación se guarda en WinVault por huella de configuración y cuenta comprobada. Hay lectura heredada condicionada. [Cerrar sesión](../../Partidas.py#L1437) bloquea reconexión local e intenta quitar la entrada activa. No revoca el permiso en Google ni borra respaldos. Si falla la retirada, la credencial puede permanecer. Revocar en la cuenta de Google y eliminar archivos en Drive son acciones distintas.
- **Contenido.** El [ZIP PG](../../Partidas.py#L123) sin cifrado propio contiene bytes de partidas e índice con nombres relativos, hashes, fecha, alias de dispositivo, disposición de ubicaciones, versiones padre y posible clave del juego. Archivos arbitrarios, nombres y alias pueden contener datos sensibles. Un hash no anonimiza ni cifra. La carpeta elegida puede tener permisos heredados. Revisar quién tiene acceso antes de usarla.
- **Transferencia.** [Intercambio](../../intercambio.py#L50) verifica cuenta y perfiles. Se guardan versiones locales y se intercambian copias faltantes manualmente o en segundo plano según configuración y reintentos. Preparar un juego puede crear su carpeta antes de respaldar. La [Biblioteca](../../Partidas.py#L781) consulta metadatos, compara el historial local y requiere selección y confirmación para aplicar un lote. Descargar al historial no equivale a restaurar. Hay una [ruta previa al juego](../../Partidas.py#L707) que puede aplicar una versión elegible con el modo automático habilitado y sus guardas. Revisar conflictos y no prometer confirmación por cada archivo.
- **Informe separado.** [Diagnóstico](../../diagnostico.py#L54) ofrece versión, sistema, códigos y comentario. Las [métricas](../../metricas.py#L66) opcionales agregan operación, resultado, rango de duración y conteo durante la sesión. [Revisión local](../../report_ui.py#L49) permite incluir por separado JSON y fotos originales con posible EXIF/GPS. El ZIP exportado permanece hasta que se elimine. No se adjunta automáticamente a Drive. El borrador de correo y el formulario público de GitHub requieren acciones del usuario. No compartir comentarios, fotos o informes sin revisar.

### Inventario HTTP compartido / Shared HTTP inventory

| Método y destino / Method and target | Datos y finalidad / Data and purpose |
|---|---|
| [GET accounts.google.com/o/oauth2/auth · POST oauth2.googleapis.com/token](../../nube.py#L207) | Consentimiento, código y PKCE o renovación / Browser consent, code and PKCE exchange or refresh. |
| [GET /drive/v3/about](../../nube.py#L264) | `user(emailAddress,permissionId)` para mostrar y validar la cuenta / Display and verify identity. |
| [GET /drive/v3/files y /files/{id}](../../drive_folders.py#L54) | Consultas paginadas sobre recursos visibles para la app. Nombres, ID, padres, tipo, papelera, capacidad de agregar, propiedades y MD5. El selector puede enumerar carpetas accesibles antes de elegir raíz / App-visible metadata, including writable folder choices before root selection. |
| [POST /drive/v3/files](../../drive_folders.py#L98) | Raíz y subcarpeta legible por juego. Nombre, padre, tipo y marcas `sp_root`, `sp_default`, `sp_game` según proceda / Create root and game folders with applicable markers. |
| [GET /drive/v3/files/{id}?alt=media](../../nube.py#L291) | ZIP faltante al historial local. [Sincronización](../../nube.py#L397) por `pg` y padre cuando existe. El modo heredado sin raíz filtra por clave sin padre / Missing archives to local history. Legacy flat mode filters by key without a parent constraint. |
| [POST /upload/drive/v3/files](../../nube.py#L363) · [PUT](../../nube.py#L320) | Nuevo ZIP, nombre, `appProperties.pg` y padre cuando procede. Multipart hasta 5 000 000 bytes. Para mayores, POST de sesión y PUT de bloques a la URL de carga / New archive and metadata, multipart up to 5,000,000 bytes, otherwise resumable session and chunk uploads. |
| [PATCH /drive/v3/files/{id}](../../drive_folders.py#L322) | Solo asociación opcional confirmada en la carpeta del juego. `sp_steam` es el AppID público del título o nulo para quitarlo / Confirmed public game AppID association or removal, not a Steam user ID. |
| DELETE | Ninguna llamada Drive DELETE ni cambio de permisos observado en esta base. Quitar una entrada de WinVault es local / No Drive DELETE or permission mutations observed. Vault removal is local. |

El permiso por archivo [2] cubre recursos creados por la aplicación o autorizados para ella. No permite explorar todo Drive. No se presupone acceso a cualquier carpeta elegida por nombre. / Per-file access covers app-created or app-authorized resources. It does not grant unrestricted Drive browsing or access by folder name alone.

### Condiciones previas

- [ ] Definir propietario, soporte operativo, dominio propio verificado en Search Console y página pública con funcionalidad y enlace visible a privacidad en el mismo dominio [6]. Revisar retención, eliminación, destinatarios, permisos heredados y condiciones con asesoría legal.
- [ ] Separar proyectos y clientes de desarrollo y producción. Sin pruebas reales hasta confirmar autorización aplicable. Usar solo cuenta propia aprobada, sin credenciales ni usuarios de prueba prestados. Con External + Testing y `drive.file`, el token de renovación caduca a los siete días [7]. Probar reautorización de la misma cuenta sin pérdida local.
- [ ] Futuro cliente público Desktop con PKCE y solo permisos aprobados. El lector actual requiere el campo `client_secret` del JSON Desktop. Un cliente instalado no puede mantenerlo confidencial. No incluir secretos confidenciales, JSON real, tokens, códigos, URL de sesión ni datos de cuenta en el repositorio, paquetes de prueba distribuidos o evidencia. Resolver el aprovisionamiento antes de distribuir.
- [ ] Si no se autoriza, mantener perfiles locales, ZIP manual y USB. Un espejo de carpeta sincronizada intercambia archivos locales con el cliente de Drive para escritorio configurado por el usuario, sin usar la API directa de SavePhoenix para ese perfil. El cliente externo puede subirlos. No presentarlo como permiso para eludir restricciones.

### Guion futuro de evidencia · 2–3 minutos · No grabado

1. **0:00–0:30** Mostrar versión, perfil ficticio Demo, archivo inventado y copia local. Explicar propósito y opción sin Google.
2. **0:30–1:00** Con permiso aplicable y cuenta autorizada, mostrar navegador y alcance por archivo. Omitir autenticación privada, correo, barra de dirección, códigos y tokens.
3. **1:00–1:45** Elegir raíz de prueba sin compartir, explicar carpeta y versión PG, respaldar y distinguir copia local de subida verificada.
4. **1:45–2:30** En otro perfil preparado, mostrar Biblioteca, sincronizar historial, confirmar destino ficticio con juego cerrado, cancelar y después restaurar. Comparar contenido y copia previa.
5. **2:30–2:50** Cerrar sesión local, explicar revocación y borrado remoto separados. Revisar fotogramas y audio antes de autorizar cualquier entrega.

## English

**Hold direct Drive use.** This is backup of authorized local game saves to the user’s own Drive, followed by recovery on another computer. Treat it as subject to Google’s express prior written consent under [1]. Examples concerning backup of files already in Drive [2, 3] do not settle this direction of transfer. User consent, a narrow scope and OAuth verification are separate from that permission. No guaranteed request channel has been identified. With owner authorization, ask for routing guidance through an official process such as [4]. Record the written answer, date, coverage and conditions privately. Silence, refusal or uncertainty keeps the hold in place.

### Data boundaries

- **Device.** SQLite holds local paths, profile settings, account and folder IDs, game associations and sync state. The session receives email for display. Profile databases, local-only application/document profiles and isolated imports are outside direct game sync. Selected game files themselves are copied.
- **OAuth.** The installed Desktop flow uses a system browser, PKCE, state and an ephemeral loopback port on `127.0.0.1` [5]. The only requested scope is `https://www.googleapis.com/auth/drive.file`. Access tokens live in the session. WinVault stores refresh tokens by configuration fingerprint and verified account, with a conditional legacy lookup. Local sign-out blocks automatic reconnection and attempts to remove the active entry. Removal may fail. Google revocation and deleting cloud backups are separate user actions.
- **Drive.** See the shared HTTP table above. Unencrypted PG ZIPs include raw files, relative names, hashes, creation time, device alias, layout, ancestry and possibly a game key. Names and arbitrary saves can contain sensitive information. Hashing does not anonymize or encrypt them. Check inherited folder access. A game folder can precede its first backup. Manual or background sync and retries exchange missing archives. Library discovery reads metadata. Batch restore requires confirmation. A separately enabled pre-play mode can apply an eligible version under its guards.
- **Feedback.** Local diagnostics include version, OS, categorical counts and voluntary comments. Optional session metrics aggregate operation, outcome, time range and count. Reviewed local reports may separately include metrics JSON or original photos with EXIF/GPS. Exports persist until deleted. They are not automatically attached to Drive. Email drafts and public GitHub forms require user action. Review before sharing.

### Gates and future video

- [ ] Confirm owner and support, verify the domain via Search Console, link an approved same-domain privacy policy from a public product page and OAuth screen [6]. Review retention, deletion, recipients, sharing and legal terms.
- [ ] Separate development and production projects and clients. Only use an approved, controlled account after applicable permission. Never borrow credentials or third-party testers. External Testing refresh tokens with this scope expire after seven days [7]. Check same-account reauthorization and local preservation.
- [ ] Plan an approved public Desktop client with PKCE. The current parser requires the Desktop JSON’s `client_secret` field, which cannot be treated as confidential in installed software. Resolve provisioning before distribution. Exclude real JSON, confidential secrets, tokens, codes, upload session URLs and account data from source, distributed test packages and evidence.
- [ ] Without authorization, use local profiles, manual ZIP or USB. The optional filesystem mirror exchanges local files with a user-configured Drive for desktop folder. That client may upload them independently. This profile does not require SavePhoenix’s direct API and does not waive any policy.
- [ ] **Future 2–3 minute demo, not recorded.** Follow the five time slots above. Show a dummy local save and offline option, approved browser consent and scope, unshared test root and verified upload, then Library discovery, sync, cancellation and confirmed recovery on a second test profile with the game closed. Compare prior data, sign out and explain revocation and deletion. Exclude authentication, personal paths, addresses, codes and tokens. Review audio and frames before any authorized submission.

## Fuentes oficiales / Official references

1. [Google Drive API Terms of Service](https://developers.google.com/workspace/drive/api/terms)
2. [Choose Google Drive API scopes](https://developers.google.com/workspace/drive/api/guides/api-specific-auth)
3. [Application Use Cases](https://support.google.com/cloud/answer/13805798?hl=en)
4. [Submitting your app for verification](https://support.google.com/cloud/answer/13461325?hl=en)
5. [OAuth 2.0 for Desktop Apps](https://developers.google.com/identity/protocols/oauth2/native-app)
6. [Submit for brand verification](https://developers.google.com/identity/protocols/oauth2/production-readiness/brand-verification)
7. [OAuth 2.0 · Refresh token expiration](https://developers.google.com/identity/protocols/oauth2)
