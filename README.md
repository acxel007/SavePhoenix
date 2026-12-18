# SavePhoenix • Beta 04 para Windows

**Español** · [English](README.en.md) · [Português](README.pt.md)

La Beta 04 detecta el idioma del sistema. Cambialo arriba a la derecha sin reiniciar. La elección se guarda en `%USERPROFILE%\.savephoenix-lang` y también se usa en la demostración. Los diálogos del sistema y algunos errores externos pueden usar otro idioma. Los perfiles y las copias se mantienen al cambiar de idioma.

Respaldá, sincronizá y recuperá tus partidas entre equipos.

[Descargar la beta para Windows](https://github.com/acxel007/SavePhoenix/archive/refs/heads/main.zip) · [Reportar un problema](https://github.com/acxel007/SavePhoenix/issues/new)

¿Jugás en una PC y querés seguir en otra o en una Legion Go? SavePhoenix guarda versiones de la carpeta que elijas y te permite volver a una partida anterior.

**Prueba gratuita por tiempo limitado.** Todavía no hay una fecha de cierre definida. Esta compilación no tiene bloqueo por fecha. Podés probarla sin cuenta de Google. No solicita pagos.

> Usá archivos de prueba al comenzar. Restaurar reemplaza toda la carpeta elegida. Conservá una copia independiente de tus partidas reales y cerrá el juego antes de restaurar.

## Empezá en cinco minutos

1. Descargá el ZIP de la beta y extraelo en una carpeta permanente. Si estás en GitHub y ves los archivos de la aplicación, podés usar **Code → Download ZIP**.
2. Instalá [Python para Windows](https://www.python.org/downloads/windows/) 3.11 o posterior con Tcl/Tk y el lanzador de Python. La aplicación necesita el comando `py -3` o `python`.
3. Abrí **Demostracion.cmd**. Simula dos equipos usando una carpeta compartida temporal. Tendrías que ver que la PC recuperó el nivel 7 y quedaron dos versiones. Al terminar se eliminan los datos de ejemplo.
4. Abrí **Iniciar.cmd** para probar la interfaz. Si falla, copiá el error de la consola sin datos personales.

## Primera prueba manual

Creá dos carpetas independientes, **PartidaDemo** y **CopiasDemo**. En la primera guardá un archivo de texto con la frase «Nivel 1».

1. Pulsá **Agregar juego**, escribí «Demo» y elegí PartidaDemo como origen y CopiasDemo como destino. Si aparece la opción de Google, elegí No.
2. Pulsá **Respaldar ahora**. Cambiá el texto a «Nivel 2», guardalo y volvé a respaldar. Deberías ver dos versiones. Repetir sin cambios no debería agregar otra.
3. Seleccioná la primera copia por hora y pulsá **Restaurar versión seleccionada**. El texto debería volver a «Nivel 1». La carpeta previa queda al lado con el sufijo `.previa-…`.
4. Probá **Crear respaldo e iniciar modo de prueba**. Editá el archivo y elegí **Terminar prueba**. Sí vuelve al punto inicial, No conserva los cambios y Cancelar mantiene activa la prueba. Otros servicios pueden seguir sincronizando por su cuenta. Pausalos antes de empezar.

## Jugar y sincronizar

- Para cada juego podés activar por separado la restauración antes de abrirlo y el respaldo al salir. Para control manual desactivá ambas casillas.
- La automatización sigue el ejecutable que abrís desde SavePhoenix. Elegí el EXE del juego, mantené SavePhoenix abierto y evitá lanzadores que se cierren antes. El inicio con Windows solo abre SavePhoenix.
- Para usar dos equipos, elegí una carpeta de copias sincronizada, distinta por juego, y esperá a que termine la transferencia antes de cambiar de equipo. Cada equipo debe tener su propia carpeta de partidas. Evitá enlaces y archivos disponibles solo en línea.
- Para **Google Drive directo**, seguí [LEEME.txt](LEEME.txt). Cada tester configura su propio cliente OAuth de escritorio. Usá la misma cuenta, el mismo proyecto y el mismo nombre de juego en ambos equipos. No hay credenciales incluidas.
- Si aparecen varias filas **Rama**, cerrá el juego en ambos equipos y sincronizá ambos historiales. En un solo equipo seleccioná el avance deseado y pulsá **Continuar desde esta rama**. Se crea una nueva versión a partir de esa partida y se conservan las demás. Sincronizá el otro equipo antes de jugar. Los avances no se combinan dentro del juego.
- Si el historial está incompleto, recuperá los ZIP faltantes antes de volver a usar la restauración automática. No borres ni renombres copias a mano.

## Qué falta validar

Las pruebas automatizadas usaron archivos temporales y un servicio de Drive simulado. Falta validar la ventana, el inicio automático y el acceso real a Google en Windows. Las copias ZIP no se cifran ni se eliminan automáticamente. Usá carpetas pequeñas y vigilá el espacio disponible. No se restauran logros ni partidas guardadas en servidores del juego.

Si venís de Beta 02 o 03, cerrala y respaldá tu archivo de perfil `%USERPROFILE%\.partidas-pg.json`. La nueva versión lee ese perfil. Actualizá ambos equipos antes de resolver conflictos y revisá el inicio con Windows si cambiaste la ubicación de la app.

## Contanos cómo te fue

En **Issues → New issue** compartí estos datos, o enviáselos a quien te pasó la beta si no tenés acceso a Issues.

- Idioma elegido, versión de SavePhoenix, Windows y Python
- Juego, dispositivo y modo de respaldo
- Pasos para reproducir el problema
- Resultado esperado y resultado observado
- Mensaje de error sin nombres, correos ni rutas personales

Nunca adjuntes partidas, tokens, credenciales, el archivo de perfiles ni capturas con datos privados. La beta no envía reportes automáticamente.

## Autorrevisión

Ejecutá **Revisar.cmd** para probar el catálogo de idiomas, los cambios de idioma con controles simulados, las copias y la sincronización simulada. Los ejercicios usan archivos temporales. No requieren credenciales de Google.
