# R1 · Restaurar y confirmar el perfil

La base 3C aplicaba la rama elegida y retiraba el marcador antes de guardar el perfil. El ejemplo de [892ff26](https://github.com/acxel007/SavePhoenix/tree/892ff26130dfcc49675600f121b4350d22606f7a/docs/estable-integracion) terminaba con la versión local en SQLite y la otra versión en disco. El respaldo siguiente tenía el padre equivocado.

## Reproducción offline

Desde la raíz del repositorio, con Python 3.11 o posterior, ejecutar

```sh
python -B docs/estable-integracion/merge_boundary.py
python -B -X faulthandler -m unittest -v test_restore_commit
```

El primer ejemplo termina abruptamente el proceso hijo tras restaurar la rama elegida y comprueba que SQLite y los archivos indican esa misma rama. Comprueba también las dos ramas intactas, los tres ZIP idénticos y el padre del respaldo siguiente. No se publica una unión. La acción de unir queda desactivada en esta revisión.

El segundo usa SQLite y archivos temporales. Para una y varias ubicaciones, interrumpe el proceso antes y después de publicar el marcador, tras desplazar la partida anterior, tras instalar una ubicación, antes y después de confirmar SQLite y al terminar. Incluye fallo de escritura mediante trigger, error al retirar el marcador, cambios de cuenta y rutas solapadas. Las pruebas con interfaz usan Tk y Drive simulado.

## Decisión al reiniciar

- Antes de publicar el marcador se registra en SQLite una huella de sus bytes e identidad física y una huella por ubicación previa. El marcador lleva el formato SavePhoenix-R1 y tres huellas en el campo R1 (`r1`). Vinculan el contexto anterior, el objetivo y el contenido previo con los datos e identidad del marcador. No incluye credenciales ni rutas absolutas nuevas.
- La transacción SQLite compara el contexto leído y actualiza solo el perfil correspondiente. En la misma transacción guarda en `meta` la huella del último marcador confirmado para ese perfil. El cálculo de hashes de partidas y archivos ZIP queda fuera del bloqueo de escritura.
- Si falta la confirmación, **Recuperar operación interrumpida** conserva las ubicaciones activas y solo repone las ubicaciones ausentes desde previas verificadas individualmente. No cambia la versión en SQLite. Si la partida activa es distinta, revisala antes de hacer un nuevo respaldo. Los datos desplazados se conservan aparte. Si la confirmación ya existe, solo se ofrece retirar el aviso correspondiente. En ambos casos se pide confirmación. Si no coinciden el contexto o los datos exigidos, se detiene la operación. Volvé a la cuenta y las rutas originales y conservá los archivos para revisión.
- Los registros anteriores a R1 sin evidencia de R1 siguen su procedimiento previo. Un registro experimental R1 sin la prueba nueva requiere revisión manual. No borres claves ni edites el marcador. No prueban que se haya confirmado una versión. Las huellas ayudan a comprobar coherencia local, no autentican archivos frente a quien pueda reescribir la base y el disco.
- Los auxiliares sin perfil SQLite, usados con diccionarios de prueba, no pueden confirmar datos durables. Las rutas de la aplicación aportan el contexto desde la ventana o el trabajador.

Estas pruebas cubren cortes de proceso en Linux. Quedan pendientes Windows, Legion Go, cortes eléctricos reales y Google Drive real. La publicación transaccional de ZIP y el reintento del monitor quedan para R2.
