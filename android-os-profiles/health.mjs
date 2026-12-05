// Pure presentation policy, driven only by observed fields and known build scope.
export function assessHealth(s, status, healthError, now = Date.now()) {
 const checks=[];
 const add=(id,name,level,detail,action)=>checks.push({id,name,level,detail,action});
 const num=v=>typeof v==='number'&&Number.isFinite(v);
 const recent=num(status?.checked_at_ms)&&now>=status.checked_at_ms&&now-status.checked_at_ms<120000;
 const heartbeat=s.running===true&&s.checks?.scope==='resource_heartbeat_only'&&num(s.checks?.timestamp)&&now>=s.checks.timestamp&&now-s.checks.timestamp<90000;
 add('identity','Identidad local',s.localAuthenticated?'ok':'unknown',s.localAuthenticated?'Sesión validada en el perfil local.':'Sin sesión validada.','Permisos');
 if(healthError)add('sqlite','Almacenamiento','error','La consulta de integridad falló: '+healthError,'Laboratorio');
 else if(!recent)add('sqlite','Almacenamiento','unknown','Sin comprobación reciente de SQLite y claves foráneas.','Laboratorio');
 else add('sqlite','Almacenamiento',status.sqlite==='ok'&&status.foreign_keys_ok===true?'ok':'error',status.sqlite==='ok'&&status.foreign_keys_ok===true?'SQLite y referencias consistentes.':'Integridad SQLite o referencias no aprobadas.','Laboratorio');
 const low=num(s.ram)&&s.ram<1536,hot=num(s.native?.thermal)&&s.native.thermal>=3;
 add('resources','Admisión de recursos',low||hot?'error':num(s.ram)&&num(s.native?.thermal)&&s.native.thermal>=0?'ok':'unknown',low||hot?[low?'RAM libre inferior a 1536 MiB.':'',hot?'Estado térmico severo o superior.':''].filter(Boolean).join(' '):num(s.ram)?s.ram+' MiB libres; sujeto al límite nativo.':'Sin lectura de RAM.','Recursos');
 if(s.running&&!heartbeat)add('supervisor','Continuidad','warning','Servicio iniciado sin latido reciente verificado.','Supervisor');
 else add('supervisor','Continuidad',heartbeat?'ok':'warning',heartbeat?'Latido Android reciente; vigilancia de recursos.':'Supervisor detenido. Actívalo si deseas vigilancia continua.','Supervisor');
 let last={},native={};try{last=JSON.parse(status?.last?.evidence||'{}');native=JSON.parse(status?.last_native?.evidence||'{}')}catch{}
 const nativeVerified=status?.last_native?.status==='completed'&&native.trace_integrity==='verified'&&Number(native.generated_tokens)>0;
 const blocked=status?.last?.status==='blocked';
 add('generation','Inferencia Qwen',blocked?'error':nativeVerified?'ok':'unknown',blocked?'Último turno bloqueado: '+(last.reason||'causa no informada'):nativeVerified?'Última generación nativa verificada (no certifica exactitud factual).':'Sin generación nativa verificada para esta cuenta.','Modelos');
 if(status?.turn_counts?.interrupted>0)add('interrupted','Turnos interrumpidos','warning',status.turn_counts.interrupted+' turnos guardados sin completar; no se reejecutaron.','Bodega');
 add('semantic','Nomic / Bodega semántica','pending','Embeddings nativos y recuperación semántica no integrados.','Modelos');
 add('runner','Runner Full / neuronas','pending','Runner original, Creadora y Formadora no integrados en este perfil.','Neuronas');
 const level=checks.some(c=>c.level==='error')?'error':checks.some(c=>c.level==='warning'||c.level==='pending')?'warning':checks.some(c=>c.level==='unknown')?'unknown':'ok';
 const label={error:'Fallo detectado',warning:'Operación parcial',unknown:'Sin certificar',ok:'Operativo'}[level];
 return {level,label,checks,heartbeat,errors:checks.filter(c=>c.level==='error').length,limitations:checks.filter(c=>c.level==='warning'||c.level==='pending').length};
}
