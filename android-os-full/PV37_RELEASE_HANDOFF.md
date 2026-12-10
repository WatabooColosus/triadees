# PV37.7 — Traspaso de certificación a preparación V137

Estado: **CI PASS / PUBLICACIÓN BLOQUEADA**. Candidato exacto certificado: `80c4336e983cfde34c8ed90588ab8f46b21ff8be`.
Fecha de auditoría: 2026-12-09 Colombia.

## Evidencia del SHA exacto

| Compuerta | GitHub Actions | Resultado |
|---|---|---|
| Laboratorio cognitivo | 48431648160 | PASS |
| Tríade Tests | 48431648074 | PASS |
| Runtime Truth CI (Python 3.11/3.12 y frontend) | 48431648085 | PASS |
| Compilación Android y emulador | 48431648101 | PASS |

La ejecución Android verificó la identidad de la función simbólica, la oportunidad metabólica (reposo denegado), 36 inferencias nativas desde una base vacía, 18+18 en procesos distintos y restauración en un tercer proceso con el modelo retirado, cero llamadas y misma identidad de Cristal y candidato. La prueba separada PV36 recuperó el candidato importado en dos procesos. Estas son evidencias con autorización sintética, no una sesión personal autenticada ni prueba física.

El artefacto `pv22-exact-debug-ci-only` (16345634917) es de laboratorio. **No publicar ni instalar como actualización de V136.** Evidencias: artefacto 16350134534.

## Bloqueo de integración

Comparación con android-os-convergence en dd46b21c5676d1eeb9d83c4ed68f5f397621cef8: ramas divergentes, candidato 736 commits por delante y 6 por detrás, base común 68fb45f499f88194837bae8fef18583294d235e7. La lista de archivos devuelta está limitada a 300; no constituye revisión integral. No forzar actualización de referencia ni fusionar automáticamente.

La compilación certificada genera fuentes con parches experimentales y configuración Firebase de prueba. No equivale a la canalización firmada. Antes de preparar una distribución privada, identificar la fuente exacta de V136, revisar las diferencias y aplicar la misma composición de fuentes en un perfil de candidato sin publicación. Verificar firma, identidad de paquete, código de versión superior, adquisición bajo demanda, checksum y ausencia de credenciales de prueba.

## Matriz de aceptación física (NO EJECUTADA)

| ID | Prueba | Criterio |
|---|---|---|
| A1 | Instalación privada compatible | Identidad y certificado compatibles; respaldo previo; conservar conversaciones y modelos; sin desinstalar V136 |
| A2 | Sesión local real | Login y reinicio sin exponer credenciales; educación desactivada por defecto |
| A3 | Opt-in y pulso | Autorizar explícitamente, minimizar, observar avance real del currículo y contador de inferencias |
| A4 | Revocación | Desactivar durante turno; no iniciar otro; no aceptar recibo sin autoridad; volver a autorizar no revive fence anterior |
| A5 | Prioridad | Abrir chat durante educación; prioridad de primer plano; registrar latencia sin prometer cancelación instantánea |
| A6 | Bodega | Verificar indexación de conversaciones nuevas, sin starvation de educación y sin cargas simultáneas |
| A7 | Recursos | Registrar RAM disponible, PSS, temperatura, batería y descanso; no reducir 3072 MiB de admisión educativa sin evidencia y revisión |
| A8 | Recuperación | Reiniciar proceso en límite seguro; conservar progreso; intención incierta bloqueada; no duplicar llamadas |
| A9 | Capacidad candidata | Revisar 24+12 registros y recuperación de Cristal; flags de promoción, aprendizaje y memoria estable falsos |
| A10 | Actualizador | Canal privado de prueba, verificación de paquete/certificado/checksum/versión y consentimiento; no activar canal público hasta aprobar |

Si la RAM disponible de la tablet no alcanza la admisión existente, documentar PAUSED/resources: no es fallo de seguridad y no habilita bajar umbrales sin pruebas. Si hay evidencia histórica incompleta, no inventar registros. No afirmar aprendizaje autónomo. Validación de servicio, energía, firma y actualización física pendientes.

## Decisión

Conservar el SHA experimental certificado sin cambios y mantener V136 pública intacta. Este documento de traspaso vive en la rama de preparación, no modifica el candidato ni concede permisos de publicación. No existe APK V137 firmada en este laboratorio.

## Signed candidate V137 — verified, not published

Official signing workflow 48440105942 on dd12dc182fbdc25146caa7913d49920ea3b82bda completed successfully (exact source gate, compile, startup-smoke 136, verified-candidate). Source remains 80c4336e983cfde34c8ed90588ab8f46b21ff8be. Artifact 16352121811 `pv37-v137-v136-upgrade-tested`, ZIP bytes 32884760, archive digest sha256:a3a3a5eb1ec01c2aefaff44df775835c9c49d600ba50d371dc7ee0b594ea5477. Signing and baseline certificate match; versionCode 137; installation UID and firstInstallTime retained; unauthenticated offline and bypass denial verified. Build evidence 16352032829, upgrade evidence 16352607515. No public release. A1 emulator compatibility portion passes, physical personal data preservation remains unverified. A2–A10 physical gates remain open. Candidate artifact can be used for authorized private physical testing, not automatic public distribution. Previous claim of no signed APK in this document applied to the earlier laboratory only.
