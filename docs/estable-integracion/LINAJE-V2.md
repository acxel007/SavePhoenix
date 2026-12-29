# Diagnóstico posterior a la cancelación vacía

`recovery_protocol.lineage.review(db, nombre, operación)` exige seleccionar explícitamente el recibo terminal `empty-staging-v2`. Devuelve un informe inmutable. **Toda salida mantiene la revisión del padre pendiente.** No usar el informe como permiso, selección persistente o fundamento para cambiar el perfil.

| Estado | Interpretación |
|---|---|
| aligned | La referencia, la base y la cabeza única concuerdan. Falta la decisión humana. |
| would-branch | El juego usaría su versión guardada aunque la cabeza sea otra. Un nuevo respaldo podría crear una rama. |
| parent-mismatch | Los datos manuales usarían la cabeza única, diferente de la referencia guardada. |
| conflict | Varias cabezas. En datos manuales el motor rechazaría la operación. En juegos el padre teórico sigue siendo la referencia del perfil. |
| no-local-data / partial-local-data | No hay archivos activos o falta alguna ubicación. Revisar antes de interpretar ausencias como cambios. |
| history-missing / history-unverified / source-changed | Faltan versiones, no se pudo verificar el grafo completo o se sustituyó la fuente registrada. Revisar una referencia íntegra o una futura raíz independiente. |
| reference-required / base-mismatch | No existe referencia y base utilizables, o las huellas de la base difieren de la versión indicada. No inventar una base nueva. |
| context-unverified | Revisar identidad, recibo, propiedad, ubicaciones y estabilidad de la lectura. |

`parent` describe la regla que se aplicaría si se llegara a crear un ZIP. No predice que vaya a crearse. `local` distingue archivos iguales a la base, cambios pendientes, conjunto vacío, ausencia previa total o parcial y base desconocida. `changed_since_close` compara los árboles con las huellas originales del cierre, incluidas identidades físicas. Puede haber cambios anteriores aún pendientes. `heads` usa el grafo de Partidas exclusivamente sobre índices verificados. No se desempata por fecha.

La lectura comprueba todos los PG locales y sus contenidos. Un diseño antiguo incompatible también obliga a revisión. Sólo la fuente de la intención tiene una huella física y de contenido histórica en el recibo. Para las demás versiones se comprueban la integridad interna, las relaciones disponibles y la estabilidad durante la lectura. No puede demostrarse la ausencia de una rama eliminada sin referencias, ni autenticar una sustitución integral de una base confiable. El resumen del informe identifica la observación, sin garantizar una instantánea atómica entre disco y SQLite. Las verificaciones pueden ser costosas. Sin integración en la interfaz ni en el monitor.
