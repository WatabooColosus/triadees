import {test} from 'node:test';
import assert from 'node:assert/strict';
import {healthSummary,residentView,organismNodes,supervisorGroups} from './health-policy.mjs';
const now=1700000000000;
const device={localAuthenticated:true,ram:2618,native:{thermal:0},running:true,checks:{timestamp:now-1000,scope:'resource_heartbeat_only'}};
const ledger={checked_at_ms:now,sqlite:'ok',foreign_keys_ok:true,last:{status:'completed'},last_native:{status:'completed',evidence:JSON.stringify({trace_integrity:'verified',generated_tokens:32})},runner_connected:false,semantic_recall:false};
const item=(r,id)=>r.checks.find(c=>c.id===id);
test('healthy mobile slice is not Full',()=>{const r=healthSummary(device,ledger,now);assert.equal(r.level,'degraded');assert.equal(item(r,'central').level,'ok');assert.equal(item(r,'runner').level,'degraded');assert.equal(item(r,'nomic').level,'degraded')});
test('SQLite error outranks incomplete modules',()=>{const r=healthSummary(device,{...ledger,sqlite:'malformed'},now);assert.equal(r.level,'blocked');assert.equal(item(r,'sqlite').level,'blocked')});
test('resource limit reports actual cause',()=>{const r=healthSummary({...device,ram:1200,native:{thermal:3}},ledger,now);assert.equal(r.level,'blocked');assert.match(item(r,'resources').reason,/1536/);assert.match(item(r,'resources').reason,/térmico/)});
test('latest blocked turn remains red locally without claiming global outage',()=>{
 const r=healthSummary(device,{...ledger,last:{status:'blocked',evidence:'{"reason":"response_echo"}'}},now);
 assert.equal(r.level,'degraded');assert.equal(r.turnBlocks,1);assert.equal(r.systemBlocks,0);
 assert.equal(r.label,'Limitado · turno rechazado');assert.equal(item(r,'central').level,'blocked');
 assert.match(item(r,'central').reason,/response_echo/);assert.equal(item(r,'qwen').level,'degraded');
 assert.equal(item(r,'supervisor').level,'ok');
 const failed=healthSummary({...device,ram:1200},{...ledger,last:{status:'blocked',evidence:'{"reason":"response_echo"}'}},now);
 assert.equal(failed.level,'blocked');assert.equal(failed.systemBlocks,1);assert.equal(failed.turnBlocks,1);
});
test('missing and stale evidence not green',()=>{const r=healthSummary({...device,checks:{...device.checks,timestamp:now-100000}},{...ledger,checked_at_ms:now-121000},now);assert.equal(item(r,'sqlite').level,'unknown');assert.equal(item(r,'central').level,'unknown');assert.equal(item(r,'supervisor').level,'degraded')});
test('unauthenticated and missing resource readings',()=>{const r=healthSummary({},null,now);assert.equal(r.level,'blocked');assert.equal(item(r,'identity').level,'blocked');assert.equal(item(r,'resources').level,'unknown')});

test('native Nomic diagnostic separate from productive recall',()=>{const integrated={...ledger,nomic_diagnostic_available:true};assert.equal(item(healthSummary(device,integrated,now),'nomic').level,'unknown');const evidence={status:'PASS',model_sha256:'b5fb2811647b8ef461519a68a3bf67014a84a66a130c8a2af9413ff9f06d3f22',dimension:768,cases:Array.from({length:14},()=>({pass:true}))};const verified=healthSummary(device,{...integrated,nomic_diagnostic:evidence},now);assert.equal(item(verified,'nomic').level,'ok');assert.equal(item(verified,'semantic').level,'degraded');assert.equal(verified.level,'degraded');assert.equal(item(healthSummary(device,{...integrated,nomic_diagnostic:{...evidence,cases:[]}},now),'nomic').level,'unknown');assert.equal(item(healthSummary(device,{...integrated,nomic_diagnostic:{status:'BLOCKED',reason:'resource'}},now),'nomic').level,'degraded')});

test('memory observation distinguishes empty, indexed, searched and changed index',()=>{const l={...ledger,semantic_search_available:true,semantic_index_count:0};assert.equal(item(healthSummary(device,l,now),'semantic').level,'unknown');const indexed={...l,semantic_index_count:3};assert.equal(item(healthSummary(device,indexed,now),'semantic').level,'unknown');const search={model_sha256:'b5fb2811647b8ef461519a68a3bf67014a84a66a130c8a2af9413ff9f06d3f22',checked_at_ms:now,index_count:3,returned:2};const found={...indexed,semantic_search_observation:search};assert.equal(item(healthSummary(device,found,now),'semantic').level,'ok');assert.equal(item(healthSummary(device,{...found,semantic_index_count:4},now),'semantic').level,'unknown');assert.equal(item(healthSummary(device,{...found,semantic_search_observation:{...search,returned:0}},now),'semantic').level,'unknown');assert.equal(item(healthSummary(device,found,now),'recall').level,'unknown')});

