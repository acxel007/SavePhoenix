# Biblioteca de Drive · recuperación manual

Comparación con Rescate 01 (`c46f470`). Capturas de la ventana Tk en Linux con Xvfb. Datos temporales y Drive en memoria. La carpeta remota se llama A y está vinculada al perfil ficticio NFS Most Wanted 2005. Las fechas y las rutas temporales cambian en cada ejecución.

| Pantalla | Antes del cambio | Después de marcar el juego |
| --- | --- | --- |
| 1024 × 576 | [Casilla bloqueada](antes-1024.png) | [Selección de NFS](despues-1024.png) |
| 1280 × 800 | [Casilla bloqueada](antes-1280.png) | [Selección de NFS](despues-1280.png) |

Las imágenes muestran la ventana de biblioteca con cinco filas. La regresión final de NFS aísla una sola fila para comprobar también ese caso.

## Reproducción

En una sesión gráfica de prueba, desde la raíz del proyecto, ejecutar `python -X faulthandler -m unittest -v test_library_restore test_steam test_languages.Languages.test_catalog`. Para la suite completa usar `python -X faulthandler -m unittest discover -v`.

1. Abrir **Biblioteca de Drive** con un perfil de prueba completo, juego cerrado, sin AppID, con dos versiones sincronizadas y una partida activa diferente.
2. Elegir fecha y marcar la casilla. En la base, al invocar la casilla, la comprobación del estado seleccionado falló en ambos tamaños. Ahora se habilita **Restaurar seleccionados**. Cambiar la fecha exige volver a marcar.
3. Revisar la ruta completa y las diferencias. Responder **No**, comprobar que se conservan los datos y repetir con **Sí**. Verificar la partida aplicada y el ZIP previo en `Previa-…`. Repetir con la otra versión.

## Lista de comprobación

- [x] `test_cached_manual_tk` abre la aplicación y usa eventos de botón Tk para marcar NFS. Niega la confirmación, comprueba el perfil y los archivos, aplica la actual y la anterior. Comprueba el hash del contenido previo. Ninguna llamada a `apply_ready`, descarga de contenido ni escritura en Drive.
- [x] El mismo caso rechaza un índice inválido y un ZIP dañado. Simula cambio de cuenta, destino, proceso y archivo al confirmar. Tras fallar, la selección desaparece y **Reintentar** vuelve a verificar. Un fallo de persistencia después de aplicar informa del problema y detiene la operación.
- [x] `test_receiver_accepts_only_empty_head` admite únicamente la cabeza verificada para una PC sin versión local y sin progreso. Rechaza la anterior y la aparición de datos locales.
- [x] `test_selection_in_tk` cubre catálogo vacío, cinco juegos y treinta filas simuladas, foco en la última, caída de red y lote detenido ante cambios. Las confirmaciones son individuales. Un rechazo deja en su sitio las restauraciones ya confirmadas.
- [x] `test_manual_repair_newer_in_tk` comprueba que la selección colectiva no marca la versión anterior. Las pruebas de cambios tardíos, marcadores y varias ubicaciones siguen ejerciendo el restaurador transaccional.
- [x] Siete idiomas, títulos largos, exportación USB secundaria y separación de Steam. La asociación opcional está en **Configuración → Steam · AppID**.
- [ ] Prueba física en Windows y Legion Go con escalado, toque, diálogo nativo y Drive autorizado. Las pruebas usan respuestas simuladas para los cuadros de confirmación. No se probaron juegos ni cuentas reales.

## English quick check

Open **Drive library**, choose a cached version by date, check the game and use **Restore selected games**. The default answer is No. Verify the full destination before accepting each restore. Check the restored file and the previous local snapshot. Selecting all ready games excludes cached, modified and older choices. Windows, touch input and live Drive remain unverified.

## Evidencia de regresión

- Tk 9, 1024 × 576, última ejecución sin otras pruebas gráficas en paralelo — 258/258 en 190,006 s con faulthandler. La primera ejecución tuvo un fallo de visibilidad a los 80 ms en Inicio con Windows (zh-CN). También se reprodujo en la base sin cambios.
- Tk 8.6, 1280 × 800 — 35/35 de biblioteca, Steam y catálogo de idiomas. Los casos ampliados de NFS y reparación con versión anterior se volvieron a ejecutar en ambos tamaños, 2/2 en cada uno.
- Tk 8.6, 1024 × 576 — 252/258 en la suite completa. Seis fallos en la bienvenida, control de 52 px frente a 81 solicitados, en `test_first_use.py:104`. Al ejecutar solo `test_first_use`, pasaron 12/12 tanto en la base como en esta rama. La causa de esa diferencia sigue pendiente. No se cambiaron las pruebas de bienvenida ni las de inicio automático.
