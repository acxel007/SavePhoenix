# SavePhoenix · Guía para pasar de la PC a la Legion Go

[English](GUIDE.en.md) · [Inicio](../README.md) · [Pruebas realizadas](PRUEBAS.md)

![Referencia histórica: pantalla de Beta 07 en Windows](arcade.png)

## 1. Prepará los dos dispositivos

Extraé **todo** el ZIP portable de Windows x64 en una ubicación permanente de cada equipo. Abrí **SavePhoenix.exe**. Mantené juntas las carpetas `app`, `runtime` y el ejecutable. No necesitás instalar Python. El ZIP de código de GitHub sirve para desarrollar y compilar.

Seleccioná el idioma arriba a la derecha. **Ventana media** vuelve a la vista de escritorio. **F11** alterna pantalla completa y **Esc** sale de ella. **Minimizar** deja activo el monitor. Para que arranque minimizado al iniciar sesión, usá **Alternar inicio con Windows**. Volvé a pulsarlo para desactivarlo. Desactivalo antes de mover la aplicación.

Si venís de Beta 06, cerrá la anterior antes de abrir esta. Al abrir Beta 08 se importan los perfiles de `%USERPROFILE%\.partidas-pg.json` a SQLite sin cambiar el JSON original. Conservá una copia privada de ese archivo y de tus partidas. La configuración es local en cada equipo. No sincronices ese archivo ni la carpeta del programa.

## 2. Hacé una prueba sin arriesgar tu progreso

1. Creá una carpeta llamada `PartidaDemo` fuera de la aplicación y guardá dentro un texto que diga «Nivel 1».
2. En **Agregar juego**, escribí «Demo», indicá «PC» como alias y elegí **Solo manual**. Usá **+ Carpeta** para agregar `PartidaDemo`. Dejá en blanco los destinos y pulsá **Guardar configuración**.
3. Pulsá **Respaldar ahora**. Cambiá el texto a «Nivel 2» y repetí. Si el contenido no cambia, la app evita crear otra versión idéntica.
4. Seleccioná la primera versión, pulsá **Restaurar versión seleccionada**, leé la vista previa y confirmá. El texto debe decir «Nivel 1». El anterior se conserva junto a la ubicación original con el sufijo `.previa-…`.

## 3. Configurá un juego real una sola vez por equipo

Abrí **Agregar juego** o **Configurar juego**. Usá el mismo nombre de juego en ambos equipos y alias distintos, por ejemplo «PC» y «Legion Go». El alias aparece en el historial compartido, por lo que conviene evitar datos personales.

| Campo | Qué elegir |
| --- | --- |
| Ejecutable | El archivo real del juego. En Steam podés buscarlo en Propiedades → Archivos instalados → Explorar. Evitá Steam.exe, Epic, GOG Galaxy, actualizadores y accesos .lnk. |
| Partidas | Una carpeta exclusiva del juego o archivos individuales. Si agregás varias ubicaciones, asigná los mismos identificadores y tipos en ambos equipos (no importa el orden). Para archivos sueltos usá el mismo nombre. Las rutas locales pueden diferir. |
| Historial local | Dejalo vacío para usar la caché local. Si lo personalizás, elegí una carpeta exclusiva, disponible sin conexión. |
| Respaldo | **Automático al cerrar** observa el ejecutable. **Solo manual** espera a que pulses Respaldar ahora. **Desactivado** pausa el respaldo y la sincronización del perfil. |

**Sugerir juegos** busca al pedirlo en Juegos guardados, Documentos/My Games y la biblioteca principal de Steam. Comprobá cada resultado. Si falta el juego, elegí las rutas manualmente. **Quitar selección** retira una ruta de la lista. Una carpeta se restaura completa, incluidos sus subdirectorios. Nunca elijas todo Documentos, AppData ni la instalación completa.

## 4. Elegí cómo compartir las copias

