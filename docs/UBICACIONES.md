# Varias ubicaciones por juego / Multiple save locations

## Español

En **Configurar juego**, agregá las carpetas o archivos exclusivos de las partidas. Cada elemento tiene un identificador. Por defecto es el nombre de la carpeta o archivo. Usá **Cambiar ID** para poner nombres sencillos como `progreso` y `ajustes` y usá los mismos en la PC y la Legion Go. Los identificadores no distinguen mayúsculas de minúsculas y no pueden repetirse en el mismo perfil. No incluyas rutas ni datos privados.

Las rutas y el orden de la lista pueden ser distintos entre equipos. Por ejemplo, la carpeta `PartidasPC` y la carpeta `SaveDataGo` pueden compartir el ID `progreso`. Se vincula carpeta con carpeta y archivo con archivo. Si los identificadores o tipos no coinciden con el respaldo, SavePhoenix no sustituye tus partidas.

Si venís de una beta que guardaba varias ubicaciones solo por su orden, conservá los ZIP anteriores. Este formato no permite validar la correspondencia de las ubicaciones, así que SavePhoenix no los restaura automáticamente ni adivina su destino. Con el juego cerrado, verificá los archivos de origen y creá un nuevo respaldo desde el equipo que tenga el progreso correcto. Las copias antiguas de una sola carpeta siguen siendo compatibles. Ante dudas, ensayá con archivos ficticios.

## English

In **Configure game**, add only folders or files dedicated to the game's save data. Each location has an ID, which defaults to the folder or file name. Use **Change ID** to set simple labels such as `progress` and `settings`, and use those same IDs on the PC and Legion Go. IDs are case-insensitive and must be unique within each profile. Do not enter a full path or private information as an ID.

Local paths and list order may differ between computers. For example, `DesktopSaves` and `HandheldSaveData` can both use the ID `progress`. Folder IDs match folders and file IDs match files. If IDs or types do not match the backup, SavePhoenix will not replace your saves.

Keep ZIP files from earlier betas that recorded multiple locations by position only. SavePhoenix cannot verify those location mappings, so it will not automatically restore them or guess a destination. Close the game, verify your local files, and create a new backup from the device with the correct progress. Older single-folder backups remain compatible. If uncertain, practice on dummy files first.

## Catálogo local de Windows / Local Windows catalog

[Ubicaciones y fuentes oficiales por AppID](GUIA.md#buscar-partidas-conocidas--prototipo-de-windows) · [English guide and sources](GUIDE.en.md) · [Microsoft Known Folder IDs](https://learn.microsoft.com/en-us/windows/win32/shell/knownfolderid) · [SHGetKnownFolderPath](https://learn.microsoft.com/en-us/windows/win32/api/shlobj_core/nf-shlobj_core-shgetknownfolderpath)

La búsqueda usa las carpetas de Windows del usuario actual. Solo admite un perfil local estándar en una unidad fija y sus rutas predeterminadas `AppData/Roaming`, `Documents` y `Saved Games`. No crea carpetas, enumera subdirectorios de partidas ni lee su contenido. Si Documentos está redirigido, por ejemplo a OneDrive, elegí la ubicación manualmente. La existencia de una carpeta no prueba que contenga el progreso actual.

The lookup uses the current Windows user's known folders. Only the standard paths above in a standard profile on a fixed local drive qualify. It does not create folders, list save subdirectories or read save contents. Select redirected folders manually, including Documents moved to OneDrive. A folder’s presence does not prove it holds current progress.
