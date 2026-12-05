# Derrotero Tríade OS → Full
Fecha de corte: 2026-12-04, Colombia.
Responsable del producto: Agencia Digital Wataboo.
Base instalada observada: V120, Android 16, arm64-v8a, Xiaomi Pad 7.
Este documento no asigna porcentajes de completitud sin un inventario de criterios.

## Reglas de entrega
- Un solo paquete co.wataboo.triade y una sola firma permanente.
- Canal de actualización desde la aplicación; versionCode creciente.
- No Termux, Ollama externo ni root como requisito.
- Conservar identidad Google, usuarios, conversaciones y datos en cada actualización.
- Distinguir implementación, contrato host, emulador, tablet física y validación longitudinal.
- Nunca publicar estado Full por una prueba sintética ni por una etiqueta de UI.
- Repositorio público; configuración sensible en secretos de Actions. No guardar datos reales de usuario en Git.
- Un modelo residente como máximo; permisos por finalidad, consentimiento y revocación.
- No sustituir Android ni prometer supervivencia ante parada forzada, restricción del fabricante o reinicio.

## Baseline 120
- CI 47451850633: compilación firmada, upgrade desde 119, identidad de instalación, bloqueo inicial sin registro y entrada externa no exportada: PASS.
- Evidencia del usuario: sesión administradora, dos conversaciones listadas, respuestas Qwen, diagnóstico aritmético 12, traza técnica verificada. No evidencia independiente de revocación Google ni acceso offline tras reinicio.
- Captura de recursos: PSS 230.7 MiB en último diagnóstico, 2618 MiB libres de 7494, batería 33 °C, térmico normal. No es pico de inferencia.
- Limitaciones: respuestas genéricas, sesión perdida al cerrar, títulos por defecto, fecha UTC presentada como local, duplicación Recursos/Percepción, supervisor a demanda, Nomic ausente, Full Runner no integrado.
- Full host 47455837805: PASS con transporte sintético. No equivale a prueba JNI.
- Full dependency isolation 47442630910: BLOCKED, runtime/task_leases.py importa effect_receipt.py que depende de pydantic; build Android anterior no encontró pydantic-core compatible para Python 3.13.

## Misiones y puertas
| ID | Prioridad | Estado al corte | Entrega y criterio de aceptación |
|---|---|---|---|
| A01 Continuidad | P0 | CODE, SDK preflight y contrato anteriores PASS; cambios finales requieren repetir | Ticket opaco revocable, Android Keystore, recuperar cuenta 120 sin re-registro, cerrar sesión revoca, caducidad y cuenta no autorizada bloquean; probar proceso muerto, reinicio, sin red y actualización |
| A02 UX conversacional | P0 | PARCIAL | Títulos derivados del tema, historial anterior conservado y editable, zona horaria local, scroll, estados de error y respuesta no genérica; comparar pregunta/respuesta exacta entre procesos |
| A03 Prioridad Android | P0 | CODE | Supervisor visible opt-in, latidos recursos, detener desde notificación, recuperación tras relanzar, no servicio Ollama; probar pantalla apagada, ahorro batería, cierre interfaz y parada forzada diferenciada |
| A04 Percepción y recursos | P1 | CODE | Paneles distintos, unidades y estado real, sensores solo con consentimiento y pantalla visible; sin consumo duplicado ni falsa lectura |
| A05 Calidad Central/Hipotálamo | P1 | PARCIAL | Reducir saludos y respuestas plantilla, intención real, contexto útil, distinguir política/modelo y medir casos españoles; benchmark fijo antes/después, sin inventar recuerdos; comparar modelo mayor solo si cabe |
| A06 Nomic/Bodega | P1 | SPEC, BLOCKED_NATIVE_EMBEDDINGS | Ver NOMIC_BODEGA_ACCEPTANCE.md. GGUF pin, JNI embeddings reales, FTS5 lexical explícito, indexación por propietario, reindexación, recuperación española, una carga a la vez |
| A07 Runner original Android | P1, paralelo a A05/A06 | BLOCKED_DEPENDENCY | Auditar ruedas Android por ABI/Python, aislar capas HTTP de dominio sin reemplazar contratos Pydantic por stubs; si procede laboratorio con versión Python compatible o ruedas reproducibles; ejecutar Runner real con JNI y SQLite en entorno aislado |
| A08 Neuronas y misiones | P2 | NOT_INTEGRATED | Creadora y Formadora originales, registro de identidad, misión, propuesta, permisos, actividad, resultados y estados; pruebas de cuarentena, revisión, aceptación y rollback; sin simular neuronas |
| A09 Cristal/Qualia/Hipotálamo | P2 | PARTIAL | Integrar regulación original, hipótesis y señales contextuales con evidencia, degradación explícita y pruebas de comportamiento; no atribuir conciencia |
| A10 Gobernanza y seguridad | P0 transversal | PARTIAL | Matriz de capacidades, consentimiento por acción, operaciones auditables, recuperación de datos, secretos, bloqueo de rutas antiguas, prueba de abuso, firma y no downgrade; per-profile encryption posterior |
| A11 Android capacidades | P2 | SPEC | Permisos realmente útiles: notificaciones, instalación, batería, sensores; luego archivos por SAF, cámara/micrófono con función y consentimiento, accesibilidad solo para tarea explícita. Evaluar launcher opcional sin privilegios de sistema; no blanket permissions |
| A12 Operación/actualizador | P0 transversal | PARTIAL PASS | Versionado único, APK exacta, SHA, firma, pruebas de actualización real y recuperación antes de login, conservación SQLite; monitor de errores, métricas de pico RAM y temperatura |
| A13 Aprendizaje gobernado | P3 | NOT_CERTIFIED | Separar memoria, conocimiento recuperado, propuestas de mejora y aprendizaje de pesos; exigir evidencia, revisión, límites de recursos y rollback |
| A14 Certificación Full | P3 | NOT_RUN | Todas las anteriores aprobadas, pruebas end-to-end reales en tablet con ambos modelos, Runner original, Bodega, Creadora/Formadora, permisos, sesiones, fallos, reinicios, batería, offline y actualizaciones. Prueba sostenida antes de declarar disponibilidad continua |

