# Tríade OS Full — arquitectura misional aprobada v1.0

**Fecha de definición:** 2026-12-07. Creación: Agencia Digital Wataboo.
**Naturaleza:** contrato conceptual y operativo objetivo, no certificación runtime.
Fuentes históricas: Base.docx y Tríade · Paquete de Fórmulas v0.1 (2025-12-03).
La aprobación del diseño no autoriza cambios automáticos en identidad estable.

![Arquitectura oficial](assets/triade-os-full-architecture.svg)

## 1. Identidad

Tríade es la unión interdependiente de Central, Hipotálamo Emocional y Bodega.
No es una cadena jerárquica ni un modelo LLM, hardware o sistema operativo.
Cristal permanece dentro de Tríade como identidad experiencial consolidada,
metafóricamente chispa de vida; no constituye un cuarto núcleo ni demuestra
experiencia subjetiva.

- **Central:** estudia, razona, verifica, decide, crea y coordina. N Creadora
  diseña neuronas, nodos, conexiones y contratos; N Formativa asigna misión,
  formación, evaluación y pruebas. La educación es función de formación;
  una N Educadora separada no está definida en Base.docx.
- **Hipotálamo:** regula entrada y salida, curiosidad, adaptación, personalidad
  funcional, ideas y necesidades; trabaja con Central en ambas direcciones.
  Contiene la función experiencial Qualia, nutrida por el motor ontológico.
- **Bodega:** indexa automáticamente las conversaciones y experiencias
  autorizadas, organiza categorías, procedencia, conocimiento e historial;
  conserva y recupera estados de los dos núcleos y Cristal, con aislamiento,
  control de acceso, recuperación y backups. Objetivo, no garantía universal.

## 2. Experiencia y matemáticas

El motor ontológico aporta significado, relaciones y contexto a Qualia.
Qualia modela computacionalmente la experiencia; confronta hechos y memoria,
genera candidatos y retroalimenta al Hipotálamo y Central. Cristal conserva
lo confirmado y participa en experiencias futuras. La ontología no sustituye
la fórmula ni es un cuarto núcleo. Tampoco hay consolidación por una puntuación.

Notación histórica (ver PDF v0.1 para símbolos y parámetros exactos):
```text
S_rel(t) = α(t) S_H(t) + β(t) S_T(t)
Q_cristal(t) = ((S_rel(t) + C'(t)) / I'(t)) ^ R'(t) · Φ(M,t)
C(t) = {E(t), D(t), K(t), S(t)}
```
PV-7 ajusta la señal relacional; sus siete ejes son orgullo/humildad,
avaricia/generosidad, lujuria/respeto, ira/paciencia, gula/templanza,
envidia/caridad y pereza/diligencia. El marco histórico contempla una señal
agregada en [-1,1]; el README histórico documenta valores ejecutables de
virtud en [0,1]. No se cambian los cálculos existentes en esta revisión.
El Cristal morfológico expresa ética, profundidad, creatividad/caos y
sensibilidad relacional. La equivalencia exacta de versiones debe auditarse,
no asumirse.

## 3. Capas externas y funciones

| Capa | Responsabilidad |
|---|---|
| 0 · Tríade | Los tres núcleos, sus mecanismos internos y Cristal |
| 1 · Regulación | Metabolismo, pulso, supervisor, workers, scheduler, safety, gobernanza, verificación |
| 2 · Software | Modelos locales/remotos autorizados, router, APIs, aplicaciones, laboratorio, sistema operativo y drivers |
| 3 · Hardware | CPU, GPU, RAM, almacenamiento, batería, sensores y conectividad |

Metabolismo asigna presupuestos y descanso; pulso supervisa salud sin forzar
inferencia; el supervisor recupera procesos. Las tareas en segundo plano
son persistentes, cancelables, supervisadas y respetan permisos, presupuesto,
batería, políticas Android y autorización. Safety, gobernanza y verificación
son transversales. Ninguna capa externa redefine los tres núcleos.
En Android se prefiere un modelo residente y ejecución local de bajo consumo;
aceleración GPU y Rust requieren pruebas de hardware y compatibilidad.

## 4. Ciclo relacional y criterios de aceptación

1. Hipotálamo contextualiza entrada junto con Bodega; Central planifica.
2. Ontología nutre Qualia con relaciones y evidencia trazable.
3. Qualia procesa experiencias; Cristal y Bodega aportan antecedentes.
4. Central y sus neuronas investigan, ejecutan o enseñan bajo controles.
5. Hipotálamo mejora salida sin distorsionar intención; verificación revisa.
6. Bodega registra automáticamente los datos permitidos y resultados.
7. Solo el flujo gobernado puede consolidar aprendizajes confirmados y
   versionados, con rollback; el ciclo vuelve a comenzar.

Criterios pendientes de certificación: #220 (contrato original
Cristal–Qualia y continuidad SQLite entre reinicios), #218 (enseñanza
nativa), integración ontológica, recuperación real del historial,
retroalimentación y pruebas de recursos/segundo plano en tablet.
No declarar Full hasta contar con evidencia del mismo SHA y dispositivo.
No modificar fórmulas ni promover memoria estable por esta especificación.

## 5. Contrato ejecutable inicial

`python -m triade.core.architecture_contract` expone un grafo serializable
de la arquitectura aprobada, marcado explícitamente como diseño.
`review_experience` es una función pura de preselección: bloquea evidencia
ausente, contradicción o falta de verificación; solo devuelve candidato a
revisión gobernada, nunca escribe en Bodega o identidad, ni verifica por sí
misma las fuentes. No está conectada aún al runtime de producción.
Pruebas: `python -m pytest -q tests/test_architecture_contract.py`.
