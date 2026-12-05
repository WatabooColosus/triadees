package co.wataboo.triade;

import android.app.Activity;
import android.app.Instrumentation;
import android.content.Context;
import android.content.Intent;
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
 public static void check(Instrumentation test,Activity activity)throws Exception{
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
   JSONObject decision=firstSnapshot.getJSONObject("governor");
   JSONObject mission=firstSnapshot.getJSONObject("mission");
   if("PASS".equals(decision.optString("status"))){
    if(!"PASS".equals(mission.optString("status"))||mission.optInt("cycle_id")!=first||
       !mission.optString("artifact_sha256").matches("[0-9a-f]{64}")||
       !"metabolic_ledger_verification".equals(mission.optString("scope")))
     throw new IllegalStateException("Resident maintenance did not produce verified evidence: "+mission);
   }else if(!"BLOCKED".equals(mission.optString("status"))||mission.has("task_id"))
    throw new IllegalStateException("Maintenance ran without governor admission");
   JSONObject qualia=firstSnapshot.getJSONObject("qualia");
   if("PASS".equals(mission.optString("status"))){
    if(!"PASS".equals(qualia.optString("status"))||qualia.optInt("persisted_components")!=5||
       !mission.optString("task_id").equals(qualia.optString("task_id"))||
       !("sha256:"+mission.getString("artifact_sha256")).equals(qualia.optString("evidence_ref"))||
       qualia.getBoolean("learning_ingested")||qualia.getBoolean("full_life_pulse"))
     throw new IllegalStateException("Resident Qualia not verified: "+qualia);
   }else if("PASS".equals(qualia.optString("status")))throw new IllegalStateException("Qualia accepted unverified mission");
   JSONObject life=firstSnapshot.getJSONObject("life");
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
   int second=await("PASS",first,105000).getInt("cycle_id");
   JSONObject nativeDecision=new JSONObject(Monitor.snapshot).getJSONObject("governor");
   if(!"android_native_sensors".equals(nativeDecision.optString("source"))||
      !"bounded_maintenance_only".equals(nativeDecision.optString("scope"))||
      !("PASS".equals(nativeDecision.optString("status"))||"BLOCKED".equals(nativeDecision.optString("status")))||
      nativeDecision.getBoolean("model_generation_allowed"))
    throw new IllegalStateException("Native governor decision missing");
   android.util.Log.i("TriadeNomicCI","NATIVE_GOVERNOR_DECISION "+nativeDecision.toString());
   stop(test,activity);
   if(Monitor.requested(context))throw new IllegalStateException("Stop did not revoke request");
   test.runOnMainSync(()->{
    Monitor.setRequested(activity,true);
    activity.startForegroundService(new Intent(activity,Monitor.class));
   });
   int third=await("PASS",second,30000).getInt("cycle_id");
   if(third<=second)throw new IllegalStateException("Persistent cycle lost");
  }finally{stop(test,activity);}
  if(Monitor.running||Monitor.requested(context))throw new IllegalStateException("Supervisor retained authorization");
 }
}
