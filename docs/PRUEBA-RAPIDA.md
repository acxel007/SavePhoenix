# SavePhoenix · Beta privada - Rescate 01 · Prueba rápida

**Rescate 01.** Probá un nombre ficticio en el primer paso del tutorial y pulsá Siguiente. Reiniciá y comprobalo en el avatar → **Usuario actual → Editar nombre**. Dejalo vacío para omitirlo en el primer inicio. Cada cuenta y el modo local guardan nombres independientes. Solo el mantenedor autorizado prueba **Usuario actual → Conectar con Google** y comprueba el nombre de esa cuenta en la confirmación de exportación USB. En una cuenta de prueba nueva, comprobá que aparezca el nombre local como sugerencia. Cambialo y pulsá **Guardar nombre**. En otra, elegí **Omitir**. Al reconectar no debe repetirse la pregunta ni cambiar el nombre local.

Cuando tengas el portable **`SavePhoenix-BetaPrivada-Rescate01-Windows-x64.zip`**, extraelo completo en una carpeta nueva y abrí `SavePhoenix.exe`. Verificá que la ventana muestre **Beta privada - Rescate 01**. **Code → Download ZIP** en GitHub descarga el código fuente. El paquete estándar no incluye configuración de Google. La variante `SavePhoenix-BetaPrivada-Rescate01-Google-Test-Windows-x64.zip` es solo para pruebas autorizadas del mantenedor y no se distribuye.

Podés respaldar manualmente sin ejecutable. El historial local se crea automáticamente. Si ya tiene copias, la importación PG avisa antes de abrir el selector. Para recuperar una versión de ese historial, elegila y pulsá **Restaurar versión seleccionada**. Nunca vacíes el historial para importar.

Los ZIP de respaldo PG solo admiten entradas sin cifrar de tipo STORED o DEFLATED. Esta comprobación no modifica copias existentes ni añade límites de tamaño a las partidas.

Si se interrumpe una comprobación de procesos, el monitor vuelve a esperar un cierre confirmado. El informe local distingue errores del monitor y del respaldo automático. Si falla el guardado del perfil, el reintento reutiliza el ZIP verificado si la partida sigue igual. También se corrigió un cierre intermitente al volver a abrir la Biblioteca de Drive.

[Kit para voluntarios](voluntarios/TESTERS-PRIVADOS.md) · [English test kit](voluntarios/TESTERS-PRIVADOS.en.md)

Abrí un solo SavePhoenix a la vez. Extraer el ZIP en otra carpeta no borra las preferencias guardadas; para probar como usuario nuevo, usá otro perfil de Windows. Empezá con archivos inventados fuera de carpetas sincronizadas. Los ZIP de respaldo no están cifrados.

En Linux, con un juego simulado activo, el promedio fue de 0,29–0,72 % de un núcleo según la cantidad de perfiles y unos 33 MiB de memoria residente. Con el juego activo o su estado incierto no hubo operaciones de ZIP, respaldo, copia, sincronización ni red. Falta medir en Windows y Legion Go. [Resultados de laboratorio](PRUEBAS.md). Las capturas de las guías pueden mostrar ediciones anteriores.

## Antes de jugar · Rescate 01

1. En un perfil de Windows de prueba, leé ambos borradores beta-2. Salí sin aceptar y comprobá que vuelven a aparecer. La importación de perfiles antiguos debe esperar a la aceptación.
2. Solo si aceptás, marcá la casilla y confirmá. Cerrá el primer tutorial con la X. La app debe salir, sin iniciar la detección ni Google. Al abrir de nuevo vuelve el tutorial, sin repetir la aceptación.
3. Probá Atrás y Siguiente. Usá Omitir o Terminar y volvé a abrir. Esperá **Agregar juego** en la biblioteca vacía o el historial si ya tenés perfiles. En **Configuración** revisá el texto en modo lectura. Las métricas siguen apagadas.
4. Repetí el tutorial desde Configuración. Cerralo antes de jugar porque pausa la detección y la sincronización. La X en esta repetición usa el cierre normal de la app.

