# Revisión local del padre tras cancelar una preparación vacía

Experimento aislado. El coordinador presenta el resultado de
`decision.propose(db, nombre, operación)`, incluidas ubicaciones, referencia,
padre, regla, cantidad de versiones y estado local. «Pendiente» compara los
archivos con la base. El cambio desde la cancelación es una comparación distinta.
Solo se admite un historial alineado con datos locales completos.

`record(db, propuesta, guard=..., confirm=...)` exige guardia positiva del
coordinador y confirmación explícita sobre esa vista (por defecto se rechaza).
Relee después de confirmar. Reserva una sola clave meta
`parent-decision/v1/<operación>` por INSERT, con huellas del contexto y pruebas
verificadas. No incluye rutas en claro. No sustituye decisiones obsoletas.
La comparación de revisión SQL puede rechazar también una escritura ajena
entre la última lectura y la reserva. Volver a inspeccionar ante incertidumbre.

`matches(db, nombre, operación)` compara la evidencia canónica completa
recalculada. Un resultado negativo puede indicar indisponibilidad. Un positivo
solo describe esa inspección. El veto persiste siempre. R2 necesitará volver
a comprobar la evidencia y la exclusión en su propia operación protegida.
SQLite no congela el disco. Los sellos detectan inconsistencias, sin autenticar
una base íntegramente falsificada ni demostrar la identidad del operador.
El límite temporal del CAS no interrumpe llamadas bloqueadas del sistema.
