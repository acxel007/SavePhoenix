# SavePhoenix · Beta privada - Rescate 01 · Windows x64

**Cambios de Rescate 01.** Agregar abre directamente el formulario de juego. En Biblioteca de Drive podés elegir y confirmar una versión actual o anterior disponible en el historial local, aunque la casilla de versiones nuevas esté gris. Configuración muestra por separado el registro de inicio y el permiso de Windows.

**Esta rama contiene código y guías.** El botón verde **Code → Download ZIP** descarga el código fuente. No hay instalador público en esta rama. Para probar la app, extraé `SavePhoenix-BetaPrivada-Rescate01-Windows-x64.zip` y abrí `SavePhoenix.exe`.

Podés respaldar manualmente sin ejecutable. El historial local se crea automáticamente. Si ya tiene copias, la importación PG avisa antes de abrir el selector. Para recuperar una versión de ese historial, elegila y pulsá **Restaurar versión seleccionada**. Nunca vacíes el historial para importar.

Los ZIP de respaldo PG solo admiten entradas sin cifrar de tipo STORED o DEFLATED. Esta comprobación no modifica copias existentes ni añade límites de tamaño a las partidas.

Si se interrumpe una comprobación de procesos, el monitor vuelve a esperar un cierre confirmado. El informe local distingue errores del monitor y del respaldo automático. Si falla el guardado del perfil, el reintento reutiliza el ZIP verificado si la partida sigue igual. También se corrigió un cierre intermitente al volver a abrir la Biblioteca de Drive.

[Kit de prueba privada para voluntarios · 10–15 min](docs/voluntarios/TESTERS-PRIVADOS.md)

**Conservación de partidas.** Antes de importar o restaurar, SavePhoenix rechaza índices PG dañados o duplicados y rutas ambiguas. El límite de 16 MiB se aplica solo a `index.json`. Si se interrumpe una restauración con varias ubicaciones, se comprueban el registro, los destinos y las copias previas antes de mover archivos durante la recuperación. Si falla esa comprobación, mantené el juego cerrado, conservá los archivos y el registro y restablecé el acceso a todas las ubicaciones antes de reintentar.

**Siete idiomas** · Español · English · Português (Brasil) · Français · Deutsch · 简体中文 · 日本語

En Linux, con un juego simulado activo, el promedio fue de 0,29–0,72 % de un núcleo según la cantidad de perfiles y unos 33 MiB de memoria residente. Con el juego activo o su estado incierto no hubo operaciones de ZIP, respaldo, copia, sincronización ni red. Falta medir en Windows y Legion Go. Las capturas pueden mostrar versiones anteriores.

En **Buscar partidas conocidas → Elegir por nombre sin Steam** podés elegir entre Stardew Valley, Factorio, Cyberpunk 2077, The Witcher 3, Hades II, Fallout 4, Baldur's Gate 3 (Public), Skyrim (2011), Hades y Transistor. El catálogo incluye diez títulos. Revisá la ruta sugerida para las partidas. Para otros juegos usá **+ Carpeta** o **+ Archivos**. Si Drive pide autorización, comprobá el ZIP local, volvé a conectar la misma cuenta y revisá la carpeta antes de sincronizar.

**Voluntarios de la beta.** Usá copias locales o USB sin conectar Google. El paquete estándar no incluye cliente OAuth. No pidas ni compartas el JSON, tokens ni credenciales.

**Solo para el mantenedor autorizado.** Si falta el cliente, elegí **Configuración → Google Drive → Importar cliente OAuth de Google** y seleccioná el JSON original de escritorio sin renombrarlo. No lo incluyas en paquetes para terceros. Al actualizar en el mismo usuario de Windows se conservan los perfiles y el cliente local ya importado. Si cambiás de cliente, volvé a autorizar la misma cuenta y verificá el destino. En External/Testing, el token de actualización de Drive vence a los 7 días.

**Rescate 01** permite revisar informes locales y adjuntar fotos o métricas por separado. No hay buzón configurado ni envíos automáticos. Google-Test es exclusivo del mantenedor autorizado. Queda pendiente la prueba física en Windows.

[**Prueba rápida · Rescate 01**](docs/PRUEBA-RAPIDA.md) · [**Guía paso a paso para PC y Legion Go**](docs/GUIA.md) · [Prueba privada PC ↔ Legion Go y USB](docs/PRUEBAS.md)