## Autodiagnóstico del portable de desarrollo

Usá solo el portable **Rescate 01** para esta comprobación. Descartá cualquier PASS de otra ejecución o versión, incluido el de Perfil 01. La hora UTC debe quedar entre el inicio y el fin de esta prueba. Falta validar el procedimiento en Windows físico.

Extraé el paquete completo en una carpeta nueva. Abrí PowerShell allí y ejecutá una sola prueba a la vez. El proceso espera al lanzador y comprueba el resultado de esa ejecución. El ejemplo usa la versión de esta rama.

```powershell
& {
$ErrorActionPreference = "Stop"
$inicio = [DateTimeOffset]::UtcNow
$p = Start-Process -FilePath '.\SavePhoenix.exe' -ArgumentList '--self-test' -PassThru -Wait -ErrorAction Stop
$fin = [DateTimeOffset]::UtcNow
$archivo = Join-Path $env:LOCALAPPDATA 'SavePhoenix\self-test.txt'
if ($p.ExitCode -ne 0) { throw "Prueba no aprobada. Salida $($p.ExitCode). Descartá cualquier PASS anterior." }
$lineas = @(Get-Content -LiteralPath $archivo -Encoding UTF8 -ErrorAction Stop)
if ($lineas.Count -ne 4 -or $lineas[0] -cne 'SavePhoenix self-test v1' -or
    $lineas[1] -cne 'Version: Beta privada - Rescate 01' -or
    $lineas[2] -cnotmatch '^UTC: (\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{6}Z)$' -or
    $lineas[3] -cne 'Status: PASS') { throw 'Informe ausente, incompatible o sin aprobación.' }
$hora = [DateTimeOffset]::Parse($lineas[2].Substring(5), [Globalization.CultureInfo]::InvariantCulture)
if ($hora -lt $inicio -or $hora -gt $fin) { throw 'El informe no corresponde a esta ejecución.' }
$lineas
}
```

Solo aprobá si el bloque termina sin errores, con salida 0 y **PASS** de la versión y hora UTC esperadas. **STARTED** indica que no hay resultado final. **FAIL** identifica la etapa que falló (`STARTUP`, `MONITOR`, `SQLITE`, `BACKUP` o `TK`). Ante un aviso de escritura o si el lanzador no arranca, ignorá el informe anterior. Anotá solo la versión, el código de salida y la categoría de un informe nuevo. La prueba usa un perfil y una partida ficticios temporales, sin iniciar sesión en Google.

## Recorrido de 10–15 minutos · PC ↔ Legion Go por USB

Prueba pendiente en Windows físico. El tiempo es orientativo con ambos equipos preparados. Usá perfiles de prueba nuevos, una USB con espacio y solo datos descartables. Podés hacer los dos primeros pasos en una sola PC.

