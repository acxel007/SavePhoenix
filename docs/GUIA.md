# SavePhoenix · Beta privada - Perfil 01 · Guía para pasar de la PC a la Legion Go

**Perfil 01.** Después de aceptar las condiciones, escribí un nombre opcional en el primer paso y pulsá **Siguiente**. Podés dejarlo vacío u omitir el recorrido. Para editarlo, abrí el avatar → **Usuario actual → Editar nombre**. Ahí también podés conectar Google. El modo local y cada cuenta tienen nombres independientes en esta PC. Usá un apodo, como Luna, porque aparece en la carpeta USB. El cambio solo afecta las próximas exportaciones, sin mover partidas ni cambiar tu cuenta. Al conectar Google manualmente por primera vez, podés editar la sugerencia local y pulsar **Guardar nombre** u **Omitir**. La elección queda en esta PC para esa cuenta. Si omitís, no se vuelve a preguntar.

Podés respaldar manualmente sin ejecutable. El historial local se crea automáticamente. Si ya tiene copias, la importación PG avisa antes de abrir el selector. Para recuperar una versión de ese historial, elegila y pulsá **Restaurar versión seleccionada**. Nunca vacíes el historial para importar.

Los ZIP de respaldo PG solo admiten entradas sin cifrar de tipo STORED o DEFLATED. Esta comprobación no modifica copias existentes ni añade límites de tamaño a las partidas.

## Primer inicio en la rama de desarrollo

El portable Preparacion 02 ya entregado conserva su pantalla anterior. En Perfil 01, elegí el idioma y leé las condiciones y el aviso de privacidad completos de la prueba privada (beta-2). Son borradores pendientes de revisión legal y de aprobación antes de cualquier distribución pública. **Salir sin aceptar** o cerrar la ventana deja la aceptación sin registrar y sale antes de iniciar la detección o conectar Google. Para participar, marcá la casilla y pulsá **Aceptar y continuar**. Las métricas siguen apagadas y son opcionales.

Revisá el mismo texto en **Configuración → Condiciones y privacidad beta**. La X durante el primer recorrido sale sin marcarlo como omitido. Cerrá el recorrido antes de jugar porque pausa la detección y la sincronización. El tutorial destaca seis controles sin ejecutar acciones de respaldo o recuperación. Usá **Atrás**, **Siguiente**, **Terminar** u **Omitir**. Tab cambia el foco y Esc omite el recorrido. Podés repetirlo desde **Configuración → Tutorial**. Se conserva localmente la revisión aceptada y si terminaste u omitiste el tutorial. Una revisión nueva vuelve a pedir aceptación, incluso en un equipo con perfiles previos.

Al volver, usá **Agregar juego** si empezás de cero o **Respaldar ahora** con el perfil elegido y el juego cerrado. Si usás el inicio minimizado, completá primero la revisión pendiente. Google sigue siendo opcional.

Español · English · Português (Brasil) · Français · Deutsch · 简体中文 · 日本語

**Conservación de partidas.** Antes de importar o restaurar, SavePhoenix rechaza índices PG dañados o duplicados y rutas ambiguas. El límite de 16 MiB se aplica solo a `index.json`. Si se interrumpe una restauración con varias ubicaciones, se comprueban el registro, los destinos y las copias previas antes de mover archivos durante la recuperación. Si falla esa comprobación, mantené el juego cerrado, conservá los archivos y el registro y restablecé el acceso a todas las ubicaciones antes de reintentar.

En Linux, con un juego simulado activo, el promedio fue de 0,29–0,72 % de un núcleo según la cantidad de perfiles y unos 33 MiB de memoria residente. Con el juego activo o su estado incierto no hubo operaciones de ZIP, respaldo, copia, sincronización ni red. Falta medir en Windows y Legion Go. [Método y resultados](PRUEBAS.md). Las capturas pueden mostrar versiones anteriores.

[English](GUIDE.en.md) · [Inicio](../README.md) · [Pruebas realizadas](PRUEBAS.md)

[Prueba privada PC ↔ Legion Go y USB](PRUEBAS.md)

**Voluntarios de la beta.** Usá copias locales o USB sin conectar Google. El paquete estándar no incluye cliente OAuth. No pidas ni compartas el JSON, tokens ni credenciales.

**Solo para el mantenedor autorizado.** Si falta el cliente, elegí **Configuración → Google Drive → Importar cliente OAuth de Google** y seleccioná el JSON original de escritorio sin renombrarlo. No lo incluyas en paquetes para terceros. Al actualizar en el mismo usuario de Windows se conservan los perfiles y el cliente local ya importado. Si cambiás de cliente, volvé a autorizar la misma cuenta y verificá el destino.

**Google opcional.** El ZIP estándar viene sin credenciales. La variante Google-Test queda reservada al mantenedor para pruebas autorizadas. Si el proyecto OAuth es **External** y sigue en **Testing**, el token de actualización de Drive vence a los **7 días**. Si Google pide autorización de nuevo, verificá primero que el ZIP local siga en Historial. Volvé a conectar la misma cuenta, comprobá la carpeta y reintentá la sincronización. Confirmá que la copia local se conserva. Si el permiso vence o se revoca, se pausan los reintentos de esa sesión hasta que elijas **Usuario actual → Conectar con Google**. Sin red, recuperá la conexión. Ante un error 403, comprobá permisos y cuota.

## Perfiles locales

[Prueba rápida para Acxel con resultados esperados](PRUEBA-RAPIDA.md). Para juegos, usá **Agregar → Agregar juego**.

1. Cerrá el programa que usa los datos. En **Agregar** elegí **Aplicación** para un proyecto o **Archivos/documentos** para documentos. Escribí un nombre único y elegí una carpeta exclusiva o un archivo de un disco local fijo. Revisá la ruta de los datos y del historial. La selección queda fija para ese perfil.
2. Usá **Respaldar ahora** con la aplicación cerrada. No se detecta ni ejecuta el programa. Estos perfiles no activan Drive, avisos de Steam, inicio con Windows ni copias automáticas. Los juegos mantienen sus propios ajustes.
3. En **Historial** elegí la versión y **Restaurar versión seleccionada**. Revisá los cambios y la ruta. Al confirmar se reemplaza la selección completa y se conserva el estado anterior junto al destino si existía. Si hay conflicto, dejá los archivos intactos para revisión.
4. Podés exportar un ZIP manual o importarlo en un perfil nuevo con historial vacío, misma categoría, nombre y tipo de selección. Para un archivo conservá también su nombre. Creá un archivo ficticio de destino si hace falta. La importación no aplica la copia.

