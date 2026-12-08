package co.wataboo.triade;

import android.app.Activity;
import android.app.Instrumentation;
import android.content.Context;
import android.content.Intent;
import android.os.Bundle;
import android.os.SystemClock;
import java.io.File;
import java.lang.reflect.Field;
import org.json.JSONObject;

/** Test APK only. No fixture credential or authorization hook in release. */
public final class ResidentRustInstrumentation extends Instrumentation {
 private String session="";
 private String fixtureRoot="";
 @Override public void onCreate(Bundle args){super.onCreate(args);start();}
 private JSONObject rust() throws Exception{
  JSONObject core=new JSONObject(Monitor.snapshot).optJSONObject("rustCore");
  return core==null?null:core.optJSONObject("resident");
 }
 private JSONObject awaitObserved(long after) throws Exception{
  long end=SystemClock.elapsedRealtime()+150000;
  while(SystemClock.elapsedRealtime()<end){
   JSONObject r=rust();
   if(r!=null&&"OBSERVED".equals(r.optString("status"))&&r.optLong("cycle")>after){
    if(r.getInt("modelCalls")!=0||r.getBoolean("authorizesLearning")||
       r.getBoolean("authorizesMissions")||r.getBoolean("personalMemoryConnected")||
       !"existing_android_monitor".equals(r.optString("scheduler")))
     throw new AssertionError("Unexpected privileges: "+r);
    JSONObject rest=new JSONObject(Monitor.snapshot).getJSONObject("adaptive_rest");
    if(rest.optBoolean("execution_authorized",true)||rest.optBoolean("model_generation_allowed",true)||rest.optBoolean("production_activated",true)||
       !("DEFERRED".equals(rest.optString("status"))||"PREVIEW_ELIGIBLE".equals(rest.optString("status"))))
     throw new AssertionError("Adaptive rest advisory unavailable or elevated: "+rest);
    JSONObject engine=new JSONObject(Monitor.snapshot).getJSONObject("bloodEngine");
    if(!"shared_native_engine_instantaneous".equals(engine.optString("scope"))||engine.getBoolean("reservation")||engine.getBoolean("authorizesInference")||engine.getBoolean("authorizesDownload")||engine.getBoolean("retainsModelBetweenCalls")||!"empty_at_sample".equals(engine.optString("state")))throw new AssertionError("Unexpected model-free engine state: "+engine);
    JSONObject backlog=r.getJSONObject("formationBacklog");
    if(!"OBSERVED".equals(backlog.optString("status"))||backlog.getInt("schema")!=1||backlog.getBoolean("authorizesLearning"))throw new AssertionError("Missing scoped needs evidence: "+backlog);
    for(String key:new String[]{"research","vocabulary","conflicts","review","budget","staged","pendingAssessment","interrupted"})if(backlog.getLong(key)<0)throw new AssertionError("Invalid backlog counter");
    return r;
   }
   SystemClock.sleep(250);
  }
  throw new AssertionError("Resident not observed: "+Monitor.snapshot);
 }
 private void preview(String question,String expected)throws Exception{
  if(!Monitor.requestPreview(session,question,()->true))throw new AssertionError("Preview not admitted");
  long end=SystemClock.elapsedRealtime()+30000;
  while(SystemClock.elapsedRealtime()<end){
   if(!Monitor.previewBusy(session)){
    String result=Monitor.previewState(session);
    if(!result.startsWith(expected))throw new AssertionError("Preview outcome: "+result);
    return;
   }
   SystemClock.sleep(100);
  }
  throw new AssertionError("Preview deadline");
 }
 private void awaitFormation(String prefix)throws Exception{
  long end=SystemClock.elapsedRealtime()+30000;
  while(SystemClock.elapsedRealtime()<end){
   String state=Monitor.formationState(session);
   if(!Monitor.formationBusy(session)&&state.startsWith(prefix))return;
   if(!Monitor.formationBusy(session))throw new AssertionError("Formation outcome: "+state);
   SystemClock.sleep(100);
  }
  throw new AssertionError("Formation deadline");
 }
 private void stop(Activity a) throws Exception{
  runOnMainSync(()->{Monitor.setRequested(a,false);a.stopService(new Intent(a,Monitor.class));});
  long end=SystemClock.elapsedRealtime()+15000;
  while(Monitor.running&&SystemClock.elapsedRealtime()<end)SystemClock.sleep(100);
  if(Monitor.running)throw new AssertionError("Monitor not stopped");
 }
 private void startMonitor(Activity a,boolean permit) throws Exception{
  runOnMainSync(()->{
   if(permit){Monitor.setRequested(a,true);Monitor.authorizeBodega(session);}
   else a.getSharedPreferences("local_supervisor",0).edit().putBoolean("enabled",true).commit();
   a.startForegroundService(new Intent(a,Monitor.class));
  });
 }
 @Override public void onStart(){
  Bundle out=new Bundle();Activity a=null;
  try{
   Context context=getTargetContext();
   Intent launch=new Intent(context,MainActivity.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
   a=startActivitySync(launch);
   Field busy=MainActivity.class.getDeclaredField("localBusy");busy.setAccessible(true);
   long settle=SystemClock.elapsedRealtime()+30000;
   while(busy.getBoolean(a)&&SystemClock.elapsedRealtime()<settle)SystemClock.sleep(100);
   if(busy.getBoolean(a))throw new AssertionError("Identity restore did not settle");
   stop(a);
   File root=new File(context.getNoBackupFilesDir(),"rust-resident-v132");
   if(root.exists())throw new AssertionError("Unexpected old test data");
   startMonitor(a,false);
   long end=SystemClock.elapsedRealtime()+45000;
   boolean deniedObserved=false;
   while(SystemClock.elapsedRealtime()<end){
    JSONObject s=new JSONObject(Monitor.snapshot);
    if(Monitor.running&&s.optJSONObject("metabolic")!=null&&"PAUSED".equals(s.getJSONObject("metabolic").optString("status"))){deniedObserved=true;break;}
    SystemClock.sleep(250);
   }
   if(!deniedObserved||!Monitor.running||root.exists()||rust()!=null||ResidentRust.isOpen())throw new AssertionError("Unauthorized start");
   stop(a);
   // Test APK only: create an isolated real Python profile, not a production
   // account. The Monitor permit and Python session share the same token.
   fixtureRoot=new File(context.getCacheDir(),"symbolic-chat-ci").getAbsolutePath();
   // An unauthenticated activity intentionally does not initialize Python.
   // Start the actual embedded runtime in this isolated test process only.
   synchronized(com.chaquo.python.Python.class){
    if(!com.chaquo.python.Python.isStarted())com.chaquo.python.Python.start(new com.chaquo.python.android.AndroidPlatform(context.getApplicationContext()));
   }
   if(!com.chaquo.python.Python.isStarted())throw new AssertionError("Python fixture startup failed");
   com.chaquo.python.PyObject profiles=com.chaquo.python.Python.getInstance().getModule("local_profiles");
   JSONObject registered=new JSONObject(profiles.callAttr("dispatch",fixtureRoot,"","localRegister",new JSONObject().put("username","fixture-chat").put("password","fixture-only-passphrase").toString()).toString());
   session=registered.getString("token");
   JSONObject formationDiagnostic=new JSONObject(profiles.callAttr("dispatch",fixtureRoot,session,"localDiagnostic","{\"command\":\"formation.observe\"}").toString());
   JSONObject qualiaDiagnostic=new JSONObject(profiles.callAttr("dispatch",fixtureRoot,session,"localDiagnostic","{\"command\":\"qualia.observe\"}").toString());
   if(!"PASS".equals(formationDiagnostic.getString("status"))||formationDiagnostic.getInt("observed")!=0||formationDiagnostic.getBoolean("learning_admitted")||
      !"PASS".equals(qualiaDiagnostic.getString("status"))||qualiaDiagnostic.getBoolean("persisted")||qualiaDiagnostic.getBoolean("learning_admitted"))
    throw new AssertionError("PV20 scoped diagnostics unavailable");
   startMonitor(a,true);
   JSONObject first=awaitObserved(0),second=awaitObserved(first.getLong("cycle"));
   if(!root.isDirectory())throw new AssertionError("No native ledger");
   if(!new File(root,"resident-life.sqlite3").isFile())throw new AssertionError("Ledger missing");
   String transfer="¿cuadrado es un tipo de cuadrilatero?";
   if(Monitor.requestPreview("",transfer,()->true)||Monitor.requestPreview(session,transfer,()->false))throw new AssertionError("Preview authorization bypass");
   preview(transfer,"No interpretable");
   if(Monitor.requestFormation("",1,()->true)||Monitor.requestFormation(session,1,()->false))
    throw new AssertionError("Invalid formation consent accepted");
   if(!Monitor.requestFormation(session,1,()->true))throw new AssertionError("Formation request rejected");
   awaitFormation("Lección evaluada");
   JSONObject trained=awaitObserved(second.getLong("cycle"));
   if(trained.getInt("reviewedLessons")!=1)throw new AssertionError("Native lesson count missing");
   preview(transfer,"Respaldada · 2 pasos de prueba");
   preview("¿triangulo es un tipo de cuadrado?","Desconocida");
   preview("¿cuadrado es un cuadrilatero?","No interpretable por Central simbólica · ambigüedad candidata a Blood; inferencia no autorizada");
   preview("Resume mi historia personal","No interpretable por Central simbólica · fuera del alcance");
   // Same callback as MainActivity uses, with no model transport at all.
   // Calling without the profile lock must fail. Under the lock the real
   // Python ledger must accept and persist the proven native response.
   ResidentChatRoute route=new ResidentChatRoute(session,()->true);
   if(!(new JSONObject(route.query(transfer)).length()==0))throw new AssertionError("Route without lock");
   Monitor.profileLock.lock();
   try{
    if(!(new JSONObject(new ResidentChatRoute("wrong-session",()->true).query(transfer)).length()==0))throw new AssertionError("Wrong session");
    if(!(new JSONObject(new ResidentChatRoute(session,()->false).query(transfer)).length()==0))throw new AssertionError("Foreground denied");
    String cid=new JSONObject(profiles.callAttr("dispatch",fixtureRoot,session,"localNew","{}").toString()).getString("id");
    JSONObject args=new JSONObject().put("id",cid).put("text","Cuadrado es un tipo de cuadrilátero?");
    JSONObject result=new JSONObject(profiles.callAttr("dispatch",fixtureRoot,session,"localSend",args.toString(),null,route).toString());
    JSONObject receipt=result.getJSONObject("last").getJSONObject("symbolic_receipt");
    JSONObject turn=result.getJSONArray("turns").getJSONObject(0);
    if(!"completed".equals(result.getString("status"))||!"approved".equals(result.getJSONObject("last").getString("safety"))||
       !"rust-resident-symbolic".equals(turn.getString("provenance"))||receipt.getInt("status")!=11||
       receipt.getInt("proof_steps")!=2||receipt.getInt("model_calls")!=0||receipt.getInt("inference_permit")!=0)
     throw new AssertionError("Symbolic chat proof missing");
    JSONObject history=new JSONObject(profiles.callAttr("dispatch",fixtureRoot,session,"localHistory",new JSONObject().put("id",cid).toString()).toString());
    if(!"rust-resident-symbolic".equals(history.getJSONArray("turns").getJSONObject(0).getString("provenance")))throw new AssertionError("Provenance lost");
    JSONObject unknownArgs=new JSONObject().put("id",cid).put("text","¿triangulo es un tipo de cuadrado?").put("use_memory",false);
    JSONObject unknown=new JSONObject(profiles.callAttr("dispatch",fixtureRoot,session,"localSend",unknownArgs.toString(),null,route).toString());
    JSONObject unknownReceipt=unknown.getJSONObject("last").getJSONObject("symbolic_receipt");
    if(!"completed".equals(unknown.getString("status"))||unknownReceipt.getInt("status")!=10||unknownReceipt.getInt("proof_steps")!=0||unknownReceipt.getInt("model_calls")!=0||
       !unknown.getJSONArray("turns").getJSONObject(1).getString("answer").startsWith("No encuentro"))throw new AssertionError("Unknown incorrectly resolved");
   }finally{Monitor.profileLock.unlock();}
   JSONObject afterPreview=awaitObserved(trained.getLong("cycle"));
   if(afterPreview.getLong("experiences")!=trained.getLong("experiences")||afterPreview.getLong("requests")!=trained.getLong("requests"))throw new AssertionError("Preview mutated cognitive evidence");
   if(trained.getJSONObject("formationBacklog").getLong("pendingAssessment")!=0)throw new AssertionError("Reviewed lesson counted as pending");
   if(!Monitor.requestFormation(session,1,()->true))throw new AssertionError("Duplicate request rejected prematurely");
   awaitFormation("Lección ya evaluada");
   Monitor.revokeBodega();
   Monitor.profileLock.lock();
   try{if(new JSONObject(route.query(transfer)).length()!=0)throw new AssertionError("Revoked chat route");}
   finally{Monitor.profileLock.unlock();}
   if(!Monitor.previewState(session).isEmpty()||Monitor.requestPreview(session,transfer,()->true))throw new AssertionError("Revoked preview accepted");
   if(Monitor.requestFormation(session,2,()->true))throw new AssertionError("Revoked lesson accepted");
   long closeEnd=SystemClock.elapsedRealtime()+15000;
   while(ResidentRust.isOpen()&&SystemClock.elapsedRealtime()<closeEnd)SystemClock.sleep(100);
   if(ResidentRust.isOpen())throw new AssertionError("Native writer retained after revocation");
   end=SystemClock.elapsedRealtime()+45000;
   // Wait for a new Monitor sample, not just the immediate cleared snapshot.
   long revokeAt=System.currentTimeMillis();
   boolean cleared=false;
   while(SystemClock.elapsedRealtime()<end){
    JSONObject s=new JSONObject(Monitor.snapshot);
    if(s.optLong("timestamp")>revokeAt&&rust()==null){cleared=true;break;}
    SystemClock.sleep(250);
   }
   if(!cleared)throw new AssertionError("Revocation not reflected");
   stop(a);
   startMonitor(a,true);
   JSONObject recovered=awaitObserved(trained.getLong("cycle"));
   if(recovered.getInt("reviewedLessons")!=1)throw new AssertionError("Lesson lost on restart");
   preview(transfer,"Respaldada · 2 pasos de prueba");
   stop(a);
   if(Monitor.requested(context))throw new AssertionError("Authorization retained");
   long stopEnd=SystemClock.elapsedRealtime()+15000;
   while(ResidentRust.isOpen()&&SystemClock.elapsedRealtime()<stopEnd)SystemClock.sleep(100);
   if(ResidentRust.isOpen())throw new AssertionError("Native writer retained after stop");
   out.putString("stream","V132_INTEGRATED_RUST_PASS cycles="+first.getLong("cycle")+","+second.getLong("cycle")+","+recovered.getLong("cycle")+" synthetic_authorization=true no_models=true lesson_retained=1 duplicate_denied=true symbolic_preview=true route_contract=true inference_permit=0 symbolic_chat=true persisted_provenance=true no_transport=true physical_question_variant=true unknown_preserved=true\nPV20_EMBEDDED_DIAGNOSTICS_PASS scoped=true rest_advisory=true production=false\n");
   finish(Activity.RESULT_OK,out);
  }catch(Throwable e){
   if(a!=null)try{stop(a);}catch(Exception ignored){}
   out.putString("stream","V132_INTEGRATED_RUST_FAIL "+e+"\n");finish(Activity.RESULT_CANCELED,out);
  }
 }
}
