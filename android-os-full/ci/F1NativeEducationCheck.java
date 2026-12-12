package co.wataboo.triade;

import android.app.ActivityManager;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.os.BatteryManager;
import android.os.PowerManager;
import android.os.SystemClock;
import co.wataboo.triade.standalone.ProviderTransport;
import com.chaquo.python.Python;
import java.io.File;
import java.util.concurrent.TimeUnit;
import org.json.JSONObject;

/** Synthetic CI session only. No production entry point or personal data. */
public final class F1NativeEducationCheck {
 private F1NativeEducationCheck(){}
 public static final class Host {
  private final Context context;
  private final ProviderTransport transport;
  private final ResidentEducationAuthority authority;
  Host(Context context,ResidentEducationAuthority authority){
   this.context=context.getApplicationContext();
   this.transport=new ProviderTransport(this.context);
   this.authority=authority;
  }
  public boolean allowed(){return Monitor.profileLock.isHeldByCurrentThread()&&authority.allowed();}
  public boolean foregroundPending(){return Monitor.interactiveWorkPending();}
  public int getCalls(){return transport.getCalls();}
  public long elapsedMillis(){return SystemClock.elapsedRealtime();}
  public boolean modelPresent()throws Exception{
   if(!allowed()||foregroundPending())return false;
   File model=new File(context.getFilesDir(),"models/qwen.gguf");
   if(model.isFile()&&model.length()==491400032L)return true;
   try(java.io.InputStream in=context.getAssets().open("qwen.gguf")){return in.read()!=-1;}
  }
  public String readResources()throws Exception{
   if(!allowed()||foregroundPending())throw new SecurityException("education authority");
   long sampled=SystemClock.elapsedRealtime();
   ActivityManager.MemoryInfo m=new ActivityManager.MemoryInfo();
   context.getSystemService(ActivityManager.class).getMemoryInfo(m);
   PowerManager p=context.getSystemService(PowerManager.class);
   Intent b=context.registerReceiver(null,new IntentFilter(Intent.ACTION_BATTERY_CHANGED));
   if(b==null)throw new IllegalStateException("battery telemetry unavailable");
   int level=b.getIntExtra(BatteryManager.EXTRA_LEVEL,-1);
   int scale=b.getIntExtra(BatteryManager.EXTRA_SCALE,-1);
   int plugged=b.getIntExtra(BatteryManager.EXTRA_PLUGGED,-1);
   if(level<0||scale<=0||level>scale||plugged<0)throw new IllegalStateException("invalid battery");
   return new JSONObject().put("ramMiB",m.availMem/1048576L)
    .put("diskGiB",context.getFilesDir().getUsableSpace()/1073741824.0)
    .put("thermal",p.getCurrentThermalStatus()).put("batteryPercent",100.0*level/scale)
    .put("charging",plugged>0).put("cpuCount",Runtime.getRuntime().availableProcessors())
    .put("lowMemory",m.lowMemory).put("powerSave",p.isPowerSaveMode())
    .put("ageMillis",SystemClock.elapsedRealtime()-sampled).toString();
  }
  public String generate(String system,String prompt,int limit)throws Exception{
   if(limit!=8||!allowed()||foregroundPending()||!modelPresent()||getCalls()!=0)
    throw new SecurityException("native education scope");
   JSONObject r=new JSONObject(readResources());
   if(r.getLong("ramMiB")<2048||r.getDouble("diskGiB")<2||r.getInt("thermal")!=0||
      r.getBoolean("lowMemory")||r.getBoolean("powerSave")||
      (!r.getBoolean("charging")&&r.getDouble("batteryPercent")<50)||
      !authority.claimGeneration())throw new SecurityException("education resources");
   String raw=transport.generate(system,prompt,limit);
   if(!allowed()||foregroundPending()||getCalls()!=1)throw new SecurityException("education result revoked");
   return raw;
  }
 }
 public static void checkCohort(Context context)throws Exception{checkCohort(context,0);}
 public static void checkRemediation(Context context)throws Exception{checkCohort(context,1);}
 public static void checkRecall(Context context)throws Exception{checkCohort(context,2);}
 public static void checkResidentCorpus(Context context)throws Exception{checkCohort(context,3);}
 private static void checkCohort(Context context,int mode)throws Exception{
  String prefix=mode==3?"F1_RESIDENT_CORPUS":mode==2?"F1_RECALL":mode==1?"F1_REMEDIATION":"F1_COHORT";
  int expected=mode==3?24:mode==2?16:mode==1?18:10;
  com.chaquo.python.PyObject session=Python.getInstance()
   .getModule(mode==3?"f1_native_resident_corpus":mode==2?"f1_native_recall_session":mode==1?"f1_native_remediation_session":"f1_native_cohort_session")
   .callAttr(mode==3?"ResidentCorpusSession":mode==2?"RecallSession":mode==1?"RemediationSession":"CohortSession",context.getCacheDir().getAbsolutePath(),SystemClock.elapsedRealtime());
  try{
   JSONObject manifest=new JSONObject(session.callAttr("manifest_json").toString());
   int total=manifest.getJSONArray("steps").length();
   if(total!=expected)throw new IllegalStateException("unexpected cohort size");
   android.util.Log.i("TriadeNomicCI",prefix+"_MANIFEST "+manifest.getString("contract_sha256"));
   if(mode==2)android.util.Log.i("TriadeNomicCI","F1_RECALL_PROVENANCE "+session.callAttr("provenance_json").toString());
   for(int i=0;i<total;i++){
    long deadline=SystemClock.elapsedRealtime()+180000L;
    while(true){
     if(!Monitor.profileLock.tryLock(15,TimeUnit.SECONDS))throw new IllegalStateException("profile busy");
     JSONObject outcome;
     int calls;
     try(ResidentEducationAuthority authority=new ResidentEducationAuthority(
       ()->Monitor.profileLock.isHeldByCurrentThread(),SystemClock::elapsedRealtime)){
      Host host=new Host(context,authority);
      outcome=new JSONObject(session.callAttr("step_json",host,i).toString());
      calls=host.getCalls();
     }finally{Monitor.profileLock.unlock();}
     if("MEASURED".equals(outcome.optString("status"))&&calls==1){
      android.util.Log.i("TriadeNomicCI",prefix+"_RECORD "+outcome.getJSONObject("record"));
      break;
     }
     if(calls!=0||!"shared_recovery".equals(outcome.optString("reason"))||
        SystemClock.elapsedRealtime()>=deadline)
      throw new IllegalStateException("cohort step blocked "+i+": "+outcome);
     Thread.sleep(5000);
    }
   }
   android.util.Log.i("TriadeNomicCI",prefix+"_COMPLETE cases="+expected+" production=false");
  }finally{session.callAttr("close");}
 }
 public static void check(Context context)throws Exception{
  if(!Monitor.profileLock.tryLock(15,TimeUnit.SECONDS))throw new IllegalStateException("profile busy");
  try(ResidentEducationAuthority authority=new ResidentEducationAuthority(
      ()->Monitor.profileLock.isHeldByCurrentThread(),SystemClock::elapsedRealtime)){
   Host host=new Host(context,authority);
   JSONObject report=new JSONObject(Python.getInstance().getModule("f1_native_education_probe")
    .callAttr("probe",context.getCacheDir().getAbsolutePath(),host).toString());
   if(!"MEASURED".equals(report.optString("status"))||host.getCalls()!=1||
      report.getInt("transport_calls")!=1||report.getBoolean("production")||
      report.getBoolean("learning_demonstrated")||report.getBoolean("promotion_allowed"))
    throw new IllegalStateException("F1 education measurement not verified: "+report);
   android.util.Log.i("TriadeNomicCI","F1_NATIVE_EDUCATION_REPORT "+report);
   android.util.Log.i("TriadeNomicCI","F1_NATIVE_EDUCATION_MEASURED calls=1 production=false");
  }finally{Monitor.profileLock.unlock();}
 }
}
