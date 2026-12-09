# PV33.8 — Preparación de actualización Android

## Estado: BLOCKED — no publicar

Corte de auditoría: 2026-12-09.
Candidato exacto: 3f665a539d8cb4c6dafc18a74e3e5c8ef1bf478a.
Rama: experiment/pv33-resident-integration.

La integración PV33.7 utiliza instrumentación experimental. No existe todavía
evidencia de ejecución educativa permanente por el servicio Monitor ni de
retención en una Xiaomi Pad 7 física. No promover este candidato a un release
consumible por el actualizador público.

## Contrato observado del actualizador

Fuente: android-native/bootstrap.sh, clase generada Updates.

- El canal descubre releases de GitHub marcados prerelease, no draft, con
  etiqueta android-native-v seguida de un entero de hasta nueve cifras.
- La versión debe ser mayor que la instalada; el código Android generado es
  100 + TRIADE_VERSION_CODE.
- El activo debe llamarse Triade-Android.apk y estar uploaded; tamaño entre
  uno y 768 MiB. SHA256SUMS contiene el digest de ese nombre exacto.
- Se contrasta el digest de GitHub si está presente, el tamaño, el SHA-256,
  el packageName, el versionCode y el conjunto de certificados firmantes
  respecto de la instalación existente.
- La descarga se publica mediante movimiento atómico; la instalación vuelve a
  verificar la APK y requiere el instalador y consentimiento de Android.
- Descarga automática de archivos superiores a 32 MiB requiere acción manual.

El APK experimental de identidad no productiva y versionCode 120 no debe
publicarse como actualización pública, aunque su compilación resulte correcta.

## Compuertas requeridas antes de publicar

| Compuerta | Evidencia | Estado del candidato |
|---|---|---|
| Laboratorio neuronal | 48416244155 | PASS |
| Runtime Truth | 48416244252 | Pendiente de resultado integral |
| Tríade Tests | 48416244101 | Pendiente |
| Android exacto | 48416244078 | Pendiente |
| Servicio Monitor real | turno educativo bajo sesión, perfil, pulso y recursos | NO VERIFICADO |
| Identidad de Bodega | candidato aislado, sin escritura estable no autorizada | Integración permanente pendiente |
| Recuperación | intentos inciertos bloqueados y resolución gobernada | Resolución pendiente |
| Dispositivo físico | arranque, recursos, suspensión, reinicio y retención | NO VERIFICADO |
| Compatibilidad de actualización | APK firmada por certificado instalado, código superior | NO VERIFICADO |
| Migración | copia de seguridad local y preservación de conversaciones, sesión y memoria | NO VERIFICADO |
| Distribución | actualización descargada desde pantalla Actualizar e instalación consentida | NO VERIFICADO |

## Secuencia de trabajo

1. Obtener conclusión completa de las cuatro ejecuciones del SHA exacto.
2. Corregir fallos y repetir certificación de cualquier SHA nuevo.
3. Implementar la ruta de servicio permanente bajo la autoridad existente;
   no elevar permisos experimentales ni registrar capacidades como aprendizaje.
4. Validar el ciclo de vida, recursos, pulso y recuperación de un turno
   interrumpido, incluida la resolución gobernada de intención pendiente.
5. Preparar APK de prueba de actualización con identidad y firma compatibles,
   sin publicar en el canal que consulta V136.
6. Validar instalación conservando datos y funcionamiento en hardware físico.
7. Solo después de aprobación de las compuertas, preparar el release con
   código superior, activo exacto y checksum; no distribuir modelos como
   parte del APK si el contrato de adquisición bajo demanda los excluye.

Este archivo es una lista de control auditada, no una compuerta automatizada,
una atestación firmada ni una autorización de release. No modifica el
actualizador existente ni publica APK alguna.
