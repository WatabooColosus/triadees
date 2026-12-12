package co.wataboo.triade;

import android.app.Activity;
import android.app.Instrumentation;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.os.SystemClock;
import java.lang.reflect.Field;
import org.json.JSONObject;

/** CI-only internal service fixture, on a freshly installed emulator.
 * This exercises the native foreground lifecycle, not Google login or
 * the production identity flow. No test hook ships in the main APK.
 */
public final class ResidentMetabolismInstrumentation {
 private static JSONObject await(String status,int after,long timeout)throws Exception{
  long end=SystemClock.elapsedRealtime()+timeout;
  while(SystemClock.elapsedRealtime()<end){
   JSONObject snapshot=new JSONObject(Monitor.snapshot);
   JSONObject metabolic=snapshot.optJSONObject("metabolic");
   if(Monitor.running&&metabolic!=null&&status.equals(metabolic.optString("status"))
     &&(!"PASS".equals(status)||metabolic.optInt("cycle_id")>after)){
    if("PASS".equals(status)&&(metabolic.optInt("verified_receipts")!=2
       ||!"foreground_supervisor".equals(metabolic.optString("source"))))
     throw new IllegalStateException("Unverified resident cycle");
    return metabolic;
   }
   SystemClock.sleep(250);
  }
  throw new IllegalStateException("Resident "+status+" not observed: "+Monitor.snapshot);
 }
 private static void stop(Instrumentation test,Activity activity)throws Exception{
  test.runOnMainSync(()->{
   Monitor.setRequested(activity,false);
   activity.stopService(new Intent(activity,Monitor.class));
  });
  long end=SystemClock.elapsedRealtime()+10000;
  while(Monitor.running&&SystemClock.elapsedRealtime()<end)SystemClock.sleep(100);
  if(Monitor.running)throw new IllegalStateException("Supervisor did not stop");
 }
 // Native publication contract only: synthetic bundle contents, genuine local
 // session token and actual Android filesystem. No production worker dispatch.
 private static java.io.File workerStage(java.io.File root)throws Exception{
  java.io.File stage=new java.io.File(root,"."+java.util.UUID.randomUUID().toString().replace("-","")+".staging");
  if(!stage.mkdir())throw new IllegalStateException("Cannot create isolated stage");
  String[] names={"input.json","execution.json","result.json","evidence.json","resource_usage.json",
   "postconditions.json","rollback.json","stdout.log","stderr.log","manifest.json"};
  for(String name:names)java.nio.file.Files.write(new java.io.File(stage,name).toPath(),new byte[]{123,125});
  return stage;
 }
 private static java.io.File workerTarget(java.io.File root){
  return new java.io.File(root,"task-"+java.util.UUID.randomUUID().toString().replace("-",""));
 }
 private static void deleteWorkerFixture(java.io.File directory)throws Exception{
  java.io.File[] files=directory.listFiles();
  if(files!=null)for(java.io.File file:files)java.nio.file.Files.deleteIfExists(file.toPath());
  java.nio.file.Files.deleteIfExists(directory.toPath());
 }
 private static void checkInlineMission(Activity activity,Monitor service,String token,Field session)throws Exception{
  android.app.ActivityManager.MemoryInfo memory=new android.app.ActivityManager.MemoryInfo();
  activity.getSystemService(android.app.ActivityManager.class).getMemoryInfo(memory);
  android.os.PowerManager power=activity.getSystemService(android.os.PowerManager.class);
  Intent battery=activity.registerReceiver(null,new android.content.IntentFilter(Intent.ACTION_BATTERY_CHANGED));
  if(battery==null)throw new IllegalStateException("Missing native battery telemetry");
  int level=battery.getIntExtra(android.os.BatteryManager.EXTRA_LEVEL,-1);
  int scale=battery.getIntExtra(android.os.BatteryManager.EXTRA_SCALE,-1);
  int plugged=battery.getIntExtra(android.os.BatteryManager.EXTRA_PLUGGED,-1);
  if(level<0||scale<=0||plugged<0)throw new IllegalStateException("Invalid native battery telemetry");
  JSONObject reading=new JSONObject().put("ramMiB",memory.availMem/1048576)
   .put("diskGiB",activity.getFilesDir().getUsableSpace()/1073741824.0)
   .put("thermal",power.getCurrentThermalStatus()).put("batteryPercent",100.0*level/scale)
   .put("charging",plugged>0).put("cpuCount",Runtime.getRuntime().availableProcessors())
   .put("lowMemory",memory.lowMemory).put("powerSave",power.isPowerSaveMode())
   .put("elapsed",SystemClock.elapsedRealtime());
  Monitor.MaintenanceHost host=new Monitor.MaintenanceHost(service,token,session.getLong(null),reading);
  java.util.concurrent.atomic.AtomicBoolean foreignAllowed=new java.util.concurrent.atomic.AtomicBoolean(true);
  Thread foreign=new Thread(()->foreignAllowed.set(host.allowed()),"f1-foreign-thread");
  foreign.start();foreign.join(1000);
  if(foreign.isAlive()||foreignAllowed.get())throw new IllegalStateException("Native authority transferred across threads");
  String root=new java.io.File(activity.getFilesDir(),"worker-probe-v1").getCanonicalPath();
  com.chaquo.python.PyObject module=com.chaquo.python.Python.getInstance().getModule("f1_central_native_probe");
  JSONObject result=new JSONObject(module.callAttr("certify_central",root,host).toString());
  if(!"PASS".equals(result.optString("status"))||!result.getBoolean("central_reviewed")||!result.getBoolean("safety_approved")||
     !result.getBoolean("mission_verified")||!result.getString("central_run_id").startsWith("run-")||
     result.getBoolean("full_worker_loop")||result.getBoolean("production"))
   throw new IllegalStateException("Inline mission not verified: "+result);
  Monitor.revokeBodega();
  JSONObject denied=new JSONObject(module.callAttr("certify",root,host).toString());
  if(!"BLOCKED".equals(denied.optString("status"))||!denied.isNull("task_id"))
   throw new IllegalStateException("Revoked inline mission not denied");
  Monitor.authorizeBodega(token);
  android.util.Log.i("TriadeNomicCI","F1_CENTRAL_NATIVE_PASS central=verified safety=approved identity=persisted cross_thread=denied revoked=denied");
 }
 private static void checkWorkerPublication(Activity activity,String token)throws Exception{
  Field current=Monitor.class.getDeclaredField("instance");
  Field session=Monitor.class.getDeclaredField("sessionEpoch");
  current.setAccessible(true);session.setAccessible(true);
  java.io.File root=new java.io.File(activity.getFilesDir(),"worker-probe-v1/tasks").getCanonicalFile();
  if(!root.isDirectory()&&!root.mkdirs())throw new IllegalStateException("Cannot create worker probe directory");
  java.io.File valid=workerStage(root),target=workerTarget(root);
  java.io.File denied=workerStage(root),deniedTarget=workerTarget(root);
  java.io.File invalid=workerStage(root),invalidTarget=workerTarget(root);
  try{
   java.nio.file.Files.delete(new java.io.File(invalid,"manifest.json").toPath());
   if(!Monitor.profileLock.tryLock(15,java.util.concurrent.TimeUnit.SECONDS))
    throw new IllegalStateException("Profile lock unavailable");
   try{
    Monitor service=(Monitor)current.get(null);
    if(service==null)throw new IllegalStateException("Monitor not running");
    long epoch=session.getLong(null);
    JSONObject reading=new JSONObject().put("elapsed",SystemClock.elapsedRealtime());
    Monitor.MaintenanceHost host=new Monitor.MaintenanceHost(service,token,epoch,reading);
    if(!host.allowed()||host.foregroundPending())throw new IllegalStateException("Native fixture lacks admission");
    Monitor.MaintenanceHost stale=new Monitor.MaintenanceHost(service,token,epoch,
     new JSONObject().put("elapsed",SystemClock.elapsedRealtime()-6000));
    if(stale.allowed()||stale.publishWorkerProbeBundle(denied.getPath(),deniedTarget.getPath()))
     throw new IllegalStateException("Stale reading published");
    if(host.publishWorkerProbeBundle(invalid.getPath(),invalidTarget.getPath())||invalidTarget.exists())
     throw new IllegalStateException("Incomplete bundle published");
    if(!host.publishWorkerProbeBundle(valid.getPath(),target.getPath())||valid.exists()||!target.isDirectory())
     throw new IllegalStateException("Native authorized rename failed");
    if(host.publishWorkerProbeBundle(denied.getPath(),target.getPath()))
     throw new IllegalStateException("Existing target overwritten");
    Thread revoke=new Thread(Monitor::revokeBodega,"f1-native-revoke");
    revoke.start();revoke.join(2000);
    if(revoke.isAlive())throw new IllegalStateException("Revocation blocked");
    if(host.allowed()||host.publishWorkerProbeBundle(denied.getPath(),deniedTarget.getPath())||
       deniedTarget.exists()||!denied.isDirectory())
     throw new IllegalStateException("Revoked host published");
    Monitor.authorizeBodega(token);
    if(host.allowed()||host.publishWorkerProbeBundle(denied.getPath(),deniedTarget.getPath()))
     throw new IllegalStateException("Old epoch restored");
    Monitor.MaintenanceHost renewed=new Monitor.MaintenanceHost(service,token,session.getLong(null),
     new JSONObject().put("elapsed",SystemClock.elapsedRealtime()));
    if(!renewed.allowed()||!renewed.publishWorkerProbeBundle(denied.getPath(),deniedTarget.getPath())||
       !deniedTarget.isDirectory()||denied.exists())
     throw new IllegalStateException("Renewed session did not publish");
    // F1_INLINE_CI_HOOK
   }finally{Monitor.profileLock.unlock();}
   android.util.Log.i("TriadeNomicCI","F1_NATIVE_PUBLICATION_PASS authorized=verified revoked=denied stale_epoch=denied stale_reading=denied incomplete=denied overwrite=denied");
  }finally{
   for(java.io.File fixture:new java.io.File[]{valid,target,denied,deniedTarget,invalid,invalidTarget})
    deleteWorkerFixture(fixture);
  }
 }
 // CI-only: same real authenticated host, actual resident ledger, separate queue.
 private static JSONObject canonicalReading(Activity activity)throws Exception{
  android.app.ActivityManager.MemoryInfo memory=new android.app.ActivityManager.MemoryInfo();
  activity.getSystemService(android.app.ActivityManager.class).getMemoryInfo(memory);
  android.os.PowerManager power=activity.getSystemService(android.os.PowerManager.class);
  Intent battery=activity.registerReceiver(null,new IntentFilter(Intent.ACTION_BATTERY_CHANGED));
  if(battery==null)throw new IllegalStateException("Missing battery telemetry");
  int level=battery.getIntExtra(android.os.BatteryManager.EXTRA_LEVEL,-1);
  int scale=battery.getIntExtra(android.os.BatteryManager.EXTRA_SCALE,-1);
  int plugged=battery.getIntExtra(android.os.BatteryManager.EXTRA_PLUGGED,-1);
  if(level<0||scale<=0||level>scale||plugged<0)throw new IllegalStateException("Invalid battery telemetry");
  return new JSONObject().put("ramMiB",memory.availMem/1048576)
    .put("diskGiB",activity.getFilesDir().getUsableSpace()/1073741824.0)
    .put("thermal",power.getCurrentThermalStatus()).put("batteryPercent",100.0*level/scale)
    .put("charging",plugged>0).put("cpuCount",Runtime.getRuntime().availableProcessors())
    .put("lowMemory",memory.lowMemory).put("powerSave",power.isPowerSaveMode())
    .put("elapsed",SystemClock.elapsedRealtime());
 }
 private static JSONObject canonicalStep(com.chaquo.python.PyObject module,String root,int cycle,Monitor.MaintenanceHost host)throws Exception{
  // Python dict -> JSON; no host fixture or injected Python modules.
  com.chaquo.python.PyObject result=module.callAttr("step",root,cycle,host);
  return new JSONObject(com.chaquo.python.Python.getInstance().getModule("json").callAttr("dumps",result).toString());
 }
 private static void checkCanonicalResident(Activity activity,String token,int cycle)throws Exception{
  Field current=Monitor.class.getDeclaredField("instance");
  Field session=Monitor.class.getDeclaredField("sessionEpoch");
  current.setAccessible(true);session.setAccessible(true);
  if(!Monitor.profileLock.tryLock(15,java.util.concurrent.TimeUnit.SECONDS))
   throw new IllegalStateException("Canonical profile lock unavailable");
  try{
   Monitor service=(Monitor)current.get(null);
   if(service==null)throw new IllegalStateException("Supervisor unavailable");
   String root=new java.io.File(activity.getFilesDir(),"resident-metabolism-v1").getCanonicalPath();
   com.chaquo.python.PyObject module=com.chaquo.python.Python.getInstance().getModule("canonical_resident_maintenance");
   long epoch=session.getLong(null);
   Monitor.MaintenanceHost host=new Monitor.MaintenanceHost(service,token,epoch,canonicalReading(activity));
   java.util.concurrent.atomic.AtomicBoolean foreignAllowed=new java.util.concurrent.atomic.AtomicBoolean(true);
   final Monitor.MaintenanceHost initialHost=host;
   Thread foreign=new Thread(()->foreignAllowed.set(initialHost.allowed()),"f1-canonical-foreign");
   foreign.start();foreign.join(1000);
   if(foreign.isAlive()||foreignAllowed.get())throw new IllegalStateException("Canonical authority transferred");
   Monitor.MaintenanceHost stale=new Monitor.MaintenanceHost(service,token,epoch,canonicalReading(activity).put("elapsed",SystemClock.elapsedRealtime()-6000));
   JSONObject denied=canonicalStep(module,root,cycle,stale);
   if(!"BLOCKED".equals(denied.optString("status"))||denied.has("task_id"))
    throw new IllegalStateException("Stale canonical mission admitted");
   host=new Monitor.MaintenanceHost(service,token,epoch,canonicalReading(activity));
   JSONObject canonicalSnapshot=new JSONObject(Monitor.snapshot);
   JSONObject first=canonicalSnapshot.getJSONObject("canonicalMaintenance");
   if(!"PASS".equals(first.optString("status"))||!first.getBoolean("mission_verified")||
      !first.getBoolean("automatic_preview")||first.getInt("cycle_id")!=cycle||
      !"foreground_supervisor".equals(first.optString("source"))||
      first.getBoolean("reused")||first.getBoolean("production_activated")||first.getBoolean("full_worker_loop")||
      !"canonical_resident_ledger_verification".equals(first.optString("scope"))||
      !first.getString("central_run_id").startsWith("run-"))
    throw new IllegalStateException("Canonical mission not verified: "+first);
   JSONObject cq=canonicalSnapshot.getJSONObject("canonicalQualia");
   JSONObject cl=canonicalSnapshot.getJSONObject("canonicalLife");
   String evidence="sha256:"+first.getString("artifact_sha256");
   if(!"PASS".equals(cq.optString("status"))||!"PASS".equals(cl.optString("status"))||
      !cq.optBoolean("automatic_preview")||!cl.optBoolean("automatic_preview")||
      cq.getInt("cycle_id")!=cycle||cl.getInt("cycle_id")!=cycle||
      !first.getString("task_id").equals(cq.optString("task_id"))||
      !first.getString("task_id").equals(cl.optString("task_id"))||
      !evidence.equals(cq.optString("evidence_ref"))||!evidence.equals(cl.optString("evidence_ref"))||
      cq.getInt("persisted_components")!=5||cq.getBoolean("learning_ingested")||
      cl.getInt("reflection_checks")!=1||cl.getBoolean("stable_promotion")||
      !cl.getBoolean("protected_tables_unchanged"))
    throw new IllegalStateException("Canonical observations not verified: "+cq+" / "+cl);
   android.util.Log.i("TriadeNomicCI","F1_CANONICAL_QUALIA_LIFE_PASS identity=verified evidence=verified components=5 reflection=1 promotion=false automatic_preview=true");
   host=new Monitor.MaintenanceHost(service,token,epoch,canonicalReading(activity));
   JSONObject formation=canonicalSnapshot.getJSONObject("canonicalFormation");
   JSONObject origin=formation.getJSONObject("origin");
   if(!"PASS".equals(formation.optString("status"))||!formation.optBoolean("automatic_preview")||
      !"foreground_supervisor".equals(formation.optString("source"))||
      !"candidate".equals(formation.optString("candidate_status"))||formation.getBoolean("reused")||
      formation.getBoolean("activated")||formation.getBoolean("learning_demonstrated")||formation.getBoolean("production")||
      !formation.getBoolean("human_review_required")||formation.getInt("model_calls")!=0||
      formation.getInt("candidate_id")<=0||formation.getDouble("structural_score")<0.8||
      !first.getString("task_id").equals(origin.optString("task_id"))||
      !first.getString("central_run_id").equals(origin.optString("central_run_id"))||
      !first.getString("receipt_id").equals(origin.optString("receipt_id"))||
      !first.getString("artifact_sha256").equals(origin.optString("manifest_sha256"))||
      !origin.optString("qualia_sha256").matches("[0-9a-f]{64}")||
      !formation.optString("candidate_sha256").matches("[0-9a-f]{64}")||
      origin.getInt("cycle_id")!=cycle||origin.getInt("pulse_reflection_checks")!=1)
    throw new IllegalStateException("Automatic formation invalid: "+formation);
   JSONObject archive=canonicalSnapshot.getJSONObject("canonicalFormationBodega");
   if(!"PASS".equals(archive.optString("status"))||!archive.optBoolean("automatic_preview")||
      !"foreground_supervisor".equals(archive.optString("source"))||archive.getBoolean("reused")||
      !archive.getBoolean("ordinary_recall_excluded")||!archive.getBoolean("crystal_reopened")||
      !archive.getBoolean("requires_independent_evaluation")||archive.getBoolean("promotion_allowed")||
      archive.getBoolean("semantic_influence_allowed")||archive.getBoolean("learning_demonstrated")||
      archive.getBoolean("execution_authorized")||archive.getBoolean("production")||archive.has("lesson")||
      !formation.getString("candidate_sha256").equals(archive.optString("candidate_sha256"))||
      !first.getString("task_id").equals(archive.getJSONObject("origin").optString("task_id"))||
      !first.getString("artifact_sha256").equals(archive.getJSONObject("origin").optString("manifest_sha256"))||
      !archive.optString("archive_sha256").matches("[0-9a-f]{64}")||
      archive.optString("packet_id").isEmpty()||archive.optString("storage_id").isEmpty())
    throw new IllegalStateException("Automatic formation Bodega invalid: "+archive);
   com.chaquo.python.PyObject archiveModule=com.chaquo.python.Python.getInstance().getModule("canonical_formation_bodega");
   final String reviewScope="resident_formation_candidate_review_v1";
   com.chaquo.python.PyObject formationModule=com.chaquo.python.Python.getInstance().getModule("canonical_resident_formation");
   host=new Monitor.MaintenanceHost(service,token,epoch,canonicalReading(activity));
   JSONObject same=canonicalStep(module,root,cycle,host);
   if(!"PASS".equals(same.optString("status"))||!same.getBoolean("reused")||
      !first.getString("task_id").equals(same.optString("task_id")))
    throw new IllegalStateException("Automatic mission was not persisted: "+same);
   Monitor.revokeBodega();
   denied=canonicalStep(module,root,cycle,host);
   if(!"BLOCKED".equals(denied.optString("status"))||denied.has("task_id"))
    throw new IllegalStateException("Revoked canonical mission admitted");
   JSONObject deniedFormation=new JSONObject(formationModule.callAttr("form_json",root,first.toString(),host).toString());
   if(!"BLOCKED".equals(deniedFormation.optString("status"))||deniedFormation.has("candidate_id"))
    throw new IllegalStateException("Revoked formation admitted");
   JSONObject deniedArchive=new JSONObject(archiveModule.callAttr("recover_json",root,first.toString(),host,reviewScope).toString());
   if(!"BLOCKED".equals(deniedArchive.optString("status"))||deniedArchive.has("lesson"))
    throw new IllegalStateException("Revoked Bodega review admitted");
   Monitor.authorizeBodega(token);
   if(host.allowed())throw new IllegalStateException("Old epoch restored");
   Monitor.MaintenanceHost renewed=new Monitor.MaintenanceHost(service,token,session.getLong(null),canonicalReading(activity));
   JSONObject repeat=canonicalStep(module,root,cycle,renewed);
   if(!"PASS".equals(repeat.optString("status"))||!repeat.getBoolean("reused")||
      !first.getString("task_id").equals(repeat.optString("task_id"))||
      !first.getString("central_run_id").equals(repeat.optString("central_run_id"))||
      !first.getString("receipt_id").equals(repeat.optString("receipt_id")))
    throw new IllegalStateException("Canonical mission duplicated or lost: "+repeat);
   renewed=new Monitor.MaintenanceHost(service,token,session.getLong(null),canonicalReading(activity));
   JSONObject formationAgain=new JSONObject(formationModule.callAttr("form_json",root,first.toString(),renewed).toString());
   if(!"PASS".equals(formationAgain.optString("status"))||!formationAgain.getBoolean("reused")||
      formationAgain.getInt("candidate_id")!=formation.getInt("candidate_id")||
      !formation.getString("candidate_sha256").equals(formationAgain.optString("candidate_sha256"))||
      !origin.getString("manifest_sha256").equals(formationAgain.getJSONObject("origin").optString("manifest_sha256")))
    throw new IllegalStateException("Formation continuity lost: "+formationAgain);
   renewed=new Monitor.MaintenanceHost(service,token,session.getLong(null),canonicalReading(activity));
   JSONObject deniedScope=new JSONObject(archiveModule.callAttr("recover_json",root,first.toString(),renewed,"ordinary_chat").toString());
   if(!"BLOCKED".equals(deniedScope.optString("status"))||deniedScope.has("lesson"))
    throw new IllegalStateException("Ordinary chat acquired candidate");
   JSONObject restored=new JSONObject(archiveModule.callAttr("recover_json",root,first.toString(),renewed,reviewScope).toString());
   if(!"CANDIDATE_REVIEW".equals(restored.optString("status"))||!restored.getBoolean("reused")||
      restored.optString("lesson").isEmpty()||restored.getBoolean("semantic_influence_allowed")||
      restored.getBoolean("promotion_allowed")||restored.getBoolean("execution_authorized")||
      !archive.getString("packet_id").equals(restored.optString("packet_id"))||
      !archive.getString("storage_id").equals(restored.optString("storage_id"))||
      !archive.getString("archive_sha256").equals(restored.optString("archive_sha256")))
    throw new IllegalStateException("Bodega continuity lost: "+restored.optString("status"));
   android.util.Log.i("TriadeNomicCI","F1_CANONICAL_FORMATION_BODEGA_PASS archive=verified crystal=restored duplicate=denied revoked=denied ordinary_recall=denied promotion=false automatic_preview=true");
   android.util.Log.i("TriadeNomicCI","F1_CANONICAL_FORMATION_PASS origin=verified candidate=persisted duplicate=denied revoked=denied model_calls=0 activated=false automatic_preview=true");
   android.util.Log.i("TriadeNomicCI","F1_CANONICAL_RESIDENT_PASS real_ledger=verified duplicate=denied revoked=denied stale=denied cross_thread=denied automatic_preview=true");
  }finally{Monitor.profileLock.unlock();}
 }
 private static void checkHistoricalFormation(JSONObject initial,int originalCycle,int laterCycle)throws Exception{
  JSONObject snapshot=new JSONObject(Monitor.snapshot);
  JSONObject archive=snapshot.getJSONObject("canonicalFormationBodega");
  JSONObject original=initial.getJSONObject("canonicalFormationBodega");
  JSONObject metabolic=snapshot.getJSONObject("metabolic");
  if(!"PASS".equals(metabolic.optString("status"))||metabolic.getInt("cycle_id")!=laterCycle||
     archive.optInt("recovery_cycle_id")!=laterCycle||
     laterCycle<=originalCycle||!"PASS".equals(archive.optString("status"))||
     !archive.getBoolean("historical_origin")||!archive.getBoolean("automatic_preview")||
     !archive.getBoolean("reused")||archive.has("lesson")||archive.getBoolean("promotion_allowed")||
     archive.getBoolean("learning_demonstrated")||archive.getBoolean("semantic_influence_allowed")||
     archive.getJSONObject("origin").getInt("cycle_id")!=originalCycle||
     !original.getJSONObject("origin").getString("task_id").equals(archive.getJSONObject("origin").optString("task_id"))||
     !original.getString("archive_sha256").equals(archive.optString("archive_sha256"))||
     !original.getString("candidate_sha256").equals(archive.optString("candidate_sha256"))||
     !original.getString("storage_id").equals(archive.optString("storage_id"))||
     !original.getString("packet_id").equals(archive.optString("packet_id")))
   throw new IllegalStateException("Historical formation continuity not verified: status="+archive.optString("status")+
    " reason="+archive.optString("reason")+" original="+originalCycle+" later="+laterCycle+
    " recovery="+archive.optInt("recovery_cycle_id")+" governor="+snapshot.optJSONObject("governor"));
  android.util.Log.i("TriadeNomicCI","F1_CANONICAL_HISTORICAL_BODEGA_PASS later_cycle=verified original_identity=preserved archive=unchanged lesson_excluded=true promotion=false");
 }
 private static void checkBodega(Instrumentation test,Activity activity)throws Exception{
  String root=new java.io.File(activity.getFilesDir(),"local-profiles-v1").getAbsolutePath();
  com.chaquo.python.PyObject profiles=com.chaquo.python.Python.getInstance().getModule("local_profiles");
  JSONObject account=new JSONObject().put("username","resident-ci-"+java.util.UUID.randomUUID().toString().substring(0,16)).put("password","synthetic-test-only");
  String token=new JSONObject(profiles.callAttr("dispatch",root,"","localRegister",account.toString()).toString()).getString("token");
  String cid=new JSONObject(profiles.callAttr("dispatch",root,token,"localNew","{}").toString()).getString("id");
  String id="resident-ci-"+java.util.UUID.randomUUID();
  com.chaquo.python.PyObject con=profiles.callAttr("_connect",root);
  try{
   con.callAttr("execute","INSERT INTO turns(id,conversation,question,status) VALUES (?,?,?,'completed')",new String[]{id,cid,"Batería y recursos de prueba"});
   con.callAttr("commit");
  }finally{con.callAttr("close");}
  try{
   Monitor.authorizeBodega(token);
   checkWorkerPublication(activity,token);
   test.runOnMainSync(()->{ResidentOverlay.setRequested(activity,true);activity.moveTaskToBack(true);});
   long deadline=SystemClock.elapsedRealtime()+120000;
   boolean indexed=false;
   while(SystemClock.elapsedRealtime()<deadline){
    JSONObject evidence=new JSONObject(Monitor.snapshot).optJSONObject("bodega");
    if(!ResidentOverlay.appVisible&&evidence!=null&&"PASS".equals(evidence.optString("status"))
      &&"authenticated_resident_idle".equals(evidence.optString("scope"))
      &&"foreground_supervisor".equals(evidence.optString("source"))&&evidence.optInt("indexed")==1){
     indexed=true;break;
    }
    SystemClock.sleep(250);
   }
   if(!indexed)throw new IllegalStateException("Resident Bodega did not produce verified minimized evidence: "+new JSONObject(Monitor.snapshot).optJSONObject("bodega"));
   con=profiles.callAttr("_connect",root);
   try{
    int count=con.callAttr("execute","SELECT count(*) FROM semantic_turns WHERE turn=?",new String[]{id}).callAttr("fetchone").callAttr("__getitem__",0).toInt();
    if(count!=1)throw new IllegalStateException("Resident Bodega vector was not persisted");
   }finally{con.callAttr("close");}
   Monitor.revokeBodega();
   profiles.callAttr("dispatch",root,token,"localLogout","{}");
   token="";
   deadline=SystemClock.elapsedRealtime()+75000;
   boolean paused=false;
   while(SystemClock.elapsedRealtime()<deadline){
    JSONObject evidence=new JSONObject(Monitor.snapshot).optJSONObject("bodega");
    if(evidence!=null&&"PAUSED".equals(evidence.optString("status"))){paused=true;break;}
    SystemClock.sleep(250);
   }
   if(!paused)throw new IllegalStateException("Resident Bodega did not pause after revocation");
  }finally{
   Monitor.revokeBodega();
   if(!token.isEmpty())profiles.callAttr("dispatch",root,token,"localLogout","{}");
  }
 }
 public static void check(Instrumentation test,Activity activity)throws Exception{
  if(!Monitor.cyclePolicy(true,false)||!Monitor.cyclePolicy(false,true)||!Monitor.cyclePolicy(true,true)||Monitor.cyclePolicy(false,false))throw new AssertionError("Cycle visibility/residency policy");
  // Wait for the existing asynchronous restore to finish before the CI fixture.
  // Reflection is confined to androidTest, not exposed to the app or WebView.
  Field busy=MainActivity.class.getDeclaredField("localBusy");
  busy.setAccessible(true);
  long end=SystemClock.elapsedRealtime()+15000;
  while(busy.getBoolean(activity)&&SystemClock.elapsedRealtime()<end)SystemClock.sleep(100);
  if(busy.getBoolean(activity))throw new IllegalStateException("Identity restore did not settle");
  Context context=activity.getApplicationContext();
  stop(test,activity);
  try{
   // Persisted preference alone (as after process death) is not authorization.
   context.getSharedPreferences("local_supervisor",0).edit().putBoolean("enabled",true).commit();
   test.runOnMainSync(()->activity.startForegroundService(new Intent(activity,Monitor.class)));
   await("PAUSED",0,15000);
   stop(test,activity);
   test.runOnMainSync(()->{
    Monitor.setRequested(activity,true);
    activity.startForegroundService(new Intent(activity,Monitor.class));
   });
   int first=await("PASS",0,30000).getInt("cycle_id");
   JSONObject firstSnapshot=new JSONObject(Monitor.snapshot);
   if(!"PAUSED".equals(firstSnapshot.getJSONObject("bodega").optString("status")))
    throw new IllegalStateException("Resident Bodega ran without profile token");
   JSONObject unauthenticatedMission=firstSnapshot.getJSONObject("mission");
   if("PASS".equals(firstSnapshot.optJSONObject("canonicalMaintenance")==null?"":firstSnapshot.getJSONObject("canonicalMaintenance").optString("status")))
    throw new IllegalStateException("Canonical preview escaped profile authority");
   if("PASS".equals(unauthenticatedMission.optString("status"))||
      unauthenticatedMission.has("task_id")||
      "PASS".equals(firstSnapshot.getJSONObject("qualia").optString("status"))||
      "PASS".equals(firstSnapshot.getJSONObject("life").optString("status")))
    throw new IllegalStateException("Resident mission escaped profile authority");
   String profileRoot=new java.io.File(activity.getFilesDir(),"local-profiles-v1").getAbsolutePath();
   com.chaquo.python.PyObject profiles=com.chaquo.python.Python.getInstance().getModule("local_profiles");
   JSONObject account=new JSONObject().put("username","mission-ci-"+java.util.UUID.randomUUID().toString().substring(0,16)).put("password","synthetic-test-only");
   String missionToken=new JSONObject(profiles.callAttr("dispatch",profileRoot,"","localRegister",account.toString()).toString()).getString("token");
   int second;
   try{
   Monitor.authorizeBodega(missionToken);
   int authenticatedCycle=await("PASS",first,105000).getInt("cycle_id");
   JSONObject authenticatedSnapshot=new JSONObject(Monitor.snapshot);
   JSONObject decision=authenticatedSnapshot.getJSONObject("governor");
   JSONObject mission=authenticatedSnapshot.getJSONObject("mission");
   if("PASS".equals(decision.optString("status"))){
    if(!"PASS".equals(mission.optString("status"))||mission.optInt("cycle_id")!=authenticatedCycle||
       !mission.optString("artifact_sha256").matches("[0-9a-f]{64}")||
       !"metabolic_ledger_verification".equals(mission.optString("scope")))
     throw new IllegalStateException("Resident maintenance did not produce verified evidence: "+mission);
   }else if(!"BLOCKED".equals(mission.optString("status"))||mission.has("task_id"))
    throw new IllegalStateException("Maintenance ran without governor admission");
   JSONObject qualia=authenticatedSnapshot.getJSONObject("qualia");
   if("PASS".equals(mission.optString("status"))){
    if(!"PASS".equals(qualia.optString("status"))||qualia.optInt("persisted_components")!=5||
       !mission.optString("task_id").equals(qualia.optString("task_id"))||
       !("sha256:"+mission.getString("artifact_sha256")).equals(qualia.optString("evidence_ref"))||
       qualia.getBoolean("learning_ingested")||qualia.getBoolean("full_life_pulse"))
     throw new IllegalStateException("Resident Qualia not verified: "+qualia);
   }else if("PASS".equals(qualia.optString("status")))throw new IllegalStateException("Qualia accepted unverified mission");
   JSONObject life=authenticatedSnapshot.getJSONObject("life");
   if("PASS".equals(qualia.optString("status"))){
    if(!"PASS".equals(life.optString("status"))||
       !qualia.optString("task_id").equals(life.optString("task_id"))||
       !qualia.optString("evidence_ref").equals(life.optString("evidence_ref"))||
       life.getInt("reflection_checks")!=1||life.getInt("observed_conversation_runs")!=0||
       !life.getBoolean("protected_tables_unchanged")||life.getBoolean("continuous_runner"))
     throw new IllegalStateException("Resident LifePulse not verified: "+life);
   }else if("PASS".equals(life.optString("status")))throw new IllegalStateException("LifePulse accepted unverified Qualia");
   android.util.Log.i("TriadeNomicCI","RESIDENT_LIFE_OBSERVATION "+life.toString());
   android.util.Log.i("TriadeNomicCI","RESIDENT_QUALIA_OBSERVATION "+qualia.toString());
   android.util.Log.i("TriadeNomicCI","GOVERNED_RESIDENT_MISSION "+mission.toString());
   // F1_CANONICAL_RESIDENT_CI_HOOK
   second=await("PASS",authenticatedCycle,105000).getInt("cycle_id");
   // F1_HISTORICAL_BODEGA_CI_HOOK
   JSONObject nativeDecision=new JSONObject(Monitor.snapshot).getJSONObject("governor");
   if(!"android_native_sensors".equals(nativeDecision.optString("source"))||
      !"bounded_maintenance_only".equals(nativeDecision.optString("scope"))||
      !("PASS".equals(nativeDecision.optString("status"))||"BLOCKED".equals(nativeDecision.optString("status")))||
      nativeDecision.getBoolean("model_generation_allowed"))
    throw new IllegalStateException("Native governor decision missing");
   android.util.Log.i("TriadeNomicCI","NATIVE_GOVERNOR_DECISION "+nativeDecision.toString());
   }finally{
    Monitor.revokeBodega();
    profiles.callAttr("dispatch",profileRoot,missionToken,"localLogout","{}");
   }
   stop(test,activity);
   if(Monitor.requested(context))throw new IllegalStateException("Stop did not revoke request");
   test.runOnMainSync(()->{
    Monitor.setRequested(activity,true);
    activity.startForegroundService(new Intent(activity,Monitor.class));
   });
   int third=await("PASS",second,30000).getInt("cycle_id");
   if(third<=second)throw new IllegalStateException("Persistent cycle lost");
   checkBodega(test,activity);
  }finally{ResidentOverlay.setRequested(activity,false);stop(test,activity);}
  if(Monitor.running||Monitor.requested(context))throw new IllegalStateException("Supervisor retained authorization");
 }
}