test('resident metabolism requires fresh verified evidence and a running supervisor',()=>{
 const now=Date.now();
 const device={localAuthenticated:true,running:true,checks:{scope:'resource_heartbeat_only',timestamp:now,metabolic:{status:'PASS',scope:'observe_only',source:'foreground_supervisor',observed_at_ms:now,verified_receipts:2,cycle_id:3}}};
 const level=d=>healthSummary(d,null,now).checks.find(x=>x.id==='metabolism').level;
 assert.equal(level(device),'ok');
 assert.notEqual(level({...device,running:false}),'ok');
 assert.notEqual(level({...device,localAuthenticated:false}),'ok');
 assert.notEqual(level({...device,checks:{...device.checks,metabolic:{...device.checks.metabolic,observed_at_ms:now-151000}}}),'ok');
 assert.notEqual(level({...device,checks:{...device.checks,metabolic:{...device.checks.metabolic,verified_receipts:0}}}),'ok');
});

test('resident maintenance evidence never implies full worker runtime',()=>{
 const now=Date.now();
 const d={localAuthenticated:true,running:true,checks:{scope:'resource_heartbeat_only',timestamp:now,mission:{status:'PASS',scope:'metabolic_ledger_verification',source:'foreground_supervisor',observed_at_ms:now,artifact_sha256:'a'.repeat(64)}}};
 const r=healthSummary(d,null,now);
 assert.equal(r.checks.find(x=>x.id==='maintenance').level,'ok');
 assert.equal(r.checks.find(x=>x.id==='runner').level,'degraded');
 assert.notEqual(healthSummary({...d,running:false},null,now).checks.find(x=>x.id==='maintenance').level,'ok');
});

test('resident Qualia requires matching fresh mission and no stable promotion',()=>{
 const mission={status:'PASS',source:'foreground_supervisor',scope:'metabolic_ledger_verification',task_id:'task-example',cycle_id:1,observed_at_ms:now,artifact_sha256:'a'.repeat(64)};
 const qualia={status:'PASS',source:'foreground_supervisor',scope:'resident_qualia_observation_only',task_id:mission.task_id,cycle_id:1,observed_at_ms:now,evidence_ref:'sha256:'+mission.artifact_sha256,persisted_components:5,learning_ingested:false,full_life_pulse:false};
 const d={...device,checks:{...device.checks,mission,qualia}};
 const level=x=>item(healthSummary(x,ledger,now),'qualia').level;
 assert.equal(level(d),'ok');
 assert.notEqual(level({...d,running:false}),'ok');
 assert.notEqual(level({...d,localAuthenticated:false}),'ok');
 for(const patch of [{task_id:'other'},{cycle_id:2},{evidence_ref:'wrong'},{observed_at_ms:now-360001},{learning_ingested:true},{persisted_components:4}]){
  assert.notEqual(level({...d,checks:{...d.checks,qualia:{...qualia,...patch}}}),'ok');
 }
 assert.notEqual(level({...d,checks:{...d.checks,mission:{...mission,status:'BLOCKED'}}}),'ok');
 assert.equal(item(healthSummary(d,ledger,now),'life').level,'unknown');
});

test('resident LifePulse requires a verified Qualia chain and protected observation',()=>{
 const mission={status:'PASS',source:'foreground_supervisor',scope:'metabolic_ledger_verification',task_id:'task-example',cycle_id:1,observed_at_ms:now,artifact_sha256:'a'.repeat(64)};
 const qualia={status:'PASS',source:'foreground_supervisor',scope:'resident_qualia_observation_only',task_id:mission.task_id,cycle_id:1,observed_at_ms:now,evidence_ref:'sha256:'+mission.artifact_sha256,persisted_components:5,learning_ingested:false,full_life_pulse:false};
 const life={status:'PASS',scope:'resident_life_observation_only',source:'foreground_supervisor',observed_at_ms:now,task_id:mission.task_id,cycle_id:1,evidence_ref:qualia.evidence_ref,qualia_experiences:1,reflection_checks:1,observed_conversation_runs:0,protected_tables_unchanged:true,continuous_runner:false,production_memory_connected:false,stable_promotion:false};
 const d={...device,checks:{...device.checks,mission,qualia,life}};
 const level=x=>item(healthSummary(x,ledger,now),'life').level;
 assert.equal(level(d),'ok');
 assert.notEqual(level({...d,running:false}),'ok');
 assert.notEqual(level({...d,localAuthenticated:false}),'ok');
 for(const patch of [{task_id:'other'},{evidence_ref:'wrong'},{observed_at_ms:now-360001},{continuous_runner:true},{stable_promotion:true},{protected_tables_unchanged:false},{reflection_checks:0}]){
  assert.notEqual(level({...d,checks:{...d.checks,life:{...life,...patch}}}),'ok');
 }
 assert.notEqual(level({...d,checks:{...d.checks,qualia:{...qualia,status:'BLOCKED'}}}),'ok');
 assert.equal(item(healthSummary(d,ledger,now),'runner').level,'degraded');
});

