# Acxel · Prueba rápida de SavePhoenix

## Elegí la prueba según tu paquete

| Función | Alfa 06 · `7b24d2bc` | Beta privada Biblioteca y Steam · `18969f1d` | PL01 · desarrollo |
|---|---|---|---|
| Juegos, detección al cerrar, Biblioteca individual, ZIP y copia externa | Sí | Sí | Sí |
| Casillas de recuperación y avisos de Steam por AppID | No | Sí | Sí |
| Aplicación y Archivos/documentos | No | No | Sí |

**Para probar ahora**, extraé completo el archivo que recibiste, `SavePhoenix-BetaPrivada-Biblioteca-Steam-Windows-x64.zip`, y abrí `SavePhoenix.exe`. Hacé primero el mínimo local. Después podés probar el cierre de un juego, ZIP, USB, las casillas de Drive y los avisos de Steam. Saltá la sección de aplicaciones y documentos.

**Si tenés abierto Alfa 06**, usá la recuperación individual y omití las pruebas de casillas, Steam y aplicaciones. Los dos portables entregados pueden mostrar «Beta 08». Identificalos por el paquete de origen.

**Cuando se empaquete PL01**, extraelo en otra carpeta y comprobá el título «Beta privada · PL01». Repetí el mínimo y probá los dos perfiles locales. La rama `beta-privada/perfiles-locales` parte de `18969f1d`. El ZIP de **Code** en GitHub contiene fuentes. Este cambio no entrega un nuevo ejecutable.

Extraé cada portable completo por separado y abrí solo uno por vez. Para aislar preferencias, usá un usuario de Windows de prueba. Trabajá con contenido inventado y sin otras nubes activas. Los ZIP no están cifrados.

## Si ves el nuevo editor de desarrollo

1. En **Agregar → Agregar juego**, escribí «Demo» y elegí **Al pulsar Respaldar ahora**. Intentá guardar con la lista vacía. Debe pedirte la partida aunque hayas indicado un ejecutable.
2. En **1. Dónde guarda el juego sus partidas**, agregá con **+ Carpeta** la carpeta ficticia `DemoNivel` del ejercicio siguiente. No elijas la instalación del juego ni la carpeta de los ZIP.
3. En **2. Dónde guarda SavePhoenix las copias**, dejá **Solo en esta PC**. No hace falta completar **Historial local**. Guardá y continuá en el paso 3 del ejercicio. Para probar el destino directo, elegí **Sincronizar copias → En esta PC + Google Drive**. Sin sesión debe ofrecerte conectar o volver a la PC. **Carpeta sincronizada (avanzado)** corresponde a OneDrive o Drive para escritorio.

4. Con el juego cerrado, pulsá **Respaldar ahora**. Si no hay ejecutable, confirmá el cierre. En el perfil sincronizado, distinguí el ZIP local del envío pendiente. Pulsá **Sincronizar y actualizar historial** y verificá el destino. Para probar respaldo automático local elegí **Automático al cerrar** y **Solo en esta PC** con un ejecutable de prueba.

Los portables anteriores conservan su editor. [Ver captura de ejemplo](configurar-juego.png).

En la versión de desarrollo, probá **Ventana media → Pantalla completa · F11 → Ventana media** después de respaldar. Comprobá que el estado de la copia siga visible al pie y que puedas acceder a **Agregar**, **Configuración**, **Respaldar ahora** y **Restaurar versión seleccionada**.

## Mínimo sin Google, USB ni juegos instalados

1. En un disco local, fuera de la aplicación y de carpetas sincronizadas, creá una carpeta exclusiva llamada `DemoNivel`. Guardá adentro `nivel.txt` con «Nivel 1» y cerrá el editor.
2. En Alfa 06 o Biblioteca y Steam pulsá **Agregar juego**. En PL01 elegí **Agregar → Agregar juego**. Llamalo «Demo», elegí **Solo manual**, agregá la carpeta con **+ Carpeta**, dejá el historial predeterminado y guardá. **Esperado** — aparece el perfil sin pedir un ejecutable ni una cuenta.
3. Pulsá **Respaldar ahora**. Cambiá el texto a «Nivel 2», cerrá el editor y volvé a respaldar. **Esperado** — dos versiones en Historial.
4. Seleccioná la primera copia por fecha y pulsá **Restaurar versión seleccionada**. Cancelá y comprobá «Nivel 2». Repetí y confirmá tras revisar el destino. **Esperado** — vuelve «Nivel 1», queda una carpeta hermana con sufijo `.previa-…` que contiene «Nivel 2» y siguen las dos versiones.

Si esto falla, conservá los archivos y anotá en qué paso ocurrió. El resto es opcional.

## Aplicaciones y documentos · PL01

