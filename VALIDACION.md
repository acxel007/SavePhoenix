# SavePhoenix Beta 07 · Criterios de recuperación

## Decisiones

La referencia inicial fue Beta 06 (`2c02d0f`). Conservamos el formato de las partidas, las carpetas hermanas de recuperación y los perfiles de usuario.

- [Ludusavi](https://github.com/mtkennerly/ludusavi/blob/master/docs/help/backup-validation.md) comprueba los metadatos y si faltan archivos en la última copia. En SavePhoenix se puede verificar cualquier versión y contrastar los SHA-256 de todos los archivos con el índice que lleva ese ZIP.
- [restic](https://github.com/restic/restic/blob/master/doc/050_restore.rst) permite simular una restauración antes de sobrescribir datos. En SavePhoenix el resumen distingue archivos nuevos, modificados, idénticos y exclusivos de la carpeta anterior. Se compara el contenido otra vez al confirmar.

## Ciclo de pruebas para cada cambio

1. Reproducir el fallo con una carpeta temporal. Añadir una prueba que compruebe los datos y el estado del perfil después del fallo.
2. Ejecutar desde la raíz `python -m unittest discover -v`, `python prueba.py` y `python Demo.py`, o abrir `Revisar.cmd`. La prueba de ventana requiere Windows o una pantalla disponible en Linux. Si se omite, repetir en un entorno gráfico.
3. Comprobar el historial de dos equipos simulados, una rama en conflicto, la cancelación y los cortes durante la restauración. Verificar que la copia anterior conserva los bytes originales. Una prueba de ZIP corrupto no debe modificar la partida ni borrar archivos del historial.
4. [Compilar el portable](build_windows/README.md), extraerlo en otra carpeta y ejecutar `SavePhoenix.exe --self-test`. Revisar la fecha y el contenido de `%LOCALAPPDATA%\SavePhoenix\self-test.txt`.
5. Antes de una versión estable, probar en Windows 10/11 y Legion Go el escalado de pantalla, el inicio minimizado, un juego abierto desde Steam y el cierre de todos sus procesos. Probar Drive con datos ficticios en dos equipos, incluyendo una interrupción de red y una resincronización. Registrar versión, resultado y pasos sin credenciales ni partidas privadas.

## Límites

El resumen compara rutas y contenido de archivos. No representa permisos, marcas de tiempo ni carpetas vacías. Un ZIP con un índice roto puede impedir reconstruir el historial aunque una versión individual sea recuperable. Mantener una copia independiente y no extraer ni restaurar versiones de origen desconocido.
