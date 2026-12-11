package co.wataboo.triade;

import android.app.Activity;
import android.app.Instrumentation;
import android.content.Context;
import android.os.Bundle;
import com.chaquo.python.Python;
import com.chaquo.python.android.AndroidPlatform;
import java.io.File;
import org.json.JSONObject;

public final class PV22ExactRouteInstrumentation extends Instrumentation {
 private boolean runnerProbe,authorityProbe,nativeProbe,educationProbe,realEducationProbe,curriculumProbe,transferProbe,educationFenceProbe,residentHostProbe,residentResumeProbe,centralDispatchProbe,specialistDispatchProbe,sourceProbe;
 private String residentCycleStage,cycleSource;
 @Override public void onCreate(Bundle args){
  super.onCreate(args);
  runnerProbe=args!=null&&"1".equals(args.getString("pv28"));
  authorityProbe=args!=null&&"1".equals(args.getString("pv28Authority"));
  nativeProbe=args!=null&&"1".equals(args.getString("pv28Native"));
  educationProbe=args!=null&&"1".equals(args.getString("pv31"));
  realEducationProbe=args!=null&&"1".equals(args.getString("pv31Real"));
  curriculumProbe=args!=null&&"1".equals(args.getString("pv31Curriculum"));
  transferProbe=args!=null&&"1".equals(args.getString("pv31Transfer"));
  educationFenceProbe=args!=null&&"1".equals(args.getString("pv34Fence"));
  residentHostProbe=args!=null&&"1".equals(args.getString("pv34Host"));
  residentResumeProbe=args!=null&&"1".equals(args.getString("pv34Resume"));
  centralDispatchProbe=args!=null&&"1".equals(args.getString("pv36Dispatch"));
  specialistDispatchProbe=args!=null&&"1".equals(args.getString("pv36Specialist"));
  sourceProbe=args!=null&&"1".equals(args.getString("pv37SourceProbe"));
  residentCycleStage=args==null?null:args.getString("pv37Cycle");
  cycleSource=args==null?null:args.getString("pv37Source");
  start();
 }
 public static final class PV28Fixture {
  private boolean permit;
  private int calls;
  public boolean allowed(){return permit;}
  public boolean foregroundPending(){return false;}
  public void enableFixture(){permit=true;}
  public int getCalls(){return calls;}
  public String readResources() throws Exception {
   return new JSONObject().put("ramMiB",4096).put("diskGiB",10).put("thermal",0)
    .put("batteryPercent",80).put("charging",false).put("cpuCount",8)
    .put("lowMemory",false).put("powerSave",false).put("ageMillis",0).toString();
  }
  public String generate(String system,String prompt,int limit) throws Exception {
   if(!permit||calls>=2||limit!=(calls==0?32:64))throw new AssertionError("fixture role order");
   calls++;
   return new JSONObject().put("status","PASS")
    .put("model_sha256","74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db")
    .put("cpu_threads",2).put("gpu_layers",0).put("context",1024)
    .put("response",limit==32?"{\"tone\":\"friendly\"}":"Hola, puedo ayudarte.")
    .put("generated_tokens",8).put("prompt_tokens",100).toString();
  }
 }
 private static void verifyPV28Runner(Context context) throws Exception {
  String root=java.nio.file.Files.createTempDirectory(context.getCacheDir().toPath(),"pv28-runner-").toString();
  PV28Fixture fixture=new PV28Fixture();
  JSONObject result=new JSONObject(Python.getInstance().getModule("pv28_runner_device_probe")
   .callAttr("probe",root,fixture,fixture).toString());
  if(!"PASS".equals(result.getString("status"))||!result.getBoolean("canonical_runner")||
    !result.getBoolean("recovery")||!result.getBoolean("rest_gate")||
    result.getInt("model_calls")!=2||fixture.getCalls()!=2||
    result.getBoolean("native_execution_attested")||result.getBoolean("personal_memory_connected")||
    result.getBoolean("production")||result.getBoolean("full_worker_loop"))
   throw new AssertionError("PV28 Runner bridge contract");
 }
 private static void verifyEducationFence(Context context) throws Exception {
  java.util.concurrent.atomic.AtomicLong clock=new java.util.concurrent.atomic.AtomicLong(1000);
  java.util.concurrent.atomic.AtomicBoolean session=new java.util.concurrent.atomic.AtomicBoolean(true);
  try(ResidentEducationAuthority fence=new ResidentEducationAuthority(session::get,clock::get)){
   if(!fence.allowed()||!fence.claimGeneration()||fence.claimGeneration())
    throw new AssertionError("education generation budget");
   clock.addAndGet(6000);
   if(!fence.allowed())throw new AssertionError("maintenance sample incorrectly expires session");
   java.util.concurrent.ExecutorService worker=java.util.concurrent.Executors.newSingleThreadExecutor();
   try{
    if(worker.submit(()->fence.allowed()).get(2,java.util.concurrent.TimeUnit.SECONDS))
     throw new AssertionError("cross-thread education authority");
   }finally{worker.shutdownNow();}
   session.set(false);
   if(fence.allowed())throw new AssertionError("revoked education authority");
   session.set(true);
   if(fence.allowed())throw new AssertionError("revoked authority revived");
  }
  try(ResidentEducationAuthority fence=new ResidentEducationAuthority(session::get,clock::get)){
   clock.addAndGet(120000);
   if(fence.allowed())throw new AssertionError("education deadline");
  }
  try(ResidentEducationAuthority fence=new ResidentEducationAuthority(session::get,clock::get)){
   clock.decrementAndGet();
   if(fence.allowed())throw new AssertionError("clock discontinuity");
  }
  if(Monitor.class.getDeclaredMethod("educationAuthority",Monitor.class,String.class,long.class)
   .invoke(null,null,"",0L)!=null)throw new AssertionError("missing session admitted");
  if(Boolean.TRUE.equals(Monitor.class.getDeclaredMethod("educationEnabled",Context.class)
   .invoke(null,context)))throw new AssertionError("education unexpectedly enabled");
  if(Boolean.TRUE.equals(Monitor.class.getDeclaredMethod("setEducationConsent",Context.class,String.class,boolean.class)
   .invoke(null,context,"",true)))throw new AssertionError("anonymous education consent");
  try(ResidentEducationHost host=new ResidentEducationHost(context,
    new ResidentEducationAuthority(()->false,android.os.SystemClock::elapsedRealtime))){
   if(host.allowed()||host.modelPresent()||host.getCalls()!=0)
    throw new AssertionError("denied resident education host");
   try{
    host.generate("synthetic","synthetic",8);
    throw new AssertionError("denied host generated");
   }catch(SecurityException expected){}
   if(host.getCalls()!=0)throw new AssertionError("denied transport reached model");
  }
 }
 // The real host uses a synthetic test-only fence, not a restored user session.
 private static JSONObject measureResidentHost(Context context,boolean resume,boolean central)throws Exception{
  File root=new File(context.getCacheDir().getCanonicalFile(),"pv34-host-restart");
  if(!resume){
   if(!root.mkdir())throw new AssertionError("fresh fixture directory required");
  }else if(!root.isDirectory())throw new AssertionError("fixture progress missing");
  long deadline=android.os.SystemClock.elapsedRealtime()+180000L;
  for(int attempt=0;attempt<36&&android.os.SystemClock.elapsedRealtime()<deadline;attempt++){
   if(!Monitor.tryResidentProfileTurn())throw new AssertionError("resident profile contention");
   try(ResidentEducationHost host=new ResidentEducationHost(context,
     new ResidentEducationAuthority(()->Monitor.profileLock.isHeldByCurrentThread()&&
      !Monitor.profileLock.hasQueuedThreads()&&!ResidentOverlay.appVisible,
      android.os.SystemClock::elapsedRealtime))){
    if(!host.allowed()||!host.modelPresent())throw new AssertionError("fixture authority or model missing");
    JSONObject result;
    if(resume){
     result=new JSONObject(Python.getInstance().getModule("pv34_education_readiness")
      .callAttr("observe_json",root.getCanonicalPath(),host).toString());
     if(!"OBSERVED".equals(result.optString("status"))||result.getInt("completed")!=1||
        result.getBoolean("execution_authorized")||host.getCalls()!=0)
      throw new AssertionError("resident recovery observation: "+result);
     return result.put("fixture_authority",true).put("physical_device_verified",false);
    }
    if(central){
     result=new JSONObject(Python.getInstance().getModule("pv36_resident_dispatch")
      .callAttr("dispatch_json",root.getCanonicalPath(),host).toString());
     if("MEASURED".equals(result.optString("status"))&&
        (!"pv36_resident_dispatch".equals(result.getString("scope"))||
         !result.getBoolean("education_dispatched")||
         !"bootstrap_fixed_curriculum".equals(result.getJSONObject("central_mission").getString("objective"))))
      throw new AssertionError("Central dispatch envelope");
    }else{
     com.chaquo.python.PyObject turn=Python.getInstance().getModule("pv33_resident_education_turn")
      .callAttr("ResidentEducationTurn",root.getCanonicalPath());
     result=new JSONObject(turn.callAttr("worker_turn_json",host).toString());
    }
    if(result.getBoolean("production")||result.getBoolean("learning_admitted")||
       result.getBoolean("full_worker_loop")||result.getBoolean("native_execution_attested"))
     throw new AssertionError("resident host scope");
    if("MEASURED".equals(result.optString("status"))){
     if(host.getCalls()!=1||result.getInt("model_calls")!=1||
        result.getJSONObject("curriculum").getInt("completed")!=1)
      throw new AssertionError("resident native measurement");
     int[] state=co.wataboo.triade.standalone.ResidentModelScope.snapshot();
     if(state[0]!=0||state[1]!=0)throw new AssertionError("resident scope leaked");
     return result.put("fixture_authority",true).put("physical_device_verified",false)
      .put("scope_released",true);
    }
    JSONObject progress=result.optJSONObject("curriculum");
    if(!"DEFERRED".equals(result.optString("status"))||host.getCalls()!=0||
       progress==null||!"shared_metabolic_recovery".equals(progress.optString("reason")))
     throw new AssertionError("resident host deferred: "+result);
   }finally{Monitor.profileLock.unlock();}
   Thread.sleep(5000);
  }
  throw new AssertionError("resident fixture deadline");
 }
 // Test-only evidence directory populated from the synthetic Android CI cohort.
 private static JSONObject measureSpecialistDispatch(Context context)throws Exception{
  File root=new File(context.getCacheDir().getCanonicalFile(),"pv36-specialist");
  if(!root.isDirectory()||!root.equals(root.getCanonicalFile()))throw new AssertionError("fixture path");
  if(!Monitor.tryResidentProfileTurn())throw new AssertionError("profile busy");
  try(ResidentEducationHost host=new ResidentEducationHost(context,
    new ResidentEducationAuthority(()->Monitor.profileLock.isHeldByCurrentThread()&&
     !Monitor.profileLock.hasQueuedThreads()&&!ResidentOverlay.appVisible,
     android.os.SystemClock::elapsedRealtime))){
   if(!host.allowed()||host.modelPresent())throw new AssertionError("no-model fixture required");
   com.chaquo.python.PyObject module=Python.getInstance().getModule("pv36_resident_dispatch");
   JSONObject result=new JSONObject(module.callAttr("dispatch_json",root.getCanonicalPath(),host).toString());
   if(!"OBSERVED".equals(result.optString("status"))||result.getBoolean("education_dispatched")||
      result.getInt("model_calls")!=0||host.getCalls()!=0||result.getBoolean("production")||
      result.getBoolean("learning_admitted")||result.getBoolean("promotion_allowed"))
    throw new AssertionError("specialist dispatch: "+result);
   JSONObject specialist=result.getJSONObject("specialist"),feedback=result.getJSONObject("feedback");
   if(!specialist.getBoolean("specialist_dispatched")||specialist.getInt("symbolic_correct")!=12||
      specialist.getInt("total")!=12||feedback.getString("crystal_sha256").length()!=64||
      feedback.getBoolean("execution_authorized"))
    throw new AssertionError("specialist feedback: "+result);
   JSONObject repeat=new JSONObject(module.callAttr("dispatch_json",root.getCanonicalPath(),host,feedback.toString()).toString());
   if(!repeat.getBoolean("diagnostic_reused")||repeat.getInt("model_calls")!=0||
      !feedback.getString("crystal_sha256").equals(repeat.getJSONObject("feedback").getString("crystal_sha256")))
    throw new AssertionError("specialist feedback replay");
   int[] released=co.wataboo.triade.standalone.ResidentModelScope.snapshot();
   if(released[0]!=0||released[1]!=0||host.getCalls()!=0)throw new AssertionError("specialist model use");
   return result.put("fixture_authority",true).put("physical_device_verified",false)
    .put("diagnostic_reused",true).put("pid",android.os.Process.myPid());
  }finally{Monitor.profileLock.unlock();}
 }
 // Fresh synthetic cohort, real native inference, no imported evidence.
 private static JSONObject measureResidentCycle(Context context,String stage,String source)throws Exception{
  if(source==null||!source.matches("[0-9a-f]{40}")||
     (!"first".equals(stage)&&!"second".equals(stage)&&!"restore".equals(stage)))
   throw new AssertionError("cycle fixture contract");
  File root=new File(context.getCacheDir().getCanonicalFile(),"pv37-fresh-cycle");
  boolean first="first".equals(stage),restore="restore".equals(stage);
  if(first){if(!root.mkdir())throw new AssertionError("fresh cycle required");}
  else if(!root.isDirectory()||!root.equals(root.getCanonicalFile()))throw new AssertionError("cycle missing");
  int completed=first?0:restore?36:18, calls=0;
  boolean admitted=false;
  long deadline=android.os.SystemClock.elapsedRealtime()+1500000L;
  com.chaquo.python.PyObject module=Python.getInstance().getModule("pv36_resident_dispatch");
  for(int attempt=0;attempt<300&&android.os.SystemClock.elapsedRealtime()<deadline;attempt++){
   if(!Monitor.tryResidentProfileTurn())throw new AssertionError("cycle profile contention");
   try(ResidentEducationHost host=new ResidentEducationHost(context,
    new ResidentEducationAuthority(()->Monitor.profileLock.isHeldByCurrentThread()&&
     !Monitor.profileLock.hasQueuedThreads()&&!ResidentOverlay.appVisible,
     android.os.SystemClock::elapsedRealtime))){
    if(!host.allowed()||host.modelPresent()==restore)throw new AssertionError("cycle model or authority");
    JSONObject result=new JSONObject(module.callAttr("dispatch_json",root.getCanonicalPath(),host,"null",source).toString());
    String status=result.getString("status");
    int n=result.getInt("model_calls");
    if(n!=host.getCalls()||n<0||n>1||result.getBoolean("production")||
       result.getBoolean("learning_admitted")||result.getBoolean("promotion_allowed"))
     throw new AssertionError("cycle envelope: "+result);
    int[] released=co.wataboo.triade.standalone.ResidentModelScope.snapshot();
    if(released[0]!=0||released[1]!=0)throw new AssertionError("cycle scope leaked");
    calls+=n;
    if("MEASURED".equals(status)){
     if(restore||n!=1)throw new AssertionError("unexpected measurement");
     completed++;
     int observed=result.has("transfer")?24+result.getJSONObject("transfer").getInt("completed"):
      result.getJSONObject("curriculum").getInt("completed");
     if(observed!=completed||completed>36)throw new AssertionError("cycle progress mismatch");
     android.util.Log.i("TriadeRuntime","PV37_CYCLE_STEP "+completed);
     if(first&&completed==18)return new JSONObject().put("completed",completed).put("model_calls",calls)
      .put("pid",android.os.Process.myPid()).put("fixture_authority",true).put("production",false);
    }else if("candidate_stored".equals(status)||"candidate_reused".equals(status)){
     if(first||restore||completed!=36||n!=0)throw new AssertionError("unexpected admission");
     admitted=true;
    }else if("OBSERVED".equals(status)){
     if(first||(!restore&&!admitted)||completed!=36||n!=0)
      throw new AssertionError("unexpected specialist");
     JSONObject feedback=result.getJSONObject("feedback");
     if(feedback.getBoolean("execution_authorized")||feedback.getString("crystal_sha256").length()!=64)
      throw new AssertionError("cycle feedback");
     JSONObject repeat=new JSONObject(module.callAttr("dispatch_json",root.getCanonicalPath(),host,feedback.toString(),source).toString());
     if(!repeat.getBoolean("diagnostic_reused")||repeat.getInt("model_calls")!=0||host.getCalls()!=0)
      throw new AssertionError("cycle repeat");
     return new JSONObject().put("completed",completed).put("model_calls",calls)
      .put("crystal_sha256",feedback.getString("crystal_sha256")).put("candidate_id",feedback.getString("candidate_id"))
      .put("pid",android.os.Process.myPid()).put("fixture_authority",true).put("production",false);
    }else if("DEFERRED".equals(status)){
     JSONObject progress=result.optJSONObject("curriculum");
     String reason=progress==null?result.optString("reason"):progress.optString("reason");
     if(n!=0||!"shared_metabolic_recovery".equals(reason))
      throw new AssertionError("cycle deferred outside recovery: "+result);
    }else throw new AssertionError("cycle blocked: "+result);
   }finally{Monitor.profileLock.unlock();}
   Thread.sleep(5000);
  }
  throw new AssertionError("cycle deadline progress="+completed+" calls="+calls);
 }
 private static void verifyMetabolicPaths(Context context) throws Exception {
  java.nio.file.Path tmp=java.nio.file.Files.createTempDirectory(context.getCacheDir().toPath(),"pv33-path-");
  java.nio.file.Path files=java.nio.file.Files.createDirectory(tmp.resolve("files"));
  java.nio.file.Path alias=tmp.resolve("alias");
  java.nio.file.Path root=files.resolve("resident-metabolism-v1");
  java.nio.file.Path ledger=root.resolve("runner-rest.json");
  try{
   java.nio.file.Files.createSymbolicLink(alias,files);
   String direct=ResidentChatRoute.metabolicLedgerPath(files.toFile());
   String alternate=ResidentChatRoute.metabolicLedgerPath(alias.toFile());
   if(!direct.equals(alternate)||!direct.equals(ledger.toFile().getCanonicalPath()))
    throw new AssertionError("metabolic alias mismatch");
   java.nio.file.Files.createSymbolicLink(ledger,tmp.resolve("outside.json"));
   try{
    ResidentChatRoute.metabolicLedgerPath(files.toFile());
    throw new AssertionError("ledger symlink accepted");
   }catch(java.io.IOException expected){}
   java.nio.file.Files.delete(ledger);
   java.nio.file.Files.delete(root);
   java.nio.file.Files.createSymbolicLink(root,tmp);
   try{
    ResidentChatRoute.metabolicLedgerPath(files.toFile());
    throw new AssertionError("root symlink accepted");
   }catch(java.io.IOException expected){}
  }finally{
   if(!java.nio.file.Files.isSymbolicLink(root))java.nio.file.Files.deleteIfExists(ledger);
   java.nio.file.Files.deleteIfExists(root);
   java.nio.file.Files.deleteIfExists(alias);
   java.nio.file.Files.deleteIfExists(files);
   java.nio.file.Files.deleteIfExists(tmp);
  }
 }
 private static void verifyProfileAuthority() throws Exception {
  java.util.concurrent.ExecutorService worker=java.util.concurrent.Executors.newSingleThreadExecutor();
  try{
   Monitor.profileLock.lock();
   try{
    if(Monitor.tryResidentProfileTurn())throw new AssertionError("reentrant resident admission");
    boolean admitted=worker.submit(()->{
     if(!Monitor.tryResidentProfileTurn())return false;
     try{return true;}finally{Monitor.profileLock.unlock();}
    }).get(2,java.util.concurrent.TimeUnit.SECONDS);
    if(admitted)throw new AssertionError("resident overlapped interactive profile");
   }finally{Monitor.profileLock.unlock();}
   boolean admitted=worker.submit(()->{
    if(!Monitor.tryResidentProfileTurn())return false;
    try{return Monitor.profileLock.isHeldByCurrentThread();}
    finally{Monitor.profileLock.unlock();}
   }).get(2,java.util.concurrent.TimeUnit.SECONDS);
   if(!admitted)throw new AssertionError("resident admission did not recover");
   if(Monitor.profileLock.isLocked())throw new AssertionError("profile lock leaked");
  }finally{worker.shutdownNow();}
 }
 private static void verifyResourceTrend() throws Exception {
  Monitor.ResourceTrend trend=new Monitor.ResourceTrend();
  if(!"UNAVAILABLE".equals(trend.sample(1,1000,100,102400,2048).getString("status")))
   throw new AssertionError("baseline must not fabricate a delta");
  JSONObject measured=trend.sample(1,31000,15100,92160,2070);
  if(!"OBSERVED".equals(measured.getString("status"))||
     measured.getLong("cpuTimeDeltaMs")!=15000||
     measured.getDouble("cpuCoreEquivalent")!=0.5||
     measured.getDouble("processPssDeltaMiB")!=-10.0||
     measured.getLong("availableRamDeltaMiB")!=22||
     measured.getBoolean("modelMemoryAttributed")||
     measured.getBoolean("gpuInferenceMeasured")||
     measured.getBoolean("energyMeasured")||measured.getBoolean("authorizesExecution"))
   throw new AssertionError("resource trend contract");
  if(!"UNAVAILABLE".equals(trend.sample(2,61000,15200,92160,2070).getString("status"))||
     !"UNAVAILABLE".equals(trend.sample(2,61000,15200,92160,2070).getString("status"))||
     !"UNAVAILABLE".equals(trend.sample(2,91000,100,92160,2070).getString("status"))||
     !"UNAVAILABLE".equals(trend.sample(2,250000,200,92160,2070).getString("status")))
   throw new AssertionError("discontinuous measurement");
 }
 // Synthetic Java host: verifies the real packaged Python bridge, not production authority.
 public static final class PV26Fixture {
  boolean permit;
  boolean foreground;
  int age;
  public boolean allowed(){return permit;}
  public boolean foregroundPending(){return foreground;}
  public String metabolicSensors(){return "{\"ram_available_mb\":3072,\"thermal\":0}";}
  public String readResources() throws Exception {
   return new JSONObject().put("ramMiB",3072).put("diskGiB",10).put("thermal",0)
    .put("batteryPercent",80).put("charging",false).put("cpuCount",8)
    .put("lowMemory",false).put("powerSave",false).put("ageMillis",age).toString();
  }
 }
 private static void verifyPV26Bridge(Context context) throws Exception {
  String root=java.nio.file.Files.createTempDirectory(context.getCacheDir().toPath(),"pv26-bridge-").toString();
  PV26Fixture host=new PV26Fixture();
  Python py=Python.getInstance();
  JSONObject tick=new JSONObject(py.getModule("metabolic_continuity").callAttr("tick_json",root,host).toString());
  if(!"PASS".equals(tick.getString("status")))throw new AssertionError("PV26 metabolic fixture");
  int cycle=tick.getInt("cycle_id");
  com.chaquo.python.PyObject bridge=py.getModule("pv26_central_maintenance");
  JSONObject denied=new JSONObject(bridge.callAttr("supervisor_step_json",root,cycle,host).toString());
  if(!"PAUSED".equals(denied.getString("status")))throw new AssertionError("PV26 permission");
  host.permit=true;host.foreground=true;
  denied=new JSONObject(bridge.callAttr("supervisor_step_json",root,cycle,host).toString());
  if(!"PAUSED".equals(denied.getString("status"))||denied.getBoolean("mission_verified"))throw new AssertionError("PV26 foreground priority");
  host.foreground=false;host.age=5001;
  denied=new JSONObject(bridge.callAttr("supervisor_step_json",root,cycle,host).toString());
  if(!"PAUSED".equals(denied.getString("status"))||denied.getBoolean("mission_verified"))throw new AssertionError("PV26 stale resources");
  host.age=0;
  JSONObject first=new JSONObject(bridge.callAttr("supervisor_step_json",root,cycle,host).toString());
  if(!"PASS".equals(first.getString("status"))||!first.getBoolean("central_reviewed")||
     !first.getBoolean("mission_verified")||first.getBoolean("reused")||
     first.getBoolean("runner_connected")||first.getBoolean("personal_memory_connected")||
     first.getBoolean("full_worker_loop")||first.getString("artifact_sha256").length()!=64)
   throw new AssertionError("PV26 mission proof");
  JSONObject repeat=new JSONObject(bridge.callAttr("supervisor_step_json",root,cycle,host).toString());
  if(!repeat.getBoolean("mission_verified")||!repeat.getBoolean("reused")||
     !first.getString("task_id").equals(repeat.getString("task_id"))||
     !first.getString("artifact_sha256").equals(repeat.getString("artifact_sha256")))
   throw new AssertionError("PV26 durable idempotency");
 }
 // Detached real Monitor object: tests epoch-local cache invalidation,
 // not an authenticated Android service lifecycle.
 private static void verifyPV26EpochIsolation() throws Exception {
  Monitor monitor=new Monitor();
  monitor.resetResidentObservationsIfEpochChanged(10);
  String[] names={"metabolic","governor","mission","qualia","life","bodega"};
  for(String name:names){
   java.lang.reflect.Field field=Monitor.class.getDeclaredField(name);
   field.setAccessible(true);
   field.set(monitor,new JSONObject().put("status","PASS").put("test_epoch",10));
  }
  monitor.resetResidentObservationsIfEpochChanged(10);
  for(String name:names){
   java.lang.reflect.Field field=Monitor.class.getDeclaredField(name);
   field.setAccessible(true);
   if(!"PASS".equals(((JSONObject)field.get(monitor)).getString("status")))
    throw new AssertionError("same epoch unexpectedly reset "+name);
  }
  monitor.resetResidentObservationsIfEpochChanged(11);
  for(String name:names){
   java.lang.reflect.Field field=Monitor.class.getDeclaredField(name);
   field.setAccessible(true);
   JSONObject value=(JSONObject)field.get(monitor);
   if(!"PAUSED".equals(value.getString("status"))||
      !"session_changed".equals(value.getString("reason"))||value.has("test_epoch"))
    throw new AssertionError("stale epoch cache "+name);
  }
  Monitor.MaintenanceHost host=new Monitor.MaintenanceHost(monitor,"fixture",11,
   new JSONObject().put("elapsed",android.os.SystemClock.elapsedRealtime()));
  if(host.allowed())throw new AssertionError("detached monitor granted authority");
 }
 @Override public void onStart(){
  Bundle out=new Bundle();
  try{
   if(co.wataboo.triade.standalone.CpuMetabolism.select(8,2800,0,90,true,false,false)!=4||
      co.wataboo.triade.standalone.CpuMetabolism.select(8,2333,0,90,false,false,false)!=3||
      co.wataboo.triade.standalone.CpuMetabolism.select(8,1800,0,90,false,false,false)!=2||
      co.wataboo.triade.standalone.CpuMetabolism.select(8,2800,2,90,true,false,false)!=1||
      co.wataboo.triade.standalone.CpuMetabolism.select(1,2800,0,90,true,false,false)!=1||
      co.wataboo.triade.standalone.CpuMetabolism.select(8,2800,0,90,true,true,false)!=1)
    throw new AssertionError("CPU metabolic thread policy");
   Context context=getTargetContext().getApplicationContext();
   if(!Python.isStarted())Python.start(new AndroidPlatform(context));
   if(sourceProbe){
    co.wataboo.triade.standalone.ModelAcquisition.certifyLocalImport(context);
    java.lang.reflect.Method opportunity=Monitor.class.getDeclaredMethod("educationOpportunity",JSONObject.class);
    JSONObject noLedger=new JSONObject().put("status","UNAVAILABLE").put("reason","no_recovery_record");
    JSONObject idle=new JSONObject().put("status","OBSERVE_ONLY").put("owner_observation",new JSONObject().put("status","IDLE"));
    JSONObject rest=new JSONObject().put("status","OBSERVE_ONLY").put("owner_observation",new JSONObject().put("status","REST"));
    JSONObject uncertain=new JSONObject().put("status","PAUSED").put("reason","inflight_or_interrupted");
    if(!(Boolean)opportunity.invoke(null,noLedger)||!(Boolean)opportunity.invoke(null,idle)||
       (Boolean)opportunity.invoke(null,rest)||(Boolean)opportunity.invoke(null,uncertain)||
       (Boolean)opportunity.invoke(null,new JSONObject().put("status","UNAVAILABLE").put("reason","profile_unavailable")))
     throw new AssertionError("education opportunity policy");
    String hash=Python.getInstance().getModule("pv32_specialized_creator").callAttr("_implementation_digest").toString();
    if(!hash.matches("[0-9a-f]{64}"))throw new AssertionError("source digest unavailable");
    out.putString("stream","PV37_ANDROID_SOURCE_PASS sha256="+hash+" production=false\nPV37_METABOLIC_OPPORTUNITY_PASS idle=true rest_denied=true\nPV38_LOCAL_IMPORT_PASS integrity=true cancellation=true reuse=true\n");
    finish(Activity.RESULT_OK,out);
    return;
   }
   if(residentCycleStage!=null){
    JSONObject result=measureResidentCycle(context,residentCycleStage,cycleSource);
    File evidence=new File(context.getCacheDir(),"pv37-cycle-"+residentCycleStage+".json");
    java.nio.file.Files.write(evidence.toPath(),result.toString().getBytes(java.nio.charset.StandardCharsets.UTF_8));
    out.putString("stream","PV37_ANDROID_CYCLE_PASS stage="+residentCycleStage+" fixture_authority=true production=false\n");
    finish(Activity.RESULT_OK,out);
    return;
   }
   if(specialistDispatchProbe){
    JSONObject result=measureSpecialistDispatch(context);
    File evidence=new File(context.getCacheDir(),"pv36-specialist.json");
    java.nio.file.Files.write(evidence.toPath(),result.toString().getBytes(java.nio.charset.StandardCharsets.UTF_8));
    out.putString("stream","PV36_ANDROID_SPECIALISTS_PASS cases=12 calls=0 fixture_authority=true production=false\n");
    finish(Activity.RESULT_OK,out);
    return;
   }
   if(residentHostProbe||residentResumeProbe){
    JSONObject result=measureResidentHost(context,residentResumeProbe,centralDispatchProbe);
    File evidence=new File(context.getCacheDir(),residentResumeProbe?"pv34-host-resume.json":"pv34-host-measure.json");
    java.nio.file.Files.write(evidence.toPath(),result.toString().getBytes(java.nio.charset.StandardCharsets.UTF_8));
    out.putString("stream",residentResumeProbe?
     "PV34_HOST_RESUME_PASS progress=1 calls=0 fixture_authority=true production=false\n":
     "PV34_HOST_NATIVE_PASS calls=1 scope_released=true fixture_authority=true production=false\n");
    if(centralDispatchProbe&&!residentResumeProbe)
     out.putString("stream",out.getString("stream")+"PV36_ANDROID_CENTRAL_PASS calls=1 fixture_authority=true production=false\n");
    finish(Activity.RESULT_OK,out);
    return;
   }
   if(transferProbe){
    JSONObject result=PV28NativeRunnerHost.measureTransfer(context);
    File evidence=new File(context.getCacheDir(),"pv31-real-transfer.json");
    java.nio.file.Files.write(evidence.toPath(),result.toString().getBytes(java.nio.charset.StandardCharsets.UTF_8));
    out.putString("stream","PV31_REAL_TRANSFER_PASS cases=12 calls=12 learned=false physical=false production=false\n");
    finish(Activity.RESULT_OK,out);
    return;
   }
   if(curriculumProbe){
    JSONObject result=PV28NativeRunnerHost.measureCurriculum(context);
    File evidence=new File(context.getCacheDir(),"pv31-real-curriculum.json");
    java.nio.file.Files.write(evidence.toPath(),result.toString().getBytes(java.nio.charset.StandardCharsets.UTF_8));
    out.putString("stream","PV31_REAL_CURRICULUM_PASS phases=24 calls=24 learned=false physical=false production=false\n");
    finish(Activity.RESULT_OK,out);
    return;
   }
   if(realEducationProbe){
    JSONObject measured=PV28NativeRunnerHost.measureEducation(context);
    out.putString("stream","PV31_REAL_EDUCATION "+measured.toString()+"\nPV31_REAL_EDUCATION_PASS cases=1 calls=1 learned=false physical=false production=false\n");
    finish(Activity.RESULT_OK,out);
    return;
   }
   String root=new File(context.getCacheDir(),"pv22-exact-lab").getAbsolutePath();
   String[] expressions={"sum(range(6))","len('casa')","4**2","17//3"};
   String[] answers={"15","4","16","5"};
   com.chaquo.python.PyObject module=Python.getInstance().getModule("pv22_device_lab");
   for(int i=0;i<expressions.length;i++){
    JSONObject result=new JSONObject(module.callAttr("probe",root,"Calcula exactamente: "+expressions[i]).toString());
    JSONObject receipt=result.getJSONObject("experimental_receipt");
    if(!"experimental_symbolic".equals(result.getString("status"))||
       !"approved".equals(result.getString("safety"))||!answers[i].equals(result.getString("response"))||
       result.getBoolean("native_generation")||result.getBoolean("memory_persisted")||
       result.getBoolean("production_authorized")||result.getBoolean("tools_executed")||
       receipt.getInt("model_calls")!=0||receipt.getBoolean("arbitrary_code_executed"))
      throw new AssertionError("route contract");
   }
   JSONObject rejected=new JSONObject(module.callAttr("probe",root,"Calcula exactamente: 1+2").toString());
   if(!"deferred".equals(rejected.getString("status"))||rejected.has("response"))
     throw new AssertionError("unsupported route");
   verifyProfileAuthority();
   verifyResourceTrend();
   verifyPV26Bridge(context);
   verifyPV26EpochIsolation();
   out.putString("stream","PV22_EXACT_ROUTE_PASS cases=4 no_model=true production=false\nPV23_PROFILE_AUTHORITY_PASS contention=true recovery=true production=false\nPV23_RESOURCE_TREND_PASS fixture=true attribution=false production=false\nPV26_ANDROID_BRIDGE_PASS fixture=true production=false\nPV26_EPOCH_CACHE_PASS detached=true production=false\n");
   if(runnerProbe){
    verifyPV28Runner(context);
    out.putString("stream",out.getString("stream")+"PV28_RUNNER_ANDROID_PASS fixture=true native=false production=false\n");
   }
   if(authorityProbe){
    verifyMetabolicPaths(context);
    out.putString("stream",out.getString("stream")+"PV33_METABOLIC_PATH_PASS alias=true symlinks_denied=true production=false\n");
    PV28WorkerHost.verify(context);
    out.putString("stream",out.getString("stream")+"PV28_WORKER_ANDROID_PASS pulse=true exclusive=true models=0 production=false\n");
    co.wataboo.triade.standalone.ResidentModelScope.verifyEmptyLifecycle();
    out.putString("stream",out.getString("stream")+"PV28_RESIDENT_SCOPE_PASS exclusive=true release=true weights=false production=false\n");
    JSONObject measured=PV28NativeRunnerHost.run(context,!nativeProbe);
    JSONObject calibration=measured.getJSONObject("calibration");
    if(calibration.getBoolean("physical_device_verified")||
       calibration.getBoolean("production")||
       calibration.getJSONObject("interval").getBoolean("model_memory_attributed")||
       calibration.getJSONObject("interval").getBoolean("energy_measured")||
       calibration.getJSONArray("model_calls").length()!=measured.getInt("transport_calls")||
       calibration.getJSONObject("before").getDouble("total_ram_mib")<=0||
       calibration.getJSONObject("interval").getLong("elapsed_ms")<0)
     throw new AssertionError("PV29 telemetry scope");
    out.putString("stream",out.getString("stream")+"PV29_CALIBRATION "+calibration.toString()+"\n");
    out.putString("stream",out.getString("stream")+"PV29_TELEMETRY_PASS process=true attribution=false physical=false production=false\n");
    if(!nativeProbe){
     if(!"DEFERRED".equals(measured.getString("status"))||measured.getInt("transport_calls")!=0)
      throw new AssertionError("model-free native admission");
     out.putString("stream",out.getString("stream")+"PV28_NATIVE_AUTHORITY_PASS missing_model=true calls=0 production=false\n");
    }else{
     out.putString("stream",out.getString("stream")+"PV28_NATIVE_MEASUREMENT "+measured.toString()+"\n");
     if(!"MEASURED".equals(measured.getString("status")))throw new AssertionError("native measurement incomplete");
    }
   }
   if(educationFenceProbe){
    verifyEducationFence(context);
    out.putString("stream",out.getString("stream")+"PV34_RESIDENT_HOST_DENIAL_PASS default_off=true calls=0 production=false\n");
    out.putString("stream",out.getString("stream")+"PV34_EDUCATION_FENCE_PASS thread=true revoked=true deadline=true calls=0 production=false\n");
   }
   if(educationProbe){
    PV28NativeRunnerHost.verifyEducationAuthority(context);
    out.putString("stream",out.getString("stream")+"PV31_ANDROID_EDUCATION_AUTHORITY_PASS missing_model=true calls=0 production=false\n");
   }
   finish(Activity.RESULT_OK,out);
  }catch(Throwable error){
   out.putString("stream","PV22_EXACT_ROUTE_BLOCKED "+error.toString()+"\n");
   finish(Activity.RESULT_CANCELED,out);
  }
 }
}
