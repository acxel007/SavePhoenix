# SavePhoenix · Prueba rápida de la beta privada

Usá **`SavePhoenix-BetaPrivada-Metricas-Windows-x64.zip`**, el portable que recibiste por chat, identificado en la ventana como **Beta privada - Metricas 01**. Extraelo completo en una carpeta nueva y abrí `SavePhoenix.exe`. **Code → Download ZIP** en GitHub descarga el código fuente, no el portable de Windows.

Abrí un solo SavePhoenix a la vez. Extraer el ZIP en otra carpeta no borra las preferencias guardadas; para probar como usuario nuevo, usá otro perfil de Windows. Empezá con archivos inventados fuera de carpetas sincronizadas. Los ZIP de respaldo no están cifrados.

## Mínimo sin Google, USB ni juegos instalados

1. En un disco local, fuera de la aplicación y de carpetas sincronizadas, creá una carpeta exclusiva llamada `DemoNivel`. Guardá adentro `nivel.txt` con «Nivel 1» y cerrá el editor.
2. En **Agregar → Agregar juego**, poné «Demo». En **1. Dónde guarda el juego sus partidas**, usá **+ Carpeta** y elegí `DemoNivel`. Elegí **Al pulsar Respaldar ahora** para el momento de la copia y **Solo en esta PC** como destino. Dejá el historial local predeterminado y guardá. **Esperado:** aparece el perfil sin pedir ejecutable ni cuenta.
3. Pulsá **Respaldar ahora**. Si no vinculaste un ejecutable, confirmá que el juego está cerrado. Cambiá el texto a «Nivel 2», cerrá el editor y volvé a respaldar. **Esperado** — dos versiones en Historial.
4. Seleccioná la primera copia por fecha y pulsá **Restaurar versión seleccionada**. Cancelá y comprobá «Nivel 2». Repetí y confirmá tras revisar el destino. **Esperado** — vuelve «Nivel 1», queda una carpeta hermana con sufijo `.previa-…` que contiene «Nivel 2» y siguen las dos versiones.

Si esto falla, conservá los archivos y anotá en qué paso ocurrió. El resto es opcional.

## Ventana en la Legion Go

Con la escala que usás normalmente, probá **Ventana media → Pantalla completa (F11) → Ventana media**. Comprobá que el estado del respaldo al pie y los botones principales sigan visibles. Si algo queda cortado, anotá la resolución y la escala de Windows.

## Aplicaciones y documentos

1. Creá otra carpeta, `ProyectoDemo`, con un texto de prueba. En **Agregar → Aplicación**, elegí un nombre nuevo, respondé **Sí** y seleccioná esa carpeta. Revisá origen e historial y confirmá. Repetí los pasos 3 y 4 del mínimo. **Esperado** — se recupera el proyecto sin ejecutar el programa.
2. En **Agregar → Archivos/documentos** respondé **No** para elegir un único documento de prueba fuera de las otras carpetas. Respaldá dos versiones con el editor cerrado. Restaurá la primera. **Esperado** — el archivo previo queda al lado y los demás documentos no cambian. No hay sincronización ni automatización para estos perfiles.
3. En `ProyectoDemo` creá un archivo llamado `token.txt` que solo diga «ficticio». Intentá respaldar ese perfil. **Esperado** — aviso y ninguna versión nueva. El filtro depende de nombres y ubicaciones. Nunca uses secretos reales para comprobarlo.

## Juego fuera de Steam

1. Usá un juego de prueba instalado manualmente, con una partida descartable y sin nube propia. Vinculá su ejecutable real y su carpeta específica. Elegí **Automático al cerrar** y dejá SavePhoenix abierto.
2. Iniciá desde el acceso habitual, guardá y cerrá todas las instancias. Esperá unos segundos. **Esperado** — detecta la ejecución y, tras confirmar el cierre estable, crea una versión local si hubo cambios.

## ZIP y USB

1. Seleccioná una versión de Demo y pulsá **Exportar respaldo** hacia una carpeta separada. Esperá la confirmación. **Esperado** — un ZIP verificable y el texto actual sin cambios.
2. En otro usuario de prueba o PC, creá el mismo perfil de juego manual con el mismo nombre, tipo e identificadores y un historial vacío. Elegí la categoría original. Un ZIP de Juego no se importa en Archivos/documentos aunque ambos perfiles se llamen «Demo». Seleccioná otra carpeta de prueba. **Importar respaldo PG (.zip)** agrega la versión. Comprobá que el texto solo cambia al restaurar explícitamente.
3. Para el juego con ejecutable, elegí **Automatización → Copia externa al cerrar** y una carpeta en la unidad A. Expulsala mientras esté inactiva. Guardá otro avance y cerrá el juego. **Esperado** — copia local y envío pendiente. Si tenés otra unidad B con la misma letra, verificá que no reciba nada. Reconectá A, dejá el juego cerrado y esperá la confirmación del reintento antes de retirarla. Debe aparecer un solo ZIP nuevo.