test('V132 resident physical observation does not imply Full OS or general learning',()=>{
 const r={scope:'resident_rust_observer_v132',scheduler:'existing_android_monitor',status:'OBSERVED',observed_at_ms:now-1000,cycle:6,interruptions:0,modelCalls:0,authorizesLearning:false,authorizesMissions:false,personalMemoryConnected:false,reviewedLessons:1,relations:7,experiences:3,activeNeurons:2,formationBacklog:{status:'OBSERVED',schema:1,authorizesLearning:false,research:0,vocabulary:0,conflicts:0,review:0,budget:0,staged:0,pendingAssessment:0,interrupted:0}};
 const d={...device,checks:{...device.checks,rustCore:{resident:r}}};
 const v=residentView(d,now);assert.equal(v.cycle,6);assert.equal(v.lessons,1);assert.equal(v.qualia.research,0);
 assert.equal(item(healthSummary(d,ledger,now),'formation').level,'ok');assert.equal(item(healthSummary(d,ledger,now),'runner').level,'degraded');
 for(const invalid of [{...d,localAuthenticated:false},{...d,running:false},{...d,checks:{...d.checks,timestamp:now-100000}},{...d,checks:{...d.checks,rustCore:{resident:{...r,observed_at_ms:now-100000}}}},{...d,checks:{...d.checks,rustCore:{resident:{...r,authorizesLearning:true}}}}]){
  const v=residentView(invalid,now);assert.equal(v.observed,false);assert.equal(v.lessons,null);assert.equal(v.qualia,null);
 }
 const missing=residentView({...d,checks:{...d.checks,rustCore:{resident:{...r,formationBacklog:{...r.formationBacklog,research:null}}}}},now);assert.equal(missing.qualia,null);
});

test('organism map separates current samples from historical evidence and does not simulate neural activity',()=>{
 const r={scope:'resident_rust_observer_v132',scheduler:'existing_android_monitor',status:'OBSERVED',observed_at_ms:now-1000,cycle:6,interruptions:0,modelCalls:0,authorizesLearning:false,authorizesMissions:false,personalMemoryConnected:false,reviewedLessons:1,formationBacklog:{status:'OBSERVED',schema:1,authorizesLearning:false,research:0,vocabulary:0,conflicts:0,review:0,budget:0,staged:0,pendingAssessment:0,interrupted:0}};
 const engine={scope:'shared_native_engine_instantaneous',state:'empty_at_sample',sampleElapsedMs:100,sampleDurationMs:1,retainsModelBetweenCalls:false,authorizesInference:false,authorizesDownload:false,reservation:false};
 const d={...device,checks:{...device.checks,rustCore:{resident:r},bloodEngine:engine}};
 const map=organismNodes(d,ledger,now),n=id=>map.find(x=>x.id===id);
 assert.equal(map.length,9);assert.equal(new Set(map.map(x=>x.id)).size,9);
 assert.equal(n('central').kind,'observed');assert.equal(n('pulse').kind,'observed');
 assert.equal(n('creator').kind,'historical');assert.equal(n('trainer').kind,'historical');
 assert.equal(n('qualia').kind,'observed');assert.equal(n('blood').kind,'observed');
 assert.match(n('blood').description,/en la muestra/);assert.equal(n('crystal').kind,'unknown');
 for(const invalid of [{...d,localAuthenticated:false},{...d,running:false},{...d,checks:{...d.checks,timestamp:now-100000}}]){
  assert.ok(organismNodes(invalid,ledger,now).every(x=>x.kind!=='observed'));
 }
 const blocked=organismNodes({...d,checks:{...d.checks,bloodEngine:{...engine,authorizesInference:true}}},ledger,now);
 assert.equal(blocked.find(x=>x.id==='blood').kind,'unknown');
});

