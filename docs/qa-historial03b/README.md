# Historial y recuperación · 3B

La referencia es `e64b9dd481f494302d217143786e4887a624ce51`. Las capturas muestran una ventana Tk real en Linux con Xvfb y un perfil ficticio Demo. Cada ejecución genera tres versiones de unos pocos bytes, por lo que la hora varía.

| Vista | 1024 × 576 | 1280 × 800 |
| --- | --- | --- |
| Historial anterior | [Antes](antes-historial-1024.png) | [Antes](antes-historial-1280.png) |
| Historial actual | [Después](despues-historial-1024.png) | [Después](despues-historial-1280.png) |
| Recuperación y USB | [Copias](despues-usb-1024.png) | [Copias](despues-usb-1280.png) |
| Automatización | [Opciones](despues-auto-1024.png) | [Opciones](despues-auto-1280.png) |

## Repetir la revisión

En un escritorio de prueba con Tk y el gestor de ventanas activo, desde la raíz del repositorio, ejecutar en cada resolución

```sh
python -X faulthandler -m unittest -v test_main_window test_restore test_sidebar test_languages test_portable_zip test_existing_save test_manual_data
```

- En la base, al incorporar la prueba nueva `test_recovery_tab_clicks`, falla en ambos tamaños porque Exportar respaldo está visible en Historial. En la propuesta, Respaldar ahora es la acción destacada, y el perfil local no ofrece sincronización.
- Seleccionar una fila y abrir Recuperación y USB. Comprobar el número y la fecha. Cancelar los selectores de carpeta. La versión sigue seleccionada y los bytes, historial y perfil permanecen intactos. El número de fila es solo una referencia visual.
- En Automatización, abrir Ver rutas con espacio. Volver al Historial, solicitar restauración y comprobar el destino. Rechazar conserva la partida. Confirmar restaura la versión elegida y conserva la carpeta previa.
- Probar exportar, importar ZIP en un historial vacío y traer una partida de otra carpeta. Aplicar una copia importada requiere otra acción. Se usan controles Tk reales con respuestas simuladas en los diálogos nativos.
- Verificar biblioteca vacía, un juego y búsqueda hasta el juego 30. Con juego abierto o estado desconocido, comprobar que la selección sigue visible y que no se puede cambiar la partida. Con recuperación pendiente, resolverla antes de modificar el perfil.
- Con una cuenta configurada y desconectada, comprobar que se pide la cuenta original sin afirmar que la copia esté sincronizada.

Quedan pendientes las pruebas físicas de Windows y Legion Go, la interacción táctil, los selectores nativos, una unidad extraíble y Drive reales, y la observación de personas sin instrucciones. Las pruebas de interfaz no miden latencia de inventarios grandes.
