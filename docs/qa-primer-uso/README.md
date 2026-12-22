# SavePhoenix · Preparacion 01 · Primer uso / First use

[55df81d](https://github.com/acxel007/SavePhoenix/commit/55df81dcc7add510a11adec18cde165e4078e3ac) · [English](#english)

## Español

**Se recuperó el nivel 1 y se conservó el nivel 2 en ambas resoluciones.** Sin P1 observado. El principal riesgo para el primer respaldo fue la legibilidad en un entorno gráfico concreto. Esta prueba no certifica el portable de Windows.

### Tres prioridades

1. **P2 en laboratorio · Selector ilegible.** En Linux con Tk 9.0.4, abrir el selector en español deja dos filas vacías bajo Deutsch. Elegir la sexta en 1280 × 800 o la séptima en 1024 × 576 deja la mayoría de los botones sin texto. La preferencia guardada fue respectivamente `zh-CN` y `ja`. Se puede volver a la primera fila para recuperar Español. En la misma máquina con otro intérprete y Tk 8.6.16 a 1024 × 576 se leen ambos nombres y la interfaz china. Hay fuentes Noto CJK instaladas. Causa sin aislar. Verificar primero el renderizado en el runtime Windows entregado. [Chino en Tk 9](zh86.png) · [Control en Tk 8.6](zh87.png)
2. **P3 · El requisito para importar aparece tarde.** En el juego local manual con dos versiones, elegir **Importar respaldo PG (.zip)**, seleccionar el ZIP recién exportado y confirmar. Solo entonces se explica que hace falta historial vacío. El rechazo protegió ambas versiones. Mostrar el requisito antes del selector y distinguir esta acción de **Restaurar versión seleccionada** para quien ya tiene historial. [Rechazo](refused85.png) · [Importación en perfil vacío](import86.png)
3. **P3 · El inicio sugiere requisitos innecesarios.** La bienvenida indica elegir ejecutable y abrir el juego, y el pie pide una carpeta exclusiva de copias. En **Agregar → Agregar juego** bastaron nombre y carpeta de partidas. El ejecutable es opcional para el botón y el historial local se crea automáticamente. Mostrar esa ruta mínima y señalar **Respaldar ahora**. [Inicio](inicio85.png) · [Editor](editor85.png)

### Recorrido y controles

- Linux, Xvfb, xfwm4, español, perfiles de usuario temporales independientes. Abrí `python Partidas.py` sin consultar la guía. Usé clics y teclas generados con XTest en controles y diálogos visibles, sin sustituir funciones. No conecté Google ni usé Steam. Los selectores nativos de Tk mostraron algunas etiquetas en inglés. No probé hardware USB, Windows, escalado de pantalla ni usuarios humanos.
- En 1024 × 576, **Ahora no → Agregar → Agregar juego**, nombre inventado, **+ Carpeta**, **Solo en esta PC**, **Al pulsar Respaldar ahora**. Guardé dos veces con contenido distinto en un archivo ficticio y confirmé el cierre sin ejecutable. Seleccioné la fila más antigua, cancelé con Esc y comprobé el segundo contenido. Repetí y confirmé la restauración. Verifiqué el primero en origen y el segundo en la carpeta previa. Exporté la primera versión a una carpeta USB simulada.
- En 1280 × 800 creé el mismo juego con carpeta vacía distinta e historial vacío. Importé ese ZIP. El destino siguió vacío hasta pulsar **Aplicar versión nueva** y confirmar el cierre. Se recuperó el nivel 1. En un segundo juego repetí las dos copias, cancelación, restauración y exportación. Los SHA-256 de los dos ZIP de origen, la copia transportada, el ZIP importado y los dos del segundo juego se mantuvieron en sus respectivas comprobaciones. No se exigió igualdad entre un ZIP exportado y el del historial.
- Abrí Configuración, volví con Cerrar, cambié idiomas y cancelé una edición sin cambiar el nombre visible. En español se alcanzaron los botones principales y el estado en ambos tamaños. En alemán, el editor compacto mantuvo Guardar y Cancelar visibles. **Reportar fallo** abrió el diagnóstico, que cerré sin exportar ni enviar. No vi acceso directo a una guía en la pantalla inicial.
- Tiempo aproximado de laboratorio, con pausas para capturas y comprobaciones. Desde cada arranque hasta la primera copia en el primer equipo transcurrieron 32 s y hasta comprobar la restauración importada en el segundo, 57 s. Los perfiles estuvieron abiertos en paralelo. No sumar ni extrapolar a tiempos de usuario. Las capturas solo contienen datos de prueba.

## English

**Level 1 was recovered and level 2 preserved at both resolutions.** No P1 observed. This Linux session does not certify the Windows portable.

### Three priorities

1. **Lab P2 · Unreadable language choices.** On Linux with Tk 9.0.4 the last two rows below Deutsch were blank. Selecting row six at 1280 × 800 or seven at 1024 × 576 left most buttons blank. The saved choices were `zh-CN` and `ja` respectively. Selecting the first row restored Spanish. On the same host, another interpreter with Tk 8.6.16 at 1024 × 576 displayed both names and the Chinese interface. Noto CJK was installed. Cause unresolved. Check the shipped Windows runtime first. [Tk 9](zh86.png) · [Tk 8.6 comparison](zh87.png)
2. **P3 · Late import restriction.** With two local manual versions, select PG ZIP import, choose the exported ZIP and confirm. Only then does the app explain that history must be empty. Both versions were protected. Explain this before file selection and point users with existing history to restoring a selected version. [Rejection](refused85.png) · [Empty history import](import86.png)
3. **P3 · Unnecessary steps implied at startup.** The welcome screen suggests choosing an executable and launching the game. The footer asks for a dedicated backup folder. A name and save folder were sufficient. Show the manual shortcut to Back up now, with optional executable and automatic local history. [Start](inicio85.png) · [Editor](editor85.png)

### Walkthrough and checks

- Linux, Xvfb, xfwm4, Spanish, separate temporary user profiles. Started `python Partidas.py` without the guide. XTest delivered clicks and keystrokes to visible controls and dialogs without replacing application functions. Some Tk dialog labels were English. No Google or Steam use. Physical USB, Windows, display scaling and human trials remain untested.
- At 1024 × 576 declined metrics, added a fictional game and save folder, kept local manual defaults, backed up two different contents and confirmed closure without an executable. Selected the older row, pressed Esc at confirmation and verified level 2 remained. Repeated and confirmed. Verified level 1 in the source and level 2 in the previous folder. Exported level 1 to a simulated USB folder.
- At 1280 × 800 used the same game with a different empty folder and empty history. Import left the folder empty until Apply new version and explicit closure confirmation. Verified level 1. Repeated the two backups, cancellation, restore and export with a second game. SHA-256 checks preserved the original pair, transported ZIP, imported ZIP and second pair at their respective checks. Export and history archives need not be byte-identical to one another.
- Opened Settings, used Close, switched languages and cancelled an edit without changing the displayed name. Main actions and status were accessible in Spanish at both sizes. Save and Cancel remained visible in the compact German editor. Report a problem opened diagnostics and was closed without export or transmission. No direct guide link was apparent on the welcome screen.
- Approximate lab elapsed times including screenshots and checks, measured separately from each launch. First backup on the first profile took 32 s. Imported restore verified on the second took 57 s. Sessions overlapped. These are not human timings and should not be added. Screenshots contain only test data.