test('each organ has an explicit reachable space without duplicating the shared formation engine',()=>{
 const nodes=organismNodes(device,ledger,now);
 assert.deepEqual(Object.fromEntries(nodes.map(n=>[n.id,n.page])),{central:'Central',creator:'Creadora',trainer:'Formadora',hypothalamus:'Hipotálamo',bodega:'Bodega',crystal:'Cristal',qualia:'Qualia',blood:'Blood',pulse:'Supervisor'});
});

test('symbolic chat success is scoped, never fabricates a Qwen inference',()=>{
 const receipt={scope:'resident_symbolic_chat_v134',status:11,proof_steps:2,demand:0,model_calls:0,inference_permit:0};
 const make=r=>({...ledger,last_native:null,last:{status:'completed',provenance:'rust-resident-symbolic',evidence:JSON.stringify({safety:'approved',symbolic_receipt:r})}});
 const valid=healthSummary(device,make(receipt),now);
 assert.equal(item(valid,'central').level,'ok');assert.equal(item(valid,'qwen').level,'unknown');
 for(const patch of [{proof_steps:0},{demand:1},{inference_permit:1},{model_calls:1},{status:15},{scope:'wrong'}]){
  assert.equal(item(healthSummary(device,make({...receipt,...patch}),now),'central').level,'unknown');
 }
 assert.equal(item(healthSummary({...device,localAuthenticated:false},make(receipt),now),'central').level,'unknown');
 assert.equal(item(healthSummary(device,make({...receipt,status:10,proof_steps:0}),now),'central').level,'ok');
});

test('PV65 scoped resident Runner requires a fresh linked Worker receipt',()=>{
 const common={status:'PASS',source:'foreground_supervisor',observed_at_ms:now-1000,task_id:'task-'+'a'.repeat(32),cycle_id:3,evidence_ref:'sha256:'+'b'.repeat(64),model_calls:0,full_worker_loop:false,learning_admitted:false,personal_memory_connected:false};
 const rr={...common,scope:'resident_canonical_runner_rules_v147',canonical_runner:true,trace_verified:true,database_consistency:true,full_runner:false,production:false,output_reference:'output.json#sha256:'+'c'.repeat(64)};
 const w={...common,scope:'resident_worker_observation_only'};
 const d={...device,checks:{...device.checks,runnerObservation:rr,workerObservation:w}};
 assert.equal(item(healthSummary(d,ledger,now),'runnerSymbolic').level,'ok');
 assert.equal(item(healthSummary(d,ledger,now),'runner').level,'degraded');
 for(const patch of [{observed_at_ms:now-150001},{observed_at_ms:now+1},{trace_verified:false},{database_consistency:false},{full_runner:true},{model_calls:1},{personal_memory_connected:true},{cycle_id:4},{task_id:'task-'+'d'.repeat(32)},{output_reference:'invalid'},{evidence_ref:'sha256:'+'d'.repeat(64)}]){
  assert.equal(item(healthSummary({...d,checks:{...d.checks,runnerObservation:{...rr,...patch}}},ledger,now),'runnerSymbolic').level,'unknown');
 }
 for(const invalid of [{...d,running:false},{...d,localAuthenticated:false},{...d,checks:{...d.checks,workerObservation:null}},{...d,checks:{...d.checks,workerObservation:{...w,observed_at_ms:now-150001}}}]){
  assert.equal(item(healthSummary(invalid,ledger,now),'runnerSymbolic').level,'unknown');
 }
});

test('PV66 supervisor grouping preserves checks and separates local rejection from system block',()=>{
 const checks=[
  {id:'sqlite',level:'blocked',scope:'system'},
  {id:'central',level:'blocked',scope:'turn'},
  {id:'model',level:'blocked',scope:'model'},
  {id:'runner',level:'degraded',scope:'system'},
  {id:'rust',level:'unknown',scope:'system'},
  {id:'pulse',level:'ok',scope:'system'},
 ];
 const groups=supervisorGroups(checks);
 assert.deepEqual(groups.map(g=>[g.id,g.items.map(c=>c.id)]),[
  ['system',['sqlite']],['turn',['central','model']],['limited',['runner']],['unknown',['rust']],['ok',['pulse']]
 ]);
 assert.equal(groups.flatMap(g=>g.items).length,checks.length);
 for(const g of groups)for(const c of g.items)assert.ok(checks.includes(c));
 assert.ok(supervisorGroups([]).every(g=>g.items.length===0));
 const report=healthSummary(device,ledger,now);
 assert.equal(supervisorGroups(report.checks).flatMap(g=>g.items).length,report.checks.length);
});
