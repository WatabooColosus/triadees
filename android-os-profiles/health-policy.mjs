// UI projection of the exact scoped resident heartbeat, never an execution permit.
export function residentView(device,now=Date.now()){
 const fresh=(stamp,age)=>Number.isFinite(stamp)&&now>=stamp&&now-stamp<=age;
 const running=device.localAuthenticated===true&&device.running===true;
 const heartbeat=running&&device.checks?.scope==='resource_heartbeat_only'&&fresh(device.checks.timestamp,90000);
 const r=device.checks?.rustCore?.resident;
 const observed=heartbeat&&r?.scope==='resident_rust_observer_v132'&&r.scheduler==='existing_android_monitor'&&r.status==='OBSERVED'&&fresh(r.observed_at_ms,90000)&&Number.isSafeInteger(r.cycle)&&r.cycle>0&&r.modelCalls===0&&r.authorizesLearning===false&&r.authorizesMissions===false&&r.personalMemoryConnected===false;
 const counter=k=>observed&&Number.isSafeInteger(r[k])&&r[k]>=0?r[k]:null;
 const q=r?.formationBacklog,keys=['research','vocabulary','conflicts','review','budget','staged','pendingAssessment','interrupted'];
 const qualia=observed&&q?.status==='OBSERVED'&&q.schema===1&&q.authorizesLearning===false&&keys.every(k=>Number.isSafeInteger(q[k])&&q[k]>=0)?Object.fromEntries(keys.map(k=>[k,q[k]])):null;
 return {running,heartbeat,observed,cycle:counter('cycle'),interruptions:counter('interruptions'),relations:counter('relations'),experiences:counter('experiences'),lessons:counter('reviewedLessons'),neurons:counter('activeNeurons'),qualia};
}
// Deterministic health policy. Never promotes an absent component to PASS.
export function healthSummary(device, ledger, now=Date.now()) {
 const checks=[];
 const add=(id,name,level,reason,action,page,scope='system')=>checks.push({id,name,level,reason,action,page,scope});
 const fresh=(stamp,age)=>Number.isFinite(stamp)&&now>=stamp&&now-stamp<=age;
 const current=ledger&&fresh(ledger.checked_at_ms,120000);
 const heartbeat=device.localAuthenticated===true&&device.running===true&&device.checks?.scope==='resource_heartbeat_only'&&fresh(device.checks.timestamp,90000);
 if(!device.localAuthenticated)add('identity','Identidad','blocked','Sesión local no validada','Iniciar sesión','Inicio');
 else add('identity','Identidad','ok','Sesión local validada; no es revalidación Google en vivo','Consultar acceso','Inicio');
 if(ledger?.query_error)add('sqlite','Bodega local','blocked','No fue posible consultar el registro: '+ledger.query_error,'Revisar diagnóstico','Terminal');
 else if(!current)add('sqlite','Bodega local','unknown','Sin diagnóstico reciente de SQLite','Consultar estado','Supervisor');
 else if(ledger.sqlite!=='ok'||ledger.foreign_keys_ok!==true)add('sqlite','Bodega local','blocked','Integridad SQLite o relaciones no aprobadas','Revisar diagnóstico; no borrar datos','Terminal');
 else add('sqlite','Bodega local','ok','SQLite y relaciones comprobadas','Consultar ledger.status','Terminal');
 const ram=device.ram, thermal=device.native?.thermal;
 if((Number.isFinite(ram)&&ram<1536)||(Number.isFinite(thermal)&&thermal>=3))add('resources','Recursos','blocked',(ram<1536?'RAM libre inferior a 1536 MiB. ':'')+(thermal>=3?'Estado térmico severo o superior.':''),'Liberar memoria o dejar enfriar','Recursos');
 else if(!Number.isFinite(ram)||!Number.isFinite(thermal)||thermal<0)add('resources','Recursos','unknown','Faltan mediciones de RAM o temperatura del sistema','Consultar recursos','Recursos');
 else if(device.native?.powerSave===true)add('resources','Recursos','degraded','Ahorro de energía activo','Ver consumo y energía','Recursos');
 else add('resources','Recursos','ok','RAM y estado térmico dentro del límite preventivo','Ver mediciones','Recursos');
 let ev={};try{ev=JSON.parse(ledger?.last?.evidence||'{}')}catch{}
 let native={};try{native=JSON.parse(ledger?.last_native?.evidence||'{}')}catch{}
 const receipt=ev.symbolic_receipt;
 const symbolicValid=device.localAuthenticated===true&&current&&ledger.last?.status==='completed'&&ledger.last?.provenance==='rust-resident-symbolic'&&ev.safety==='approved'&&receipt?.scope==='resident_symbolic_chat_v134'&&receipt.model_calls===0&&receipt.inference_permit===0&&receipt.demand===0&&Number.isSafeInteger(receipt.proof_steps)&&([11,12].includes(receipt.status)?receipt.proof_steps>0&&receipt.proof_steps<=4096:[10,13,14].includes(receipt.status)&&receipt.proof_steps===0);
 const nativeValid=device.localAuthenticated===true&&current&&ledger.last_native?.status==='completed'&&native.trace_integrity==='verified'&&Number.isSafeInteger(native.generated_tokens)&&native.generated_tokens>0;
 if(!device.localAuthenticated||ledger?.query_error||!current)add('central','Central / conversación','unknown','Sin consulta autorizada y reciente del registro','Consultar evidencia','Supervisor','turn');
 else if(ledger.last?.status==='blocked')add('central','Central / conversación','blocked','Último turno rechazado: '+(ev.reason||'causa no informada')+'; no prueba una caída del organismo','Abrir conversación','Conversar','turn');
 else if(ledger.last?.status==='interrupted')add('central','Central / conversación','degraded','Último turno interrumpido; no reejecutado','Abrir conversación','Conversar','turn');
 else if(symbolicValid)add('central','Central / conversación','ok','Último turno por currículo Rust; cero llamadas al modelo. No recertifica Qwen','Ver Central','Central','turn');
 else if(ledger.last?.provenance==='rust-resident-symbolic')add('central','Central / conversación','unknown','Recibo simbólico incompleto o inválido','Revisar evidencia','Supervisor','turn');
 else if(nativeValid)add('central','Central / conversación','ok','Generación previa verificada; no demuestra exactitud factual','Ver modelo','Modelos','turn');
 else add('central','Central / conversación','unknown','Sin evidencia reciente de respuesta verificada','Probar conversación','Conversar','turn');
 if(!device.localAuthenticated||!current)add('qwen','Qwen / generación','unknown','Sin evidencia autorizada reciente','Ver modelos','Modelos','model');
 else if(ledger.last?.status==='blocked')add('qwen','Qwen / generación','degraded','Último turno rechazado; no se confirma una avería del motor ni una generación nueva aprobada','Probar modelo y revisar traza','Laboratorio','model');
 else if(nativeValid)add('qwen','Qwen / generación','ok','Evidencia histórica de generación nativa; no mide disponibilidad instantánea ni conocimiento general','Ver modelo','Modelos','model');
 else add('qwen','Qwen / generación','unknown','Sin generación nativa verificada en el registro; una respuesta simbólica no es prueba de Qwen','Probar modelo','Laboratorio','model');
 if(!current||!native.hypothalamus)add('hypothalamus','Hipotálamo / Qwen','unknown','Sin evidencia de inferencia compartida','Probar conversación','Conversar');
 else if(native.hypothalamus.ok===true&&native.hypothalamus.native_calls===1&&native.model_sha256&&native.model_sha256===native.hypothalamus.model_sha256)add('hypothalamus','Hipotálamo / Qwen','ok','Señales del mismo modelo verificadas; no demuestra exactitud afectiva','Ver neuronas','Neuronas');
 else add('hypothalamus','Hipotálamo / Qwen','degraded','Reglas de respaldo; señales del modelo no verificadas','Probar conversación','Conversar');
 if(heartbeat)add('supervisor','Continuidad Android','ok','Latido reciente del servicio','Ver permisos','Permisos');
 else if(device.running===true)add('supervisor','Continuidad Android','degraded','Servicio sin latido reciente','Revisar continuidad','Supervisor');
 else add('supervisor','Continuidad Android','degraded','Servicio de vigilancia detenido','Activar continuidad','Supervisor');
 const metabolic=ledger?.metabolic_diagnostic;
 const metabolicStages=['observe','evaluate','propose','authorize','execute','verify','consolidate'];
 const metabolicPass=metabolic?.status==='PASS'&&metabolic.scope==='original_metabolic_coordinator_observe_only'&&Array.isArray(metabolic.stages)&&metabolic.stages.length===7&&metabolicStages.every(x=>metabolic.stages.includes(x))&&metabolic.verified_receipts===2&&metabolic.recovery==='interrupted'&&metabolic.full_life_pulse===false;
 const resident=device.checks?.metabolic;
 const residentFresh=heartbeat&&device.localAuthenticated===true&&fresh(resident?.observed_at_ms,150000)&&resident?.source==='foreground_supervisor';
 if(residentFresh&&resident.status==='PASS'&&resident.scope==='observe_only'&&resident.verified_receipts===2&&Number.isInteger(resident.cycle_id)&&resident.cycle_id>0)add('metabolism','Metabolismo','ok','Ciclo residente observado · '+resident.cycle_id+' · sin Workers ni Pulso Vital','Ver Supervisor','Supervisor');
 else if(residentFresh&&resident.status==='BLOCKED')add('metabolism','Metabolismo','degraded','Ciclo residente bloqueado: '+(resident.reason||'evidencia incompleta'),'Ver Supervisor','Supervisor');
 else if(!current)add('metabolism','Metabolismo','unknown','Sin lectura reciente del registro','Consultar','Laboratorio');
 else if(metabolicPass)add('metabolism','Metabolismo','unknown','Laboratorio aprobado; sin ciclo residente reciente verificado','Ver evidencia','Laboratorio');
 else if(metabolic?.status==='BLOCKED')add('metabolism','Metabolismo','degraded','Prueba no aprobada: '+(metabolic.reason||'revisar evidencia'),'Repetir','Laboratorio');
 else add('metabolism','Metabolismo','unknown','Prueba original pendiente','Ejecutar prueba','Laboratorio');
 const mission=device.checks?.mission;
 if(heartbeat&&device.localAuthenticated===true&&fresh(mission?.observed_at_ms,360000)&&mission?.source==='foreground_supervisor'&&mission?.scope==='metabolic_ledger_verification'&&mission.status==='PASS'&&/^[0-9a-f]{64}$/.test(mission.artifact_sha256||''))add('maintenance','Mantenimiento residente','ok','Última misión verificada; no equivale a WorkerLoop Full','Consultar Supervisor','Supervisor');
 else if(heartbeat&&mission?.status==='BLOCKED')add('maintenance','Mantenimiento residente','degraded','Misión no admitida o bloqueada por recursos','Consultar Supervisor','Supervisor');
 else add('maintenance','Mantenimiento residente','unknown','Sin evidencia reciente de misión','Consultar Supervisor','Supervisor');
 const governor=device.checks?.governor;
 const governorFresh=heartbeat&&device.localAuthenticated===true&&fresh(governor?.observed_at_ms,150000)&&governor?.source==='android_native_sensors';
 if(governorFresh&&governor.status==='PASS'&&governor.scope==='bounded_maintenance_only')add('governor','Resource Governor','ok','Mantenimiento limitado admitido; inferencia continua no autorizada','Ver recursos','Recursos');
 else if(governorFresh&&governor.status==='BLOCKED')add('governor','Resource Governor','degraded','Admisión denegada: '+(governor.reason||'sin detalle'),'Ver recursos','Recursos');
 else add('governor','Resource Governor','unknown','Sin decisión nativa reciente','Comprobar','Supervisor');
 const qualia=device.checks?.qualia;
 const qFresh=heartbeat&&device.localAuthenticated===true&&fresh(qualia?.observed_at_ms,360000)&&fresh(mission?.observed_at_ms,360000);
 const qValid=qFresh&&qualia.source==='foreground_supervisor'&&qualia.status==='PASS'&&qualia.scope==='resident_qualia_observation_only'&&qualia.persisted_components===5&&qualia.learning_ingested===false&&qualia.full_life_pulse===false&&mission.status==='PASS'&&mission.source==='foreground_supervisor'&&mission.scope==='metabolic_ledger_verification'&&/^[0-9a-f]{64}$/.test(mission.artifact_sha256||'')&&typeof mission.task_id==='string'&&qualia.task_id===mission.task_id&&Number.isInteger(mission.cycle_id)&&qualia.cycle_id===mission.cycle_id&&qualia.evidence_ref==='sha256:'+mission.artifact_sha256;
 if(qValid)add('qualia','Qualia residente','ok','Experiencia vinculada a misión verificada; sin aprendizaje consolidado','Ver misiones','Misiones');
 else if(heartbeat&&qualia?.status==='BLOCKED')add('qualia','Qualia residente','degraded','Observación bloqueada: '+(qualia.reason||'evidencia incompleta'),'Ver misiones','Misiones');
 else add('qualia','Qualia residente','unknown','Sin experiencia residente reciente y vinculada','Ver laboratorio','Laboratorio');
 const cognition=ledger?.cognitive_diagnostic;
 const labValid=current&&device.localAuthenticated===true&&cognition?.scope==='isolated_authenticated_cognition_lab'&&cognition.status==='PASS'&&cognition.continuous_runner===false&&cognition.production_memory_connected===false&&Number.isFinite(cognition.checked_at_ms)&&cognition.checked_at_ms<=now;
 const life=cognition?.results?.life, formation=cognition?.results?.formation;
 const lifeValid=labValid&&life?.status==='PASS'&&life.scope==='original_life_pulse_observation_tick'&&life.cycles===2&&life.reflection_checks===2&&life.protected_tables_unchanged===true&&life.continuous_runner===false;
 const formationValid=labValid&&formation?.status==='PASS'&&formation.scope==='isolated_neuron_specification_and_assessment'&&formation.duplicate_prevented===true&&formation.activated===false;
 const residentLife=device.checks?.life;
 const residentLifeValid=qValid&&fresh(residentLife?.observed_at_ms,360000)&&residentLife?.source==='foreground_supervisor'&&residentLife.status==='PASS'&&residentLife.scope==='resident_life_observation_only'&&residentLife.task_id===qualia.task_id&&residentLife.cycle_id===qualia.cycle_id&&residentLife.evidence_ref===qualia.evidence_ref&&residentLife.qualia_experiences===1&&residentLife.reflection_checks===1&&residentLife.observed_conversation_runs===0&&residentLife.protected_tables_unchanged===true&&residentLife.continuous_runner===false&&residentLife.production_memory_connected===false&&residentLife.stable_promotion===false;
 if(residentLifeValid)add('life','Pulso Vital residente','ok','Tick original de observación vinculado a Qualia; sin Runner continuo ni análisis de conversaciones','Ver misiones','Misiones');
 else if(heartbeat&&residentLife?.status==='BLOCKED')add('life','Pulso Vital residente','degraded','Observación bloqueada: '+(residentLife.reason||'evidencia incompleta'),'Ver misiones','Misiones');
 else add('life','Pulso Vital','unknown',lifeValid?'Laboratorio aprobado; sin evidencia residente reciente':'Sin prueba local aprobada del Pulso Vital','Ver laboratorio','Laboratorio');
 const view=residentView(device,now);
 add('residentRust','Núcleo Rust residente',view.observed?'ok':'unknown',view.observed?'Ciclo nativo '+view.cycle+' observado; no equivale a Runner Full':'Sin observación nativa reciente','Ver organismo','Inicio');
 add('residentQualia','Qualia · necesidades',view.qualia?'ok':'unknown',view.qualia?'Ocho contadores observados en el núcleo curricular; no representa todo el conocimiento':'Sin contadores nativos verificados','Ver Qualia','Qualia');
 add('formation','Creadora y Formadora',view.lessons>0?'ok':'unknown',view.lessons>0?view.lessons+' lecciones revisadas en currículo residente; sin aprendizaje general autónomo':formationValid?'Candidata evaluada en laboratorio; sin lecciones residentes confirmadas':'Sin formación residente comprobada','Ver formación','Formación');
 const rr=device.checks?.runnerObservation,w=device.checks?.workerObservation;
 const runnerObserved=heartbeat&&fresh(rr?.observed_at_ms,150000)&&fresh(w?.observed_at_ms,150000)
  &&rr.source==='foreground_supervisor'&&w.source==='foreground_supervisor'
  &&rr.scope==='resident_canonical_runner_rules_v147'&&w.scope==='resident_worker_observation_only'
  &&rr.status==='PASS'&&w.status==='PASS'&&rr.canonical_runner===true&&rr.trace_verified===true
  &&rr.database_consistency===true&&rr.model_calls===0&&w.model_calls===0
  &&rr.full_runner===false&&rr.full_worker_loop===false&&w.full_worker_loop===false
  &&rr.learning_admitted===false&&w.learning_admitted===false
  &&rr.personal_memory_connected===false&&w.personal_memory_connected===false&&rr.production===false
  &&/^task-[0-9a-f]{32}$/.test(rr.task_id||'')&&rr.task_id===w.task_id
  &&Number.isSafeInteger(rr.cycle_id)&&rr.cycle_id>0&&rr.cycle_id===w.cycle_id
  &&/^sha256:[0-9a-f]{64}$/.test(rr.evidence_ref||'')&&rr.evidence_ref===w.evidence_ref
  &&/^output[.]json#sha256:[0-9a-f]{64}$/.test(rr.output_reference||'');
 add('runnerSymbolic','Runner original / simbólico',runnerObserved?'ok':'unknown',runnerObserved?'Ciclo acotado verificado, ligado al Worker; sin modelo ni memoria personal':'Sin recibo reciente y coherente del ciclo simbólico','Consultar Supervisor','Supervisor');
 if(ledger?.runner_connected!==true)add('runner','Runner Full','degraded','Runner integral y WorkerLoop Full aún no conectados','Consultar misiones','Misiones');
 else add('runner','Runner Full','unknown','Conexión informada; falta certificación integral','Consultar misiones','Misiones');
 const nomic=ledger?.nomic_diagnostic;
 const nomicPass=nomic?.status==='PASS'&&nomic.model_sha256==='b5fb2811647b8ef461519a68a3bf67014a84a66a130c8a2af9413ff9f06d3f22'&&nomic.dimension===768&&Array.isArray(nomic.cases)&&nomic.cases.length===14&&nomic.cases.every(c=>c?.pass===true);
 if(!current)add('nomic','Nomic v2 / inferencia','unknown','Sin consulta reciente del registro','Comprobar','Laboratorio');
 else if(ledger.nomic_diagnostic_available!==true)add('nomic','Nomic v2 / inferencia','degraded','Diagnóstico nativo no disponible','Revisar laboratorio','Laboratorio');
 else if(nomicPass)add('nomic','Nomic v2 / inferencia','ok','14/14 consultas sintéticas verificadas en este dispositivo; última prueba registrada','Ver evidencia','Laboratorio');
 else if(nomic?.status==='BLOCKED')add('nomic','Nomic v2 / inferencia','degraded','Última prueba no aprobada: '+(nomic.reason||'revisar evidencia'),'Repetir prueba','Laboratorio');
 else add('nomic','Nomic v2 / inferencia','unknown','Diagnóstico nativo integrado; falta prueba local','Ejecutar prueba','Laboratorio');
 const count=ledger?.semantic_index_count, search=ledger?.semantic_search_observation;
 const searched=search?.model_sha256==='b5fb2811647b8ef461519a68a3bf67014a84a66a130c8a2af9413ff9f06d3f22'&&Number.isFinite(search.checked_at_ms)&&search.checked_at_ms<=now&&search.index_count===count&&Number.isInteger(search.returned)&&search.returned>0&&search.returned<=Math.min(count,5);
 if(!current)add('semantic','Bodega / memoria semántica','unknown','Sin consulta reciente del índice','Ver Bodega','Bodega');
 else if(ledger.semantic_search_available!==true)add('semantic','Bodega / memoria semántica','degraded','Búsqueda nativa no disponible','Ver Bodega','Bodega');
 else if(count===0)add('semantic','Bodega / memoria semántica','unknown','Integrada · sin preguntas indexadas','Indexar preguntas','Bodega');
 else if(searched)add('semantic','Bodega / memoria semántica','ok',count+' preguntas indexadas · búsqueda ejecutada con resultados; relevancia no certificada','Ver Bodega','Bodega');
 else add('semantic','Bodega / memoria semántica','unknown','Índice disponible · falta búsqueda con resultados sobre el índice actual','Buscar','Bodega');
 const recall=native.recall;
 if(current&&ledger.last?.status==='completed'&&ledger.last?.provenance==='policy'&&ev.safety==='approved'&&ev.recall?.state==='source_answered'&&ev.recall.sources?.length===1)add('recall','Central / memoria recuperada','ok','Respuesta por regla con declaración indexada; sin inferencia ni validación de identidad','Ver conversación','Conversar');
 else if(current&&ledger.last_native?.status==='completed'&&native.trace_integrity==='verified'&&recall?.state==='included'&&recall.sources?.length===1)add('recall','Central / memoria recuperada','ok','Última generación nativa incluyó una fuente; no implica exactitud factual','Ver conversación','Conversar');
 else add('recall','Central / memoria recuperada','unknown','Recuperación activa por defecto · sin evidencia en la última generación nativa','Probar conversación','Conversar');
 const systemBlocks=checks.filter(c=>c.level==='blocked'&&c.scope==='system');
 const turnBlocks=checks.filter(c=>c.level==='blocked'&&c.scope==='turn');
 const level=systemBlocks.length?'blocked':checks.some(c=>c.level==='degraded'||c.level==='blocked')?'degraded':checks.some(c=>c.level==='unknown')?'unknown':'ok';
 return {level,checks,issues:checks.filter(c=>c.level!=='ok'),heartbeat,systemBlocks:systemBlocks.length,turnBlocks:turnBlocks.length,label:level==='blocked'?'Bloqueo del sistema':turnBlocks.length?'Limitado · turno rechazado':{degraded:'Degradado',unknown:'Sin verificar',ok:'Operativo'}[level]};
}

