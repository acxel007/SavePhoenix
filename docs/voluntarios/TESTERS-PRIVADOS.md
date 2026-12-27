# SavePhoenix · Beta privada - Rescate 01 · Prueba privada con 3–5 voluntarios

[English](TESTERS-PRIVADOS.en.md) · [Prueba rápida](../PRUEBA-RAPIDA.md) · [Guía completa](../GUIA.md)

**El objetivo en 10–15 minutos es recuperar un texto inventado sin ayuda.** Podés parar en cualquier momento. La prueba básica requiere una PC con Windows 10 u 11 x64. La USB, la segunda máquina y la actualización son opcionales y pueden llevar más tiempo. Falta validar estos recorridos en equipos físicos.

## Antes de empezar

- Usá el portable estándar recibido en privado. Extraelo completo en una carpeta nueva, abrí `SavePhoenix.exe` y anotá la versión del título (por ejemplo, `Beta privada - Rescate 01`). El ZIP de **Code** en GitHub contiene el código fuente. Si Windows bloquea el programa, detenete y anotá el bloqueo sin desactivar protecciones.
- Usá un usuario de Windows de prueba y un perfil de juego nuevo. Otra carpeta del portable comparte preferencias con el mismo usuario. Si ya existe Demo o ves datos reales, pará y usá otro usuario de prueba.
- No conectes Google. Google-Test es exclusivo del mantenedor autorizado y no se distribuye. Esta prueba no ofrece acceso público a Drive. Nadie debe pedirte JSON de Google, contraseñas, tokens, rutas absolutas, datos de cuentas ni partidas reales.
- Las métricas son voluntarias. Podés rechazarlas y usar un reloj. Si las activás antes de agregar el juego, resumen intentos, resultados y duración por rangos en esta sesión. Cerrar la aplicación descarta el resumen. Minimizarla mantiene la sesión. Podés desactivar y borrar desde Configuración. Los archivos que exportaste se eliminan aparte.

## Prueba básica

Anotá el tiempo aproximado desde que empezás cada tarea hasta que ves el resultado. Si algo falla, conservá los archivos localmente y completá la ficha. No sigas si un destino te resulta desconocido.

1. **Preparar · 2 min.** Creá una carpeta local nueva `DemoNivel` fuera del portable y de carpetas sincronizadas. Guardá dentro `nivel.txt` con el texto `Nivel 1`. Cerrá el editor después de cada cambio.
2. **Agregar · 2 min.** En **Agregar**, escribí `Demo`. Usá **+ Carpeta** para elegir `DemoNivel`. Elegí **Al pulsar Respaldar ahora** y **Solo en esta PC**. Dejá el historial predeterminado y guardá sin ejecutable. Debe aparecer Demo sin pedir cuenta.
3. **Respaldar · 2 min.** Pulsá **Respaldar ahora** y confirmá que el juego está cerrado. Cambiá el texto a `Nivel 2`, cerrá el editor y repetí el respaldo. En Historial deben aparecer dos versiones. Identificá la segunda por fecha.
4. **Cancelar y restaurar · 3 min.** Elegí la primera versión y pulsá **Restaurar versión seleccionada**. Cancelá y comprobá que sigue `Nivel 2`. Cerrá el editor. Repetí, revisá que el destino sea la carpeta de prueba y confirmá. Debe volver `Nivel 1`. Verificá `Nivel 2` en la carpeta hermana con sufijo `.previa-…` y ambas versiones en Historial.
5. **Repetir · 2 min.** Cerrá SavePhoenix por completo y volvé a abrirlo. Restaurá la segunda versión con el editor cerrado. Verificá `Nivel 2` y anotá el resultado de ambos intentos.

En el perfil con dos versiones, pulsá **Recuperación y USB → Importar ZIP de SavePhoenix**. Debe avisar que el historial tiene que estar vacío antes de abrir el selector. Cerrá el aviso y comprobá que ambas copias sigan ahí.

## Ampliaciones opcionales