**Los ZIP no están cifrados.** Se rechazan rutas generales, enlaces y nombres reconocibles de navegadores, secretos y archivos de bloqueo. El filtro no reconoce todos los datos privados ni garantiza que un programa esté cerrado. Revisá los contenidos. Evitá perfiles completos, bases de datos activas y carpetas sincronizadas. Un respaldo de datos no reinstala una aplicación.

## 1. Prepará los dos dispositivos

Extraé **todo** el ZIP portable de Windows x64 en una ubicación permanente de cada equipo. Abrí **SavePhoenix.exe**. Mantené juntas las carpetas `app`, `runtime` y el ejecutable. No necesitás instalar Python. El ZIP de código de GitHub sirve para desarrollar y compilar.

Elegí arriba a la derecha entre español, inglés, portugués de Brasil, francés, alemán, chino simplificado y japonés. **Ventana media** vuelve a la vista de escritorio. **F11** alterna pantalla completa y **Esc** sale de ella. **Minimizar** deja activo el monitor. En **Configuración → Inicio con Windows**, confirmá la ruta para iniciar minimizado con tu usuario, incluso sin juegos. Desde ahí podés desactivarlo o reparar una ruta obsoleta si moviste la carpeta completa del portable.

**Registrado** confirma el comando guardado. Para comprobar el inicio real, revisá **Configuración de Windows → Aplicaciones → Inicio**, cerrá SavePhoenix, reiniciá Windows e iniciá sesión. Comprobá que aparece minimizado. Si Windows bloqueó la entrada, habilitala allí. Si la entrada es desconocida, revisá si tenés otra instalación. SavePhoenix no la sustituye.

Si venís de Beta 06, cerrá la anterior antes de abrir esta. Al iniciar por primera vez se importan los perfiles de `%USERPROFILE%\.partidas-pg.json` a SQLite sin cambiar el JSON original. Conservá una copia privada de ese archivo y de tus partidas. La configuración es local en cada equipo. No sincronices ese archivo ni la carpeta del programa.

## 2. Hacé una prueba sin arriesgar tu progreso

1. Creá una carpeta llamada `PartidaDemo` fuera de la aplicación y guardá dentro un texto que diga «Nivel 1».
2. En **Agregar juego**, escribí «Demo», indicá «PC» como alias y elegí **Al pulsar Respaldar ahora**. Usá **+ Carpeta** para agregar `PartidaDemo`. Mantené **Solo en esta PC** y pulsá **Guardar configuración**.
3. Pulsá **Respaldar ahora**. Cambiá el texto a «Nivel 2» y repetí. Si el contenido no cambia, la app evita crear otra versión idéntica.
4. Seleccioná la primera versión, pulsá **Restaurar versión seleccionada**, leé la vista previa y confirmá. El texto debe decir «Nivel 1». El anterior se conserva junto a la ubicación original con el sufijo `.previa-…`.

## 3. Configurá un juego real una sola vez por equipo

Abrí **Agregar juego** o **Configurar juego**. Para juegos de Drive, vinculá la copia desde la biblioteca en el segundo equipo. Usá alias distintos, por ejemplo «PC» y «Legion Go». El alias aparece en el historial compartido, por lo que conviene evitar datos personales.

### Configurar juego en Perfil 01

![Editor con el ejecutable indicado, el aviso de partida faltante y Solo en esta PC seleccionado](configurar-juego.png)

*Captura de la app en Linux con un juego ficticio. El portable anterior conserva los campos de su versión.*

1. Escribí un nombre y elegí cuándo respaldar. El ejecutable identifica el proceso que se cierra. No indica dónde está tu progreso.
2. **1. Dónde guarda el juego sus partidas** — con **+ Carpeta** agregá la carpeta que contiene tus partidas, o usá **+ Archivos** para archivos sueltos. Debe aparecer al menos una fila. Si solo conocés el ejecutable, probá **Buscar partidas conocidas**. No selecciones la instalación ni la carpeta de los ZIP.
3. **2. Dónde guarda SavePhoenix las copias** — dejá **Solo en esta PC** para empezar sin Google. Para personalizar el historial, abrí **Opciones avanzadas**. Si elegís **Sincronizar copias → En esta PC + Google Drive**, conectá Google desde la ventana principal. La app recuerda la carpeta de la cuenta o te pide elegirla. No escribas una ruta de nube. Para OneDrive o Drive para escritorio elegí **Carpeta sincronizada (avanzado)**.
4. Pulsá **Guardar configuración**. Con el juego cerrado, probá **Respaldar ahora** y revisá **Historial**. El modo automático también funciona en esta PC sin Google.

| Campo | Qué elegir |
| --- | --- |
| Ejecutable | El archivo real del juego. En Steam podés buscarlo en Propiedades → Archivos instalados → Explorar. Evitá Steam.exe, Epic, GOG Galaxy, actualizadores y accesos .lnk. |
| Partidas | Una carpeta exclusiva del juego o archivos individuales. Si agregás varias ubicaciones, asigná los mismos identificadores y tipos en ambos equipos (no importa el orden). Para archivos sueltos usá el mismo nombre. Las rutas locales pueden diferir. |
| Historial local | Dejalo vacío para usar la caché local. Si lo personalizás, elegí una carpeta exclusiva, disponible sin conexión. |
| Cuándo crear una copia | **Automático al cerrar** observa el ejecutable. **Al pulsar Respaldar ahora** espera tu indicación. **Desactivado** pausa el respaldo y la sincronización del perfil. |

**Buscar partidas conocidas → Explorar carpetas locales y Steam (avanzado)** conserva la búsqueda local de la versión anterior. Solo al pulsarla busca en Juegos guardados, Documentos/My Games y la biblioteca principal de Steam. Comprobá cada resultado. Si falta el juego, elegí las rutas manualmente. **Quitar selección** retira una ruta de la lista. Una carpeta se restaura completa, incluidos sus subdirectorios. Nunca elijas todo Documentos, AppData ni la instalación completa.

### Buscar partidas conocidas · prototipo de Windows