// Only explicitly denied, implemented permissions are actionable; unknown is not denied.
export function pendingAndroidPermissions(device, ledger) {
 const pending=[], unknown=[];
 const add=(id,label,reason,action,granted)=>{
  if(granted===false)pending.push({id,label,reason,action});
  else if(granted!==true)unknown.push(label);
 };
 add('overlay','Mostrar sobre otras apps','Permite el acceso flotante de Tríade.','residentPermission',device.overlayGranted);
 add('notifications','Notificaciones','Permite ver avisos y el estado del servicio.','notifications',device.notifications);
 add('battery','Batería sin restricciones','Reduce las limitaciones de Android en segundo plano.','battery',device.batteryExempt);
 if(ledger?.hardware?.backgroundRestricted===true)pending.push({id:'background',label:'Actividad en segundo plano',reason:'Android informa una restricción adicional. Revisa los ajustes de Tríade.',action:'appSettings'});
 return {pending,unknown};
}


// A node is an evidence summary, not a claim of concurrent neuron execution.
export function organismNodes(device,ledger,now=Date.now()){
 const v=residentView(device,now),health=healthSummary(device,ledger,now);
 const node=(id,label,kind,description,page)=>({id,label,kind,description,page});
 const visible=device.localAuthenticated===true;
 const historical=(id,label,check,page)=>{
  const c=health.checks.find(x=>x.id===check);
  return node(id,label,!visible?'unknown':c?.level==='ok'?'historical':c?.level==='blocked'?'blocked':c?.level==='degraded'?'limited':'unknown',visible?c?.reason||'Sin evidencia':'Sesión no validada',page);
 };
 const e=device.checks?.bloodEngine;
 const engine=v.heartbeat&&e?.scope==='shared_native_engine_instantaneous'&&e.reservation===false&&e.authorizesInference===false&&e.authorizesDownload===false&&e.retainsModelBetweenCalls===false&&Number.isFinite(e.sampleDurationMs)&&e.sampleDurationMs>=0&&e.sampleDurationMs<=5000&&Number.isFinite(e.sampleElapsedMs)&&e.sampleElapsedMs>=0;
 const blood=engine&&['empty_at_sample','busy_unknown_model'].includes(e.state);
 const formation=v.lessons>0;
 return [
  node('central','Central',v.observed?'observed':'unknown',v.observed?'Núcleo Rust · ciclo '+v.cycle:'Sin muestra nativa reciente','Central'),
  node('creator','Creadora',formation?'historical':'unknown',formation?v.lessons+' lecciones conjuntas revisadas':'Sin formación residente confirmada','Creadora'),
  node('trainer','Formadora',formation?'historical':'unknown',formation?v.lessons+' lecciones conjuntas revisadas':'Sin formación residente confirmada','Formadora'),
  historical('hypothalamus','Hipotálamo','hypothalamus','Hipotálamo'),
  historical('bodega','Bodega','semantic','Bodega'),
  node('crystal','Cristal','unknown','Regulación integrada; sin observación independiente reciente','Cristal'),
  node('qualia','Qualia',v.qualia?'observed':'unknown',v.qualia?'8 indicadores del currículo observados':'Sin muestra verificada','Qualia'),
  node('blood','Blood',blood?'observed':'unknown',blood?e.state==='empty_at_sample'?'Sin modelo cargado en la muestra':'Motor ocupado; modelo no identificado':'Sin muestra verificada','Blood'),
  node('pulse','Ω Pulso',v.heartbeat?'observed':v.running?'limited':'unknown',v.heartbeat?'Latido reciente del supervisor':v.running?'Sin latido reciente':'Supervisor detenido o sin sesión','Supervisor')
 ];
}

// Presentation only: preserve every diagnostic and its existing scope.
export function supervisorGroups(checks){
 const groups=[
  {id:'system',label:'Bloqueos del sistema',items:[]},
  {id:'turn',label:'Turnos y otras operaciones rechazadas',items:[]},
  {id:'limited',label:'Limitaciones y funciones pendientes',items:[]},
  {id:'unknown',label:'Sin comprobar',items:[]},
  {id:'ok',label:'Evidencia disponible',items:[]},
 ];
 for(const check of checks){
  const id=check.level==='blocked'?(check.scope==='system'?'system':'turn'):
   check.level==='degraded'?'limited':check.level==='ok'?'ok':'unknown';
  groups.find(group=>group.id===id).items.push(check);
 }
 return groups;
}
