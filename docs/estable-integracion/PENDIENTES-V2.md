# Índice experimental de evidencias pendientes

Solo diagnóstico y veto. No se importa desde la aplicación. El llamador debe fijar un
ProfileDB local confiable ya inicializado y su dispositivo. El esquema no distingue
una réplica del mismo almacén ni prueba ausencia si se perdió toda evidencia.
No construir ProfileDB para sondear una ruta desconocida.

## Contrato de integración futura

1. Consultar `pending.inspect(db, expected=mapa, expected_owner=cuenta)` con el mapa
   durable completo del dispositivo (sin filtrar por sesión) y cuenta vigente,
   incluso si es None. Un resultado con `review` veta todas las mutaciones.
   `busy` permite reintentar, `missing` requiere comprobar la base, `stale`
   exige releer, `database` o `unverified` requieren revisar formato y acceso.
   `orphan` indica evidencia sin atribución única, incluso de otro dispositivo
   si no se puede vincular al mapa actual. No inventar rutas ni adoptar filas.
   `schema='absent'` distingue una base reconocida sin tabla experimental.
2. Para cada perfil consultar `blocked(nombre)`, también desde monitor, respaldo,
   importación, restauración, reparación, sincronización, subida y sus callbacks.
   Mostrar motivos por perfil, permitir navegación y rescate independiente con
   sus propias guardas. Una fase committed también bloquea. No interpretar la
   presencia como autenticidad ni la ausencia como autorización.
3. Para alta, edición, cambio de cuenta, renombre, movimiento o baja, pasar además
   `proposed` (mapa completo resultante) y `owner` (cuenta resultante). Vetar
   si `rejected`, incluso si desapareció el nombre. Este campo solo evalúa el
   cambio propuesto. Cambiar la raíz Drive exige consultar todos los perfiles
   de esa cuenta y comparar sus vínculos durables. Nunca guardar un mapa obsoleto.
4. Repetir antes de publicar, invalidar vistas viejas y comparar dentro del CAS
   de escritura la identidad de DB, filas, cuenta, raíces y evidencias esperadas.
   Serializar mutaciones y revalidar físicamente las rutas en la operación.
   Dos lecturas SQL alrededor del sondeo detectan diferencias observadas, sin
   garantizar atomicidad entre SQLite y archivos ni detectar cambios de ida y vuelta.
   No activar antes de integrar estas condiciones y el rescate verificable.

## Alcance

Solo se consultan columnas de metadatos y nombres derivados de ubicaciones
configuradas, incluidos ambos órdenes del journal. Cada raíz conocida, incluso
un save anterior distinto de locations, reserva su aviso y previa V2, marcador
individual y los dos journals de una ubicación (archivo y carpeta). Se comprueban
también las claves durables de esos marcadores y journals. Se reutiliza la misma
consulta de claves para todas las raíces. Las reservas físicas vigentes siguen
excluidas al evaluar el mapa propuesto. Una ruta anterior canónica sin evidencia
ni conflictos puede corregirse. Normalizar un alias solo sirve para excluirlo.
Las claves restore-marker/ bloquean aunque falte el aviso. Las constancias
históricas restore/ por sí solas sobreviven al retiro y no son operaciones.
No se leen avisos, ZIP ni partidas. Se calculan claves de nombres, sin recorrer
directorios. Las previas antiguas con token arbitrario no se descubren sin
selección explícita en rescate. No se puede detectar una reserva huérfana
invisible bajo un ancestro sin evidencia ni raíz conocida.

Topes de inspección, sin truncar ni imponer límites al contenido de partidas:
512 filas y 16 Mi de caracteres o bytes por consulta de inventario, límite SQLite
de 4 MiB por registro y 32 ubicaciones por juego. Excesos o volúmenes no
verificables requieren revisión. La espera SQLite de 50 ms por contención no
limita latencia del sistema de archivos. Usar fuera del hilo gráfico.
