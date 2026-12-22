# SavePhoenix · MSIX · Evaluación previa / Preflight

**Estado / Status — NO-GO** · [Fuente / Source](https://github.com/acxel007/SavePhoenix/tree/fcebac7ba3180695701e6c776d443a9a68625790) · [XML de diseño / Design XML](AppxManifest.xml.template)

## Español

**Decisión provisional.** Mantener el portable privado para pruebas. Evaluar MSIX de escritorio de confianza plena en laboratorio por su identidad estable y sus actualizaciones administradas. El paquete puede cambiar la vista del sistema de archivos y del registro. Un MSI o EXE clásico sin empaquetar reduce ese riesgo concreto, pero exige diseñar instalador, actualizaciones, firma, reversión y desinstalación segura. El lanzador del ZIP no es un instalador. Si MSIX no puede demostrar que el juego ve los archivos restaurados y que sobreviven a la desinstalación, detener esa vía y comparar un prototipo clásico antes de decidir.

### Evidencia y riesgos de la base

| Código actual | Implicación para MSIX |
|---|---|
| [Partidas.py, startup](../../Partidas.py#L1504) alterna el valor `PartidasPG` en `HKCU\Software\Microsoft\Windows\CurrentVersion\Run`. [El lanzador](../../build_windows/main_windows.go#L27) fija `SAVEPHOENIX_PORTABLE_HOME` e inicia `runtime\pythonw.exe` con `app\boot_savephoenix.py`. | Una ruta física con versión puede caducar. La consulta del valor por nombre tampoco identifica a su propietario. El empaquetado puede aislar escrituras en el registro. |
| [ProfileDB](../../perfil_db.py#L11) usa `%LOCALAPPDATA%\SavePhoenix\settings.sqlite3`, con alternativa `~/.savephoenix` y legado `~/.partidas-pg.json`. [Diagnóstico](../../build_windows/boot_savephoenix.py#L11) y [marcador](../../Partidas.py#L844) también usan almacenamiento local. | Una base nueva puede quedar privada al paquete y desaparecer al quitarlo. Una base preexistente puede compartirse con el portable. Verificar también archivos auxiliares de SQLite. El diagnóstico puede ser descartable, los perfiles no. |
| [Historial](../../arcade.py#L650) en `Path.home()/.partidas-cache`, [manual](../../Partidas.py#L2047), rutas elegidas, espejo y USB. [Importaciones y copias previas](../../Partidas.py#L452) en `Path.home()/.savephoenix-imports`. | Hay datos reales aunque el nombre diga «cache». Preservar los ZIP, las importaciones y su asociación al perfil. Conservar bytes sin reconstruir el índice no basta. |
| [Registro simple](../../Partidas.py#L22), [registro multiubicación](../../ubicaciones.py#L128) junto al primer destino y [copias previas](../../ubicaciones.py#L146) junto a cada destino. | Una restauración en AppData puede mezclar archivos existentes y nuevos, incluso temporales, renombrados y registros. Un PASS interno no demuestra visibilidad para el juego. |
| [Configuración OAuth](../../nube.py#L18) y [WinVault](../../nube.py#L75) con [clave por cliente y cuenta](../../nube.py#L242). | Una credencial puede sobrevivir sin su perfil. No asumir continuidad ni borrado automático. Evitar reconexión implícita por claves antiguas. |

Según [1], en aplicaciones virtualizadas desde Windows 10 1903, los archivos nuevos de AppData pueden ir a una ubicación privada que Windows combina en la vista de la aplicación y limpia al desinstalar. Es posible modificar archivos existentes. El comportamiento anterior era diferente. La carpeta de instalación de WindowsApps es de solo lectura. La confianza plena no elimina estas diferencias.

### Bloqueos y diseño propuesto

- [ ] Antes de arrancar la aplicación empaquetada, distinguir la identidad del paquete. Impedir que la versión MSIX lea, cambie o borre el valor Run del portable. El XML omite el inicio automático, pero eso por sí solo no desactiva el botón actual. Más adelante, evaluar `windows.startupTask` desactivada inicialmente, con consentimiento explícito, inicio minimizado, una sola instancia y respeto a la desactivación del usuario o del sistema [2, 6].
- [ ] Ofrecer un directorio local persistente aprobado por el usuario, fuera de WindowsApps, AppData, datos privados del paquete, sincronizadores y partidas. Validar ruta efectiva, permisos, enlaces, espacio, volumen y solapamiento. No mover carpetas de juego para esquivar redirecciones. Bloquear la restauración en ubicaciones no verificadas. Conservar la recuperación transaccional en el volumen de destino.
- [ ] Hoy [Exportar respaldo](../../Partidas.py#L381) opera por versión. Falta exportación y reimportación verificable de perfiles e historial completo. Diseñar un inventario versionado con claves de juego, tipos e ID de ubicación, relaciones de versiones, pendientes y hashes. Excluir credenciales y diagnósticos. Reconfirmar rutas, dispositivos y vínculos de cuenta antes de activar sincronización.
- [ ] Cerrar ambos programas, resolver operaciones pendientes y conservar copia externa verificada. Detectar por separado datos nuevos, portables y heredados. Mostrar diferencias antes de copiar, usar un destino nuevo y una instantánea SQLite coherente. Reabrir, comparar y probar recuperación antes de cambiar la referencia. Ante conflicto o fallo, parar, conservar originales y permitir reintento sin duplicar. No depender de un aviso de desinstalación.
- [ ] No incluir JSON de cliente, tokens, perfiles, partidas, archivos de diagnóstico ni configuraciones personales. Probar primero sin Google. En un ensayo posterior autorizado, comprobar WinVault, retorno OAuth local, cuenta correcta, revocación, cierre y reinstalación. `--self-test` solo verifica inicialización y dependencias del backend. Mantener Drive fuera de la oferta pública hasta resolver permisos y revisión.

## English

**Provisional decision.** Keep the private portable for testing. Evaluate full-trust desktop MSIX in a lab for stable package identity and managed updates. A conventional unpackaged MSI/EXE reduces package virtualization risk but shifts responsibility for installation, signing, updates, rollback and cleanup to the publisher. The portable launcher is not an installer. Stop MSIX work if game-visible restores and data survival cannot be demonstrated. Compare a classic prototype before choosing.

### Current evidence and proposed gates

The source links above refer to the app baseline. For virtualized desktop apps from Windows 10 version 1903, new AppData files can be private to the package, merged into the app’s view and removed at uninstall. Existing files may be modified directly [1]. An app-only readback cannot establish what an unpackaged game sees.

- [ ] The launcher starts bundled Python and supplies its physical home. The current startup toggle writes or deletes HKCU Run value `PartidasPG` by name. Versioned paths can expire and registry changes may be isolated. Detect package identity before startup and prevent packaged code from touching the portable entry. Omitting the extension alone leaves the existing toggle active. Later evaluate a disabled-by-default native startup task, explicit opt-in, minimized launch, singleton handling and user or policy disablement [2, 6].
- [ ] LocalAppData holds SQLite settings, diagnostics and a run marker. Check both new and existing databases and sidecars. Treat diagnostics as disposable. Keep profiles recoverable independently. The home directory’s `.partidas-cache` and `.savephoenix-imports`, custom history, mirror and USB locations contain real data. Preserve both content and mappings.
- [ ] Offer a verified user-approved local directory outside read-only WindowsApps, AppData, package storage, sync roots and game saves. Check effective paths, permissions, links, free space, volume identity and overlap. Keep journals, staging and prior copies on their intended volumes. Do not relocate game saves to bypass virtualization. Block unverified restore destinations.
- [ ] Current PG export covers individual versions. Profile and full-history round trips remain to be implemented. Include game keys, location types and IDs, version ancestry, pending states and hashes. Exclude credentials and diagnostics. Confirm device paths and account bindings again before enabling sync.
- [ ] Close both apps and resolve pending operations first. Keep a verified independent copy. Distinguish packaged, portable and legacy data. Preview differences, copy a consistent SQLite snapshot into a new destination, reopen and verify recovery before switching. Preserve originals, stop on conflicts and retry without duplicates. Never rely on an uninstall prompt.
- [ ] Exclude client JSON, tokens, profiles, saves and diagnostics. Begin offline. WinVault credentials may outlive the profile. Later, under separate authorization, test client and account isolation, loopback OAuth, revocation, logout and reinstall without legacy fallback. The self-test checks backend initialization and dependencies only. Keep public Drive availability on hold.

## Laboratorio futuro / Future lab

**ES** · Acxel debe aprobar la vía, el responsable, cuenta individual o empresa, soporte, privacidad y licencias. Windows y el SDK son necesarios para validar el esquema, empaquetar, firmar para laboratorio con autorización separada, instalar y ejecutar WACK. Ahora solo se revisan fuentes y sintaxis XML. Sin cuenta, certificado, instalación ni envío.

**EN** · Acxel must approve the route, responsible party, individual or company account, support, privacy and licensing. Windows and the SDK are required for schema validation, packaging, separately authorized lab signing, installation and WACK. Current work covers source review and XML syntax only. No account, certificate, installation or submission.

**Plantilla / Template** · `x64`, `Windows.Desktop`, `packagedClassicApp`, `mediumIL`. El mínimo propuesto 19041 corresponde a los atributos uap10 [3], sin afirmar compatibilidad probada. Justificar la capacidad restringida `runFullTrust` para lanzar Python/Tk, acceder a archivos elegidos y comprobar procesos configurados con permisos del usuario, sin elevación. No solicitar excepciones de virtualización ni acceso amplio adicional.

The proposed 19041 floor supports the uap10 attributes [3] and carries no compatibility claim. Justify restricted `runFullTrust` for bundled Python/Tk, user-selected files and configured process checks under the user’s permissions. No administrator elevation, virtualization exemptions or additional broad capabilities.

**Preparación futura / Future staging** · Copiar la plantilla como `stage\AppxManifest.xml` solo después de aprobar los bloqueos. Sustituir todos los campos entre llaves. / Only after gates pass, copy the template to that path and replace every placeholder.

- Partner Center · Name, Publisher DN, PublisherDisplayName, descripción aprobada / approved description, versión creciente / increasing version `A.B.C.0`, MaxVersionTested real / actual tested OS version.
- Raíz limpia / clean root · `SavePhoenix.exe`, `runtime\`, `app\`, licencias y guías revisadas / reviewed licenses and guides. Sin material privado ni esta plantilla / no private material or template.
- PNG propios por preparar / original PNGs still needed at 100% · `Assets\StoreLogo.png` 50×50, `Assets\Square44x44Logo.png` 44×44, `Assets\Square150x150Logo.png` 150×150. Validar escalas y ficha aparte / validate scale variants and listing art separately.

Comando propuesto [7] desde el SDK con salida nueva fuera de stage. No ejecutado. / Proposed SDK command [7] with a fresh output path outside staging. Not executed.

```powershell
MakeAppx.exe pack /d .\stage /p .\out\SavePhoenix-lab-x64.msix
```

### Matriz de aceptación / Acceptance matrix

Usar exclusivamente usuarios y partidas ficticias. Anotar versión de Windows, paquete, salida, hashes y resultado sin rutas personales. / Use disposable accounts and dummy saves only. Record OS and package versions, exit codes, hashes and outcomes without personal paths.

| Caso / Case | Prueba y criterio / Test and pass condition |
|---|---|
| Instalación / Install | Usuario estándar, base nueva y portable previo por separado. Probar lanzador, Tk, autodiagnóstico actualizado, copia manual y cierre estable. / Standard user, clean and legacy cases separately. Verify launcher, Tk, current self-test, manual backup and stable close. |
| Visibilidad / Visibility | Crear niveles 1 y 2 en carpeta normal y AppData local y roaming, con archivos existentes y nuevos. Restaurar y comparar SHA-256 desde un proceso externo sin empaquetar. / Test levels 1 and 2 in ordinary, local and roaming AppData folders, existing and new files. Compare restored SHA-256 outside the package. |
| Interrupción / Interruption | Simular corte en segunda ubicación y USB ausente. Comprobar registro, previas, reintento y cancelación sin pérdida. / Simulate a second-location interruption and missing USB. Verify journals, prior copies, retry and cancellation without loss. |
| Actualización / Update | A → B con misma identidad y versión mayor en orden numérico. Verificar perfiles, ZIP, importaciones, inicio optativo único y estado desactivado. / Same identity and higher version. Verify profiles, ZIPs, imports, one opted-in launch and disabled state. |
| Desinstalar y reinstalar / Remove and reinstall | Comparar hashes desde fuera antes y después de quitar B. Reinstalar en el mismo usuario y recuperar perfiles y ambas versiones desde exportación. Probar otro usuario aislado. / Compare external hashes before and after removal. Reinstall for the same user and recover profiles and both versions from export. Check isolation under a second user. |
| Certificación / Certification | WACK en Windows, revisar errores, política de privacidad, soporte y justificación de capacidades [4, 9]. / Run WACK on Windows and review errors, privacy, support and capability justification [4, 9]. |

**Primera entrega solo si se autoriza / First submission only if authorized** · **Private audience** desde el inicio, grupo de prueba con consentimiento, **Free**, sin cambio programado a público. Elegir **Don't publish this submission until I select Publish now** [5, 8]. Enviar como pública impide volver a privada. / Start with a consenting private group, Free pricing, no scheduled public transition and the manual publishing hold above. Submitting as public prevents switching back to private. No submission is authorized here.

## Fuentes Microsoft / Microsoft references
1. [Packaged desktop apps and virtualization](https://learn.microsoft.com/en-us/windows/msix/desktop/desktop-to-uwp-behind-the-scenes)
2. [Desktop extensions](https://learn.microsoft.com/en-us/windows/apps/desktop/modernize/desktop-to-uwp-extensions)
3. [Manual conversion and manifest](https://learn.microsoft.com/en-us/windows/msix/desktop/desktop-to-uwp-manual-conversion)
4. [Store readiness checklist](https://learn.microsoft.com/en-us/windows/apps/publish/store-readiness-checklist)
5. [MSIX visibility](https://learn.microsoft.com/en-us/windows/apps/publish/publish-your-app/msix/visibility-options)
6. [StartupTask](https://learn.microsoft.com/en-us/uwp/api/windows.applicationmodel.startuptask)
7. [MakeAppx](https://learn.microsoft.com/en-us/windows/msix/package/create-app-package-with-makeappx-tool)
8. [Publishing hold](https://learn.microsoft.com/en-us/windows/apps/publish/publish-your-app/msix/manage-submission-options)
9. [Support information](https://learn.microsoft.com/en-us/windows/apps/publish/publish-your-app/msix/support-info)
