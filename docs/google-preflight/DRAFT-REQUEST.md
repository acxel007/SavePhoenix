# SavePhoenix · Consulta interna / Internal inquiry draft

**Sin enviar · No publicar / Unsent · Do not publish** · [Expediente técnico / Technical dossier](PLAN.md)

## Español

**Asunto sugerido — Solicitud de orientación y consentimiento previo por escrito para respaldos de partidas locales en Google Drive**

Equipo de Google Drive:

Estamos evaluando una función opcional de SavePhoenix, una aplicación de escritorio para Windows. Queremos que cada usuario pueda respaldar partidas locales de juegos que esté autorizado a copiar en su propio Drive y recuperarlas en otra computadora. El origen son archivos locales, incluso cuando el juego no ofrece guardado en la nube.

Según los [términos de la API de Drive](https://developers.google.com/workspace/drive/api/terms), entendemos que este caso puede requerir consentimiento expreso previo por escrito. ¿Podrían confirmar el procedimiento y el equipo competente? Si corresponde a su equipo, solicitamos ese consentimiento para el uso descrito. ¿Qué condiciones se aplicarían a las pruebas privadas y a una eventual distribución pública? Si deben revisarse por separado, agradeceríamos instrucciones para cada etapa.

Proponemos un cliente Desktop público con navegador del sistema, PKCE y únicamente `https://www.googleapis.com/auth/drive.file`. La aplicación comprueba la cuenta mediante el correo y el identificador de permiso. Conserva el token de renovación en el almacén de Windows. El usuario elige las ubicaciones de partida y autoriza el destino. Puede respaldar manualmente o al cerrar un juego configurado. La aplicación puede crear carpetas, consultar metadatos e intercambiar versiones faltantes en segundo plano. También puede actualizar, con confirmación, una propiedad de carpeta con el identificador público del juego en Steam.

Las versiones ZIP no tienen cifrado propio y pueden contener datos sensibles. La recuperación desde Biblioteca requiere confirmación. Un modo automático opcional puede aplicar una versión elegible antes de jugar. El diseño revisado no elimina archivos de Drive ni modifica permisos. Se puede usar el respaldo local o USB sin vincular Google.

¿Qué evidencia técnica, documentación de privacidad y demostración necesitan? ¿Hay restricciones adicionales sobre el contenido, la sincronización automática, la conservación de versiones o la recuperación en otro dispositivo? No asumimos que la autorización del usuario o la verificación OAuth concedan el permiso solicitado.

## English

**Suggested subject — Request for guidance and prior written consent for local game save backups to Google Drive**

Dear Google Drive team,

We are evaluating an optional feature of SavePhoenix, a Windows desktop app. We want users to back up local game saves they are authorized to copy to their own Drive and recover them on another computer. The source is local game data, including saves from games without cloud support.

Under the [Drive API Terms of Service](https://developers.google.com/workspace/drive/api/terms), we understand this use may require express prior written consent. Could you confirm the appropriate process and team? If your team handles these requests, we request that consent for the use described here. What conditions would apply to private testing and possible public distribution? If separate reviews are required, please advise on each stage.

We propose a public Desktop client using the system browser, PKCE and only `https://www.googleapis.com/auth/drive.file`. The app checks account identity using the email address and permission ID. It stores the refresh token in Windows Credential Manager. Users select save locations and authorize a destination. Backups can be manual or triggered when a configured game closes. The app can create folders, inspect metadata and exchange missing versions in the background. With confirmation, it can also update a folder property containing a public Steam game ID.

ZIP versions have no application-level encryption and may contain sensitive data. Library restoration requires confirmation. An optional automatic mode can apply an eligible version before play. The reviewed design does not delete Drive files or change permissions. Local and USB backups are available without linking Google.

What technical evidence, privacy documentation and demonstration would you need? Are there additional restrictions on content, automatic synchronization, version retention or cross-device recovery? We do not assume that user authorization or OAuth verification grants the requested permission.
