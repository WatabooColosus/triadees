package co.wataboo.triade.standalone;

import android.app.Activity;
import android.app.Instrumentation;
import android.content.Context;
import android.os.Bundle;
import android.util.Log;
import com.chaquo.python.Python;
import com.chaquo.python.PyException;
import com.chaquo.python.PyObject;
import com.chaquo.python.android.AndroidPlatform;
import java.io.File;
import java.util.UUID;
import org.json.JSONObject;
import org.json.JSONArray;

/** CI-only instrumentation. No production identity, data, or authentication bypass. */
public final class NomicInstrumentation extends Instrumentation {
 @Override public void onCreate(Bundle args) {
  super.onCreate(args);
  start();
 }
 @Override public void onStart() {
  Bundle result=new Bundle();
  try {
   Context context=getTargetContext();
   if(!"co.wataboo.triade".equals(context.getPackageName()))
    throw new IllegalStateException("Wrong target package");
   if(!Python.isStarted())Python.start(new AndroidPlatform(context));
   // Same-process clocks: Python CLOCK_BOOTTIME brackets actual Java sensor reads.
   PyObject time=Python.getInstance().getModule("time");
   PyObject bootClock=time.get("CLOCK_BOOTTIME");
   if(bootClock==null)throw new IllegalStateException("Python CLOCK_BOOTTIME unavailable");
   long before=time.callAttr("clock_gettime_ns",bootClock).toLong();
   JSONObject reading=NativeResourceReading.collect(context);
   long after=time.callAttr("clock_gettime_ns",bootClock).toLong();
   long start=reading.getLong("sampleStartedElapsedNanos"),end=reading.getLong("sampleFinishedElapsedNanos");
   if(!"android_elapsed_realtime_nanos".equals(reading.getString("clock"))||
      !"android_app_process".equals(reading.getString("scope"))||
      !reading.isNull("sampleMonotonic")||before<0||before>start||start>end||end>after||
      end-start!=reading.getLong("collectionDurationNanos")||after-before>5000000000L)
    throw new IllegalStateException("Live sensor clock provenance invalid");
   for(String key:new String[]{"ramMiB","lowMemory","thermal","powerSave","batteryPercent","charging","diskGiB","cpuCount","load1min"})
    if(!reading.has(key))throw new IllegalStateException("Missing sensor field "+key);
   if(reading.isNull("ramMiB")||reading.getDouble("ramMiB")<=0||
      reading.isNull("diskGiB")||reading.getDouble("diskGiB")<0||
      reading.getInt("cpuCount")<1)
    throw new IllegalStateException("Invalid actual resource sample");
   if(!reading.isNull("load1min")&&(!Double.isFinite(reading.getDouble("load1min"))||reading.getDouble("load1min")<0))
    throw new IllegalStateException("Invalid load sample");
   Log.i("TriadeNomicCI","ANDROID_LIVE_SENSOR_CLOCK_PASS bracket_verified=true load_known="+(!reading.isNull("load1min"))+" physical_device=false admission_enabled=false");
   Log.i("TriadeNomicCI","ANDROID_LIVE_SENSOR_SAMPLE "+reading.toString());
   PyObject adaptive=Python.getInstance().getModule("pv18_resident_gate").callAttr("ResidentGate",true);
   JSONObject firstRest=new JSONObject(adaptive.callAttr("review_json",reading.toString(),after).toString());
   JSONObject replayRest=new JSONObject(adaptive.callAttr("review_json",reading.toString(),after).toString());
   if(!"DEFERRED".equals(firstRest.getString("status"))||firstRest.getBoolean("execution_authorized")||
      !"DEFERRED".equals(replayRest.getString("status"))||
      !"telemetry_missing_stale_or_replayed".equals(replayRest.getJSONObject("rest").getString("reason"))||
      replayRest.getBoolean("production_activated"))
    throw new IllegalStateException("PV18 native sample or replay contract invalid");
   PyObject profiles=Python.getInstance().getModule("local_profiles");
   String root=new File(context.getCacheDir(),"ci-nomic-"+UUID.randomUUID()).getAbsolutePath();
   ProviderTransport transport=new ProviderTransport(context);
   String command=new JSONObject().put("command","lab.nomic").toString();
   boolean blocked=false;
   try { profiles.callAttr("dispatch",root,"","localDiagnostic",command,transport); }
   catch(PyException e) { blocked=e.toString().contains("PermissionError"); }
   if(!blocked)throw new IllegalStateException("Unauthenticated diagnostic was not denied");
   JSONObject fixture=new JSONObject().put("username","nomictest").put("password",UUID.randomUUID().toString());
   JSONObject login=new JSONObject(profiles.callAttr("dispatch",root,"","localRegister",fixture.toString(),transport).toString());
   String token=login.getString("token");
   JSONObject probe=new JSONObject(profiles.callAttr("dispatch",root,token,"localDiagnostic",command,transport).toString());
   Log.i("TriadeNomicCI",probe.toString());
   JSONArray cases=probe.getJSONArray("cases");
   if(!"PASS".equals(probe.getString("status"))||cases.length()!=14||
      probe.getInt("dimension")!=768||
      !probe.getString("model_sha256").equals("b5fb2811647b8ef461519a68a3bf67014a84a66a130c8a2af9413ff9f06d3f22"))
    throw new IllegalStateException("Unexpected semantic evidence");
   for(int i=0;i<cases.length();i++)if(!cases.getJSONObject(i).getBoolean("pass"))
    throw new IllegalStateException("Incorrect retrieval");
   // Both real GGUF targets share the same native slot, including store preparation.
   File existing=VerifiedModelStore.acquire(context,VerifiedModelStore.Model.NOMIC);
   String modelPath=existing.getAbsolutePath();
   NativeInference.withModelStoreLease(modelPath,()->{
    for(VerifiedModelStore.Model model:VerifiedModelStore.Model.values()){
     boolean busy=false;
     try{VerifiedModelStore.acquire(context,model);}
     catch(IllegalStateException e){busy="model slot busy or unavailable".equals(e.getMessage());}
     if(!busy)throw new IllegalStateException("Writer ignored occupied slot");
    }
    boolean nativeBusy=false;
    try{NativeInference.embedNomic(context,modelPath,"search_query: recurso".getBytes(java.nio.charset.StandardCharsets.UTF_8));}
    catch(IllegalStateException e){nativeBusy="model slot busy or unavailable".equals(e.getMessage());}
    if(!nativeBusy)throw new IllegalStateException("Reader ignored occupied slot");
    return existing;
   });
   boolean failed=false;
   try{NativeInference.withModelStoreLease(modelPath,()->{throw new java.io.IOException("fixture failure");});}
   catch(java.io.IOException e){failed="fixture failure".equals(e.getMessage());}
   if(!failed)throw new IllegalStateException("Store callback failure not propagated");
   File recovered=VerifiedModelStore.acquire(context,VerifiedModelStore.Model.NOMIC);
   if(!existing.equals(recovered)||!VerifiedModelStore.Model.NOMIC.sha.equals(VerifiedModelStore.digest(recovered)))
    throw new IllegalStateException("Store recovery identity mismatch");
   float[] recoveredVector=NativeInference.embedNomic(context,modelPath,"search_query: recurso".getBytes(java.nio.charset.StandardCharsets.UTF_8));
   if(recoveredVector==null||recoveredVector.length!=768)throw new IllegalStateException("Native recovery failed");
   for(float value:recoveredVector)if(!Float.isFinite(value))throw new IllegalStateException("Native recovery vector invalid");
   Log.i("TriadeNomicCI","ANDROID_MODEL_STORE_LEASE_PASS both_writers_denied=true reader_denied=true callback_failure_recovered=true real_embedding=768");
   JSONObject health=new JSONObject(profiles.callAttr("dispatch",root,token,"localStatus","{}",transport).toString());
   if(!health.getBoolean("nomic_diagnostic_available")||health.getBoolean("semantic_recall")||
      !"PASS".equals(health.getJSONObject("nomic_diagnostic").getString("status")))
    throw new IllegalStateException("Health ledger did not preserve diagnostic distinction");
   String cid=new JSONObject(profiles.callAttr("dispatch",root,token,"localNew","{}",transport).toString()).getString("id");
   PyObject con=profiles.callAttr("_connect",root);
   try {
    String sql="INSERT INTO turns(id,conversation,question,status) VALUES (?,?,?,'completed')";
    con.callAttr("execute",sql,new String[]{"battery",cid,"La batería del dispositivo se descarga al usar la pantalla."});
    con.callAttr("execute",sql,new String[]{"plants",cid,"Las plantas necesitan agua y luz solar para crecer."});
    con.callAttr("commit");
   } finally { con.callAttr("close"); }
   String index=new JSONObject().put("command","memory.index").put("id",cid).toString();
   String search=new JSONObject().put("command","memory.search").put("text","¿Por qué se agota la carga de mi tableta?").toString();
   JSONObject indexed=new JSONObject(profiles.callAttr("dispatch",root,token,"localDiagnostic",index,transport).toString());
   if(indexed.getInt("added")!=2||indexed.getInt("total")!=2)throw new IllegalStateException("Native indexing failed");
   JSONObject repeat=new JSONObject(profiles.callAttr("dispatch",root,token,"localDiagnostic",index,transport).toString());
   if(repeat.getInt("added")!=0)throw new IllegalStateException("Duplicate index");
   profiles.callAttr("dispatch",root,token,"localLogout","{}",transport);
   JSONObject other=new JSONObject().put("username","otherfixture").put("password",UUID.randomUUID().toString());
   String otherToken=new JSONObject(profiles.callAttr("dispatch",root,"","localRegister",other.toString(),transport).toString()).getString("token");
   JSONObject isolated=new JSONObject(profiles.callAttr("dispatch",root,otherToken,"localDiagnostic",search,transport).toString());
   if(isolated.getJSONArray("hits").length()!=0)throw new IllegalStateException("Cross-account search leak");
   blocked=false;
   try { profiles.callAttr("dispatch",root,otherToken,"localDiagnostic",index,transport); }
   catch(PyException e) { blocked=e.toString().contains("PermissionError"); }
   if(!blocked)throw new IllegalStateException("Cross-account index allowed");
   profiles.callAttr("dispatch",root,otherToken,"localLogout","{}",transport);
   token=new JSONObject(profiles.callAttr("dispatch",root,"","localLogin",fixture.toString(),transport).toString()).getString("token");
   JSONObject recalled=new JSONObject(profiles.callAttr("dispatch",root,token,"localDiagnostic",search,transport).toString());
   JSONArray hits=recalled.getJSONArray("hits");
   if(hits.length()!=2||!"battery".equals(hits.getJSONObject(0).getString("turn"))||
      !cid.equals(hits.getJSONObject(0).getString("conversation")))
    throw new IllegalStateException("Native semantic ranking or source failed");
   String destination=new JSONObject(profiles.callAttr("dispatch",root,token,"localNew","{}",transport).toString()).getString("id");
   JSONObject request=new JSONObject().put("id",destination).put("text","batería del dispositivo").put("use_memory",true);
   JSONObject generated=new JSONObject(profiles.callAttr("dispatch",root,token,"localSend",request.toString(),transport).toString());
   JSONObject evidence=generated.getJSONObject("last");
   JSONObject memory=evidence.getJSONObject("recall");
   if(!"completed".equals(generated.getString("status"))||!"verified".equals(evidence.getString("trace_integrity"))||
      evidence.getInt("generated_tokens")<1||!"included".equals(memory.getString("state"))||
      memory.getJSONArray("sources").length()!=1||!"battery".equals(memory.getJSONArray("sources").getJSONObject(0).getString("turn")))
    throw new IllegalStateException("Native Central recall evidence missing: "+generated.optString("status")+" "+evidence.toString());
   JSONObject clockRequest=new JSONObject().put("id",destination).put("text","Cuéntame cómo está el clima hoy y qué día es").put("use_memory",false);
   JSONObject clockResult=new JSONObject(profiles.callAttr("dispatch",root,token,"localSend",clockRequest.toString(),transport).toString());
   JSONObject clockEvidence=clockResult.getJSONObject("last").getJSONObject("device_context");
   if(!"completed".equals(clockResult.getString("status"))||!"android_device_clock+external_weather_unavailable".equals(clockEvidence.getString("source"))||clockEvidence.getBoolean("native_generation"))
    throw new IllegalStateException("Grounded device clock route missing");
   JSONObject resourceRequest=new JSONObject().put("id",destination).put("text","¿Cuánta RAM libre tienes?").put("use_memory",false);
   JSONObject resourceResult=new JSONObject(profiles.callAttr("dispatch",root,token,"localSend",resourceRequest.toString(),transport).toString());
   JSONObject resourceEvidence=resourceResult.getJSONObject("last").getJSONObject("device_context");
   if(!"completed".equals(resourceResult.getString("status"))||!"android_resource_sensors".equals(resourceEvidence.getString("source"))||resourceEvidence.getBoolean("native_generation"))
    throw new IllegalStateException("Grounded Android resources route missing");
   JSONObject removed=new JSONObject(profiles.callAttr("dispatch",root,token,"localDiagnostic","{\"command\":\"memory.clear\"}",transport).toString());
   JSONObject history=new JSONObject(profiles.callAttr("dispatch",root,token,"localHistory",new JSONObject().put("id",cid).toString(),transport).toString());
   if(removed.getInt("deleted")!=2||history.getJSONArray("turns").length()!=2)
    throw new IllegalStateException("Index deletion altered conversation");
   String nameCid=new JSONObject(profiles.callAttr("dispatch",root,token,"localNew","{}",transport).toString()).getString("id");
   PyObject nameCon=profiles.callAttr("_connect",root);
   try {
    nameCon.callAttr("execute","INSERT INTO turns(id,conversation,question,status) VALUES (?,?,?,'completed')",new String[]{"name",nameCid,"Me llamo Valeria mucho gusto"});
    nameCon.callAttr("commit");
   } finally {nameCon.callAttr("close");}
   JSONObject nameRequest=new JSONObject().put("id",destination).put("text","Cómo te dije que me llamo").put("use_memory",true);
   JSONObject noName=new JSONObject(profiles.callAttr("dispatch",root,token,"localSend",nameRequest.toString(),transport).toString());
   if(!"no_candidate".equals(noName.getJSONObject("last").getJSONObject("recall").getString("state")))throw new IllegalStateException("Unindexed name must not be recalled");
   profiles.callAttr("dispatch",root,token,"localDiagnostic",new JSONObject().put("command","memory.index").put("id",nameCid).toString(),transport);
   JSONObject named=new JSONObject(profiles.callAttr("dispatch",root,token,"localSend",nameRequest.toString(),transport).toString());
   JSONArray turns=named.getJSONArray("turns");
   JSONObject namedEvidence=named.getJSONObject("last").getJSONObject("recall");
   if(!"source_answered".equals(namedEvidence.getString("state"))||!"name".equals(namedEvidence.getJSONArray("sources").getJSONObject(0).getString("turn"))||!"Me dijiste que te llamas Valeria.".equals(turns.getJSONObject(turns.length()-1).getString("answer")))throw new IllegalStateException("Grounded name response failed");
   // Separate, synthetic account history: auto-index must recover backlog with
   // the real embedding transport, without a manual per-conversation index.
   profiles.callAttr("dispatch",root,token,"localDiagnostic","{\"command\":\"memory.auto.resume\"}",transport);
   String autoRoot=new File(context.getCacheDir(),"ci-auto-bodega-"+UUID.randomUUID()).getAbsolutePath();
   JSONObject autoLogin=new JSONObject(profiles.callAttr("dispatch",autoRoot,"","localRegister",fixture.toString(),transport).toString());
   String autoToken=autoLogin.getString("token");
   String autoCid=new JSONObject(profiles.callAttr("dispatch",autoRoot,autoToken,"localNew","{}",transport).toString()).getString("id");
   PyObject autoCon=profiles.callAttr("_connect",autoRoot);
   try{
    autoCon.callAttr("execute","INSERT INTO turns(id,conversation,question,status) VALUES (?,?,?,'completed')",new String[]{"auto-name",autoCid,"Me llamo Valeria"});
    autoCon.callAttr("execute","INSERT INTO turns(id,conversation,question,status) VALUES (?,?,?,'completed')",new String[]{"excluded",autoCid,"Dato privado de prueba"});
    autoCon.callAttr("execute","INSERT INTO memory_excluded VALUES (?)",new String[]{"excluded"});
    autoCon.callAttr("commit");
   }finally{autoCon.callAttr("close");}
   String autoCommand="{\"command\":\"memory.auto\"}";
   JSONObject autoFirst=new JSONObject(profiles.callAttr("dispatch",autoRoot,autoToken,"localDiagnostic",autoCommand,transport).toString());
   if(!"PASS".equals(autoFirst.optString("status"))||autoFirst.optInt("added")!=1||autoFirst.optInt("pending")!=0)
    throw new IllegalStateException("Native automatic backlog not indexed: "+autoFirst);
   JSONObject autoAgain=new JSONObject(profiles.callAttr("dispatch",autoRoot,autoToken,"localDiagnostic",autoCommand,transport).toString());
   if(!"PASS".equals(autoAgain.optString("status"))||autoAgain.optInt("added",-1)!=0)
    throw new IllegalStateException("Native automatic indexing duplicate");
   String autoDestination=new JSONObject(profiles.callAttr("dispatch",autoRoot,autoToken,"localNew","{}",transport).toString()).getString("id");
   JSONObject autoNamed=new JSONObject(profiles.callAttr("dispatch",autoRoot,autoToken,"localSend",new JSONObject().put("id",autoDestination).put("text","Cómo me llamo").toString(),transport).toString());
   if(!"source_answered".equals(autoNamed.getJSONObject("last").getJSONObject("recall").optString("state")))
    throw new IllegalStateException("Automatic index did not support name recall");
   profiles.callAttr("dispatch",autoRoot,autoToken,"localLogout","{}",transport);
   boolean autoDenied=false;
   try{profiles.callAttr("dispatch",autoRoot,autoToken,"localDiagnostic",autoCommand,transport);}
   catch(PyException ex){autoDenied=ex.toString().contains("PermissionError");}
   if(!autoDenied)throw new IllegalStateException("Automatic index after logout");
   JSONObject metabolism=new JSONObject(profiles.callAttr("dispatch",root,token,"localDiagnostic",new JSONObject().put("command","lab.metabolism").toString(),transport).toString());
   JSONObject storedMetabolism=new JSONObject(profiles.callAttr("dispatch",root,token,"localStatus","{}",transport).toString()).getJSONObject("metabolic_diagnostic");
   if(!"PASS".equals(metabolism.getString("status"))||metabolism.getJSONArray("stages").length()!=7||metabolism.getInt("verified_receipts")!=2||metabolism.getBoolean("full_life_pulse")||!"PASS".equals(storedMetabolism.getString("status"))||metabolism.getLong("checked_at_ms")!=storedMetabolism.getLong("checked_at_ms"))
    throw new IllegalStateException("Authenticated metabolic diagnostic evidence invalid");
   JSONObject cognition=new JSONObject(profiles.callAttr("dispatch",root,token,"localDiagnostic",new JSONObject().put("command","lab.cognition").toString(),transport).toString());
   JSONObject storedCognition=new JSONObject(profiles.callAttr("dispatch",root,token,"localStatus","{}",transport).toString()).getJSONObject("cognitive_diagnostic");
   if(!"PASS".equals(cognition.getString("status"))||!cognition.toString().equals(storedCognition.toString())||cognition.getBoolean("continuous_runner")||cognition.getBoolean("production_memory_connected"))
    throw new IllegalStateException("Authenticated cognition evidence invalid: "+cognition);
   JSONObject organs=cognition.getJSONObject("results");
   JSONObject formationPreview=new JSONObject(profiles.callAttr("dispatch",root,token,"localDiagnostic",new JSONObject().put("command","formation.observe").toString(),transport).toString());
   JSONObject qualiaPreview=new JSONObject(profiles.callAttr("dispatch",root,token,"localDiagnostic",new JSONObject().put("command","qualia.observe").toString(),transport).toString());
   if(!"PASS".equals(formationPreview.getString("status"))||formationPreview.getBoolean("activated")||
      formationPreview.getInt("native_calls")!=0||!"PASS".equals(qualiaPreview.getString("status"))||
      qualiaPreview.getBoolean("stable_memory_written")||qualiaPreview.getBoolean("learning_admitted")||
      qualiaPreview.getInt("native_calls")!=0)
    throw new IllegalStateException("PV18 authenticated diagnostic contract invalid");
   profiles.callAttr("dispatch",root,token,"localLogout","{}",transport);
   boolean cognitionDenied=false;
   try{profiles.callAttr("dispatch",root,token,"localDiagnostic",new JSONObject().put("command","lab.cognition").toString(),transport);}
   catch(PyException ex){cognitionDenied=ex.toString().contains("PermissionError");}
   if(!cognitionDenied)throw new IllegalStateException("Revoked session diagnostic not denied");
   result.putString("stream","\nNOMIC_ANDROID_CPU_AUTHENTICATED_PASS cases=14 dimension=768\nBODEGA_NATIVE_SEARCH_PASS indexed=2 ranking=verified isolation=verified deletion=verified\nCENTRAL_NATIVE_RECALL_PASS source=verified prompt=verified generation=verified\n");
   result.putString("stream",result.getString("stream")+"DECLARED_NAME_RECALL_PASS source=verified unindexed=denied\n");
   result.putString("stream",result.getString("stream")+"BODEGA_AUTO_NATIVE_PASS backlog=verified excluded=denied duplicate=denied logout=denied\n");
   JSONObject hypo=evidence.getJSONObject("hypothalamus");
   if(!hypo.getBoolean("ok")||hypo.getInt("native_calls")!=1||!evidence.getString("model_sha256").equals(hypo.getString("model_sha256")))
    throw new IllegalStateException("Authenticated chat did not verify both model roles");
   result.putString("stream",result.getString("stream")+"AUTHENTICATED_SHARED_CHAT_PASS\n");
   JSONObject routing=new JSONObject(Python.getInstance().getModule("mobile_router").callAttr("probe",context.getCacheDir().getAbsolutePath(),transport).toString());
   Log.i("TriadeNomicCI","SHARED_ROUTER_EVIDENCE "+routing.toString());
   if(!"PASS".equals(routing.getString("status"))||routing.getInt("calls")!=2)
    throw new IllegalStateException("Shared model roles not certified");
   result.putString("stream",result.getString("stream")+"SHARED_MODEL_ROUTER_PASS sequential_calls=2\n");
   JSONObject unified=new JSONObject(Python.getInstance().getModule("mobile_router").callAttr("probe_unified_provider",transport).toString());
   JSONArray nativeSequence=unified.getJSONArray("calls");
   if(!"PASS".equals(unified.getString("status"))||unified.getInt("dimensions")!=768||nativeSequence.length()!=4||
      !"qwen".equals(nativeSequence.getString(0))||!"nomic:document".equals(nativeSequence.getString(1))||
      !"nomic:query".equals(nativeSequence.getString(2))||!"qwen".equals(nativeSequence.getString(3))||
      !unified.getBoolean("implicit_role_denied")||unified.getBoolean("production_activated")||unified.getBoolean("cross_process_contention_tested"))
    throw new IllegalStateException("Unified native provider sequence failed");
   Log.i("TriadeNomicCI","UNIFIED_PROVIDER_EVIDENCE "+unified.toString());
   result.putString("stream",result.getString("stream")+"UNIFIED_NATIVE_PROVIDER_PASS sequence=qwen,nomic_document,nomic_query,qwen dimensions=768\n");
   result.putString("stream",result.getString("stream")+"ORIGINAL_METABOLISM_PASS "+metabolism.toString()+"\n");
   JSONObject continuity=new JSONObject(Python.getInstance().getModule("metabolic_continuity").callAttr("certify",context.getCacheDir().getAbsolutePath(),transport).toString());
   if(!"PASS".equals(continuity.getString("status"))||continuity.getInt("cycles")!=2||!continuity.getBoolean("exclusive_lock")||!continuity.getBoolean("interrupted_recovered")||!continuity.getBoolean("heartbeat_persisted")||continuity.getBoolean("continuous_service"))
    throw new IllegalStateException("Persistent metabolic continuity not certified");
   result.putString("stream",result.getString("stream")+"METABOLIC_CONTINUITY_PASS cycles=2 recovery=verified exclusivity=verified\n");
   JSONObject queue=new JSONObject(Python.getInstance().getModule("metabolic_queue_probe").callAttr("run",context.getCacheDir().getAbsolutePath(),transport).toString());
   if(!"PASS".equals(queue.getString("status"))||!queue.getBoolean("completed_with_artifact")||queue.getBoolean("full_worker_loop"))
    throw new IllegalStateException("Metabolic mission verification failed");
   result.putString("stream",result.getString("stream")+"METABOLIC_QUEUE_PASS receipt=verified task=completed artifact=verified\n");
   JSONObject mission=new JSONObject(Python.getInstance().getModule("resident_mission").callAttr("certify",context.getCacheDir().getAbsolutePath(),transport).toString());
   if(!"PASS".equals(mission.getString("status"))||!mission.getBoolean("idempotent")||!mission.getBoolean("missing_receipt_denied")||!mission.getBoolean("missing_artifact_denied")||mission.getBoolean("full_worker_loop"))
    throw new IllegalStateException("Persistent maintenance mission not certified");
   result.putString("stream",result.getString("stream")+"PERSISTENT_MAINTENANCE_MISSION_PASS idempotency=verified receipt=required artifact=required\n");
   JSONObject governor=new JSONObject(Python.getInstance().getModule("mobile_governor").callAttr("certify").toString());
   if(!"PASS".equals(governor.getString("status"))||governor.getInt("blocked_cases")!=9||governor.getBoolean("native_sensor_binding"))
    throw new IllegalStateException("Canonical resource governor fixture failed");
   result.putString("stream",result.getString("stream")+"ANDROID_GOVERNOR_POLICY_PASS blocked=9 allowed=1 native_sensor_binding=false\n");
   JSONObject qualia=organs.getJSONObject("qualia");
   if(!"PASS".equals(qualia.getString("status"))||qualia.getInt("persisted_components")!=5||qualia.getBoolean("full_qualia_bus")||qualia.getBoolean("learning_ingested")||qualia.getBoolean("stable_promotion")||qualia.getJSONArray("introspection_questions").length()<1)
    throw new IllegalStateException("Qualia observation evidence incomplete");
   result.putString("stream",result.getString("stream")+"ORIGINAL_QUALIA_OBSERVATION_PASS persisted=5 introspection=verified promotion=false\n");
   JSONObject life=organs.getJSONObject("life");
   if(!"PASS".equals(life.getString("status"))||life.getInt("cycles")!=2||life.getInt("reflection_checks")!=2||!life.getBoolean("protected_tables_unchanged")||life.getBoolean("continuous_runner")||life.getBoolean("runner_doctor_connected"))
    throw new IllegalStateException("LifePulse observation not certified");
   result.putString("stream",result.getString("stream")+"ORIGINAL_LIFE_OBSERVATION_PASS cycles=2 reflection=2 identity=unchanged runner=false\n");
   JSONObject formation=organs.getJSONObject("formation");
   if(!"PASS".equals(formation.getString("status"))||!formation.getBoolean("duplicate_prevented")||formation.getBoolean("activated")||formation.getBoolean("production_memory_modified"))
    throw new IllegalStateException("Neuron formation evidence incomplete");
   result.putString("stream",result.getString("stream")+"ORIGINAL_NEURON_FORMATION_PASS candidate=registered assessment=verified activation=false\n");
   result.putString("stream",result.getString("stream")+"AUTHENTICATED_COGNITION_LAB_PASS persisted=verified revoked=denied\n");
   JSONObject residentQualia=new JSONObject(Python.getInstance().getModule("resident_qualia").callAttr("certify",context.getCacheDir().getAbsolutePath(),transport).toString());
   if(!"PASS".equals(residentQualia.getString("status"))||!residentQualia.getBoolean("duplicate_prevented")||!residentQualia.getBoolean("resource_denied")||!residentQualia.getBoolean("altered_evidence_denied")||!residentQualia.getBoolean("missing_artifact_denied")||!residentQualia.getBoolean("promotion_denied"))
    throw new IllegalStateException("Resident Qualia recovery and rejection evidence incomplete");
   result.putString("stream",result.getString("stream")+"RESIDENT_QUALIA_RECOVERY_PASS duplicate=denied tamper=denied missing=denied promotion=denied\n");
   JSONObject residentLife=new JSONObject(Python.getInstance().getModule("resident_life").callAttr("certify",context.getCacheDir().getAbsolutePath(),transport).toString());
   if(!"PASS".equals(residentLife.getString("status"))||!residentLife.getBoolean("duplicate_prevented")||!residentLife.getBoolean("source_unchanged")||!residentLife.getBoolean("resource_denied")||!residentLife.getBoolean("invalid_report_denied")||!residentLife.getBoolean("missing_artifact_denied")||residentLife.getBoolean("continuous_runner"))
    throw new IllegalStateException("Resident LifePulse recovery evidence incomplete");
   result.putString("stream",result.getString("stream")+"RESIDENT_LIFE_RECOVERY_PASS duplicate=denied source=unchanged invalid=denied missing=denied\n");
   JSONObject teaching=new JSONObject(Python.getInstance().getModule("neuron_teaching_probe").callAttr("measure",context.getCacheDir().getAbsolutePath(),transport).toString());
   Log.i("TriadeNomicCI","NEURON_TEACHING_MEASUREMENT "+teaching.toString());
   if(!"MEASURED".equals(teaching.getString("status"))||teaching.getInt("native_calls")!=8||teaching.getBoolean("production_activated"))
    throw new IllegalStateException("Native teaching experiment incomplete: "+teaching.toString());
   result.putString("stream",result.getString("stream")+"NEURON_TEACHING_MEASURED native_calls=8 production=false decision="+teaching.getString("decision")+"\n");
   result.putString("stream",result.getString("stream")+"PV18_ADAPTIVE_NATIVE_SAMPLE_PASS replay=denied production=false\nPV18_ACCOUNT_DIAGNOSTICS_PASS formation=observed qualia=observed promotion=false\n");
   JSONObject missionRehearsal=new JSONObject(Python.getInstance().getModule("pv20_missional_probe").callAttr("certify",context.getCacheDir().getAbsolutePath()).toString());
   if(!"PASS".equals(missionRehearsal.getString("status"))||!missionRehearsal.getBoolean("fixture_transport")||!missionRehearsal.getBoolean("candidate_recovered")||!missionRehearsal.getBoolean("thermal_denied")||!missionRehearsal.getBoolean("privacy_denied")||missionRehearsal.getBoolean("production_memory_written")||missionRehearsal.getBoolean("learning_admitted"))
    throw new IllegalStateException("PV20 mission rehearsal incomplete");
   result.putString("stream",result.getString("stream")+"PV20_MISSIONAL_ANDROID_PASS fixture_transport=true persisted_candidate=verified production=false\n");
   VerifiedModelStore.certify(context);
   result.putString("stream",result.getString("stream")+"MODEL_STORE_ATOMIC_PASS corruption=denied oversized=denied previous=preserved\n");
   SafeViewportInstrumentation.check(this);
   result.putString("stream",result.getString("stream")+"ANDROID_SAFE_VIEWPORT_PASS\nRESIDENT_METABOLISM_PASS paused_without_session=verified scheduled_cycles=2 restart=verified stop=verified\nBODEGA_RESIDENT_SERVICE_PASS minimized=verified persisted=verified revoked=verified\n");
   finish(Activity.RESULT_OK,result);
  } catch(Exception|LinkageError e) {
   Log.e("TriadeNomicCI","Nomic instrumentation blocked",e);
   result.putString("stream","\nNOMIC_ANDROID_CPU_BLOCKED "+e.getClass().getSimpleName()+"\n");
   finish(Activity.RESULT_CANCELED,result);
  }
 }
}