1. **PC · 4 min.** Seguí el [mínimo local](#mínimo-sin-google-usb-ni-juegos-instalados) para crear dos versiones de Demo. Verificá que cancelar conserve «Nivel 2» y restaurar devuelva «Nivel 1». Pulsá **Recuperación y USB → Importar ZIP de SavePhoenix** en el perfil que ya tiene dos versiones. Debe aparecer el aviso de historial ocupado sin abrir el selector. Cerrá el aviso y verificá que ambas versiones sigan ahí.
2. **USB · 2 min.** En Historial, seleccioná la copia de «Nivel 2» por fecha. Usá **Recuperación y USB → Exportar respaldo** en una carpeta vacía de la USB. Esperá la confirmación y expulsá la unidad de forma segura. El archivo debe llamarse `PG-…zip` y el texto de la PC debe seguir en «Nivel 1».
3. **Legion Go · 4 min.** Creá un perfil de juego local manual «Demo» con una carpeta de prueba distinta que contenga `nivel.txt` con «Inicio». Usá **Cambiar ID** para que la carpeta tenga el mismo ID que en la PC (`DemoNivel` si conservaste el predeterminado). Dejá el historial vacío y cerrá el editor. Usá **Recuperación y USB → Importar ZIP de SavePhoenix** desde la USB. Verificá que siga «Inicio». En Historial seleccioná la versión importada, revisá el destino y confirmá la restauración con el juego cerrado. Comprobá «Nivel 2» y conservá el original USB.
4. **Vuelta opcional · 5 min.** En la Legion Go guardá «Nivel 3», cerrá el editor, respaldá y exportá esa versión a otra carpeta de la USB. En la PC usá un segundo usuario de Windows ya preparado, con un perfil manual nuevo «Demo», el mismo ID y el historial vacío. Importá, revisá y restaurá como en el paso 3. Verificá «Nivel 3» y que las copias del primer usuario sigan intactas. Si no tenés ese entorno, dejá la vuelta pendiente. Nunca vacíes un historial para importar.

Anotá los resultados. Los ensayos de Drive, copia externa automática e [informes](#métricas-e-informes) se hacen por separado.

## Mínimo sin Google, USB ni juegos instalados

1. En un disco local, fuera de la aplicación y de carpetas sincronizadas, creá una carpeta exclusiva llamada `DemoNivel`. Guardá adentro `nivel.txt` con «Nivel 1» y cerrá el editor.
2. Pulsá **Agregar juego** en el centro (o **Agregar** en el lateral) y poné «Demo». En **1. Dónde guarda el juego sus partidas**, usá **+ Carpeta** y elegí `DemoNivel`. Elegí **Al pulsar Respaldar ahora** para el momento de la copia y **Solo en esta PC** como destino. Dejá el historial local predeterminado y guardá. **Esperado:** aparece el perfil sin pedir ejecutable ni cuenta.
3. Pulsá **Respaldar ahora**. Si no vinculaste un ejecutable, confirmá que el juego está cerrado. Cambiá el texto a «Nivel 2», cerrá el editor y volvé a respaldar. **Esperado** — dos versiones en Historial.
4. Seleccioná la primera copia por fecha y pulsá **Restaurar versión seleccionada**. Cancelá y comprobá «Nivel 2». Repetí y confirmá tras revisar el destino y comprobar que el juego está cerrado. **Esperado** — vuelve «Nivel 1», queda una carpeta hermana con sufijo `.previa-…` que contiene «Nivel 2» y siguen las dos versiones.

Si esto falla, conservá los archivos y anotá en qué paso ocurrió. El resto es opcional.

## Ventana en la Legion Go

Con la escala que usás normalmente, probá **Ventana media → Pantalla completa (F11) → Ventana media**. Comprobá que el estado del respaldo al pie y los botones principales sigan visibles. Si algo queda cortado, anotá la resolución y la escala de Windows.

## Comprobaciones de Rescate 01

- Pulsá **Agregar**. Debe abrirse el formulario de juego sin elegir categoría. Cancelá y comprobá que la lista no cambió. Si ya tenías perfiles ficticios de aplicaciones o documentos, comprobá que conservan su historial. No se crean perfiles nuevos de esos tipos.
- En **Configuración → Inicio con Windows**, revisá el comando antes de aceptar. Cerrá SavePhoenix y reiniciá Windows para comprobar si se abre minimizado. Después desactivá la opción y repetí la prueba. Registrar la entrada no quita un bloqueo de Windows.
- Solo para el mantenedor autorizado con datos ficticios y el juego cerrado. En Biblioteca de Drive elegí una versión disponible, marcá el juego y pulsá **Restaurar seleccionados**. Revisá fecha y destino. Cancelá y verificá que el progreso sigue intacto. Repetí con confirmación y comprobá el progreso y la copia previa. La selección masiva sigue reservada a versiones nuevas elegibles.

## Idiomas y búsqueda opcional

Cambiá el idioma en la parte superior. Probá Español, English, Português (Brasil), Français, Deutsch, 简体中文 y 日本語. Al reiniciar debe mantenerse la última elección.

En **Agregar → Buscar partidas conocidas**, se abre un menú sin consultar Steam. Cancelá y verificá que tus campos sigan intactos. Volvé a abrirlo. Con **Elegir por nombre sin Steam** elegí uno de los diez títulos de Rescate 01 (Stardew Valley, Factorio, Cyberpunk 2077, The Witcher 3, Hades II, Fallout 4, Baldur's Gate 3 (Public), Skyrim (2011), Hades y Transistor) y pulsá **Buscar carpeta**. Revisá ruta y fuente. Cancelá sin guardar. Una carpeta antigua no prueba que el juego siga instalado. Si no hay coincidencias, usá **+ Carpeta** o **+ Archivos**.

Solo si usás Steam, probá **Buscar juegos instalados en Steam (opcional)**. La opción avanzada revisa también carpetas locales. Podés agregar un juego sin usar ninguna búsqueda.

## Juego fuera de Steam

1. Usá un juego de prueba instalado manualmente, con una partida descartable y sin nube propia. Vinculá su ejecutable real y su carpeta específica. Elegí **Automático al cerrar** y dejá SavePhoenix abierto.
2. Iniciá desde el acceso habitual, guardá y cerrá todas las instancias. Esperá unos segundos. **Esperado** — detecta la ejecución y, tras confirmar el cierre estable, crea una versión local si hubo cambios.

## ZIP y USB

1. Seleccioná una versión de Demo y pulsá **Recuperación y USB → Exportar respaldo** hacia una carpeta separada. Esperá la confirmación. **Esperado** — un ZIP verificable y el texto actual sin cambios.
2. En otro usuario de prueba o PC, creá el mismo perfil de juego manual con el mismo nombre, tipo e identificadores y un historial vacío. Elegí la categoría original. Un ZIP de Juego no se importa en Archivos/documentos aunque ambos perfiles se llamen «Demo». Seleccioná otra carpeta de prueba. **Recuperación y USB → Importar ZIP de SavePhoenix** agrega la versión. Comprobá que el texto solo cambia al restaurar explícitamente.
3. Para el juego con ejecutable, elegí **Automatización → Copia externa al cerrar** y una carpeta en la unidad A. Expulsala mientras esté inactiva. Guardá otro avance y cerrá el juego. **Esperado** — copia local y envío pendiente. Si tenés otra unidad B con la misma letra, verificá que no reciba nada. Reconectá A, dejá el juego cerrado y esperá la confirmación del reintento antes de retirarla. Debe aparecer un solo ZIP nuevo.

## Importar una partida antigua desde USB

1. Con Demo configurado y cerrado, prepará otra carpeta o USB con una copia inventada: `nivel.txt` con «Nivel antiguo».
2. En Demo, elegí **Recuperación y USB → Importar partida existente** y seleccioná la carpeta de origen. Revisá los cambios y confirmá. **Esperado:** nada cambia en Demo y no se sube a Drive.
3. Pulsá **Restaurar importada**, seleccioná la copia de prueba por fecha y tipo, revisá y confirmá. **Esperado:** vuelve «Nivel antiguo» y se conserva una copia anterior a restauración, disponible en el mismo selector. La USB queda intacta.
4. Para agregar el progreso restaurado al historial normal, pulsá **Respaldar ahora** con el juego cerrado. Esta prueba admite una ubicación por juego. Si falta la carpeta de destino, creala primero guardando una partida de prueba en el juego.

## Métricas e informes

En **Configuración → Métricas locales** podés activar la medición solo para esa sesión. Hacé una copia y cancelá otra acción. La vista previa mostrará contadores por operación, resultado y rango de duración, sin nombres de juegos, cuentas, rutas o identificadores. **Exportar resumen** guarda un JSON únicamente tras confirmación; no lo envía a nadie. **Dejar apagadas y borrar** elimina los contadores de la sesión, no los archivos que ya exportaste.

1. Cerrá las opciones sin activar y comprobá que podés seguir trabajando. Si querés probar las métricas, activalas, abrí **Configurar juego** y cancelá. Revisá el resultado y el rango de duración.
2. Abrí **Reportar fallo → Revisar y exportar**. Revisá el comentario y guardá primero un ZIP nuevo solo con `diagnostico.txt`. Compará su contenido con la vista previa.
3. Opcionalmente elegí una imagen ficticia. Revisá los datos visibles y los metadatos EXIF/GPS del original. En otra exportación, autorizá por separado las fotos y el JSON de **Métricas locales** si está disponible. Si cambian los contadores aprobados, revisá de nuevo. Comprobá que solo estén los archivos elegidos. No hace falta enviar nada.
4. Si aparece **Posible cierre inesperado**, la causa es incierta. **Posponer** conserva un aviso y **Descartar aviso** lo quita. **Revisar informe** muestra la versión actual y un código. El ZIP mínimo excluye métricas y fotos. No provoqués un apagón para probarlo.

**Dónde guardar el informe.** Elegí una carpeta local sin sincronización, fuera de partidas, importaciones, historiales y destinos de copia. Esta comprobación se aplica al ZIP normal, al de interrupción y al JSON de métricas. Si una unidad externa configurada está desconectada o no se puede verificar, conectá la unidad correcta o revisá el destino antes de reintentar. SavePhoenix no detecta todos los sincronizadores externos. No hay buzón configurado ni envío automático.

## Drive · PC → Legion Go → PC

**Voluntarios.** Probá las copias locales o USB. No pidas, importes ni compartas archivos JSON de OAuth.

**Solo para el mantenedor autorizado.** En el equipo privado de prueba, abrí **Configuración → Google Drive → Importar cliente OAuth de Google** y elegí la exportación original del cliente de **Escritorio** del proyecto autorizado sin renombrarla (hasta 64 KiB). Los perfiles y el cliente ya importado se conservan al actualizar bajo el mismo usuario de Windows. Si ya funciona, no hace falta volver a importarlo. Verificá la procedencia antes de confirmar un reemplazo. La copia local en `%LOCALAPPDATA%\SavePhoenix\credentials.json` tiene prioridad sobre el cliente del portable. Si el archivo previo es inválido o está redirigido, revisalo localmente antes de reintentar. Conservá el original privado, fuera del ZIP, del repositorio y de los informes. Elegí **Usuario actual → Conectar con Google** si hace falta autorizar. Cambiar los bytes del cliente cambia la clave de búsqueda de la sesión.

**Google opcional.** El ZIP estándar viene sin credenciales. La variante Google-Test queda reservada al mantenedor para pruebas autorizadas. Si el proyecto OAuth es **External** y sigue en **Testing**, el token de actualización de Drive vence a los **7 días**. Si Google pide autorización de nuevo, verificá primero que el ZIP local siga en Historial. Volvé a conectar la misma cuenta, comprobá la carpeta y reintentá la sincronización. Confirmá que la copia local se conserva. Ante una autorización vencida o revocada, debe pedir **Usuario actual → Conectar con Google**, detener los reintentos de esa sesión y mantener la subida pendiente. Una cuenta distinta no debe recibirla. Al volver a la original, comprobá que no haya duplicados ni restauración automática. Un corte de red o un error 403 no implica que el permiso haya vencido.

En el perfil del juego, elegí **Sincronizar copias → En esta PC + Google Drive**. Podés seguir usando **Respaldar ahora** con el juego cerrado. **Carpeta sincronizada (avanzado)** es una carpeta local que sincroniza otro programa, como OneDrive o Drive para escritorio; no hace falta para Drive directo.

Probá **Configuración → Google Drive → Cambiar carpeta** junto al avatar, incluso sin juegos. Con una cuenta de prueba sin destino, elegí **Crear o usar SavePhoenix** y cerrá antes de **Confirmar creación**. Comprobá que no se creó nada y que seguís conectado. Volvé por Configuración para confirmar o **Elegir una carpeta existente**. Al reiniciar no debe aparecer la bienvenida. Si la carpeta guardada no está disponible, revisá la conexión y el destino antes de cambiarlo.

1. Si estás probando un perfil heredado y aparece **Reparar vínculo**, revisá y confirmá solo la recuperación del vínculo; no descarga ni restaura partidas. En Rescate 01 comprobá que el botón desaparezca y se indique el estado sin reabrir. Si ya tenés la copia en el historial y el vínculo es válido, podés marcarla individualmente. Si falla la consulta en Rescate 01, pulsá **Reintentar** y comprobá que no queden marcas anteriores. Si hay una versión nueva verificada, revisá la ruta indicada. No hace falta AppID. Solo con acceso autorizado, usá la misma cuenta de prueba y carpeta de Drive. En los portables privados reutilizá la configuración local `app/credentials.desktop.json` si ya la tenés. Si falta, omití esta prueba. No compartas el archivo. Desactivá la restauración automática.
2. En la PC guardá nivel 2, cerrá el juego y esperá confirmación de sincronización. En Legion Go abrí **Biblioteca de Drive**, vinculá la instalación y sus ubicaciones locales con los mismos tipos e ID. Cerrá la biblioteca y pulsá **Sincronizar y actualizar historial**. **Esperado** — descargar no reemplaza la partida.
3. Volvé a la biblioteca. Las casillas empiezan vacías. Marcá solo la de prueba, pulsá **Restaurar seleccionados**, revisá y confirmá con el juego cerrado. Verificá nivel 2 dentro del juego. Guardá nivel 3, cerrá, sincronizá y repetí la revisión en la PC. **Esperado** — nivel 3 en la PC.
4. Si hay cambios locales inesperados o ramas en conflicto, detenete y conservá ambas copias. La selección masiva debe excluirlo. Un conflicto bloquea también la restauración individual. Nunca fuerces la sustitución.

## Avisos de Steam

1. En Rescate 01, elegí **Configuración → Activar avisos de Steam**. En el portable Exportacion 01 entregado, el ajuste sigue en la biblioteca. Para probar la asociación, abrí **Configuración → Steam · AppID** y elegí la asociación para el respaldo de prueba. Tomá el número de la página oficial del juego. En la otra PC habilitá **Activar avisos de Steam** para la misma cuenta y carpeta.
2. Con SavePhoenix abierto, completá la instalación y dejá el juego cerrado. **Esperado** — el aviso permite revisar la biblioteca, descartar o aplazar. No inicia el juego ni restaura por sí solo. Para Epic y otros instaladores usá la selección manual.

## Registro privado

Anotá versión del paquete, rótulo de ventana, Windows, equipo, paso, resultado esperado, resultado observado y si pasó, falló o quedó pendiente. Omití correos, rutas personales, tokens y archivos de configuración. Las pruebas simuladas en Linux no certifican Windows, Drive real, Steam, Legion Go ni unidades físicas.

## Conservación de partidas

Antes de importar o restaurar, SavePhoenix rechaza índices PG dañados o duplicados y rutas ambiguas. El límite de 16 MiB se aplica solo a `index.json`. Si se interrumpe una restauración, cerrá el juego y elegí **Historial → Revisar recuperación**. Elegí un destino local independiente. Agregá una por una las previas o desplazadas que quieras incluir y revisá rutas, faltantes y tamaños. **Guardar copia de rescate** solo copia la selección. Conservá también los originales y el marcador. El aviso sigue pendiente y las tareas automáticas del perfil siguen pausadas.

## Si conservás un portable anterior

Los paquetes anteriores conservan sus nombres y funciones originales. Para este recorrido, comprobá el nombre del ZIP y el título indicados al principio.

### Biblioteca a USB · solo para el mantenedor con Drive autorizado

Con juegos ficticios cerrados, seguí **Biblioteca de Drive → Exportar biblioteca a USB**. Elegí una carpeta privada del USB y confirmá el alcance. Esperá el recuento de ZIP. Verificá en **SavePhoenix → Mi perfil…** que `index.json` indique `complete: true` y que cada juego tenga sus versiones en `versions`. Repetí y cancelá durante la copia. El primer resultado debe seguir intacto. Si una prueba se interrumpe, no confíes en que estén todas las versiones. No compartas los ZIP ni el índice.
