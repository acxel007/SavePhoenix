# Revisión local del padre tras cancelar una preparación vacía

Experimento aislado. El coordinador presenta el resultado de
`decision.propose(db, nombre, operación)`, incluidas ubicaciones, referencia,
padre, regla, cantidad de versiones y estado local. «Pendiente» compara los
archivos con la base. El cambio desde la cancelación es una comparación distinta.
Solo se admite un historial alineado con datos locales completos.

`record(db, propuesta, guard=..., confirm=...)` exige guardia positiva del
coordinador y confirmación explícita sobre esa vista (por defecto se rechaza).
Relee después de confirmar. Cada propuesta fija la revisión anterior y su sello. En cada lectura se verifica
la secuencia completa en meta `parent-decision/v2/<operación>/<número>`.
Una decisión v1 previa, si existe, sigue intacta como origen de la cadena.
Cada nueva revisión incorpora el sello anterior y las huellas del contexto sin
rutas en claro. Un INSERT y el avance condicional de `head` se confirman juntos.
Solo la última revisión cuenta, incluso si vuelven los bytes de una anterior.
Se rechazan huecos, duplicados consecutivos, cabeza incoherente y propuestas
competidoras obsoletas. Una respuesta incierta requiere inspeccionar de nuevo.
Si cambió la evidencia y sigue alineada, se puede pedir otro consentimiento.
La cadena no detecta la restauración íntegra de una instantánea antigua de la
base ni cambios externos que no dejen rastro observable.
La comparación de revisión SQL puede rechazar también una escritura ajena
entre la última lectura y la reserva. Volver a inspeccionar ante incertidumbre.

`matches(db, nombre, operación)` compara la evidencia canónica completa
recalculada. Un resultado negativo puede indicar indisponibilidad. Un positivo
solo describe esa inspección. El veto persiste siempre. R2 necesitará volver
a comprobar la evidencia y la exclusión en su propia operación protegida.
SQLite no congela el disco. Los sellos detectan inconsistencias, sin autenticar
una base íntegramente falsificada ni demostrar la identidad del operador.
El límite temporal del CAS no interrumpe llamadas bloqueadas del sistema.
