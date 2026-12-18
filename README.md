# SavePhoenix · Beta 07 para Windows

**Español** · [English](README.en.md) · [Português](README.pt.md)

Respalda partidas de PC, conserva versiones anteriores y permite mover el progreso entre una computadora y una Legion Go. La beta no requiere una cuenta de SavePhoenix, no cobra y no tiene fecha de vencimiento incorporada.

## Descargas e instalación

- **Paquete portable para Windows 10/11 x64:** si recibiste `SavePhoenix-Beta07-Windows-x64-Portable.zip`, extraelo completo y abrí `SavePhoenix.exe`. No requiere instalar Python. Podés verificarlo con [el SHA-256 publicado](SHA256SUMS.txt).
- **Código fuente de GitHub:** **Code → Download ZIP** descarga el código, no el ejecutable. Para ejecutarlo desde el código, usá Python 3.11 o posterior con Tcl/Tk y abrí `Iniciar.cmd`.
- **Compilar el portable:** seguí la [guía de compilación](build_windows/README.md), con versiones y huellas verificadas de las dependencias.
- **Reportar un fallo:** [abrí un issue](https://github.com/acxel007/SavePhoenix/issues/new) con el resultado esperado, lo que ocurrió, tu versión de Windows y los pasos. No adjuntes partidas, perfiles, credenciales ni capturas con correos.

## Empezá por una partida de prueba

1. **Extraé todo el ZIP portable** a una carpeta que podás conservar. Abrí **SavePhoenix.exe** desde esa carpeta. No necesita instalar Python. No muevas el .exe separado de sus carpetas.
2. Creá dos carpetas **fuera del ZIP y de la carpeta de la aplicación**: `PartidaDemo` y `CopiasDemo`. En la primera creá un archivo de texto que diga «Nivel 1».
3. En **Agregar juego**, elegí las carpetas y llamalo «Demo». Pulsá **Respaldar ahora**. Cambiá el texto a «Nivel 2» y volvé a respaldar.
4. Con el juego cerrado, elegí la primera copia en el historial y pulsá **Restaurar versión seleccionada**. El texto debería volver a «Nivel 1». El avance anterior queda en una carpeta hermana `.previa-…`.

**Antes de usar partidas reales**, conservá una copia independiente y cerrá el juego. Restaurar reemplaza la carpeta de partidas completa. Usá una carpeta exclusiva por juego, no Documentos, tu perfil ni toda la instalación del juego.

## Verificá antes de restaurar

Con el juego cerrado, seleccioná una versión y pulsá **Verificar y comparar**. Se leen los archivos del ZIP y se comprueba cada SHA-256 contra el índice de esa copia. La vista previa muestra cuántos archivos se agregarían, cambiarían o quedarían iguales. Los que aparecen como «Solo en la carpeta anterior» quedarán en la carpeta hermana `.previa-…` si confirmás. Comparar no reemplaza la partida. La verificación detecta daños accidentales, pero no acredita quién creó el ZIP.

Al restaurar manualmente o elegir una rama, revisá el resumen antes de confirmar. Si cambia el contenido de la partida o de la versión elegida, repetí la comparación. Si un ZIP falla, conservalo y probá otra versión. Aunque la partida siga igual, **Respaldar ahora** crea una copia completa nueva si falla la verificación de la base local. Un índice dañado puede seguir bloqueando la restauración automática. Recuperá el ZIP original desde otra copia independiente antes de reanudar la sincronización.

## Respaldo automático sin abrir el juego desde SavePhoenix

1. Agregá el juego y elegí su carpeta de partidas y su destino de copias.
2. Pulsá **Elegir ejecutable del juego** y seleccioná el **.exe real del juego**, no `Steam.exe`, Epic ni un acceso directo. En Steam podés encontrar la carpeta desde las propiedades del juego.
3. Marcá **Respaldar al cerrar, incluso desde Steam u otro acceso** y dejá SavePhoenix abierto o minimizado. Entrá al juego como de costumbre. Al cerrar todas sus ventanas, SavePhoenix espera unos segundos, verifica que el proceso terminó y crea la copia. Si vinculaste Drive, puede subir la copia en segundo plano; sin conexión conserva el respaldo local.
4. Pulsá **Alternar inicio con Windows** en SavePhoenix para que se abra minimizado cuando iniciás sesión. La opción es reversible y no requiere permisos de administrador. Para activarla, guardá antes la app en una carpeta permanente.

Mientras un juego detectado está abierto, SavePhoenix solo comprueba de vez en cuando si el proceso sigue activo. Deja las nuevas copias y subidas para cuando los juegos vigilados estén cerrados. Si una subida empezó antes de que volvieras a jugar, puede terminar en segundo plano.

**Respaldo y restauración son distintos.** Si abrís un juego por fuera, SavePhoenix no reemplaza tu partida tras detectar su arranque: el juego ya podría estar leyendo o escribiendo. Para traer progreso de otra PC, sincronizá y restaurá con el juego cerrado. El modo de abrirlo desde SavePhoenix sigue disponible si querés que revise una copia antes de lanzarlo. No cierres SavePhoenix por completo si querés que siga detectando juegos.

## De la PC a la Legion Go

- **Carpeta sincronizada:** podés usar una carpeta de Google Drive para escritorio disponible sin conexión. Elegí un destino distinto por juego, compartí esa carpeta de copias entre equipos y mantené las partidas locales separadas. Esperá a que Drive termine antes de cambiar de equipo.
- **Google Drive directo:** el botón **Vincular Google Drive** abre el navegador. Esta beta no trae un cliente de Google preconfigurado. Para habilitarlo, seguí [LEEME.txt](LEEME.txt): ambos equipos necesitan el mismo cliente OAuth, la misma cuenta y el mismo nombre para el juego. Los perfiles locales existentes no se convierten automáticamente.
- **Conflictos:** si avanzaste en los dos equipos, sincronizá ambos historiales con los juegos cerrados. Elegí **Continuar desde esta rama** en un solo equipo. Se conserva el historial de ambas ramas, pero los avances no se mezclan dentro del juego.

## Automatización y recuperación

- La revisión y restauración **antes de abrir** es una opción del lanzamiento desde SavePhoenix. El respaldo **después del cierre** también puede funcionar sin usar su lanzador, con la detección del ejecutable activada.
- Tras **restaurar a mano**, se respeta tu elección: el inicio automático no vuelve a aplicar otra copia encima. Esa pausa termina al crear un respaldo nuevo o al desactivar y reactivar la restauración automática.
- Si Drive no está disponible y ya tenés una partida local, la app puede ofrecerte jugar sin descargar. Tu respaldo se crea localmente antes del intento de subirlo. Volvé a sincronizar cuando haya conexión.
- Si el proceso se cierra entre los dos movimientos de una restauración, SavePhoenix intenta recuperar la carpeta anterior al volver a acceder al perfil. No borres carpetas `.previa-…` hasta revisar tu partida.
- Para experimentar, usá **Crear respaldo e iniciar modo de prueba**. Pausá Steam Cloud u otras nubes de ese juego por separado. El modo no revierte logros ni datos guardados en servidores.

Las copias no se cifran ni se borran automáticamente. No borres ZIP sueltos del historial: las versiones nuevas pueden depender de versiones anteriores. No compartás tus partidas, credenciales ni el archivo de perfiles cuando reportés un fallo.

## Código y verificaciones

En la versión de código fuente, `Iniciar.cmd` abre la interfaz con Python 3.11 o posterior; `Revisar.cmd` corre las pruebas. Incluyen dos equipos simulados, conflictos, restauración interrumpida, transferencias interrumpidas e idiomas (español, inglés y portugués). La primera prueba en Windows real debe usar datos ficticios. No se necesita iniciar sesión en Google para el modo local.
