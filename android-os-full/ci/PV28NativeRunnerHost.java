package co.wataboo.triade;

import android.app.ActivityManager;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.os.BatteryManager;
import android.os.Build;
import android.os.PowerManager;
import android.os.SystemClock;
import co.wataboo.triade.standalone.ProviderTransport;
import co.wataboo.triade.standalone.ResidentModelScope;
import com.chaquo.python.Python;
import java.io.File;
import java.nio.file.Files;
import org.json.JSONObject;

/** Test APK only: explicit instrumentation permit, never authenticated service authority. */
public final class PV28NativeRunnerHost {
 private final Context context;
 private final Thread owner;
 private final ProviderTransport transport;
 private boolean permit=true;
 private boolean education=false;
 private int completed;
 private final org.json.JSONArray measuredCalls=new org.json.JSONArray();
 private PV28NativeRunnerHost(Context c){
  context=c.getApplicationContext();owner=Thread.currentThread();
  transport=new ProviderTransport(context);
 }
 public boolean allowed(){
  return permit&&Thread.currentThread()==owner&&!owner.isInterrupted()
   &&Monitor.profileLock.isHeldByCurrentThread();
 }
 public boolean foregroundPending(){return Monitor.profileLock.hasQueuedThreads();}
 public boolean modelPresent(){
  File f=new File(context.getFilesDir(),"models/qwen.gguf");
  return !Files.isSymbolicLink(f.toPath())&&f.isFile()&&f.length()==491400032L;
 }
 public int getCalls(){return transport.getCalls();}
 public long elapsedMillis(){return SystemClock.elapsedRealtime();}
 public String restLedgerPath()throws Exception{
  // Android may expose its own private files through /data/user/0 aliases.
  // Canonicalize the trusted Context directory, never a caller-supplied path.
  return ResidentChatRoute.metabolicLedgerPath(context.getFilesDir());
 }
 public String readResources() throws Exception {
  long start=SystemClock.elapsedRealtime();
  ActivityManager.MemoryInfo mem=new ActivityManager.MemoryInfo();
  context.getSystemService(ActivityManager.class).getMemoryInfo(mem);
  PowerManager pm=context.getSystemService(PowerManager.class);
  Intent battery=context.registerReceiver(null,new IntentFilter(Intent.ACTION_BATTERY_CHANGED));
  if(battery==null)throw new IllegalStateException("battery unavailable");
  int level=battery.getIntExtra(BatteryManager.EXTRA_LEVEL,-1);
  int scale=battery.getIntExtra(BatteryManager.EXTRA_SCALE,-1);
  int plugged=battery.getIntExtra(BatteryManager.EXTRA_PLUGGED,-1);
  if(level<0||scale<=0||plugged<0)throw new IllegalStateException("battery unavailable");
  return new JSONObject().put("ramMiB",mem.availMem/1048576.0)
   .put("diskGiB",context.getFilesDir().getUsableSpace()/1073741824.0)
   .put("thermal",Build.VERSION.SDK_INT>=29?pm.getCurrentThermalStatus():-1)
   .put("batteryPercent",100.0*level/scale).put("charging",plugged!=0)
   .put("cpuCount",Runtime.getRuntime().availableProcessors())
   .put("lowMemory",mem.lowMemory).put("powerSave",pm.isPowerSaveMode())
   .put("ageMillis",SystemClock.elapsedRealtime()-start).toString();
 }
 private boolean resourcesAllowed()throws Exception{
  JSONObject r=new JSONObject(readResources());
  return r.getLong("ageMillis")<=5000&&r.getDouble("ramMiB")>=3072
   &&r.getDouble("diskGiB")>=2&&r.getInt("thermal")==0
   &&!r.getBoolean("lowMemory")&&!r.getBoolean("powerSave")
   &&(r.getBoolean("charging")||r.getDouble("batteryPercent")>=(education?50:25));
 }
 public String generate(String system,String prompt,int limit)throws Exception{
  if(!allowed()||foregroundPending()||!modelPresent()||!resourcesAllowed()
    ||completed>=(education?1:2)||limit!=(education?8:(completed==0?32:64)))
   throw new IllegalStateException("native Runner admission denied");
  JSONObject before=PV29Telemetry.sample(context);
  String raw=transport.generate(system,prompt,limit);
  JSONObject after=PV29Telemetry.sample(context);
  JSONObject nativeResult=new JSONObject(raw);
  JSONObject measured=new JSONObject().put("role",education?"educator":(completed==0?"hypothalamus":"central"))
   .put("before",before).put("after",after).put("interval",PV29Telemetry.interval(before,after));
  for(String field:new String[]{"status","model_sha256","generated_tokens","prompt_tokens",
    "elapsed_ms","asset_prepare_ms","model_load_ms","context_setup_ms","first_token_ms","generation_ms",
    "decode_tokens_per_second","cpu_threads","gpu_layers","context"}){
   if(nativeResult.has(field))measured.put(field,nativeResult.get(field));
  }
  // The fixed educational prompts are synthetic, never user conversations.
  if(education&&"PASS".equals(nativeResult.optString("status"))){
   String answer=nativeResult.getString("response");
   if(answer.getBytes(java.nio.charset.StandardCharsets.UTF_8).length>4096)
    throw new IllegalStateException("education answer exceeds budget");
   measured.put("synthetic_answer",answer);
  }
  measuredCalls.put(measured);
  if(!allowed()||foregroundPending()||!resourcesAllowed())
   throw new IllegalStateException("native Runner admission changed");
  completed++;
  return raw;
 }
 static void verifyEducationAuthority(Context context)throws Exception{
  if(!Monitor.tryResidentProfileTurn())throw new IllegalStateException("profile busy");
  PV28NativeRunnerHost host=new PV28NativeRunnerHost(context);
  host.education=true;
  try{
   com.chaquo.python.PyObject module=Python.getInstance().getModule("pv31_native_education");
   host.permit=false;
   JSONObject denied=new JSONObject(module.callAttr("probe",host).toString());
   if(!"authority".equals(denied.optString("reason"))||host.getCalls()!=0)
    throw new AssertionError("education revoked authority reached transport");
   host.permit=true;
   if(host.modelPresent())throw new AssertionError("model-free education test contaminated");
   JSONObject missing=new JSONObject(module.callAttr("probe",host).toString());
   if(!"model_missing".equals(missing.optString("reason"))||host.getCalls()!=0||
      missing.getBoolean("production")||missing.getBoolean("native_execution_attested"))
    throw new AssertionError("education missing model admission");
  }finally{
   host.permit=false;
   Monitor.profileLock.unlock();
  }
 }
 static JSONObject measureEducation(Context context)throws Exception{
  if(!Monitor.tryResidentProfileTurn())throw new IllegalStateException("profile busy");
  PV28NativeRunnerHost host=new PV28NativeRunnerHost(context);
  host.education=true;
  try{
   if(!host.modelPresent())throw new AssertionError("verified model required");
   JSONObject result;
   try(ResidentModelScope scope=ResidentModelScope.open()){
    result=new JSONObject(Python.getInstance().getModule("pv31_native_education")
      .callAttr("probe",host).toString());
    if(!"MEASURED".equals(result.optString("status"))||host.completed!=1||
       host.getCalls()!=1||result.optInt("transport_calls")!=1||
       host.measuredCalls.length()!=1||result.getBoolean("production")||
       result.getBoolean("learning_admitted")||result.getBoolean("promotion_allowed"))
     throw new AssertionError("education not measured: "+result.toString());
    JSONObject report=result.getJSONObject("report");
    JSONObject call=host.measuredCalls.getJSONObject(0);
    if(!"echo-1".equals(report.getString("case_id"))||
       !"baseline".equals(report.getString("phase"))||
       !report.getBoolean("generation_ok")||report.getBoolean("weights_updated")||
       !"PASS".equals(call.getString("status"))||
       !"74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db".equals(call.getString("model_sha256"))||
       call.getInt("generated_tokens")<1||call.getInt("generated_tokens")>8||
       !"REST".equals(result.getJSONObject("recovery").getString("status")))
     throw new AssertionError("invalid native education evidence");
    int[] state=ResidentModelScope.snapshot();
    if(state[0]!=1||state[1]!=1||state[2]!=1||state[3]!=0)
     throw new AssertionError("unexpected model residency");
    result.put("resident_loads",state[2]).put("resident_reuses",state[3]);
   }
   int[] released=ResidentModelScope.snapshot();
   if(released[0]!=0||released[1]!=0)throw new AssertionError("education scope leaked");
   return result.put("native_transport_completed",true)
    .put("physical_device_verified",false).put("scope_released",true)
    .put("native_call",host.measuredCalls.getJSONObject(0));
  }finally{
   host.permit=false;
   Monitor.profileLock.unlock();
  }
 }
 static JSONObject measureCurriculum(Context context)throws Exception{
  File root=Files.createTempDirectory(context.getCacheDir().getCanonicalFile().toPath(),"pv31-cohort-").toFile();
  com.chaquo.python.PyObject turn=Python.getInstance().getModule("pv33_resident_education_turn")
   .callAttr("ResidentEducationTurn",root.getCanonicalPath());
  org.json.JSONArray calls=new org.json.JSONArray();
  long deadline=SystemClock.elapsedRealtime()+1500000L;
  for(int turns=0;turns<360&&SystemClock.elapsedRealtime()<deadline;turns++){
   if(Thread.currentThread().isInterrupted())throw new InterruptedException("curriculum interrupted");
   if(!Monitor.tryResidentProfileTurn())throw new IllegalStateException("profile busy");
   PV28NativeRunnerHost host=new PV28NativeRunnerHost(context);
   host.education=true;
   JSONObject result;
   try{
    if(!host.modelPresent())throw new AssertionError("verified model required");
    try(ResidentModelScope scope=ResidentModelScope.open()){
     JSONObject envelope=new JSONObject(turn.callAttr("worker_turn_json",host).toString());
     String status=envelope.getString("status");
     if(!"pv33_experimental_resident_education_turn".equals(envelope.getString("scope"))||
        envelope.getBoolean("production")||envelope.getBoolean("full_worker_loop")||
        envelope.getBoolean("learning_admitted")||envelope.getBoolean("promotion_allowed")||
        envelope.getBoolean("native_execution_attested")||
        envelope.getInt("model_calls")!=host.getCalls())
      throw new AssertionError("resident curriculum envelope");
     result=envelope.optJSONObject("curriculum");
     if(result==null)throw new AssertionError("resident curriculum admission: "+envelope.toString());
     if(!status.equals(result.getString("status")))throw new AssertionError("resident status mismatch");
     int[] state=ResidentModelScope.snapshot();
     if(result.getBoolean("production")||result.getBoolean("learning_admitted")||
        result.getBoolean("promotion_allowed")||result.getBoolean("native_execution_attested"))
      throw new AssertionError("curriculum scope");
     if("MEASURED".equals(status)){
      if(host.completed!=1||host.getCalls()!=1||host.measuredCalls.length()!=1||
         result.getInt("completed")!=calls.length()+1||state[1]!=1||state[2]!=1||state[3]!=0)
       throw new AssertionError("curriculum measurement mismatch");
      JSONObject call=host.measuredCalls.getJSONObject(0);
      if(!"PASS".equals(call.getString("status"))||
         !"74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db".equals(call.getString("model_sha256")))
       throw new AssertionError("curriculum native model identity");
      calls.put(new JSONObject().put("index",calls.length()).put("receipt_sha256",result.getString("receipt_sha256")).put("native_call",call));
      android.util.Log.i("TriadeRuntime","PV31_CURRICULUM_STEP "+result.getInt("completed")+" "+result.getString("receipt_sha256"));
     }else if("COMPLETE".equals(status)||"DEFERRED".equals(status)){
      if(host.getCalls()!=0||state[1]!=0||state[2]!=0||state[3]!=0)
       throw new AssertionError("non-measurement loaded model");
      if("DEFERRED".equals(status)&&!"shared_metabolic_recovery".equals(result.optString("reason")))
       throw new AssertionError("curriculum admission: "+result.toString());
     }else throw new AssertionError("curriculum failed: "+result.toString());
    }
    int[] released=ResidentModelScope.snapshot();
    if(released[0]!=0||released[1]!=0)throw new AssertionError("curriculum scope leaked");
   }finally{
    host.permit=false;
    Monitor.profileLock.unlock();
   }
   if("COMPLETE".equals(result.getString("status"))){
    if(calls.length()!=24||result.getInt("completed")!=24||result.getJSONArray("receipts").length()!=24)
     throw new AssertionError("incomplete curriculum");
    File database=new File(root,"native-curriculum.sqlite3");
    for(String suffix:new String[]{"-wal","-journal"}){
     File sidecar=new File(root,database.getName()+suffix);
     if(sidecar.exists()&&sidecar.length()!=0)throw new AssertionError("uncheckpointed curriculum");
    }
    if(!database.isFile()||database.length()>4194304L)
     throw new AssertionError("curriculum export budget");
    Files.copy(database.toPath(),new File(context.getCacheDir(),"pv35-exported-curriculum.sqlite3").toPath(),
     java.nio.file.StandardCopyOption.REPLACE_EXISTING);
    android.util.Log.i("TriadeRuntime","PV33_NATIVE_TURN_PASS phases=24 calls=24 production=false");
    return result.put("native_calls",calls).put("physical_device_verified",false).put("scope_released",true);
   }
   Thread.sleep(5000);
  }
  throw new AssertionError("bounded curriculum deadline exceeded, measurements="+calls.length());
 }
 static JSONObject measureTransfer(Context context)throws Exception{
  com.chaquo.python.PyObject module=Python.getInstance().getModule("pv31_native_transfer");
  org.json.JSONArray records=new org.json.JSONArray();
  long deadline=SystemClock.elapsedRealtime()+900000L;
  for(int turns=0;turns<200&&SystemClock.elapsedRealtime()<deadline;turns++){
   if(Thread.currentThread().isInterrupted())throw new InterruptedException("transfer interrupted");
   if(!Monitor.tryResidentProfileTurn())throw new IllegalStateException("profile busy");
   PV28NativeRunnerHost host=new PV28NativeRunnerHost(context);
   host.education=true;
   try{
    if(!host.modelPresent())throw new AssertionError("verified model required");
    try(ResidentModelScope scope=ResidentModelScope.open()){
     JSONObject result=new JSONObject(module.callAttr("step_json",host,records.length()).toString());
     String status=result.getString("status");
     int[] state=ResidentModelScope.snapshot();
     if(result.getBoolean("production")||result.getBoolean("learning_admitted")||
        result.getBoolean("promotion_allowed")||result.getBoolean("native_execution_attested"))
      throw new AssertionError("transfer scope");
     if("MEASURED".equals(status)){
      if(host.completed!=1||host.getCalls()!=1||host.measuredCalls.length()!=1||
         result.getInt("transfer_index")!=records.length()||state[1]!=1||state[2]!=1||state[3]!=0)
       throw new AssertionError("transfer measurement mismatch");
      JSONObject call=host.measuredCalls.getJSONObject(0);
      if(!"PASS".equals(call.getString("status"))||
         !"74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db".equals(call.getString("model_sha256")))
       throw new AssertionError("transfer native model identity");
      records.put(new JSONObject().put("receipt",result).put("native_call",call));
      android.util.Log.i("TriadeRuntime","PV31_TRANSFER_STEP "+records.length());
     }else if("DEFERRED".equals(status)){
      if(host.getCalls()!=0||state[1]!=0||state[2]!=0||state[3]!=0||
         !"shared_metabolic_recovery".equals(result.optString("reason")))
       throw new AssertionError("transfer admission: "+result.toString());
     }else throw new AssertionError("transfer failed: "+result.toString());
    }
    int[] released=ResidentModelScope.snapshot();
    if(released[0]!=0||released[1]!=0)throw new AssertionError("transfer scope leaked");
   }finally{
    host.permit=false;
    Monitor.profileLock.unlock();
   }
   if(records.length()==12)return new JSONObject().put("scope","pv31_native_transfer_instrumentation")
    .put("records",records).put("completed",12).put("scope_released",true)
    .put("physical_device_verified",false).put("production",false).put("learning_admitted",false);
   Thread.sleep(5000);
  }
  throw new AssertionError("bounded transfer deadline exceeded, measurements="+records.length());
 }
 static JSONObject run(Context context,boolean expectMissing)throws Exception{
  if(!Monitor.tryResidentProfileTurn())throw new IllegalStateException("profile busy");
  PV28NativeRunnerHost host=new PV28NativeRunnerHost(context);
  File root=null;
  try{
   JSONObject before=PV29Telemetry.sample(context);
   JSONObject result;
   try(ResidentModelScope scope=ResidentModelScope.open()){
   root=Files.createTempDirectory(context.getCacheDir().toPath(),"pv28-native-").toFile();
   com.chaquo.python.PyObject module=Python.getInstance().getModule("pv28_runner_device_probe");
   host.permit=false;
   JSONObject denied=new JSONObject(module.callAttr("native_probe",root.getPath(),host).toString());
   if(!"authority".equals(denied.optString("reason"))||host.getCalls()!=0)
    throw new AssertionError("revoked authority reached transport");
   host.permit=true;
   if(expectMissing&&host.modelPresent())throw new AssertionError("model-free test contaminated");
   result=new JSONObject(module.callAttr("native_probe",root.getPath(),host).toString());
   if(expectMissing&&(!"model_missing".equals(result.optString("reason"))||host.getCalls()!=0))
    throw new AssertionError("missing model reached transport");
   if(result.getBoolean("production")||result.getBoolean("native_execution_attested"))
    throw new AssertionError("unexpected production or attestation");
   if(!expectMissing&&"MEASURED".equals(result.optString("status"))&&host.completed!=2)
    throw new AssertionError("native transport completion mismatch");
   int[] state=ResidentModelScope.snapshot();
   if(expectMissing&&(state[1]!=0||state[2]!=0||state[3]!=0))
    throw new AssertionError("model-free scope loaded weights");
   if(!expectMissing&&"MEASURED".equals(result.optString("status"))
      &&(state[1]!=1||state[2]!=1||state[3]!=1))
    throw new AssertionError("resident weights not reused");
   result.put("resident_loads",state[2]).put("resident_reuses",state[3]);
   }
   int[] released=ResidentModelScope.snapshot();
   if(released[0]!=0||released[1]!=0)throw new AssertionError("native scope retained");
   return result.put("calibration",PV29Telemetry.report(before,PV29Telemetry.sample(context),
    new JSONObject(result.toString()),host.measuredCalls));
  }finally{
   host.permit=false;
   try{if(root!=null)Files.deleteIfExists(root.toPath());}
   finally{Monitor.profileLock.unlock();}
  }
 }
}