1. Cerrá el juego. En **Agregar → Agregar juego** podés usar **+ Carpeta** o **+ Archivos** directamente. **Buscar partidas conocidas** abre las opciones sin consultar Steam. Cancelar conserva tus campos.
2. Recomendado para cualquier tienda: **Elegir por nombre sin Steam**. Seleccioná un título y pulsá **Buscar carpeta**. Solo se comprueba su carpeta estándar de Windows. Una coincidencia puede ser de una instalación anterior. No necesitás Steam ni un número de juego.
3. Si querés consultar las bibliotecas locales de Steam, elegí **Buscar juegos instalados en Steam (opcional)**. Solo se sugieren títulos del catálogo con una única instalación completa por AppID y una carpeta de partidas existente.

Al guardar, se vuelve a verificar la ruta sugerida y, solo en la búsqueda por instalación, la instalación de Steam. Para respaldar al cerrar, elegí el archivo `.exe` real del juego.

En ambos casos, seleccioná el resultado y leé la ruta y la fuente oficial en el panel desplazable. Pulsá **Revisar carpeta** y confirmá solo si es tu partida. La respuesta predeterminada es **No**. El doble clic no confirma. El nombre y las ubicaciones que ya elegiste se conservan. Si querés solo los archivos de progreso de Hades, Hades II o Transistor, cancelá y usá **+ Archivos** para evitar ajustes y registros.

Los enlaces llevan a Steam y a las instrucciones oficiales de cada juego.

