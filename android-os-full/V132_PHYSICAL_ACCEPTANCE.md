# V132 — aceptación física en Xiaomi Pad 7

Estado inicial: **NOT_RUN**. No es una certificación física.
Fuente exacta del candidato: `e3c4b85b35bc172b9cb3db817c2cf62a691ef971`.
CI de firma: https://github.com/WatabooColosus/triadees/actions/runs/47725798646
No instalar una APK CI/debug. Solo usar el actualizador oficial cuando exista
la publicación android-native-v132 con APK y SHA256SUMS verificados.
No borrar datos, reinstalar, eliminar modelos ni abrir privilegios de root.

## Pruebas indispensables

| ID | Acción física | Evidencia esperada | Resultado |
|---|---|---|---|
| P01 | Actualizar desde V131 sin desinstalar; abrir Acerca de | VersionCode 132, sesión previa recuperable | NOT_RUN |
| P02 | Abrir una conversación conocida y consultar historial | Turnos anteriores intactos; no divulgar contenido en capturas | NOT_RUN |
| P03 | Consultar inventario de modelos | Qwen y Nomic previamente adquiridos disponibles sin nueva descarga obligatoria | NOT_RUN |
| P04 | Abrir Misiones con supervisor activo | Rust residente OBSERVED, scheduler existing_android_monitor, cycle > 0 | NOT_RUN |
| P05 | Tomar dos capturas de contadores Rust separadas por al menos 90 segundos | Segundo ciclo mayor, no modelo invocado por observador | NOT_RUN |
| P06 | Ver indicadores de Qualia | Ocho contadores observados; UNVERIFIED no equivale a cero | NOT_RUN |
| P07 | Conectar alimentación, verificar al menos 2048 MiB disponibles y temperatura segura; autorizar geometría si aún no se evaluó | 1/4 a 4/4, transferencia 1, dos relaciones revisadas, 0 llamadas al modelo | NOT_RUN |
| P08 | Esperar siguiente pulso y consultar reviewedLessons | Aumenta exactamente una lección respecto al valor anterior | NOT_RUN |
| P09 | Repetir la misma lección | Ya evaluada; sin incremento adicional | NOT_RUN |
| P10 | Autorizar números bajo las mismas condiciones si no se evaluó | Una segunda lección evaluada y contador incrementado una sola vez | NOT_RUN |
| P11 | Detener supervisor desde control interno, reiniciarlo con sesión autorizada | Nuevo ciclo; reviewedLessons se conserva, sin repetición automática | NOT_RUN |
| P12 | Minimizar usando Ω con permiso concedido; volver tras tres minutos | Continuidad si Android conserva el servicio; informar interrupción si lo detiene | NOT_RUN |
| P13 | Reiniciar dispositivo, abrir Tríade y recuperar sesión mediante flujo normal | Sin apertura de escritor no autorizado; lecciones e historial conservados | NOT_RUN |
| P14 | Cerrar sesión, comprobar pantalla de acceso; entrar nuevamente mediante flujo normal | Sin datos de sesión visibles tras revocación; nueva sesión recupera estado curricular | NOT_RUN |
| P15 | Preguntar en chat normal 27×14 y una pregunta conocida | Ruta existente responde sin regresión; esta versión no conecta currículo al chat | NOT_RUN |
| P16 | Abrir Bodega, buscar una conversación no sensible que existía antes de actualización | Historial y recuperación anterior disponibles; no certificar relevancia general por un ejemplo | NOT_RUN |

## Clasificación
PASS: evidencia directa y repetible.
FAIL: resultado observado contradice el criterio.
BLOCKED: condición necesaria no disponible (RAM, alimentación, temperatura,
sesión, Android). No forzar el límite ni considerarlo fallo funcional sin diagnóstico.
NOT_RUN: aún no observado. No asumir PASS.

Si P01, P02, P03, P07–P11 o P14 fallan, detener ampliación de funcionalidades
y registrar defecto reproducible; no borrar datos ni intentar downgrade.
Adjuntar versión, fecha local, módulo, acción y captura recortada sin
credenciales, identificadores privados ni conversaciones personales.

V132 no certifica chat simbólico de V133, aprendizaje autónomo general,
caché de modelos residente entre solicitudes, GPU/NPU, Runner Full ni
migración de Bodega. Un indicador verde no es prueba de esas capacidades.
