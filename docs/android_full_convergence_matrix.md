# Tríade Full Android — matriz de convergencia

Inventario del código canónico; no confundir archivos, pruebas aisladas y servicio operativo.

| Subsistema | Núcleo original | Estado |
|---|---|---|
| Central, Hipotálamo, Cristal, Safety, Verificación | triade/core | Perfil parcial; modelo compartido en certificación |
| Bodega | triade/core/bodega.py, triade/memory | SQLite y recuperación parcial; autoindexación pendiente |
| Router | triade/models/model_router.py | Dos roles certificados en laboratorio |
| Almacén modelos | VerifiedModelStore | Experimental; descarga remota pendiente |
| Metabolismo | triade/metabolism/coordinator.py y módulos | Laboratorio observe_only con sensores nativos y recibos |
| Latido | triade/runtime/live_heartbeat.py | Adaptación RAM nativa en laboratorio |
| Pulso vital | triade/core/life_pulse.py | Pendiente: reflexión y ciclo cognitivo continuo |
| Pulso de sistema | triade/core/system_pulse_builder.py | Pendiente |
| Scheduler y cola | triade/runtime/event_scheduler.py, task_leases.py | Rama separada aprobada en emulador |
| Living Workers | triade/workers | Regresiones pendientes |
| Gobernador y presupuesto | triade/core/resource_governor.py, triade/runtime/resource_ledger.py | Integración parcial |
| Qualia e introspección | triade/qualia | Pendiente |
| Creadora y Formadora | triade/core/neuron_creator.py, neuron_trainer.py, triade/neuron_factory | Pendiente |
| Currículo y aprendizaje | triade/neurons, triade/learning | Pendiente |
| Identidad y confianza | triade/memory, triade/core/life_pulse.py | Pendiente |
| Permisos y promoción | triade/core/permission_governor.py, neuron_candidate_governance.py | Pendiente |
| GPU/NPU | Adaptadores nativos | Sin inferencia acelerada certificada |

Orden: metabolismo y latido; cola y gobernador común; servicio autenticado;
WorkerLoop real; Runner; pulso vital; formación y aprendizaje verificables.
No activar promociones ni descargas arbitrarias. No sustituir el núcleo original.
