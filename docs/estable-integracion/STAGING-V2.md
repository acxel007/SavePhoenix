# Preparación aislada de un PG local

El coordinador de confianza usa `staging.review(db, nombre, versión)` y presenta perfil, ubicaciones, versión y bytes. Sólo con juego cerrado, sesión estable y exclusión cooperativa mantenida llama a `staging.stage(db, revisión, guard=..., confirm=...)`. Ambos callbacks deben devolver exactamente `True`. La revisión caduca en 120 segundos para la admisión. La operación requiere el esquema V2 ya instalado. No hay migraciones.

| Corte | Evidencia al reabrir |
|---|---|
| Antes del primer commit | Ningún archivo creado por esta operación |
| Tras el primer commit | La única fila recovery_v2 tiene fase staging, incluso sin hermanos visibles |
| Durante copia o aviso | Misma fila y cualquier material parcial, sin adoptar ni limpiar |
| Tras el segundo commit | Misma clave, fase prepared, aviso temporal y etapas verificables con prepared.plan |

La intención contiene el contexto previo y objetivo, versión, huella física y de contenido del PG, y huellas originales por ubicación. Su sello cubre perfil, conjunto canónico, operación, fase y registro. No se guarda una ruta suministrada por el archivo. La clave única excluye otro escritor sobre el mismo perfil, conjunto u operación. El índice bloquea el perfil aun sin aviso. Un lector anterior que desconoce staging puede restringir toda la base. Se deben actualizar juntos los consumidores experimentales.

Se usan los filtros de índice PG, límite de 16 MiB de metadatos, miembros STORED/DEFLATED, validación de nombres, layout, juego y SHA por archivo. El espacio se estima por dispositivo con tamaños declarados. No reserva espacio ni garantiza cabida ante cuotas o sobrecoste de directorios. La copia por bloques crea exclusivamente hermanos nuevos y archivos nuevos dentro de ellos. Se sincronizan archivos y en Linux directorios. Las comprobaciones de contenido ocurren fuera de la transacción de escritura. La transición CAS exige la intención exacta y conserva el contrato PREPARED existente.

Tras InspectPending o pérdida de respuesta, consultar el índice y la fila durable. Si la base está ocupada o la evidencia es ambigua, mantener la revisión pendiente. Una intención staging interrumpida requiere una futura resolución explícita que inventaríe y preserve lo encontrado. No volver a extraer sobre esos nombres, adoptar una etapa, retirar la fila ni automatizar la continuación. Sólo un PREPARED verificado permite solicitar por separado nueva revisión y consentimiento para continuar.

Se presupone una base confiable y coordinación entre escritores. Los hashes no prueban autoría del PG. No hay atomicidad entre SQLite y el sistema de archivos ni protección absoluta frente a sustituciones externas entre comprobación y llamada al sistema. Las lecturas completas pueden tardar y la cancelación se comprueba entre fases y durante la copia. Windows físico y pérdida eléctrica pendientes. Sin activación en la aplicación.
