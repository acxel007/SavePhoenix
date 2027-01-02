# SavePhoenix · Beta privada - Rescate 01 · Prueba rápida

**Solo QA interna.** El candidato `QA-stage-sin-runtime` contiene fuentes y recursos. Carece de instalador, `SavePhoenix.exe` y entorno de ejecución. Las pruebas físicas de Windows y Legion Go siguen pendientes.

Usá una máquina virtual limpia o un usuario de prueba nuevo y sin cuentas personales. Extraer en otra carpeta no aísla el perfil. Verificá el manifiesto SHA256 y abrí una sola instancia de `app/Partidas.py` con el entorno autorizado de QA. Si falta, detené la prueba. Mantené la red desconectada y usá solo archivos ficticios fuera de carpetas sincronizadas. Los ZIP de partidas no están cifrados.

## Crear dos copias locales

1. En una carpeta vacía llamada `Demo`, creá `nivel.txt` con el texto «Nivel 1». Guardá una copia de control fuera de esa carpeta.
2. Pulsá **Agregar juego** en la bienvenida o **Agregar** en la barra lateral. Escribí «Demo» y usá **+ Carpeta** para elegir la carpeta de prueba.
3. Si querés probar la detección en lugar del alta manual, abrí **Buscar partidas conocidas** con datos simulados. Podés usar **Elegir por nombre sin Steam** o la búsqueda opcional de Steam. Revisá la carpeta propuesta y confirmá solo si es la de prueba. Podés cancelar.
4. Elegí **Solo en esta PC** y **Al pulsar Respaldar ahora**. En **Ejecutable directo del juego**, indicá únicamente el ejecutable de prueba autorizado, cerrado. Aunque el editor lo muestre como opcional, este flujo necesita comprobar el cierre. Si falta el ejecutable o la detección no está disponible, anotá el bloqueo. No abras juegos.
5. Pulsá **Guardar configuración**. En la lista elegí Demo y pulsá **Respaldar ahora**. Esperá la confirmación en **Historial**. Cambiá el texto a «Nivel 2», guardá y repetí el respaldo. Comprobá que haya dos versiones distintas.

## Recuperar sin perder el progreso anterior

**Aplicar reemplaza el progreso activo.** Conservá una copia independiente de «Nivel 2» y mantené cerrado el juego. Si cambia el destino o aparece un conflicto, cancelá.

1. En **Historial**, elegí la versión de «Nivel 1» y pulsá **Restaurar versión seleccionada**. Respondé **No** y comprobá que siga «Nivel 2». Repetí, revisá versión y destino y confirmá la preparación. Todavía debe quedar «Nivel 2».
2. Con la misma versión seleccionada, pulsá **Aplicar versión preparada**. Revisá las rutas activas y el aviso de que se conservará el estado anterior. Confirmá y verificá «Nivel 1» en la carpeta activa.
3. Pulsá **Finalizar restauración**. Revisá el destino que muestra el diálogo y confirmá el cierre. Después comprobá que la copia conservada contenga Nivel 2. Conservá la copia anterior. Si falta una confirmación, detenete y revisá el estado antes de continuar. No borres archivos ni des por hecho que se deshicieron los cambios.

## Pasar el historial por USB o carpeta

1. En el origen, elegí Demo y abrí **Recuperación y USB** → **Copiar historial**. Elegí una unidad de prueba o **Explorar otra carpeta** si no aparece. Revisá el destino, confirmá y esperá el recuento. Repetí sin cambios y comprobá que no se creen duplicados.
2. En otro perfil aislado, agregá Demo con el mismo nombre y una carpeta local distinta. Si vas a restaurar, elegí al agregarlo el ejecutable ficticio autorizado, cerrado, y comprobá que la detección esté disponible. Sin esos requisitos podés importar el historial, pero no aplicar una versión. Abrí **Recuperación y USB** → **Revisar historial USB** y elegí un archivo `PG-*.zip` dentro de la biblioteca exportada. Verificá juego, versiones y destino.
3. **Importar al historial** pide confirmar todas las versiones. Si aceptás, verificá el historial y que la partida activa siga intacta. Para aplicarla, seguí las tres etapas anteriores. Si hay incompatibilidad, conservá ambos historiales.

## Drive opcional · solo con simulador autorizado

Si no hay simulador, omití este bloque. No ingreses credenciales ni conectes cuentas reales.

