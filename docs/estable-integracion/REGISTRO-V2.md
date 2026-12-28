# Registro experimental de recuperación V2

Implementación aislada en `recovery_protocol/registry.py`. Solo usar con una base de prueba. Ni la aplicación ni el empaquetador la importan. Comparte el [contrato del clasificador](CLASIFICACION-V2.md). No publica archivos, no intercambia raíces y no retira avisos.

## Secuencia de prueba

1. `install_schema(db)` requiere una base ProfileDB existente. Crea exclusivamente la tabla versionada `recovery_v2` en una transacción explícita. Repetir conserva filas y pruebas anteriores. Una definición distinta se rechaza sin migración.
2. El llamador de prueba usa un identificador nuevo de 32 dígitos hexadecimales y `staging(items, operation)` para conocer las rutas hermanas exclusivas. Prepara los datos sin reemplazar nada. `proposal(db, name, operation, version)` devuelve el registro canónico para revisión, con las huellas del PG local, perfil anterior, objetivo, activas y datos preparados. El llamador prepara el aviso exacto con `classifier.notice(operation, json.loads(reviewed))` y conserva su identidad física desde la creación. Ninguna ruta se toma del aviso.
3. `prepare(db, name, operation, version, reviewed, notice_pin, guard=...)` verifica de nuevo la propuesta y el aviso temporal. Solo el retorno normal confirma la inserción de prepared. Un segundo intento de inserción, incluso idéntico, falla sin sustituir la evidencia. Tras una interrupción hay que consultar la operación original y revisar el estado, jamás crear otra para resolver la primera.
4. Solo el fixture publica y mueve los datos. El aviso conserva su identidad en el mismo directorio. Si falta o el intercambio queda incompleto, se conserva prepared para rescate y revisión.
5. `commit` recibe los mismos argumentos. Exige el dictamen instalado de una inspección nueva y la fila exacta. El guard de solo lectura puede cancelar lanzando una excepción al inicio o antes de la última verificación. Después se vuelven a comprobar los árboles y la fuente. La fase final no admite cancelación. El CAS actualiza solo el JSON del perfil elegido (id, base y manual_restore) y el sello y fase de la fila correspondiente. Ambas escrituras se confirman juntas. Nunca se borra la fila. Si falla la transacción, volver a consultar antes de reintentar sobre la misma evidencia. Si ya consta committed, no repetir la confirmación.

## Límites de integración

Se abren conexiones SQLite en modo de lectura y escritura sin creación, con sincronización FULL y espera por bloqueo de 50 ms. La espera no limita el tiempo del sistema de archivos. La transacción compara el contexto íntegro, evidencia, identidad y metadatos de los caminos críticos y el aviso pequeño. Un cambio concurrente de otro perfil durante la revisión puede obligar a repetirla. Un perfil independiente ya actualizado se conserva. No se recorren árboles, leen ZIP ni ejecutan callbacks bajo el bloqueo.

No hay atomicidad entre SQLite y los sistemas de archivos. Un escritor externo que modifique un archivo interno tras la última lectura sin cambiar la identidad o metadatos de su raíz podría pasar inadvertido. El futuro integrador deberá excluir operaciones incompatibles, comprobar juego cerrado y consentimiento y gestionar la interrupción sin deducir el linaje. Las pruebas presuponen una base local de confianza y un solo coordinador. El sello no autentica frente a sustitución de todas las evidencias.

Antes de activar este flujo hay que permitir rescatar las previas V2 por ubicación derivada y verificarlas en un archivo independiente fuera del espacio reservado. Hace falta diseñar el retiro del registro y aviso tolerante a cortes, sin destruir originales. Hasta entonces se mantienen las reservas. Los estados legados, alterados o ambiguos solo permiten rescate independiente. No hay reanudación automática.

Pruebas con `python -B -m unittest test_recovery_registry test_recovery_protocol`. Solo datos ficticios. Los reinicios reabren SQLite y los cortes se modelan en las fronteras de publicación. No equivalen a una prueba de pérdida eléctrica ni de Windows físico.

### Confianza y dispositivos

Quien invoque el registro debe seleccionar la base confiable y fijar su identidad física desde la apertura. Verificar el esquema y la marca de inicialización del dispositivo solicitado no distingue una réplica completa con el mismo dispositivo. Los controles físicos del registro cubren la operación en curso. Un dispositivo explícito inicializado puede compartir la base con el predeterminado mientras este sigue en la bienvenida. El predeterminado requerirá su propia inicialización con `open_profiles()` antes de usar el registro.