## Secuencia propuesta
Siguiente actualización (objetivo V121, no publicada): A01, A02, A03, A04 y gates A10/A12. No introducir Nomic o Full Runner no verificados en esta entrega.
Siguiente bloque: A05, A06 y A07 en laboratorios independientes, sin bloquear reparaciones pequeñas de usuario.
Convergencia: A08/A09/A11/A13 y A14. Versiones posteriores se asignan al publicar, no por promesa.
Ninguna misión se aprueba por tiempo transcurrido. Un bloqueo explícito conserva la versión estable.

## Ampliación A03/A11: modo residente Ω (2026-12-04)
Consentimiento de propietario: tablet experimental personal; activación explícita en la app y concesión de permiso especial por Android. No equivale a acceso root ni a autorización universal sobre otras aplicaciones.
- Estado CODE: servicio visible, burbuja TYPE_APPLICATION_OVERLAY movible, minimizar con retorno por toque, borde gris/ámbar/rojo según latido y recursos, ocultar en bloqueo y mientras Tríade está visible; controles de apagar y revocar. No lectura de pantalla ni inyección de entradas.
- Aceptación: instalar actualización firmada desde 120; probar permiso denegado, concedido y revocado; tocar y arrastrar burbuja sobre otra app, volver a conversación previa, minimizar, apagar pantalla, abrir tras bloqueo, rotación y cierre normal, logout, detención desde notificación, parada forzada respetada; medir RAM/consumo sin modelo residente, sin capturas de otras aplicaciones. No verde Full mientras falten capacidades.
- Inicio después de reinicio: pendiente de evaluar según Android/HyperOS; no evadir restricciones ni relanzar tras parada forzada. Recuperación de sesión válida desde Keystore y SQLite; no registrar otra vez.
- Rediseño de acceso: primera activación Google separada de desbloqueo de cuenta existente, fecha de validación, actualización antes de login y mensajes claros. Pruebas de UI y de identidad reales pendientes.

## A15 — Aprovechamiento del hardware (2026-12-04)
Objetivo: acelerar Tríade sin root y sin degradar continuidad, privacidad, temperatura o batería.
- Baseline V121 publicada: run 47459512870, tag android-native-v121. La certificación física de overlay, continuidad y Google permanece pendiente.
- CODE: HardwareAudit obtiene SoC, ABI, CPU lógica, OpenGL ES y Vulkan anunciados por Android, exención estándar de batería, restricción de fondo, ahorro y standby. HyperOS sin restricciones no es una propiedad verificable por estas APIs. No inventar confirmación.
- CODE: lab.graphics realiza contexto EGL/GLES fuera de pantalla y lectura de píxel, informa fabricante/controlador; PASS solo certifica esa operación, puede ser software/emulador. No implica Vulkan, Adreno acelerando Qwen ni NPU.
- P1: certificar ejecución en Pad 7 real y obtener renderer/driver; comparar CPU 2 vs 4 hilos (6/8 solo si recursos admitidos). No cambiar el contrato productivo silenciosamente.
- P1: laboratorio Vulkan independiente; enumeración de dispositivos físicos, extensiones, prueba de cómputo; compilar llama.cpp con backend Vulkan en ARM64 y verificar capas realmente offloaded. No usar GPU si no está disponible o falla la prueba. Evaluar OpenCL Adreno por separado; soporte específico del Snapdragon 7+ Gen 3 y controladores por confirmar.
- P2: estudiar Hexagon HTP/QNN y backend Hexagon de llama.cpp; requisitos de SDK, ABI, redistribución y soporte de SoC/controlador. No asumir NPU accesible por permisos; no usar binarios propietarios no autorizados.
- Criterio de cada backend: misma huella GGUF, misma batería de prompts españoles, contexto y límite de salida comparables, exactitud mínima, latencia de carga y primer token, prefill/decode t/s, pico PSS/RAM, térmico, energía estimada o medida, estabilidad y fallback CPU explícito. GPU y NPU comparten RAM física; un modelo a la vez; bloqueo térmico y reserva de RAM no desactivados.
- Prioridad: A01-A04 continúan; A06 Nomic, A07 Runner y A15 laboratorio GPU en paralelo. Certificar antes de activar una política automática. Nomic puede usar backend distinto a Qwen si las pruebas justifican beneficio.
Referencias técnicas: https://www.mi.com/global/product/xiaomi-pad-7/specs/ ; https://developer.android.com/reference/android/os/PowerManager ; https://github.com/ggml-org/llama.cpp/blob/master/docs/backend/snapdragon/README.md ; https://github.com/ggml-org/llama.cpp/blob/master/docs/backend/OPENCL.md