- **Usuario actual** → **Editar nombre** permite guardar un alias ficticio. Con un juego agregado, usá **Conectar con Google** y después **Configurar carpeta de Drive**. Verificá por separado la cuenta simulada y la carpeta privada antes de confirmar.
- **Subida manual.** En **Historial**, seleccioná una versión y pulsá **Copiar a Drive**. Revisá el destino y las versiones anteriores necesarias. Esperá la confirmación de Drive.
- **Al cierre.** En **Configurar juego**, elegí **Automático al cerrar** y guardá. Para ese juego, en **Automatización**, pulsá **Drive al cerrar · Activar…** y confirmá cuenta y carpeta. Simulá el cierre desde el entorno de QA. Verificá primero la copia local y después la subida. Usá **Drive al cerrar · Desactivar…** para quitar esta opción. Si falla Drive, comprobá la copia local y revisá el estado remoto antes de volver a intentarlo.
- **Recuperación.** Si vas a restaurar en un juego nuevo, al agregarlo elegí el ejecutable ficticio autorizado, cerrado, y comprobá que la detección esté disponible. Sin esos requisitos podés importar el historial, pero no aplicar una versión. Elegí el juego y abrí **Historial** → **Copias en Drive**. Seleccioná una versión y pulsá **Descargar y revisar**. Si faltan copias compatibles, revisá el destino y confirmá **Añadir al historial**. La restauración se hace aparte.
- **Buscar otras bibliotecas** solo aparece para un juego nuevo con historial vacío, sin versión asignada ni base guardada y sin biblioteca propia en Drive. Si no aparece, no fuerces la vinculación ni borres el historial. Si aparece, pulsá el botón. Seleccioná origen y versión, descargá y revisá. Solo si reconocés la biblioteca, confirmá **Vincular a este juego**. Volvé a abrir **Copias en Drive** para importar.

## Qué registrar

Anotá versión, resolución, paso, resultado esperado y resultado observado. Omití rutas personales y datos de cuenta. Las capturas y guías anteriores pueden mostrar otros controles.

[Resultados de laboratorio](PRUEBAS.md) · [Kit para voluntarios](voluntarios/TESTERS-PRIVADOS.md) · [English test kit](voluntarios/TESTERS-PRIVADOS.en.md)

## Autodiagnóstico exclusivo del portable Windows

**Omití esta sección en el candidato sin runtime.** Solo corresponde a una futura prueba autorizada con el paquete completo `SavePhoenix-BetaPrivada-Rescate01-Windows-x64.zip` y su ejecutable verificado. En ese caso, desde la carpeta extraída del portable aislado, usá PowerShell para comprobar una ejecución por vez.

```powershell
& {
$ErrorActionPreference = "Stop"
$inicio = [DateTimeOffset]::UtcNow
$p = Start-Process -FilePath '.\SavePhoenix.exe' -ArgumentList '--self-test' -PassThru -Wait -ErrorAction Stop
$fin = [DateTimeOffset]::UtcNow
$archivo = Join-Path $env:LOCALAPPDATA 'SavePhoenix\self-test.txt'
if ($p.ExitCode -ne 0) { throw "Prueba no aprobada. Salida $($p.ExitCode). Descartá cualquier PASS anterior." }
$lineas = @(Get-Content -LiteralPath $archivo -Encoding UTF8 -ErrorAction Stop)
if ($lineas.Count -ne 4 -or $lineas[0] -cne 'SavePhoenix self-test v1' -or
    $lineas[1] -cne 'Version: Beta privada - Rescate 01' -or
    $lineas[2] -cnotmatch '^UTC: (\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{6}Z)$' -or
    $lineas[3] -cne 'Status: PASS') { throw 'Informe ausente, incompatible o sin aprobación.' }
$hora = [DateTimeOffset]::Parse($lineas[2].Substring(5), [Globalization.CultureInfo]::InvariantCulture)
if ($hora -lt $inicio -or $hora -gt $fin) { throw 'El informe no corresponde a esta ejecución.' }
$lineas
}
```

Solo aprobá si el bloque termina sin errores, con salida 0 y **PASS** de la versión y hora UTC esperadas. **STARTED** indica que no hay resultado final. **FAIL** identifica la etapa que falló (`STARTUP`, `MONITOR`, `SQLITE`, `BACKUP` o `TK`). Ante un aviso de escritura o si el lanzador no arranca, ignorá el informe anterior. Anotá solo la versión, el código de salida y la categoría de un informe nuevo. La prueba usa un perfil y una partida ficticios temporales, sin iniciar sesión en Google.
