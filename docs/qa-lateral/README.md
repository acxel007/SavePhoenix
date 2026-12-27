# Mis partidas · prueba de la lista lateral

Ventana principal Tk 8.6 en Linux con Xvfb y xfwm4. Las capturas muestran el mismo perfil ficticio de 31 juegos al iniciar en ventana media. No se usaron credenciales ni datos de juego reales.

| Pantalla | Base `ae8c0ac` | Lista lateral |
| --- | --- | --- |
| 1024 × 576 | [Desplegable](antes-1024.png) | [Lista compacta](despues-1024.png) |
| 1280 × 800 | [Desplegable](antes-1280.png) | [Lista](despues-1280.png) |

En ambas pantallas, la prueba inicial de `test_sidebar.Sidebar.test_list` falló en la base al encontrar un desplegable con el nombre del juego activo. La selección de idioma conserva su propio desplegable.

## Recorrido reproducible

1. Abrir un perfil vacío. Debe aparecer una sola acción visible para agregar un juego. Configurar queda deshabilitado. Con un juego, se ven su título y su historial directamente.
2. Con los datos de prueba, pulsar **Bosque**, segundo juego, y **Respaldar ahora**. La selección por sí sola no modifica los perfiles. Solo el historial de Bosque recibe el ZIP.
3. Con cinco o más juegos aparece **Buscar**. Escribir `30`. El contador indica coincidencias y la fila activa sigue marcada aunque no coincida. Pulsar **Circuito 30** y limpiar la búsqueda con × o Esc. Las flechas cambian la selección. El filtro se aplica al nombre completo.
4. Cambiar de cuenta simulada y de idioma. El juego seleccionado no debe cambiar. Drive indica el destino configurado. El estado de la conexión se consulta en Usuario actual. Pendiente indica que hay una tarea pendiente en el perfil.
5. Intentar cambiar la selección durante la transferencia de un ZIP. Se conserva el juego original hasta finalizar. Comprobar también perfiles anteriores de aplicaciones y documentos con `test_manual_data`.

El editor existente conserva el nombre de un juego ya creado como campo de solo lectura. La prueba de renombre y retirada de otra fila modifica solo el modelo temporal del widget. No se añadió una función de renombrar o borrar perfiles.

## Verificación

En una sesión con pantalla y las dependencias habituales del proyecto, ejecutar

```sh
python -X faulthandler -m unittest -v test_sidebar test_portable_zip test_external_ui test_languages test_first_use
python -X faulthandler -m unittest discover -v
```

El comportamiento de escala, entrada táctil y teclado físico en Windows y Legion Go queda pendiente. Las cuentas de prueba usan un doble de Drive.

- Tk 9.0 a 1024 × 576, suite completa con faulthandler y zona America/Costa_Rica — 266/266 en 199,944 s. Tcl registró avisos de callbacks pendientes tras destruir ventanas de pruebas de monitor y biblioteca (9 de `watch_tick` y 6 de `refresh`).
- Tk 8.6, selección indicada arriba — 44/44 a 1024 × 576 y 44/44 a 1280 × 800. Incluye las 12 pruebas de bienvenida. El [fallo de ancho anterior](../qa-biblioteca/README.md) afectaba la barra superior al ejecutar la suite completa en Tk 8.6. No se reprodujo en estas corridas focalizadas. Falta repetir esa secuencia completa en integración. No se modificaron la bienvenida ni la barra superior.

## Corrección de títulos que se veían iguales

En la base `0be1344`, la prueba `test_sidebar.Sidebar.test_collisions` mostró la misma etiqueta «Saga del …efinitiva» para Bosque Azul y Bosque Rojo. Ahora las abreviaturas que coinciden llevan un número. Se reservan también los nombres que ya contienen números. La numeración se calcula con toda la lista, no con los resultados de búsqueda. Es una ayuda visual y puede cambiar si cambia la colección.

- [1024 × 576](titulos-1024.png) y [1280 × 800](titulos-1280.png), con la segunda fila seleccionada por clic. El encabezado muestra el título completo.
- Buscar «Rojo», limpiar el filtro y pulsar ↓. Verificar el nombre completo del tercer juego antes de respaldar. Solo su carpeta de prueba recibe un ZIP.
- Una búsqueda sin coincidencias mantiene la selección y lo avisa. Si se retira del modelo la fila activa, la aplicación deja de mostrar ese historial y espera una selección explícita.

Verificación de la corrección en Linux con Xvfb y datos ficticios: 9/9 con Tk 8.6 en cada tamaño (`test_sidebar` y `test_languages.Languages.test_catalog`), 269/269 en la suite completa con Tk 9.0 y faulthandler (210,013 s). Persisten avisos de temporizadores de pruebas al destruir ventanas.