1. Creá otra carpeta, `ProyectoDemo`, con un texto de prueba. En **Agregar → Aplicación**, elegí un nombre nuevo, respondé **Sí** y seleccioná esa carpeta. Revisá origen e historial y confirmá. Repetí los pasos 3 y 4 del mínimo. **Esperado** — se recupera el proyecto sin ejecutar el programa.
2. En **Agregar → Archivos/documentos** respondé **No** para elegir un único documento de prueba fuera de las otras carpetas. Respaldá dos versiones con el editor cerrado. Restaurá la primera. **Esperado** — el archivo previo queda al lado y los demás documentos no cambian. No hay sincronización ni automatización para estos perfiles.
3. En `ProyectoDemo` creá un archivo llamado `token.txt` que solo diga «ficticio». Intentá respaldar ese perfil. **Esperado** — aviso y ninguna versión nueva. El filtro depende de nombres y ubicaciones. Nunca uses secretos reales para comprobarlo.

## Juego fuera de Steam

1. Usá un juego de prueba instalado manualmente, con una partida descartable y sin nube propia. Vinculá su ejecutable real y su carpeta específica. Activá **Respaldar al cerrar, incluso desde Steam u otro acceso** y dejá SavePhoenix abierto.
2. Iniciá desde el acceso habitual, guardá y cerrá todas las instancias. Esperá unos segundos. **Esperado** — detecta la ejecución y, tras confirmar el cierre estable, crea una versión local si hubo cambios.

## ZIP y USB

1. Seleccioná una versión de Demo y pulsá **Exportar respaldo** hacia una carpeta separada. Esperá la confirmación. **Esperado** — un ZIP verificable y el texto actual sin cambios.
2. En otro usuario de prueba o PC, creá el mismo perfil de juego manual con el mismo nombre, tipo e identificadores y un historial vacío. En PL01 elegí la categoría original. Un ZIP de Juego no se importa en Archivos/documentos aunque ambos perfiles se llamen «Demo». Seleccioná otra carpeta de prueba. **Importar respaldo** agrega la versión. Comprobá que el texto solo cambia al restaurar explícitamente.
3. Para el juego con ejecutable, elegí **Automatización → Copia externa al cerrar** y una carpeta en la unidad A. Expulsala mientras esté inactiva. Guardá otro avance y cerrá el juego. **Esperado** — copia local y envío pendiente. Si tenés otra unidad B con la misma letra, verificá que no reciba nada. Reconectá A, dejá el juego cerrado y esperá la confirmación del reintento antes de retirarla. Debe aparecer un solo ZIP nuevo.

## Drive · PC → Legion Go → PC

En la versión de desarrollo, probá **Configuración → Google Drive → Cambiar carpeta** junto al avatar, incluso sin juegos. Con una cuenta de prueba sin destino, elegí **Crear o usar SavePhoenix** y cerrá antes de **Confirmar creación**. Comprobá que no se creó nada y que seguís conectado. Volvé por Configuración para confirmar o **Elegir una carpeta existente**. Al reiniciar no debe aparecer la bienvenida. Si la carpeta guardada no está disponible, revisá la conexión y el destino antes de cambiarlo.

1. Solo con acceso autorizado, usá la misma cuenta de prueba y carpeta de Drive. En los portables privados reutilizá la configuración local `app/credentials.desktop.json` si ya la tenés. Si falta, omití esta prueba. No compartas el archivo. Desactivá la restauración automática.
2. En la PC guardá nivel 2, cerrá el juego y esperá confirmación de sincronización. En Legion Go abrí **Biblioteca de Drive**, vinculá la instalación y sus ubicaciones locales con los mismos tipos e ID. Cerrá la biblioteca y pulsá **Sincronizar y actualizar historial**. **Esperado** — descargar no reemplaza la partida.
3. En Alfa 06 revisá **Aplicar versión nueva**. En Biblioteca y Steam o PL01 volvé a la biblioteca. Las casillas empiezan vacías. Marcá solo la de prueba, pulsá **Restaurar seleccionados**, revisá y confirmá con el juego cerrado. Verificá nivel 2 dentro del juego. Guardá nivel 3, cerrá, sincronizá y repetí la revisión en la PC. **Esperado** — nivel 3 en la PC.
4. Si hay cambios locales inesperados o ramas en conflicto, detenete y conservá ambas copias. En Biblioteca y Steam o PL01 el juego debe quedar fuera de la selección o indicarse como omitido. Nunca fuerces la sustitución.

## Steam · Biblioteca y Steam o PL01

1. En la Biblioteca, confirmá **Steam AppID** para el respaldo de prueba. Tomá el número de la página oficial del juego. En la otra PC habilitá **Activar avisos de Steam** para la misma cuenta y carpeta.
2. Con SavePhoenix abierto, completá la instalación y dejá el juego cerrado. **Esperado** — el aviso permite revisar la biblioteca, descartar o aplazar. No inicia el juego ni restaura por sí solo. Para Epic y otros instaladores usá la selección manual.

## Registro privado

Anotá versión del paquete, rótulo de ventana, Windows, equipo, paso, resultado esperado, resultado observado y si pasó, falló o quedó pendiente. Omití correos, rutas personales, tokens y archivos de configuración. Las pruebas simuladas en Linux no certifican Windows, Drive real, Steam, Legion Go ni unidades físicas.
