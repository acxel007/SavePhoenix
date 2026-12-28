# Recuperación local v2 · propuesta en revisión

`recovery_protocol/classifier.py` se ejecuta solo desde pruebas. No figura en el portable, no instala tablas y no se invoca al iniciar la aplicación. La UI vigente sigue ofreciendo únicamente una copia de rescate independiente. Ningún dictamen autoriza escritura, sincronización ni inferencia de padre.

## Identificación

Se consulta SQLite con `mode=ro` y espera máxima de bloqueo de 50 ms. Se usa el dispositivo actual y la clave exacta del perfil. Se busca también por el conjunto de rutas normalizadas y ordenadas, sin depender de etiquetas ni del orden visual. Ambas claves y el identificador aleatorio de operación de 128 bits son únicos en la tabla propuesta. Una fila que coincide por una sola clave es contradictoria. La tabla debe existir en un almacén de confianza. Ausencia de tabla, perfil, base o acceso implica revisión.

El aviso se sitúa junto a la primera raíz en orden de ruta normalizada. Su nombre es `.savephoenix-v2-notice-<huella de ruta>`. Cada raíz reserva su propia hermana `.savephoenix-v2-previous-<huella de ruta>`. No reutilizar ni reemplazar esas rutas ocupadas. Antes de otra operación se requerirá conservar las previas en una ubicación independiente verificada. El aviso contiene únicamente la cabecera SavePhoenix/v2, la operación y la huella del registro canónico. No contiene instrucciones ni rutas. Se comprueban también los avisos alternativos por raíz, los marcadores anteriores individuales y los journals de orden original y lógico, incluida su evidencia SQLite pendiente. Una prueba histórica de commit retirada en su día sin aviso pendiente no concede permisos.

La fila vincula el perfil y conjunto a la operación, fase, registro JSON canónico y cadena de identidades físicas del aviso preparado en el mismo directorio. La huella de contexto comprende dispositivo, titular, raíces Drive, perfil exacto, directorios padre y caché. El registro guarda huellas anterior y objetivo, nombre PG estricto, identidad y SHA-256 del ZIP, huellas previas e instaladas por ubicación en orden lógico. Incluyen identidad física, nombres relativos, carpetas vacías y contenido. Una previa inicialmente ausente se representa con null. Se verifica la fuente contra juego, esquema y hashes internos. Solo se modela la restauración manual de un PG local con identidad y layout válidos. Otros flujos requieren revisión.

## Cortes y resultados

| Evidencia observada | Dictamen y límite |
|---|---|
| Sin fila ni aviso, alias o previa reservada | `no-record` solo describe lo observado. No acredita ausencia de una operación si se perdieron todas las pruebas. |
| Fila preparada sin aviso, aviso sin fila, restos antiguos, formatos alterados, DB inaccesible | `rescue-review`. Conservar todo y ofrecer rescate independiente. |
| Aviso publicado antes del intercambio, intercambio parcial, archivos faltantes, avance externo antes del commit o discrepancia de contexto | `rescue-review`. Nunca atribuir el progreso a la fuente ni al perfil anterior. |
| Perfil anterior exacto, aviso y fuente íntegros, todas las previas y activas coinciden con la preparación y el contenido PG | `review-installed`. Una revisión posterior podría ofrecer volver al estado previo o confirmar la referencia exacta. |
| Fase committed y perfil objetivo exacto con id, base y manual_restore, aviso, fuente y previas válidos | `review-notice-only`. Una fase futura podría retirar solo el aviso tras confirmar. Se admite progreso posterior en las activas presentes del tipo esperado. No se reemplaza ni se le atribuye contenido. |
| Aviso retirado pero fila aún presente | `rescue-review`, incluso si la fila dice committed. |

## Contrato de integración futura

1. Revisar cuenta, juego cerrado, exclusión de operaciones solapadas y destino. Preparar y comprobar la fuente, las ubicaciones temporales y el aviso sin alterar las activas. Calcular identidades en el mismo volumen y directorio de destino.
2. Guardar prepared con CAS corto sobre el perfil y contexto exactos antes de publicar el aviso sin reemplazo. Conservar el aviso durante todos los movimientos. Nunca mantener el bloqueo SQLite mientras se calcula un hash.
3. Actualizar perfil y evidencia committed en **la misma transacción** tras verificar el intercambio. El aviso permanece hasta confirmar durabilidad. Cualquier decisión posterior necesita otra revisión, comparación y consentimiento. Este módulo no implementa estos pasos.
4. La confianza reside en la base local íntegra. Las huellas detectan divergencias y no autentican frente a quien pueda reescribir todas las pruebas. Dos lecturas SQLite rodean la inspección de archivos, sin atomicidad conjunta entre volúmenes. No usar el dictamen como autorización persistente. Ante pérdida simultánea de todos los rastros se necesita evidencia independiente.

Prueba reproducible con `python -B -m unittest test_recovery_protocol`. Los casos construyen imágenes de disco y SQLite de cada frontera con directorios temporales y ZIP PG reales sintéticos. Se comparan membresía, identidades y bytes antes y después. No se simula durabilidad física ante un apagón ni se prueba Windows en esta etapa.

## Aislamiento de ubicaciones y límites para integrar

Antes de abrir el aviso o calcular huellas de contenido se comparan las raíces, cachés, espejos y carpetas externas con las previas reservadas, avisos y alias de cada perfil. Se comprueba identidad física en cada prefijo, también cuando falta el último componente. Un cruce afecta a los perfiles implicados. Si no se puede demostrar separación (volumen inaccesible, enlace o redirección), corresponde revisión. Una ruta con `..` nunca identifica al perfil consultado. Para excluir ubicaciones de terceros se puede reducir ese tramo solo tras comprobar el directorio atravesado. En Windows se usa la normalización de mayúsculas del sistema y se exige un montaje inequívoco para las raíces. Queda pendiente validarlo en Windows físico.

La interfaz de rescate actual clasifica con `rescate_local._role` únicamente las hermanas con sufijos anteriores. **No habilitar mutaciones V2** hasta que el rescate pueda derivar cada previa V2 desde las raíces confiables, validar su identidad y aislamiento y copiarla con selección y verificación explícitas. Nunca tomar rutas del marcador. Antes de retirar el registro se deberá conservar la previa en un archivo independiente verificado, sin borrar originales, o mantener pendiente la operación hasta resolver la reserva. Una previa aún en su nombre reservado impide devolver `no-record`, incluso si faltan la fila y el aviso. La pérdida simultánea de todas las pruebas sigue sin ser certificable.

### Reservas sin perfil de origen

El prefijo `.savephoenix-v2-` queda reservado en cualquier componente, sin distinguir mayúsculas, incluso para usos futuros. La clasificación del perfil consultado rechaza esas rutas en partidas, ubicaciones adicionales, caché, espejo y destino externo aunque el perfil original haya desaparecido o cambiado de ruta. Las rutas de otros perfiles siguen participando en las comparaciones físicas. Su nombre por sí solo no bloquea un perfil independiente.

La futura integración deberá impedir eliminar o reconfigurar un perfil pendiente, mantener disponible el rescate independiente y aplicar la misma reserva al validar la configuración antes de guardarla. El clasificador no busca restos recorriendo discos ni puede atribuir un alias físico externo que ya no esté representado en la configuración. Si no se puede comprobar una identidad necesaria, corresponde revisión. La ausencia de registro no certifica que no existan restos en otra ubicación.
