# Límite de la preparación de un respaldo en 3C

Base de código `2915ec5b16920794a4dd428545f4ffdb2ce18acd`. Solo diagnóstico. Desde la raíz del repositorio en Linux, con Python 3.11 o posterior, ejecutar

```sh
python -B docs/estable-integracion/merge_boundary.py
```

El programa usa perfiles, SQLite y archivos temporales. El hijo invoca la resolución real y termina con código 42 al entrar a la copia de unión, antes de generar su ZIP. El padre abre SQLite de nuevo y comprueba los bytes. No hace falta iniciar sesión ni abrir la interfaz.

## Resultado observado

- Dos ramas, local y other, con el mismo padre. Se elige other.
- Al interrumpir, la partida activa contiene other, la carpeta previa contiene local y SQLite conserva local. Siguen los tres ZIP originales byte por byte. No hay marcador pendiente.
- Tras escribir next en la partida activa y respaldar, el padre registrado es local. El trabajo nuevo parte de other. La unión seleccionada no quedó registrada.

## Por qué un registro de publicación aislado no cubre este caso

En Partidas.py, choose llama a resolve, que llama a restore antes de backup(merge=heads). Restore retira el marcador y cambia id/base en RAM. El proceso puede morir antes incluso de preparar el ZIP. El mismo problema de orden existe si se intenta iniciar la preparación después del retorno de restore con varias ubicaciones. Solo se ejecutó la variante de carpeta única.

Adelantar PREPARED sin acoplarlo al resultado de la restauración tampoco basta. Si el proceso muere antes de restaurar, la publicación automática de una unión preconstruida daría por aplicada una elección que no se completó. El contenido activo puede haber cambiado al reiniciar. No permite deducir qué ocurrió. Mantener una transacción SQLite abierta durante toda la operación incumpliría el límite de bloqueo y su rollback tampoco revierte los renombres del sistema de archivos.

## Alternativa para revisar antes de implementar

Separar en este flujo la restauración explícita de la confirmación de la unión. Mantener el marcador de restauración existente hasta confirmar por CAS el perfil y la versión elegida. Si hay interrupción con marcador, exigir la recuperación explícita antes de continuar. Solo después de confirmar la restauración y retirar el marcador iniciar el respaldo de unión con el PREPARED propuesto. Si falta la unión, conservar las ramas y pedir nueva confirmación, sin deducir ni publicar una unión a partir de datos activos cambiados. Requiere revisar el orden de confirmación y recuperación tanto de carpeta única como de varias ubicaciones, fuera de un cambio limitado al publicador ZIP.

No se implementó esa alternativa. Siguen pendientes los fallos de publicación/SQLite, escritura global desactualizada y reintento de monitor de 3C.