**Español** · [English](README.en.md) · [Português](README.pt.md) · [Français](docs/GUIDE.fr.md) · [Deutsch](docs/GUIDE.de.md) · [简体中文](docs/GUIDE.zh-CN.md) · [日本語](docs/GUIDE.ja.md)

Respalda partidas de PC, conserva versiones anteriores y permite mover el progreso entre una computadora y una Legion Go.

SavePhoenix también funciona con juegos instalados manualmente si elegís su ejecutable real y sus archivos de guardado. Copia partidas; no cambia la licencia ni modifica el juego.

## Código y soporte

- **Código fuente de GitHub:** **Code → Download ZIP** descarga el código, no el ejecutable. Para ejecutarlo desde el código, usá Python 3.11 o posterior con Tcl/Tk y abrí `Iniciar.cmd`.
- **Compilar el portable:** seguí la [guía de compilación](build_windows/README.md), con versiones y huellas verificadas de las dependencias.
- **Reportar un fallo:** usá **Reportar fallo** en la aplicación o [abrí un issue público](https://github.com/acxel007/SavePhoenix/issues/new) con el resultado esperado, lo que ocurrió, tu versión de Windows y los pasos. No adjuntes partidas, perfiles, credenciales ni capturas con correos.

## Empezá por una partida de prueba

1. **Extraé todo el ZIP portable** a una carpeta que podás conservar. Abrí **SavePhoenix.exe** desde esa carpeta. No necesita instalar Python. No muevas el .exe separado de sus carpetas.
2. Creá dos carpetas **fuera del ZIP y de la carpeta de la aplicación**: `PartidaDemo` y `CopiasDemo`. En la primera creá un archivo de texto que diga «Nivel 1».
3. En **Agregar juego**, elegí las carpetas y llamalo «Demo». Pulsá **Respaldar ahora**. Cambiá el texto a «Nivel 2» y volvé a respaldar.
4. Con el juego cerrado, elegí la primera copia en el historial y pulsá **Restaurar versión seleccionada**. El texto debería volver a «Nivel 1». El avance anterior queda en una carpeta hermana `.previa-…`.

**Antes de usar partidas reales**, conservá una copia independiente y cerrá el juego. Restaurar reemplaza la carpeta de partidas completa. Usá una carpeta exclusiva por juego, no Documentos, tu perfil ni toda la instalación del juego.

## Respaldo automático sin abrir el juego desde SavePhoenix

1. Agregá el juego y elegí su carpeta de partidas y su destino de copias.
2. En **Automatización**, pulsá **Elegir ejecutable del juego** y seleccioná el **.exe real del juego**, no `Steam.exe`, Epic ni un acceso directo. En Steam podés encontrar la carpeta desde las propiedades del juego.
3. Elegí **Automático al cerrar** en **Configurar juego** y dejá SavePhoenix abierto o minimizado. Entrá al juego como de costumbre. Al cerrar todas sus ventanas, SavePhoenix espera unos segundos, verifica que el proceso terminó y crea la copia. Si vinculaste Drive, puede subir la copia en segundo plano; sin conexión conserva el respaldo local.
4. Pulsá **Configuración → Inicio con Windows** y confirmá la activación en SavePhoenix para que se abra minimizado cuando iniciás sesión. La opción es reversible y no requiere permisos de administrador. Para activarla, guardá antes la app en una carpeta permanente.

Mientras un juego detectado está abierto, SavePhoenix solo comprueba de vez en cuando si el proceso sigue activo. Deja las nuevas copias y subidas para cuando los juegos vigilados estén cerrados. Si una subida empezó antes de que volvieras a jugar, puede terminar en segundo plano.

**Respaldo y restauración son distintos.** Si abrís un juego por fuera, SavePhoenix no reemplaza tu partida tras detectar su arranque: el juego ya podría estar leyendo o escribiendo. Cuando veas **Versión nueva lista**, pulsá **Aplicar versión nueva** con el juego cerrado. El modo de abrirlo desde SavePhoenix sigue disponible si querés que revise una copia antes de lanzarlo. No cierres SavePhoenix por completo si querés que siga detectando juegos.

## De la PC a la Legion Go

- **Carpeta sincronizada:** podés usar una carpeta de Google Drive para escritorio disponible sin conexión. Indicá la carpeta compartida en **Carpeta sincronizada**. Usá una distinta por juego y mantené el historial local en otra ubicación. Esperá a que Drive termine antes de cambiar de equipo.
- **Conflictos:** si avanzaste en los dos equipos, sincronizá ambos historiales con los juegos cerrados. Elegí **Usar esta versión y resolver conflicto** en un solo equipo. Se conserva el historial de ambas ramas, pero los avances no se mezclan dentro del juego.

### Google Drive directo (opcional)

1. Verificá la configuración local de Drive indicada al inicio. Si ya importaste un cliente propio, se conserva su prioridad.
2. Pulsá **Conectar con Google** una vez por dispositivo y autorizá en el navegador. La app intenta reconectar en segundo plano al abrirse. Si Google vence o revoca el permiso, volvé a vincular manualmente. La credencial de sesión queda en el Administrador de credenciales de Windows; no en SQLite.
3. Abrí **Configuración → Google Drive** y seleccioná una carpeta disponible para la app o creá una. Por el permiso `drive.file`, no se listan todas las carpetas de Mi unidad. Elegí la misma carpeta en ambos equipos. Activá **Google Drive directo** en el equipo de origen. En el segundo, vinculá el respaldo desde **Biblioteca de Drive**.
4. **Si ya usabas Drive en otra beta**, sincronizá primero con el destino viejo y conservá sus ZIP. Al elegir otro destino, editá cada perfil y aceptá el cambio explícitamente; las copias anteriores no se borran. Sincronizá de nuevo y verificá el historial en el segundo dispositivo antes de usar partidas reales.

Los perfiles y destinos se guardan en SQLite local, en `%LOCALAPPDATA%\SavePhoenix\settings.sqlite3`, por usuario de Windows y equipo; la preferencia de carpeta de Drive se separa por cuenta de Google. La primera apertura importa el JSON anterior de perfiles locales si existe y lo deja intacto. No sincronices esta base entre equipos ni la adjuntes en reportes.

**Ubicaciones múltiples:** asigná a cada carpeta o archivo el mismo identificador lógico en ambos equipos (por ejemplo, «campaña» y «ajustes»). El orden y las rutas locales pueden diferir. Las copias viejas con varias ubicaciones identificadas solo por posición no se restauran en esta beta; conservá sus ZIP y verificá cualquier migración por separado. Una copia vieja de una ubicación sigue siendo compatible si coincide con el tipo de ubicación.

## Automatización y recuperación

- La revisión y restauración **antes de abrir** es una opción del lanzamiento desde SavePhoenix. El respaldo **después del cierre** también puede funcionar sin usar su lanzador, con la detección del ejecutable activada.
- Tras **restaurar a mano**, se respeta tu elección: el inicio automático no vuelve a aplicar otra copia encima. Esa pausa termina al crear un respaldo nuevo o al desactivar y reactivar la restauración automática.
- Si Drive no está disponible y ya tenés una partida local, la app puede ofrecerte jugar sin descargar. Tu respaldo se crea localmente antes del intento de subirlo. Volvé a sincronizar cuando haya conexión.
- Si el proceso se cierra entre los dos movimientos de una restauración, SavePhoenix intenta recuperar la carpeta anterior al volver a acceder al perfil. No borres carpetas `.previa-…` hasta revisar tu partida.
- Para experimentar, usá **Crear respaldo e iniciar modo de prueba**. Pausá Steam Cloud u otras nubes de ese juego por separado. El modo no revierte logros ni datos guardados en servidores.

Las copias no se cifran ni se borran automáticamente. No borres ZIP sueltos del historial: las versiones nuevas pueden depender de versiones anteriores. No compartás tus partidas, credenciales ni el archivo de perfiles cuando reportés un fallo.

## Código y verificaciones

En la versión de código fuente, `Iniciar.cmd` abre la interfaz con Python 3.11 o posterior; `Revisar.cmd` corre las pruebas. Incluyen dos equipos simulados, conflictos, restauración interrumpida, transferencias interrumpidas e idiomas (español, inglés, portugués, francés, alemán, chino simplificado y japonés). La primera prueba en Windows real debe usar datos ficticios. No se necesita iniciar sesión en Google para el modo local.