- **Solo local.** Dejá la carpeta sincronizada vacía y Drive directo desmarcado.
- **Google Drive para escritorio.** Creá una carpeta exclusiva del juego en Drive y dejala disponible sin conexión en ambas máquinas. Seleccionala en **Carpeta sincronizada** en las dos. Mantené el historial local separado. El mensaje «Carpeta actualizada» confirma la entrega a esa carpeta. Revisá en Drive que la subida y la descarga hayan terminado.
- **Google Drive directo.** Seguí estos pasos.

1. Instalá el mismo cliente OAuth de escritorio en los dos equipos: habilitá Drive API en Google Cloud y guardá su JSON como `%LOCALAPPDATA%\SavePhoenix\credentials.json`. También podés elegir el JSON descargado con **Importar cliente OAuth de Google** en **Configurar juego**. Esto no sustituye la configuración en Google Cloud. Ningún cliente ni secreto viene en el ZIP. [Configuración detallada](../LEEME.txt).
2. Pulsá **Vincular Google Drive** una vez por dispositivo y autorizá en el navegador. La app intenta reconectar en segundo plano al abrirse. Si Google vence o revoca el permiso, volvé a vincular manualmente. La credencial de sesión queda en el Administrador de credenciales de Windows; no en SQLite.
3. Abrí **Carpeta de Google Drive** y seleccioná una carpeta disponible para la app o creá una. Por el permiso `drive.file`, no se listan todas las carpetas de Mi unidad. Elegí la misma carpeta en ambos equipos. Luego editá o agregá cada juego con **Google Drive directo**. SavePhoenix crea una subcarpeta propia por juego; usá el mismo nombre al configurarlo en ambos equipos.
4. **Si ya usabas Drive en otra beta**, sincronizá primero con el destino viejo y conservá sus ZIP. Al elegir otro destino, editá cada perfil y aceptá el cambio explícitamente; las copias anteriores no se borran. Sincronizá de nuevo y verificá el historial en el segundo dispositivo antes de usar partidas reales.

Los perfiles y destinos se guardan en SQLite local, en `%LOCALAPPDATA%\SavePhoenix\settings.sqlite3`, por usuario de Windows y equipo; la preferencia de carpeta de Drive se separa por cuenta de Google. La primera apertura importa el JSON anterior si existe y lo deja intacto. No sincronices esta base entre equipos ni la adjuntes en reportes.

**Ubicaciones múltiples:** asigná a cada carpeta o archivo el mismo identificador lógico en ambos equipos (por ejemplo, «campaña» y «ajustes»). El orden y las rutas locales pueden diferir. Las copias viejas con varias ubicaciones identificadas solo por posición no se restauran en esta beta; conservá sus ZIP y verificá cualquier migración por separado. Una copia vieja de una ubicación sigue siendo compatible si coincide con el tipo de ubicación.

Al cambiar el destino no se migran automáticamente los historiales anteriores. Revisá que se hayan enviado las copias pendientes. Si ya tenías una carpeta compartida en Beta 06, conservá sus ZIP, elegí un historial local separado y usá la carpeta anterior como **Carpeta sincronizada**. Actualizá y revisá las versiones antes de continuar.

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

Para el diagnóstico básico, ejecutá `.\SavePhoenix.exe --self-test` desde PowerShell en la carpeta extraída. Revisá `%LOCALAPPDATA%\SavePhoenix\self-test.txt`. Esta comprobación no inicia sesión en Google.

## Informe de diagnóstico privado

Con el juego cerrado, pulsá **Reportar fallo**. Podés revisar el diagnóstico, agregar hasta tres fotos PNG o JPG de hasta 5 MiB cada una y explicar qué pasó. Revisá cualquier foto antes de incluirla y ocultá datos personales; los archivos seleccionados se incluyen tal cual. El diagnóstico no agrega partidas, rutas, identificadores de Drive ni credenciales. **Revisar y exportar** crea un ZIP local. No se envía solo. Si tenés una dirección de soporte, **Abrir borrador de correo** abre tu cliente de correo; adjuntá vos el ZIP revisado y decidí si enviarlo. El formulario de GitHub es público.
