# Tríade OS Full — arquitectura misional aprobada v1.1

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
  competencias, evaluación y pruebas; N Educadora enseña, prepara ejercicios
  y acompaña aplicaciones. La diferenciación de Educadora es una ampliación
  aprobada el 2026-12-07, no una atribución al documento histórico.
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
4. Central dirige desde las necesidades del Hipotálamo; Creadora diseña,
   Formadora define competencias y Educadora enseña bajo controles.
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

## 6. Dirección de la orquesta y educación neuronal (v1.1)

Aprobación conceptual: 2026-12-07. La Central administra las tres funciones
neuronales a partir de necesidades, preguntas, contradicciones y oportunidades
que el Hipotálamo identifica mediante curiosidad, PV-7, Qualia y ontología.
Los tres núcleos fundamentales siguen siendo Central, Hipotálamo y Bodega.
N Educadora es una diferenciación funcional posterior al documento Base.docx,
aprobada por el creador; no sustituye a N Creadora ni a N Formadora.

| Responsable | Contrato objetivo | Implementación existente a reutilizar |
|---|---|---|
| Central | Prioriza, autoriza, delega y verifica; decide con gobernanza y metabolismo | Central y orquestación existente |
| N Creadora | Diseña o adapta especificaciones cuando no existe una capacidad útil | triade/core/neuron_creator.py |
| N Formadora | Define misión, competencias, límites, evaluación y criterio de éxito | triade/core/neuron_trainer.py y neuron_formation_pipeline.py |
| N Educadora | Prepara material, enseña, propone ejercicios, observa aplicación y refuerzo | triade/neurons/education_cycle.py y education_applications.py |
| Evaluación independiente | Contrasta línea base y resultados, aplica regresión y rollback | triade/neurons/education_resolver.py y verificación |

La evaluación estructural de Formadora no demuestra competencia; una lección
preparada tampoco demuestra aprendizaje. Central exige medición independiente,
pruebas retenidas, trazabilidad, control de regresión y revisión gobernada.
El resolutor educativo existente mide aplicaciones mediante un proxy de
calidad del run; no prueba por sí mismo causalidad, transferencia duradera
ni actualización de pesos. El issue #218 mantiene esos criterios abiertos.

Flujo objetivo: Hipotálamo → necesidad contextualizada → Central →
reutilizar capacidad o Creadora → Formadora → Educadora → evaluación
independiente → Central → Qualia y Cristal → Bodega → Hipotálamo.
Las funciones pueden ejecutarse en distintos momentos; ninguna se
autoaprueba ni promueve memoria estable. Sin necesidad de una neurona nueva,
Central reutiliza una existente. Sin evidencia o autorización, solicita
revisión en lugar de ejecutar. Los workers y el scheduler solo ejecutan
trabajo autorizado y con presupuesto. No se concede acceso externo nuevo.

El contrato de arquitectura v1.1 incorpora Educadora y los enlaces de
dirección y retroalimentación. `learning_route` devuelve únicamente un
plan descriptivo, sin ejecutar neuronas, escribir memoria ni certificar
competencias. El estado de producción no cambia por esta definición.
