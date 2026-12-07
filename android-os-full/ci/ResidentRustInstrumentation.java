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
  if(!Monitor.requestPreview("synthetic-ci-permit",question,()->true))throw new AssertionError("Preview not admitted");
  long end=SystemClock.elapsedRealtime()+30000;
  while(SystemClock.elapsedRealtime()<end){
   if(!Monitor.previewBusy("synthetic-ci-permit")){
    String result=Monitor.previewState("synthetic-ci-permit");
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
   String state=Monitor.formationState("synthetic-ci-permit");
   if(!Monitor.formationBusy("synthetic-ci-permit")&&state.startsWith(prefix))return;
   if(!Monitor.formationBusy("synthetic-ci-permit"))throw new AssertionError("Formation outcome: "+state);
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
   if(permit){Monitor.setRequested(a,true);Monitor.authorizeBodega("synthetic-ci-permit");}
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
   startMonitor(a,true);
   JSONObject first=awaitObserved(0),second=awaitObserved(first.getLong("cycle"));
   if(!root.isDirectory())throw new AssertionError("No native ledger");
   if(!new File(root,"resident-life.sqlite3").isFile())throw new AssertionError("Ledger missing");
   String transfer="¿cuadrado es un tipo de cuadrilatero?";
   if(Monitor.requestPreview("",transfer,()->true)||Monitor.requestPreview("synthetic-ci-permit",transfer,()->false))throw new AssertionError("Preview authorization bypass");
   preview(transfer,"No interpretable");
   if(Monitor.requestFormation("",1,()->true)||Monitor.requestFormation("synthetic-ci-permit",1,()->false))
    throw new AssertionError("Invalid formation consent accepted");
   if(!Monitor.requestFormation("synthetic-ci-permit",1,()->true))throw new AssertionError("Formation request rejected");
   awaitFormation("Lección evaluada");
   JSONObject trained=awaitObserved(second.getLong("cycle"));
   if(trained.getInt("reviewedLessons")!=1)throw new AssertionError("Native lesson count missing");
   preview(transfer,"Respaldada · 2 pasos de prueba");
   preview("¿triangulo es un tipo de cuadrado?","Desconocida");
   preview("¿cuadrado es un cuadrilatero?","No interpretable por Central simbólica · ambigüedad candidata a Blood; inferencia no autorizada");
   preview("Resume mi historia personal","No interpretable por Central simbólica · fuera del alcance");
   JSONObject afterPreview=awaitObserved(trained.getLong("cycle"));
   if(afterPreview.getLong("experiences")!=trained.getLong("experiences")||afterPreview.getLong("requests")!=trained.getLong("requests"))throw new AssertionError("Preview mutated cognitive evidence");
   if(trained.getJSONObject("formationBacklog").getLong("pendingAssessment")!=0)throw new AssertionError("Reviewed lesson counted as pending");
   if(!Monitor.requestFormation("synthetic-ci-permit",1,()->true))throw new AssertionError("Duplicate request rejected prematurely");
   awaitFormation("Lección ya evaluada");
   Monitor.revokeBodega();
   if(!Monitor.previewState("synthetic-ci-permit").isEmpty()||Monitor.requestPreview("synthetic-ci-permit",transfer,()->true))throw new AssertionError("Revoked preview accepted");
   if(Monitor.requestFormation("synthetic-ci-permit",2,()->true))throw new AssertionError("Revoked lesson accepted");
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
   out.putString("stream","V132_INTEGRATED_RUST_PASS cycles="+first.getLong("cycle")+","+second.getLong("cycle")+","+recovered.getLong("cycle")+" synthetic_authorization=true no_models=true lesson_retained=1 duplicate_denied=true symbolic_preview=true route_contract=true inference_permit=0\n");
   finish(Activity.RESULT_OK,out);
  }catch(Throwable e){
   if(a!=null)try{stop(a);}catch(Exception ignored){}
   out.putString("stream","V132_INTEGRATED_RUST_FAIL "+e+"\n");finish(Activity.RESULT_CANCELED,out);
  }
 }
}