- [Stardew Valley](https://store.steampowered.com/app/413150/) · `413150` · [`%APPDATA%\StardewValley\Saves`](https://www.stardewvalley.net/missing-corrupt-save-file-troubleshooting-guide/)
- [Factorio](https://store.steampowered.com/app/427520/) · `427520` · [`%APPDATA%\Factorio\saves`](https://wiki.factorio.com/Application_directory)
- [Cyberpunk 2077](https://store.steampowered.com/app/1091500/) · `1091500` · [`%USERPROFILE%\Saved Games\CD Projekt Red\Cyberpunk 2077`](https://support.cdprojektred.com/en/cyberpunk%20/pc/sp-technical/issue/1706/where-are-my-game-saves-located)
- [The Witcher 3: Wild Hunt](https://store.steampowered.com/app/292030/) · `292030` · [`%USERPROFILE%\Documents\The Witcher 3\gamesaves`](https://support.cdprojektred.com/en/witcher-3/pc/sp-technical/issue/2599/how-do-i-perform-a-clean-install-of-the-game-1)
- [Hades II](https://store.steampowered.com/app/1145350/) · `1145350` · [`%USERPROFILE%\Saved Games\Hades II`](https://www.supergiantgames.com/faqs/hades-ii/)
- [Fallout 4](https://store.steampowered.com/app/377160/) · `377160` · [`%USERPROFILE%\Documents\My Games\Fallout4\Saves`](https://help.bethesda.net/app/answers/detail/a_id/33403/)
- [Baldur's Gate 3](https://store.steampowered.com/app/1086940/) · `1086940` · [`%LOCALAPPDATA%\Larian Studios\Baldur's Gate 3\PlayerProfiles\Public\Savegames\Story`](https://larian.com/support/faqs/retrieving-requested-files_81)
- [The Elder Scrolls V: Skyrim (2011)](https://store.steampowered.com/app/72850/) · `72850` · [`%USERPROFILE%\Documents\My Games\Skyrim\Saves`](https://help.bethesda.net/app/answers/detail/a_id/30598/)
- [Hades](https://store.steampowered.com/app/1145360/) · `1145360` · [`%USERPROFILE%\Documents\Saved Games\Hades`](https://www.supergiantgames.com/faqs/hades/)
- [Transistor](https://store.steampowered.com/app/237930/) · `237930` · [`%USERPROFILE%\Documents\Saved Games\Transistor`](https://www.supergiantgames.com/faqs/transistor/)

Perfil 01 incluye diez títulos. Preparacion 02 incluye los seis primeros y Feedback 01 solo Stardew Valley y Factorio. Windows debe identificar las [carpetas estándar](https://learn.microsoft.com/en-us/windows/desktop/shell/knownfolderid) del perfil actual en una unidad local fija.

- Baldur’s Gate 3 solo se sugiere para `Public` bajo `C:/Users/<usuario>/AppData/Local`. Elegí otros perfiles manualmente. No se enumeran.
- Skyrim corresponde al original de 2011. Para Special Edition, elegí la carpeta manualmente.
- Si usás `/alternatesavemount` en Hades o la versión de Microsoft Store guarda en otro lugar, elegí manualmente la carpeta activa. Puede quedar una carpeta antigua.
- Para [Borderlands 3](https://support.borderlands.com/hc/es/articles/40344330367251-Transferir-archivos-de-guardado-de-Borderlands-3-entre-Epic-y-Steam-en-PC), seleccioná solamente la subcarpeta de tu cuenta en la plataforma correspondiente. Evitá incluir todo `SaveGames`. Red Dead Redemption 2 también requiere selección manual porque no hay una subcarpeta de progreso genérica verificada.

Confirmá la carpeta únicamente si corresponde a tu juego. Para cambiar de sugerencia, quitá la anterior. Revisá el perfil y pulsá **Guardar configuración**. Podés elegir **Solo en esta PC** sin JSON. Ver una sugerencia no respalda ni restaura.

El catálogo comprueba una ruta estándar local de Windows sin abrir partidas ni consultar Internet. Una carpeta existente puede estar vacía. Si usás una ruta personalizada, un perfil redirigido, enlaces u otro juego de Steam, Epic, GOG u otra tienda, elegí **+ Carpeta** o **+ Archivos** manualmente.

## 4. Elegí cómo compartir las copias

En **Cuándo crear una copia**, elegí **Al pulsar Respaldar ahora** para hacer copias a pedido. El ejecutable es opcional en ese caso y obligatorio para respaldar al cerrar o vincular desde Biblioteca. **Sincronizar copias** permite enviar las versiones, pero no activa el respaldo al cerrar.

- **Solo en esta PC** crea el historial local automáticamente. Cerrá el juego y pulsá **Respaldar ahora**. Si no configuraste el ejecutable, confirmá que ya cerraste el juego. Este perfil nuevo no envía copias a Drive, una carpeta sincronizada ni USB.
- **Automático al cerrar + Solo en esta PC** usa el ejecutable real y guarda localmente. **Al cerrar si inicio desde SavePhoenix** solo cubre las sesiones lanzadas desde la app.
- **Sincronizar copias** admite tanto el botón como el cierre automático. Elegí uno de los dos destinos siguientes. Cambiar de destino conserva los historiales anteriores. Completá los envíos pendientes antes de cambiar.
- **Carpeta sincronizada (avanzado).** Para OneDrive o Google Drive para escritorio, creá una carpeta exclusiva del juego en el proveedor y dejala disponible sin conexión en ambas máquinas. Seleccionala en **Carpeta sincronizada** en las dos. Mantené el historial local separado. El mensaje «Carpeta actualizada» confirma la entrega a esa carpeta. Revisá en Drive que la subida y la descarga hayan terminado.
- **En esta PC + Google Drive.** Seguí estos pasos.

1. Verificá la configuración local de Drive indicada al inicio. Si ya importaste un cliente propio, se conserva su prioridad.
2. Pulsá **Usuario actual → Conectar con Google** una vez por dispositivo y autorizá en el navegador. La app intenta reconectar en segundo plano al abrirse. Si Google vence o revoca el permiso, volvé a vincular manualmente. La credencial de sesión queda en el Administrador de credenciales de Windows; no en SQLite.
3. Abrí **Configuración → Google Drive → Cambiar carpeta** y seleccioná una carpeta disponible para la app o creá una. Por el permiso `drive.file`, no se listan todas las carpetas de Mi unidad. Elegí la misma carpeta en ambos equipos. En el equipo de origen, configurá cada juego con **En esta PC + Google Drive**. Para recuperar una copia existente, usá la biblioteca en la segunda PC.
4. **Si ya usabas Drive en otra beta**, sincronizá primero con el destino viejo y conservá sus ZIP. Al elegir otro destino, editá cada perfil y aceptá el cambio explícitamente; las copias anteriores no se borran. Sincronizá de nuevo y verificá el historial en el segundo dispositivo antes de usar partidas reales.

**Con el juego cerrado, podés usar Respaldar ahora.** La app verifica primero el ZIP local. Si aparece «sincronización pendiente», falta confirmar el envío. Windows puede reintentarlo en segundo plano. Para intercambiar versiones ahora, pulsá **Sincronizar y actualizar historial**. Este botón no captura una partida nueva ni aplica automáticamente una descargada. En una carpeta sincronizada, verificá también que el proveedor haya terminado la subida.

### Carpetas automáticas de Drive

1. Al conectar o cambiar de cuenta desde la app, si falta el destino, aparece una bienvenida. Pulsá **Crear o usar SavePhoenix** para buscar la carpeta propia de la cuenta. Si falta, pulsá **Confirmar creación**. También podés **Elegir una carpeta existente** entre las visibles para la app o usar **Crear una carpeta** con otro nombre. Cerrar antes de confirmar conserva la sesión y permite seguir en local. La reconexión de fondo no abre la bienvenida.
2. En la segunda PC usá la misma configuración local de Google y la misma cuenta. La opción automática busca la marca privada de la carpeta. Ignora homónimos ajenos. Si aparecen destinos antiguos o ambiguos, compará los identificadores y seleccioná el original. No se trasladan copias.
3. Al guardar un juego nuevo con Drive directo, la app prepara su carpeta en segundo plano. **Carpeta de Drive lista** indica que el destino existe. Para comprobar la subida, respaldá, sincronizá y verificá la versión en Drive. Si falla la preparación, el perfil queda local y se reintenta al reconectar o tras un minuto de inactividad en Windows.

**Configuración → Google Drive → Cambiar carpeta** está arriba junto al avatar, incluso sin juegos. Si el destino guardado no se puede verificar, revisá la conexión y los permisos antes de elegir otro. SavePhoenix mantiene el destino anterior hasta que elijas uno. Cambiar de cuenta y cerrar sesión siguen en el avatar.

Ejemplo de estructura — `SavePhoenix/Juego/PG-versión.zip`. Cada versión reúne todas las ubicaciones con sus identificadores, tipos y estructura interna. Los perfiles locales, de aplicaciones y de documentos quedan fuera.

Cada juego nuevo creado con Drive directo tiene identidad propia. Para recuperar su historial en otra PC, usá **Biblioteca de Drive**. Recrear el título a mano no recupera la identidad que exige la importación ZIP.

Los perfiles y destinos se guardan en SQLite local, en `%LOCALAPPDATA%\SavePhoenix\settings.sqlite3`, por usuario de Windows y equipo; la preferencia de carpeta de Drive se separa por cuenta de Google. La primera apertura importa el JSON anterior de perfiles locales si existe y lo deja intacto. No sincronices esta base entre equipos ni la adjuntes en reportes.

**Ubicaciones múltiples:** asigná a cada carpeta o archivo el mismo identificador lógico en ambos equipos (por ejemplo, «campaña» y «ajustes»). El orden y las rutas locales pueden diferir. Las copias viejas con varias ubicaciones identificadas solo por posición no se restauran en esta beta; conservá sus ZIP y verificá cualquier migración por separado. Una copia vieja de una ubicación sigue siendo compatible si coincide con el tipo de ubicación.

Al cambiar el destino no se migran automáticamente los historiales anteriores. Revisá que se hayan enviado las copias pendientes. Si ya tenías una carpeta compartida en Beta 06, conservá sus ZIP, elegí un historial local separado y usá la carpeta anterior como **Carpeta sincronizada**. Actualizá y revisá las versiones antes de continuar.

### Administrá tu cuenta de Google

Pulsá el avatar de la esquina superior derecha. En **Usuario actual** comprobá el correo confirmado y la carpeta elegida antes de sincronizar. La app recuerda el avatar por cuenta y mantiene otro para el modo local.

![Menú del avatar con una cuenta ficticia y opciones para cambiar, cerrar sesión o crear una cuenta de Google](google-account-menu.png)

*Captura de la interfaz en Linux. La cuenta y las respuestas de Google son simuladas.*

| Acción | Resultado |
| --- | --- |
| **Cambiar de cuenta de Google** | Elegí la cuenta en el navegador. Si cancelás o falla la autorización, se conserva la sesión anterior. La nueva cuenta usa su propia carpeta. Para sincronizar juegos de la anterior, volvé a esa cuenta. |
| **Cerrar sesión** | Esperá a que terminen las transferencias y confirmá. SavePhoenix bloquea la reconexión automática en esta PC e intenta quitar la credencial local de la cuenta activa. Si aparece una advertencia del almacén, el bloqueo sigue vigente. Los perfiles, las partidas y las copias locales se conservan. |
| **Crear una cuenta de Google** | Completá el registro en el sitio de Google. Después volvé a SavePhoenix y pulsá **Usuario actual → Conectar con Google**. Nunca ingreses tu contraseña en la app. |

El cierre afecta solo a SavePhoenix en esta PC. No cierra la sesión del navegador ni revoca el acceso de otros equipos.

## Recuperá una partida en otra PC

**Antes de empezar**, sincronizá el equipo de origen y cerrá el juego en ambos equipos. En la nueva PC, instalá el juego y abrí SavePhoenix con la misma cuenta de Google. En **Configuración → Google Drive → Cambiar carpeta**, elegí la carpeta que ya usabas. Crear otra con el mismo nombre genera un destino diferente.

### 1. Detectá el respaldo

Abrí **Biblioteca de Drive**. La lista consulta metadatos de la carpeta elegida y comprueba que el identificador del ZIP corresponda a la cuenta, la carpeta y el juego. Todavía no se descarga el historial ni se modifica la partida. Si dos juegos tienen el mismo título, distinguí sus identificadores. Si no sabés cuál elegir, detenete y verificá el origen.

![Biblioteca de Drive con Órbita DEMO seleccionado y el botón Vincular juego](drive-library.png)

*Captura de la app en Linux con Drive simulado y un juego ficticio. El código junto al título identifica el juego.*

### Si ya sincronizaste en esta misma PC con una versión anterior

Perfil 01 ofrece **Reparar vínculo** si al perfil le faltan identificadores locales y la cuenta, el destino, el juego y la carpeta única de Drive coinciden. Cerrá el juego, comprobá el perfil y confirmá la reparación. Solo se completan los identificadores locales. No se descargan, mueven ni restauran partidas. Si el destino o la identidad difieren, verificá la cuenta en el avatar y la carpeta en **Configuración → Google Drive**. Conservá el perfil y sus ZIP originales.

En Perfil 01, la fila se vuelve a comprobar en la misma ventana. Si falla la verificación, corregí la causa y pulsá **Actualizar**. Se comprueban de nuevo los vínculos y se borran las marcas anteriores. Actualizar no sincroniza ni restaura. Si venció la autorización, cerrá la biblioteca y volvé a conectar Google Drive. **Identidad vinculada** confirma el vínculo local. **Listo para restaurar** muestra la versión y las rutas que recibirán los archivos. Revisalas antes de confirmar. **Seleccionar todos los listos** excluye juegos bloqueados. El portable Exportacion 01 ya entregado todavía requiere cerrar y volver a abrir la biblioteca.

Si faltan descargas, cerrá la biblioteca y revisá el historial del juego. **Sincronizar y actualizar historial** puede descargar ZIP de Drive y subir ZIP locales. Usalo solo si querés ese intercambio. Si hay cambios locales o conflictos, conservá ambas versiones y revisá el historial antes de continuar.

**Restaurar una sola partida.** Una casilla gris excluye el juego de la selección masiva de versiones nuevas. Tener el ZIP en Historial no garantiza que la partida activa coincida con él. Para un juego ya vinculado con el historial completo y sin conflictos, cerrá el juego, elegí la versión por fecha UTC e identificador (la última aparece primero) y pulsá **Restaurar esta versión**. Comprobá las rutas y los cambios antes de confirmar. Si hay progreso, se crea una copia verificada en una subcarpeta local `Previa-…` del historial, fuera de la sincronización. El juego conserva la elección manual. Cancelar no modifica las partidas. También podés consultar **Historial**. Si falta configurar el ejecutable, revisá **Configurar juego**. **Steam opcional** solo configura avisos de instalación y no es necesario para recuperar partidas.

### Avisos opcionales de Steam en Windows

1. En esta revisión, elegí **Configuración → Activar avisos de Steam** con la cuenta y la carpeta correctas. El ajuste está apagado por defecto. Al activarlo, abrí **Biblioteca de Drive** y buscá la fila del respaldo correcto. Pulsá **Steam opcional · AppID**, ingresá el número que figura en la dirección de la tienda de Steam después de `/app/` y confirmá. Se guarda solo el AppID como dato adicional privado en la carpeta del juego en Drive. Para corregirlo, pulsá **Steam** junto al número, quitá la asociación y pulsá **Actualizar**. Las copias antiguas necesitan esta asociación explícita.
2. En el equipo donde querés recibir avisos, elegí la misma cuenta y carpeta y pulsá **Activar avisos de Steam** en **Configuración**. El portable Exportacion 01 anterior tenía este ajuste en la biblioteca. Usá **Desactivar avisos de Steam** para detenerla sin quitar las asociaciones.
3. Dejá SavePhoenix abierto. En reposo revisa instalaciones existentes y nuevas aproximadamente cada minuto. Los cambios de asociación hechos en otra PC pueden tardar diez minutos. Solo consulta las bibliotecas locales declaradas por Steam y los manifiestos de los AppID asociados. Requiere una instalación completa, una coincidencia única y verificación en línea. No usa títulos para emparejar juegos.
4. **Sí** abre la biblioteca con el respaldo primero, **No** descarta ese aviso para este equipo, cuenta, carpeta y asociación, y **Cancelar** lo aplaza hasta reiniciar SavePhoenix. El aviso no descarga ni aplica partidas ni abre juegos. Seguí los pasos de vinculación y revisión. Para Epic, instalaciones manuales o detección fallida, abrí la biblioteca manualmente.

### 2. Vinculá la instalación local

Pulsá **Vincular juego**. Podés cambiar el nombre local sin perder el vínculo. Elegí el ejecutable del juego en esta PC y agregá sus ubicaciones con **+ Carpeta** o **+ Archivos**. Si la ruta no aparece, consultá [Ubicaciones](UBICACIONES.md) y seleccionala manualmente. No elijas una carpeta general ni copies la ruta del otro equipo.

Usá **Cambiar ID** para igualar los identificadores y tipos de ubicación del equipo de origen. Pulsá **Guardar configuración** y confirmá los ID. El perfil empieza con **Sincronizar copias** y **Al pulsar Respaldar ahora**. La confirmación es tuya y la comprobación del contenido se hace después de descargarlo.

### Recuperación selectiva

La captura anterior muestra una versión previa de la biblioteca.

1. Al encontrar respaldos en la carpeta elegida, SavePhoenix ofrece abrir la biblioteca una vez por cuenta en este equipo. Podés rechazar la invitación y abrir **Biblioteca de Drive** más tarde. La invitación consulta solo metadatos.
2. Para cada juego **Pendiente de configurar**, vinculá la instalación como se indica arriba. Si ya tiene perfil, revisá el ejecutable y los destinos en **Configurar juego**. Cerrá la biblioteca y pulsá **Sincronizar y actualizar historial** en cada perfil vinculado. Esta operación puede enviar también copias locales pendientes. Volvé a abrir la biblioteca.
3. Todas las casillas empiezan desmarcadas. **Listo** requiere un vínculo verificado, historial coincidente, una única versión nueva compatible, juego cerrado y progreso local sin cambios. Si hay conflictos, revisá ambas versiones y conservá una copia independiente antes de decidir.
4. Marcá los juegos deseados o pulsá **Seleccionar todos los listos**. Elegí **Restaurar seleccionados**, revisá los nombres y versiones y confirmá. Mantené los juegos cerrados. La app vuelve a verificar cada juego por separado y conserva el estado anterior al aplicar.
5. Revisá cada fila antes de jugar. Si cambia la cuenta o se pierde la conexión, comprobá el destino y volvé a abrir la biblioteca. Las versiones ya aplicadas se conservan. No repitas una restauración si el perfil no se pudo guardar.

### 3. Descargá y revisá antes de aplicar

Pulsá **Sincronizar y actualizar historial**. Los ZIP llegan a la caché local. Revisá el historial y, si aparece **Versión nueva lista**, pulsá **Aplicar versión nueva** con el juego cerrado. Es el paso que puede sustituir partidas. Si en esta PC ya hay progreso, guardá primero una copia independiente.

![Historial de Órbita DEMO en la segunda PC con Versión nueva lista y Aplicar versión nueva](drive-ready.png)

*Captura de la misma prueba después de sincronizar. La partida aún no se aplicó.*

| Qué ves | Qué hacer |
| --- | --- |
| Error al verificar la biblioteca | Revisá la red, la cuenta y la carpeta. Volvé a abrir la biblioteca. |
| No hay respaldos verificables | Confirmá que el otro equipo terminó de subir. Las copias antiguas sin identidad verificable quedan fuera. Conservá sus ZIP y usá el perfil original sin migrarlo. |
| ID incompatibles o cambios locales | No fuerces el reemplazo. Comprobá las ubicaciones y protegé el progreso local. |
| Dos ramas | Sincronizá ambos equipos y revisá [Conflictos y vuelta atrás](#6-conflictos-y-vuelta-atrás) antes de elegir una rama. |

## Recuperá una partida antigua de USB o disco local

1. Configurá el juego con **una sola ubicación** y cerralo. En **Historial → Importar partida existente**, elegí la carpeta exacta de la partida antigua o un archivo si el perfil usa un archivo. No elijas la unidad completa ni la carpeta de instalación. Para un ZIP de SavePhoenix usá **Importar respaldo PG (.zip)**.
2. Revisá el juego, origen, destino y cuántos archivos se agregarían, cambiarían o retirarían. Confirmá y esperá **Copia local verificada** antes de retirar la USB. El original queda intacto. La copia sin cifrar queda en la carpeta personal, dentro de `.savephoenix-imports`, separada del historial, Drive y el envío automático.
3. En **Restaurar importada**, elegí una **Partida importada** por fecha y hora local y tamaño. Pulsá **Revisar copia** y confirmá solo si querés reemplazar **todo** el contenido indicado. Si había progreso, para volver atrás elegí **Copia anterior a restauración** en esa misma lista.
4. Comprobá el progreso. **Respaldar ahora** crea una versión normal si hay cambios. Después de restaurar, las copias al cerrar y la sincronización siguen las opciones del perfil.

Si falta la carpeta después de reinstalar, abrí el juego, guardá una vez, cerralo y comprobá el destino antes de reintentar. SavePhoenix no crea una ruta sin verificar.

Si el juego guarda en ZIP (por ejemplo, Factorio), confirmá que esos archivos son partidas nativas. SavePhoenix revisa los nombres y atributos internos y conserva el archivo entero sin descomprimirlo. No uses esta opción para paquetes de transporte. Se rechazan ZIP anidados, cifrados o con `index.json` en la raíz.

Usá solo partidas de confianza. Se rechazan enlaces, programas y datos sensibles reconocibles. El filtro no garantiza que el contenido sea seguro ni que sea compatible con el juego. No se admiten ZIP genéricos ni perfiles con varias ubicaciones.

## Llevá una versión en ZIP sin Google

Con el juego cerrado, elegí el perfil y seleccioná **una fila** de **Historial**. Pulsá **Exportar respaldo** y elegí una carpeta existente en la PC o en una unidad USB, fuera de las partidas y de los historiales. Esperá la confirmación de verificación antes de desconectar la unidad.

![Historial con la segunda de tres versiones seleccionada y los botones Exportar respaldo e Importar respaldo](portable-zip.png)

*Captura real de la interfaz en Linux con tres partidas ficticias.*

El archivo `PG-*.zip` contiene solo esa versión. No necesita los ZIP anteriores. Se conservan las rutas relativas de la partida, la fecha, las sumas de verificación y los identificadores de juego y ubicaciones para comprobar compatibilidad. Se omiten el alias del equipo, la cuenta de Google y las rutas de configuración. **El ZIP no está cifrado.** Revisá qué guarda el juego dentro de sus propios archivos antes de compartirlo. Android puede almacenar o transportar el ZIP. La restauración de partidas de PC se hace en la PC.

### Recuperá la copia en otra PC

1. Conservá el nombre del ZIP. Creá un perfil local del mismo juego, con el nombre original usado al crear el perfil, **Solo en esta PC**, historial vacío y sin sincronización. Las rutas pueden cambiar. Conservá el tipo y los ID de las ubicaciones.
2. En **Historial**, pulsá **Importar respaldo PG (.zip)** y elegí un ZIP de confianza. Confirmá la importación. Solo se agrega al historial. Si el juego, los ID o la integridad no coinciden, revisá el origen. Los ZIP antiguos sin identificador de juego no son compatibles con esta transferencia.
3. Revisá la versión importada. Para reemplazar la partida, elegí **Restaurar versión seleccionada**, comprobá las rutas y los cambios, y confirmá. Se conserva el estado anterior.

Si el historial ya tiene versiones, usá otro perfil local independiente en un equipo limpio. No borres tus copias para vaciarlo. La exportación es manual y necesita espacio temporal en la PC y en el destino.

## Copia externa al cerrar en Windows

1. Creá una carpeta para el juego en la unidad externa, fuera de las partidas, el historial y las carpetas sincronizadas. Mantené el historial local en la PC.
2. En **Automatización**, elegí el ejecutable y activá el respaldo al cerrar. Para jugar desde Steam u otro acceso, activá la detección. Sin detección, iniciá el juego desde SavePhoenix.
3. Pulsá **Copia externa al cerrar**, elegí la carpeta existente y confirmá el juego y la ruta. Dejá SavePhoenix abierto. Al cerrar, primero verifica la copia local. Después exporta un ZIP independiente en segundo plano. Esperá la confirmación antes de retirar la unidad.
4. **Copia externa pendiente** indica que falta completar al menos una versión. Reconectá la misma unidad, comprobá la carpeta y dejá espacio libre en ambos discos. Con los juegos cerrados, SavePhoenix reintenta unos 30 segundos después de un fallo. Los pendientes se guardan al reiniciar. Para desactivar, pulsá el mismo botón y confirmá. Se olvida la cola y se conservan los archivos.

El portable usa el identificador de volumen de Windows. Puede cambiar la letra. Otra unidad con la letra anterior no sirve. Si cambia el identificador al formatear, volvé a configurar el destino. Se requiere una unidad local con letra al elegirla y Python 3.12 o superior si ejecutás el código fuente. No se crean carpetas ausentes. Evitá enlaces y ubicaciones de red.

Los ZIP no están cifrados. Se verifican antes de publicarse, sin reemplazar versiones existentes. Una desconexión brusca puede dejar un archivo `.partial` que no se usa para restaurar. Si la versión local está dañada o tiene nombres de archivo restringidos, revisala con **Exportar respaldo**. Drive y la exportación manual funcionan por separado. Para recuperar el progreso usá **Importar respaldo PG (.zip)** como se explica arriba.

## 5. Jugá y cambiá de equipo

1. Dejá SavePhoenix abierto o minimizado y abrí el juego desde Steam, Epic, GOG o tu acceso habitual.
2. Verificá «Juego detectado» en la primera prueba. Cerrá el juego al terminar. El monitor comprueba los procesos cada 3,5 segundos y espera al menos 7 segundos de ausencia confirmada. Si otra instancia sigue abierta, espera.
3. El respaldo se verifica en local primero. Una copia pendiente se reintenta en reposo. No apagues la PC hasta confirmar la subida si querés continuar inmediatamente en otro equipo.
4. **Antes de abrir el juego en la Legion Go**, revisá SavePhoenix. En modo automático comprueba el destino en reposo, normalmente cada 90 segundos. Para adelantar la revisión, pulsá **Sincronizar y actualizar historial**.
5. Cuando veas **Versión nueva lista**, pulsá **Aplicar versión nueva**. Solo se aplica si la partida local sigue sin cambios respecto de la base registrada o es una ubicación inicial vacía. Si accediste al juego antes, cerralo y revisá el historial. Detectar un juego abierto nunca inicia la sustitución de la partida.

## 6. Conflictos y vuelta atrás

| Situación | Acción segura |
| --- | --- |
| Avanzaste sin conexión | Mantené la copia local. Cuando vuelva la conexión, esperá el reintento o sincronizá. |
| Hay cambios locales sin respaldar | Primero respaldá en ese dispositivo. Sincronizá los dos. No fuerces una restauración para ocultar el aviso. |
| Hay dos ramas | Cerrá ambos juegos y terminá las dos sincronizaciones. Seleccioná una fila marcada **Rama** y pulsá **Continuar desde esta rama** en un solo equipo. Se conserva el historial de ambas y se crea una versión de continuación. No se combinan archivos. |
| Querés probar otra ruta del juego | En **Automatización**, iniciá el modo de prueba y pausá por separado Steam Cloud u otros servicios del juego. Al terminar, elegí volver o conservar. No afecta logros ni datos de servidores. |
| Hubo un cierre brusco | Con el juego cerrado, volvé a acceder al perfil. No borres archivos .savephoenix ni carpetas .previa o .interrumpida. Si hay un aviso de recuperación pendiente, guardá una copia independiente antes de intervenir. |

Una restauración manual detiene la sustitución automática al iniciar desde SavePhoenix hasta que haya otro respaldo con cambios o vuelvas a activar esa opción. Los ZIP no están cifrados, no se eliminan automáticamente y pueden depender de otras versiones del historial.

## 7. Si algo falla

Pulsá **Reportar fallo** o [abrí el formulario](https://github.com/acxel007/SavePhoenix/issues/new?template=fallo.yml). Usá nombres ficticios y contá qué esperabas y qué ocurrió. El formulario es público. No adjuntes partidas, perfiles, correos, capturas con rutas personales, archivos de credenciales ni tokens.

Seguí el [autodiagnóstico con PowerShell](PRUEBA-RAPIDA.md#autodiagnóstico-del-portable-de-desarrollo). Verificá salida, versión, hora UTC y PASS. Esta comprobación no inicia sesión en Google.

## Informe de diagnóstico privado

Con el juego cerrado, pulsá **Reportar fallo**. Podés revisar el diagnóstico, agregar hasta tres fotos PNG o JPG de hasta 5 MiB cada una y explicar qué pasó. El ZIP incluye solo texto por defecto. Para incluir originales, marcá la casilla en la vista previa después de revisar los datos visibles y los metadatos EXIF, que pueden revelar tu ubicación. El diagnóstico no agrega partidas, rutas, identificadores de Drive ni credenciales. **Revisar y exportar** crea un ZIP local. No se envía solo. Si tenés una dirección de soporte, **Abrir borrador de correo** abre tu cliente de correo; adjuntá vos el ZIP revisado y decidí si enviarlo. El formulario de GitHub es público.

En **Revisar y exportar**, comprobá el comentario en `diagnostico.txt`. Si activaste las métricas y hay datos, abrí la pestaña **Métricas locales** para revisar `metricas.json`. Solo se incluye si marcás su casilla, independiente de las fotos. Si las métricas aprobadas cambian, volvé a revisar antes de guardar. Usá una carpeta local sin sincronización. Borrar o desactivar métricas no elimina los ZIP exportados. El informe mínimo de interrupción nunca incluye métricas.

**Dónde guardar el informe.** Elegí una carpeta local sin sincronización, fuera de partidas, importaciones, historiales y destinos de copia. Esta comprobación se aplica al ZIP normal, al de interrupción y al JSON de métricas. Si una unidad externa configurada está desconectada o no se puede verificar, conectá la unidad correcta o revisá el destino antes de reintentar. SavePhoenix no detecta todos los sincronizadores externos. No hay buzón configurado ni envío automático.

## Métricas locales opcionales

Para detectar pasos lentos, activá las métricas antes de agregar o configurar un juego. Cerrar las opciones descarta el aviso durante esta sesión. Si necesitás ayuda, usá **Reportar fallo** en la ventana principal incluso si rechazaste la invitación. El resumen nunca se adjunta automáticamente.

En **Beta privada - Perfil 01**, el consentimiento de métricas y los contadores duran solo durante la sesión. Al volver a abrir SavePhoenix, el aviso reaparece con las métricas apagadas aunque las hubieras activado antes. Exportar guarda un archivo local y no envía el resumen a nadie. Podés ignorar el aviso, elegir **Ahora no** o entrar a **Ver opciones**. También podés abrir **Configuración → Métricas locales**. **Activar esta sesión** solo cuenta las acciones posteriores. Cerrar el diálogo sin activar te permite seguir usando todas las funciones.

Se agrupan hasta 1000 acciones manuales en memoria. El resumen incluye la versión de la app y, por fila, una operación, un resultado, un rango de duración y la cantidad. Los códigos son `add` (agregar juego), `configure` (editarlo), `backup` (respaldar), `sync` (sincronizar o actualizar historial), `restore` (restaurar) e `import` (importar). Los resultados son `ok`, `error` y `cancel`. Una restauración en lote cuenta como una acción y cualquier fallo u omisión cuenta como error.

La duración incluye el tiempo de decisión en los diálogos de la operación. Para agregar un juego empieza al elegir Juego. Los rangos son menos de 1 segundo, de 1 a menos de 5, de 5 a menos de 30, de 30 a menos de 120 y 120 o más. No se mide el tiempo de juego ni las tareas automáticas. No se registran nombres, identificadores, rutas, cuentas, mensajes de error, capturas ni horas exactas.

**Borrar métricas** vacía el resumen y permite seguir contando. **Dejar apagadas y borrar** también detiene la medición. Salir de la aplicación descarta los datos. Minimizarla mantiene la sesión abierta. No se envía nada y adjuntar el resumen al informe de fallos es opcional. Para conservar el JSON de la vista previa, pulsá **Exportar resumen**, elegí un archivo nuevo fuera de las partidas y respaldos en una carpeta local sin sincronización y confirmá. Los archivos exportados se borran por separado.

## Posible cierre inesperado

Al abrir SavePhoenix, un marcador local puede indicar que una sesión no terminó normalmente. No identifica la causa. Si la app arranca minimizada, el aviso espera a que vuelvas a la ventana.

- **Revisar informe** muestra la versión actual y el código `POSSIBLE_UNCLEAN_EXIT`. Guardar crea un ZIP local de texto y quita el aviso. Nada se envía.
- **Posponer** o cerrar conserva un único aviso para el próximo inicio. **Descartar aviso** lo quita sin exportar.
- Para añadir detalles por decisión propia, abrí **Reportar fallo** por separado.

El marcador solo guarda el estado. Si no se puede leer o actualizar, la detección puede fallar. Un fallo de inicio puede dejar un código genérico y la versión en `startup-error-v1.txt`. La app no lee ni adjunta registros anteriores.

## Copiar la biblioteca de Drive a USB

1. Cerrá los juegos. Con la cuenta y la carpeta de Drive correctas, abrí **Biblioteca de Drive → Exportar biblioteca a USB**. No hace falta marcar juegos. Se incluyen todas las versiones verificables de los juegos listados, incluso ramas y juegos sin configurar aquí. El progreso que todavía no llegó a Drive queda fuera.
2. Verificá el nombre de la cuenta en **Usuario actual → Editar nombre** antes de exportar. Usá hasta 24 caracteres sin correo ni rutas. Creá o elegí una subcarpeta privada dentro del USB. Evitá la raíz de la unidad, partidas, historiales y carpetas sincronizadas. Confirmá la cantidad de juegos y el destino. Los ZIP originales no están cifrados y pueden contener datos personales. No compartas la carpeta.
3. Esperá el resultado antes de retirar la unidad. **Cancelar** puede esperar a que termine una lectura. Se conservan los ZIP verificados si se interrumpe. El aviso separa omisiones por privacidad de entradas inválidas o duplicadas. Revisá esas versiones en Drive antes de reintentar. Si falta espacio, hay un archivo demasiado grande para FAT32 o la unidad se desconecta, revisá el resultado y repetí en un destino adecuado. Cada intento usa una carpeta nueva.
4. Encontrarás `SavePhoenix/Luna-fecha-hora-sufijo/Juego-ID/versions/PG-….zip`. Para recuperar una versión, usá la importación PG con un perfil local manual compatible, clave de juego y ubicaciones coincidentes e historial vacío. Revisá y confirmá la restauración por separado.

La bitácora `index.json` junto a las carpetas de juegos indica el formato (`schema: 1`), si terminó (`complete`) y los archivos verificados (`archives`). Si falta o indica false, tratá la exportación como incompleta. Cada entrada incluye nombre de carpeta, clave PG, versión fechada, ruta relativa, SHA-256 y ranuras lógicas. La pista `hint` solo propone una raíz y ruta del catálogo para una carpeta única asociada a un título conocido. Nunca uses la bitácora como autorización para escribir. En otra PC, usá **Buscar partidas conocidas** y confirmá la ubicación local o elegila manualmente. Esta versión no importa la bitácora ni modifica los ZIP o los guardados activos.