## Importar una partida antigua desde USB

1. Con Demo configurado y cerrado, prepará otra carpeta o USB con una copia inventada: `nivel.txt` con «Nivel antiguo».
2. En Demo, elegí **Importar partida existente** y seleccioná la carpeta de origen. Revisá los cambios y confirmá. **Esperado:** nada cambia en Demo y no se sube a Drive.
3. Pulsá **Restaurar importada**, seleccioná la copia de prueba por fecha y tipo, revisá y confirmá. **Esperado:** vuelve «Nivel antiguo» y se conserva una copia anterior a restauración, disponible en el mismo selector. La USB queda intacta.
4. Para agregar el progreso restaurado al historial normal, pulsá **Respaldar ahora** con el juego cerrado. Esta prueba admite una ubicación por juego. Si falta la carpeta de destino, creala primero guardando una partida de prueba en el juego.

## Métricas voluntarias

En **Configuración → Métricas locales** podés activar la medición solo para esa sesión. Hacé una copia y cancelá otra acción. La vista previa mostrará contadores por operación, resultado y rango de duración, sin nombres de juegos, cuentas, rutas o identificadores. **Exportar resumen** guarda un JSON únicamente tras confirmación; no lo envía a nadie. **Dejar apagadas y borrar** elimina los contadores de la sesión, no los archivos que ya exportaste.

## Drive · PC → Legion Go → PC

En el perfil del juego, elegí **Sincronizar copias → En esta PC + Google Drive**. Podés seguir usando **Respaldar ahora** con el juego cerrado. **Carpeta sincronizada (avanzado)** es una carpeta local que sincroniza otro programa, como OneDrive o Drive para escritorio; no hace falta para Drive directo.

Probá **Configuración → Google Drive → Cambiar carpeta** junto al avatar, incluso sin juegos. Con una cuenta de prueba sin destino, elegí **Crear o usar SavePhoenix** y cerrá antes de **Confirmar creación**. Comprobá que no se creó nada y que seguís conectado. Volvé por Configuración para confirmar o **Elegir una carpeta existente**. Al reiniciar no debe aparecer la bienvenida. Si la carpeta guardada no está disponible, revisá la conexión y el destino antes de cambiarlo.

1. Si estás probando un perfil heredado y aparece **Reparar vínculo**, revisá y confirmá solo la recuperación del vínculo; no descarga ni restaura partidas. Solo con acceso autorizado, usá la misma cuenta de prueba y carpeta de Drive. En los portables privados reutilizá la configuración local `app/credentials.desktop.json` si ya la tenés. Si falta, omití esta prueba. No compartas el archivo. Desactivá la restauración automática.
2. En la PC guardá nivel 2, cerrá el juego y esperá confirmación de sincronización. En Legion Go abrí **Biblioteca de Drive**, vinculá la instalación y sus ubicaciones locales con los mismos tipos e ID. Cerrá la biblioteca y pulsá **Sincronizar y actualizar historial**. **Esperado** — descargar no reemplaza la partida.
3. Volvé a la biblioteca. Las casillas empiezan vacías. Marcá solo la de prueba, pulsá **Restaurar seleccionados**, revisá y confirmá con el juego cerrado. Verificá nivel 2 dentro del juego. Guardá nivel 3, cerrá, sincronizá y repetí la revisión en la PC. **Esperado** — nivel 3 en la PC.
4. Si hay cambios locales inesperados o ramas en conflicto, detenete y conservá ambas copias. El juego debe quedar fuera de la selección o indicarse como omitido. Nunca fuerces la sustitución.

## Avisos de Steam

1. En la Biblioteca, si querés probar esta función opcional, confirmá **Steam opcional · AppID** para el respaldo de prueba. Tomá el número de la página oficial del juego. En la otra PC habilitá **Activar avisos de Steam** para la misma cuenta y carpeta.
2. Con SavePhoenix abierto, completá la instalación y dejá el juego cerrado. **Esperado** — el aviso permite revisar la biblioteca, descartar o aplazar. No inicia el juego ni restaura por sí solo. Para Epic y otros instaladores usá la selección manual.

## Registro privado

Anotá versión del paquete, rótulo de ventana, Windows, equipo, paso, resultado esperado, resultado observado y si pasó, falló o quedó pendiente. Omití correos, rutas personales, tokens y archivos de configuración. Las pruebas simuladas en Linux no certifican Windows, Drive real, Steam, Legion Go ni unidades físicas.

## Si conservás un portable anterior

Identificá la versión por el nombre del ZIP, no por el arte de la pantalla. Alfa 06 tiene restauración individual; Biblioteca y Steam agregó casillas de restauración y avisos de Steam; PL01 agregó perfiles locales de aplicaciones y documentos. Esos portables usan rótulos anteriores, como **Solo manual**, y no tienen el menú nuevo para cambiar la carpeta de Drive. Para seguir esta guía, abrí el ZIP **Metricas** indicado al inicio.
