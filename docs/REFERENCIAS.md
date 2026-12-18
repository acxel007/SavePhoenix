# Decisiones de diseño y licencias

Se compararon los proyectos como referencias de comportamiento. Esta versión continúa el código de SavePhoenix Beta 06. No incorpora código, manifiestos, bases de datos ni recursos gráficos de esos tres proyectos.

| Proyecto | Licencia consultada | Decisión para SavePhoenix |
| --- | --- | --- |
| [Ludusavi](https://github.com/mtkennerly/ludusavi) y [su manifiesto](https://github.com/mtkennerly/ludusavi-manifest) | [MIT del programa](https://github.com/mtkennerly/ludusavi/blob/master/LICENSE) y [MIT del manifiesto](https://github.com/mtkennerly/ludusavi-manifest/blob/master/LICENSE) | Su catálogo separa el conocimiento del juego de las rutas locales. Aquí las sugerencias son locales, opcionales y editables. No se importa su catálogo. |
| [rclone](https://rclone.org/) | [MIT](https://rclone.org/licence/) | La distinción entre [copy](https://rclone.org/commands/rclone_copy/) y [sync](https://rclone.org/commands/rclone_sync/) importa para la recuperación. La carpeta compartida recibe las versiones ausentes en ambos sentidos. Eliminar localmente no ordena borrar el otro extremo. |
| [Nimbus de t0mbi](https://github.com/t0mbi/nimbus) | MIT declarada en [Cargo.toml](https://github.com/t0mbi/nimbus/blob/main/Cargo.toml) y en el [README](https://github.com/t0mbi/nimbus#license). No se encontró un archivo LICENSE independiente en la raíz. | Su servicio en segundo plano permite mantener el acceso habitual. SavePhoenix observa procesos y aplaza la copia hasta el cierre. Prepara las versiones nuevas sin restaurar automáticamente al ver un arranque externo. |

## Servicios y distribución

Se conserva el permiso [drive.file de Google Drive](https://developers.google.com/workspace/drive/api/guides/api-specific-auth) de la Beta 06. El cliente OAuth se configura fuera del paquete. La sesión persistente en Windows usa WinVault. La carpeta sincronizada es una alternativa independiente.

El ZIP incluye los avisos del runtime, Go, Tcl/Tk y las dependencias de Python en la carpeta Licencias. Las versiones de los paquetes se fijan mediante las huellas de wheels-win-amd64.json. Las licencias de los proyectos de referencia no determinan la licencia de SavePhoenix.