- **USB física.** Exportá la segunda versión con **Recuperación y USB → Exportar respaldo** a una carpeta vacía de la USB. Esperá el éxito y expulsala de forma segura. Reconectala y comprobá que existe un `PG-…zip`. Los ZIP no están cifrados. Conservá el original y no lo compartas.
- **PC ↔ Legion Go.** En el segundo equipo usá un usuario de prueba, Demo nuevo, historial vacío y otra carpeta `DemoNivel` con `nivel.txt` que diga `Inicio`. Comprobá el mismo ID de ubicación con **Cambiar ID**. Cerrá el editor y usá **Recuperación y USB → Importar ZIP de SavePhoenix**. Debe seguir `Inicio` hasta restaurar explícitamente la versión importada. Comprobá `Nivel 2`. Para volver, respaldá `Nivel 3` en la Legion Go, exportá a otra carpeta USB y repetí en la PC con otro usuario de Windows nuevo. Verificá `Nivel 3` y que el usuario original conserve su historial. Nunca vacíes un historial para importar.
- **Retirar o actualizar el portable.** Conservá una copia independiente del texto y del ZIP de prueba. Cerrá la app. Solo si las partidas y el historial están fuera del portable, renombrá la carpeta del programa para simular retirarlo sin borrar nada. Extraé el paquete estándar en una carpeta nueva y abrilo con el mismo usuario. Comprobá Demo, las versiones y una restauración. Si usaste la misma versión, anotá “reinstalación”. Solo marcá “actualización” si recibiste otra versión autorizada y anotaste ambas. No borres datos de usuario ni ejecutes dos copias a la vez.

## Ficha para devolver en privado

Copiá solo esta ficha al canal privado acordado con quien te invitó. Omití cualquier dato personal. Si necesitaste ayuda, indicá en qué paso. Usá **OK / Falló / Bloqueado / Sin probar**.

| Dato o tarea | Resultado | Tiempo aproximado o detalle |
|---|---|---|
| Versión y Windows 10/11 | | Opcional, portátil / escritorio / consola portátil |
| Agregar Demo | | |
| Respaldar | | |
| Cancelar sin cambios | | |
| Restaurar y comprobar copia previa | | |
| Repetición tras reiniciar | | |
| USB / ida / vuelta | | Por separado |
| Reinstalación / actualización | | Versiones |
| Bloqueo o ayuda | | Paso, qué esperabas, qué pasó y si se repite |
| Comentario libre | | ¿Qué botón o mensaje cambiarías? |
| Captura anonimizada voluntaria | | Omitir ante cualquier duda |

**Informe local opcional.** En **Reportar fallo → Revisar y exportar**, revisá el texto completo. Dejá fotos y métricas desmarcadas. Elegí **Guardar ZIP local (solo texto)** con un nombre nuevo fuera de partidas, importaciones, respaldos y carpetas sincronizadas. Abrí el ZIP y compará `diagnostico.txt` con la vista previa. Si difiere, no lo compartas. Solo si querés incluir métricas activas con datos, revisá el JSON y autorizalo por separado. Si cambia, revisalo de nuevo. Las fotos originales pueden revelar texto visible y metadatos EXIF/GPS. Si decidís aportar una captura, compartí aparte solo una copia anonimizada y sin metadatos. Nada se envía automáticamente. No hay buzón configurado. Evitá el formulario público de GitHub para esta prueba.

## Para quien coordina

Registrá una ficha por participante y versión, sin nombres. **Avanzar** exige al menos tres participantes distintos, repetición documentada, recuperación del 100 % de los datos ficticios probados y cero P1/P2 abiertos de pérdida de datos o privacidad. **Detener** si falta evidencia o falla un criterio. Documentá el incidente, corregí y repetí el recorrido afectado con datos nuevos. Los escenarios sin probar quedan pendientes y no avalan compatibilidad física.

### Invitación para Facebook · borrador sin publicar

> Busco de 3 a 5 personas con Windows 10 u 11 x64 para probar SavePhoenix en privado. ¿Podés dedicar 10–15 minutos a respaldar y recuperar un texto inventado y contarme dónde te trabaste? No necesitás juegos ni cuentas de Google. USB y Legion Go son opcionales. Si te interesa, escribime por privado sin adjuntar archivos ni datos personales.
