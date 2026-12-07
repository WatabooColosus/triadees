# H13 — Admisión nativa y medición física
Corte: 2026-12-07. Agencia Digital Wataboo.
Estado: protocolo de aceptación, no certificación física ni autorización productiva.

## Evidencias disponibles
- Regulación JNI #215: 11/11 flujos, revisión RAM/térmica bajo lease; no política completa.
- GGUF #216: 9/9 flujos en el candidato; descriptor retenido y SHA-256 antes de cargar.
- Instalador Android e3dee506: 3/3 flujos; contención y recuperación en emulador (47883374273).
- Telemetría a2629ef: 3/3 flujos; CLOCK_BOOTTIME de Python encierra reloj Java; load_known=false (47883821237).
- Puente temporal aaf291f: 3/3 flujos host; no activación productiva.
- Coste SHA bdd9472, Android emulado CPU (47877735296): Qwen 491400032 bytes, 14 muestras, mediana 1371.834 ms, máximo 1435.545 ms; Nomic 344120288 bytes, 36 muestras, mediana 959.590 ms, máximo 1780.272 ms. No extrapolar a ARM64 físico.
- Convergencia 73e7d78: candidato independiente; exigir resultado del laboratorio combinado.

## Contrato de carga del procesador
/proc/loadavg puede estar restringido al UID de la aplicación. No sustituir load1min por número de núcleos, frecuencia, temperatura, tiempo de CPU de la app, PSS ni cero. Una medida de CPU propia no representa presión global ni equivale a load average. Registrar fuente, unidad, alcance y disponibilidad. Mientras load1min sea null, la política canónica opcional debe denegar (telemetry_incomplete u otra razón previa válida). Una política Android alternativa requiere contrato y aprobación separados, observación real, pruebas negativas y comparación con la política existente; no conceder capacidades por ausencia de datos.

## Medición de memoria en ARM64
1. APK de laboratorio identificada por SHA, firma, versionCode, ABI, modelo GGUF y backend; sin datos de usuario, sin cambios a la Bodega. Registrar sistema/SoC y estado térmico, alimentación y batería.
2. Registrar PSS/RSS de proceso mediante APIs disponibles y memoria disponible del sistema antes de adquirir el lease, tras hash, durante carga, creación de contexto, prefill, generación/embedding y después de liberar. Identificar métricas y unidad; no llamar PSS a RSS. Registrar errores y huecos de muestreo. No equiparar tamaño GGUF con working set.
3. Medir muestras periódicas con intervalo declarado, además de marcas de fase. Un máximo observado no garantiza un pico real; incluir incertidumbre y margen explícito. No sumar PSS y RSS. Incluir memoria del proceso y cualquier worker auxiliar, sin doble conteo de páginas compartidas.
4. Repetir arranque frío y cálido, mínimo cinco ciclos por motor y configuración, con carga serial Qwen → Nomic → Qwen, mismo corpus y límites. Registrar latencia SHA, carga, contexto, primer token, decode, embedding, pico observado, recuperación al finalizar, temperatura y cancelaciones. Comparar muestreo activado/desactivado para documentar sobrecoste.
5. Usar el máximo observado más margen justificado como candidato de cota, con procedencia de la medición, modelo SHA, backend, ABI, contexto, hilos y versión. Rechazar cota fuera de 1..4096 MiB o configuración distinta. El margen de reserva canónico de 1024 MiB sigue siendo adicional. No deducir cota de otra configuración o emulador.
6. Ejecutar condiciones negativas mediante fixtures controladas antes de probar condiciones normales físicamente. No provocar sobrecalentamiento, batería agotada o presión extrema. Abortos, falta de sensor o cierre del proceso se registran como BLOCKED/NOT_RUN, no PASS.

## Puertas de promoción
- A: pruebas de transporte real y frescura; sensores desconocidos preservados.
- B: identidad, integridad, exclusividad, instalador coordinado y recuperación, todos en el mismo candidato.
- C: cotas de memoria físicas reproducibles por configuración; fuente de presión global validada o alternativa gobernada explícitamente.
- D: prueba de admisión bajo bloqueo con medición nueva, antes de inferencia; pruebas de batería, RAM, almacenamiento, temperatura, frescura, carga y cancelación.
- E: actualización firmada y conservación de identidad/datos, regresión física sostenida, rollback y evidencia de límites.

No habilitar la política completa ni declarar Full mientras C/D/E estén pendientes. No hacer uso de GPU o NPU por inferencia de disponibilidad; repetir las mediciones y comprobar aceleración real.
