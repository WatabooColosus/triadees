package co.wataboo.triade;

import android.app.*;
import android.content.*;
import android.os.*;
import java.util.concurrent.*;
import org.json.*;

/** User-authorized foreground heartbeat and bounded private Bodega indexing. */
public final class Monitor extends Service {
 static volatile boolean running=false;
 static volatile String snapshot="{}";
 static volatile long awakeUntil=0;
 private ScheduledExecutorService executor;
 private ResidentOverlay overlay;
 private ResidentRust rustResident;
 private ScheduledFuture<?> heartbeatTask;
 private static volatile boolean authorizedInProcess=false;
 private JSONObject metabolic=new JSONObject();
 private JSONObject governor=new JSONObject();
 private JSONObject mission=new JSONObject();
 private static final boolean CANONICAL_MAINTENANCE_PREVIEW=false;
 private JSONObject canonicalPreview=new JSONObject();
 private JSONObject canonicalQualia=new JSONObject();
 private JSONObject canonicalLife=new JSONObject();
 private JSONObject canonicalFormation=new JSONObject();
 private JSONObject canonicalFormationBodega=new JSONObject();
 private JSONObject qualia=new JSONObject();
 private JSONObject life=new JSONObject();
 private JSONObject workerObservation=new JSONObject();
 private JSONObject runnerObservation=new JSONObject();
 private long lastRunnerAttempt=-60000L;
 private long lastWorkerAttempt=-60000L;
 private JSONObject bodega=new JSONObject();
 // Owned only by the single heartbeat executor. Never delete durable history.
 private long observationsEpoch=-1;
 void resetResidentObservationsIfEpochChanged(long epoch)throws JSONException{
  if(observationsEpoch==epoch)return;
  JSONObject paused=new JSONObject().put("status","PAUSED").put("reason","session_changed");
  metabolic=new JSONObject(paused.toString());governor=new JSONObject(paused.toString());
  mission=new JSONObject(paused.toString());qualia=new JSONObject(paused.toString());
  canonicalPreview=new JSONObject(paused.toString());
  canonicalQualia=new JSONObject(paused.toString());canonicalLife=new JSONObject(paused.toString());
  canonicalFormation=new JSONObject(paused.toString());
  canonicalFormationBodega=new JSONObject(paused.toString());
  life=new JSONObject(paused.toString());bodega=new JSONObject(paused.toString());
  workerObservation=new JSONObject(paused.toString());lastWorkerAttempt=-60000L;
  runnerObservation=new JSONObject(paused.toString());lastRunnerAttempt=-60000L;
  observationsEpoch=epoch;
 }
 // Advisory only: never grants a Rust, Bodega or model execution permit.
 private com.chaquo.python.PyObject adaptiveGate;
 private long adaptiveEpoch=-1;
 private JSONObject adaptiveRest(JSONObject reading,long epoch)throws JSONException{
  if(!authorizedInProcess||!requested(this)||!running||bodegaToken.isEmpty()||
     epoch!=sessionEpoch||!com.chaquo.python.Python.isStarted()){
   adaptiveGate=null;adaptiveEpoch=-1;
   return new JSONObject().put("status","PAUSED").put("reason","authorization_or_runtime_unavailable").put("execution_authorized",false);
  }
  try{
   if(adaptiveGate==null||adaptiveEpoch!=epoch){
    adaptiveGate=com.chaquo.python.Python.getInstance().getModule("pv18_resident_gate").callAttr("ResidentGate",true);
    adaptiveEpoch=epoch;
   }
   String raw=adaptiveGate.callAttr("review_json",reading.toString(),SystemClock.elapsedRealtimeNanos()).toString();
   if(epoch!=sessionEpoch||!authorizedInProcess||!requested(this)||!running){
    adaptiveGate=null;adaptiveEpoch=-1;
    return new JSONObject().put("status","PAUSED").put("reason","authorization_changed").put("execution_authorized",false);
   }
   return new JSONObject(raw).put("source","foreground_supervisor").put("observed_at_ms",System.currentTimeMillis());
  }catch(Exception|LinkageError e){
   adaptiveGate=null;adaptiveEpoch=-1;
   return new JSONObject().put("status","DEFERRED").put("reason",e.getClass().getSimpleName()).put("execution_authorized",false);
  }
 }
 private static volatile String bodegaToken="";
 static final java.util.concurrent.locks.ReentrantLock profileLock=new java.util.concurrent.locks.ReentrantLock(true);
 private static final Object SESSION_LOCK=new Object();
 private static volatile long sessionEpoch=0;
 private static volatile Monitor instance;
 private static String formation="Sin lección solicitada";
 private static boolean forming=false;
 private static boolean previewing=false;
 private static String previewResult="";
 static boolean previewBusy(String token){
  synchronized(SESSION_LOCK){return token!=null&&!token.isEmpty()&&token.equals(bodegaToken)&&previewing;}
 }
 static String previewState(String token){
  synchronized(SESSION_LOCK){return token!=null&&!token.isEmpty()&&token.equals(bodegaToken)?previewResult:"";}
 }
 // Only called synchronously by the authenticated profile executor, which
 // already owns profileLock. No WebView action, additional worker or model call.
 static long[] routeForChat(String token,String question,java.util.function.BooleanSupplier activityPermit){
  if(!profileLock.isHeldByCurrentThread())return null;
  final Monitor service; final long epoch;
  synchronized(SESSION_LOCK){
   service=instance;epoch=sessionEpoch;
   if(service==null||!running||!authorizedInProcess||!requested(service)||token==null||token.isEmpty()||!token.equals(bodegaToken)||
     !ResidentOverlay.appVisible||forming||previewing||!activityPermit.getAsBoolean())return null;
   try{
    JSONObject reading=new JSONObject(snapshot);
    long sampled=reading.optLong("timestamp",-1),now=System.currentTimeMillis();
    if(!"resource_heartbeat_only".equals(reading.optString("scope"))||sampled<0||now<sampled||now-sampled>90000||!"PASS".equals(reading.getJSONObject("governor").optString("status")))return null;
   }catch(Exception e){return null;}
  }
  final long deadline=SystemClock.elapsedRealtime()+5000L;
  java.util.function.BooleanSupplier permit=()->instance==service&&running&&authorizedInProcess&&requested(service)&&
    epoch==sessionEpoch&&token.equals(bodegaToken)&&ResidentOverlay.appVisible&&activityPermit.getAsBoolean()&&
    SystemClock.elapsedRealtime()<=deadline&&!Thread.currentThread().isInterrupted();
  try{
   long[] result=service.rustResident.preview(question,permit);
   return permit.getAsBoolean()?result:null;
  }catch(RuntimeException|LinkageError e){return null;}
 }
 static boolean requestPreview(String token,String question,java.util.function.BooleanSupplier activityPermit){
  synchronized(SESSION_LOCK){
   Monitor service=instance;
   if(service==null||!running||!authorizedInProcess||!requested(service)||token==null||token.isEmpty()||!token.equals(bodegaToken)||
     !ResidentOverlay.appVisible||forming||previewing||question==null||question.trim().isEmpty()||
     question.getBytes(java.nio.charset.StandardCharsets.UTF_8).length>512||question.indexOf(0)>=0||!activityPermit.getAsBoolean())return false;
   final long epoch=sessionEpoch,deadline=SystemClock.elapsedRealtime()+15000L;
   previewing=true;previewResult="Consultando Central";
   java.util.function.BooleanSupplier permit=()->instance==service&&running&&authorizedInProcess&&requested(service)&&
    epoch==sessionEpoch&&token.equals(bodegaToken)&&ResidentOverlay.appVisible&&activityPermit.getAsBoolean()&&
    SystemClock.elapsedRealtime()<=deadline;
   try{
    service.executor.execute(()->{
     long[] result=null;
     try{
      if(permit.getAsBoolean()&&"PASS".equals(service.governor.optString("status"))&&!profileLock.hasQueuedThreads()&&profileLock.tryLock()){
       try{if(permit.getAsBoolean())result=service.rustResident.preview(question,permit);}
       finally{profileLock.unlock();}
      }
     }catch(RuntimeException|LinkageError ignored){}
     finally{
      synchronized(SESSION_LOCK){
       if(epoch==sessionEpoch&&instance==service&&token.equals(bodegaToken)){
        previewing=false;
        if(!permit.getAsBoolean()||result==null)previewResult="Consulta no confirmada";
        else{
         switch((int)result[0]){
          case 11:previewResult="Respaldada · "+result[1]+" pasos de prueba · 0 llamadas al modelo";break;
          case 12:previewResult="Refutada · "+result[1]+" pasos de prueba · 0 llamadas al modelo";break;
          case 10:previewResult="Desconocida · no equivale a falsa";break;
          case 13:previewResult="Conflicto · requiere revisión";break;
          case 14:previewResult="Presupuesto de razonamiento agotado";break;
          default:previewResult=result[2]==1?"No interpretable por Central simbólica · ambigüedad candidata a Blood; inferencia no autorizada":"No interpretable por Central simbólica · fuera del alcance; sin respuesta generativa";
         }
        }
       }
      }
     }
    });
    return true;
   }catch(RejectedExecutionException e){previewing=false;previewResult="Supervisor no disponible";return false;}
  }
 }
 static String formationState(String token){
  synchronized(SESSION_LOCK){return token!=null&&!token.isEmpty()&&token.equals(bodegaToken)?formation:"";}
 }
 static boolean formationBusy(String token){
  synchronized(SESSION_LOCK){return token!=null&&!token.isEmpty()&&token.equals(bodegaToken)&&forming;}
 }
 static boolean requestFormation(String token,int id,java.util.function.BooleanSupplier activityPermit){
  synchronized(SESSION_LOCK){
   Monitor service=instance;
   if(service==null||!running||!authorizedInProcess||!requested(service)||token==null||token.isEmpty()||!token.equals(bodegaToken)||
      !ResidentOverlay.appVisible||forming||previewing||id<1||id>2||!activityPermit.getAsBoolean())return false;
   final long epoch=sessionEpoch;
   final long deadline=SystemClock.elapsedRealtime()+15000L;
   forming=true;formation="Formación solicitada";
   java.util.function.BooleanSupplier permit=()->instance==service&&running&&authorizedInProcess&&requested(service)&&
     epoch==sessionEpoch&&token.equals(bodegaToken)&&ResidentOverlay.appVisible&&activityPermit.getAsBoolean()&&
     SystemClock.elapsedRealtime()<=deadline;
   try{
    service.executor.execute(()->{
     int code=-1;
     try{
      if(permit.getAsBoolean()&&"PASS".equals(service.governor.optString("status"))&&
        !profileLock.hasQueuedThreads()&&profileLock.tryLock()){
       try{if(permit.getAsBoolean())code=service.rustResident.teach(id,permit);}
       finally{profileLock.unlock();}
      }
     }catch(RuntimeException|LinkageError e){code=-3;}
     finally{
      synchronized(SESSION_LOCK){
       if(epoch==sessionEpoch&&instance==service&&token.equals(bodegaToken)){
        forming=false;
        formation=code==1?"Lección evaluada: 1/4 a 4/4, transferencia 1, dos relaciones revisadas, 0 llamadas al modelo":
         code==0?"Lección ya evaluada; no se repite":code==-5?"Recursos insuficientes: alimentación externa, 2048 MiB y temperatura segura":
         "Formación no confirmada ("+code+"). Revisa el supervisor y los recursos.";
       }
      }
     }
    });
    return true;
   }catch(RejectedExecutionException e){forming=false;formation="Supervisor no disponible";return false;}
  }
 }
 static void authorizeBodega(String token){
  String next=token==null?"":token;
  synchronized(SESSION_LOCK){
   if(next.equals(bodegaToken))return;
   bodegaToken=next;sessionEpoch++;snapshot="{}";formation="Sin lección solicitada";forming=false;previewing=false;previewResult="";
   Monitor current=instance;
   if(current!=null)current.enqueueRustClose();
  }
 }
 static void revokeBodega(){
  synchronized(SESSION_LOCK){
   bodegaToken="";sessionEpoch++;snapshot="{}";formation="Sin lección solicitada";forming=false;previewing=false;previewResult="";
   Monitor current=instance;
   if(current!=null)current.enqueueRustClose();
  }
 }
 private void enqueueRustClose(){
  ScheduledExecutorService e=executor;
  if(e!=null)try{e.execute(()->rustResident.close());}catch(RejectedExecutionException ignored){}
 }
 public static final class BodegaPermit {
  private final Monitor service;
  private final String token;
  BodegaPermit(Monitor service,String token){this.service=service;this.token=token;}
  public boolean allowed(){return !token.isEmpty()&&token.equals(bodegaToken)&&authorizedInProcess&&running&&requested(service)&&!ResidentOverlay.appVisible&&!Thread.currentThread().isInterrupted();}
 }
 private JSONObject bodegaTick(JSONObject reading)throws JSONException{
  String token=bodegaToken;
  BodegaPermit permit=new BodegaPermit(this,token);
  if(!permit.allowed())return new JSONObject().put("status","PAUSED").put("reason","continuity_or_session_unavailable");
  if(!tryResidentProfileTurn())return new JSONObject().put("status","PAUSED").put("reason","interactive_priority");
  try{
   if(!permit.allowed())return new JSONObject().put("status","PAUSED").put("reason","authorization_changed");
   if(!"PASS".equals(governorDecision(reading).optString("status")))
    return new JSONObject().put("status","BLOCKED").put("reason","resource_governor");
   String root=new java.io.File(getFilesDir(),"local-profiles-v1").getAbsolutePath();
   Object transport=new co.wataboo.triade.standalone.ProviderTransport(getApplicationContext());
   String raw=com.chaquo.python.Python.getInstance().getModule("semantic_memory").callAttr("resident_step_json",root,token,transport,permit).toString();
   JSONObject result=new JSONObject(raw);
   if(!permit.allowed())return new JSONObject().put("status","PAUSED").put("reason","authorization_changed");
   return result.put("source","foreground_supervisor").put("observed_at_ms",System.currentTimeMillis());
  }catch(Exception|LinkageError e){return new JSONObject().put("status","BLOCKED").put("reason",e.getClass().getSimpleName());}
  finally{profileLock.unlock();}
 }
 // Resident background work shares the authenticated profile admission gate.
 // Timed zero-wait tryLock respects fair-lock waiters, unlike plain tryLock.
 static boolean tryResidentProfileTurn(){
  if(profileLock.isHeldByCurrentThread()||Thread.currentThread().isInterrupted())return false;
  try{return profileLock.tryLock(0,TimeUnit.MILLISECONDS);}
  catch(InterruptedException e){Thread.currentThread().interrupt();return false;}
 }
 private JSONObject residentRustStep(String token,long epoch)throws JSONException{
  if(!tryResidentProfileTurn())return new JSONObject().put("status","PAUSED")
   .put("reason","interactive_priority").put("scope","resident_rust_observer_v132")
   .put("scheduler","existing_android_monitor").put("modelCalls",0)
   .put("authorizesLearning",false).put("authorizesMissions",false)
   .put("personalMemoryConnected",false);
  try{
   return rustResident.step(()->authorizedInProcess&&running&&requested(this)&&!token.isEmpty()
    &&token.equals(bodegaToken)&&epoch==sessionEpoch&&!Thread.currentThread().isInterrupted(),governor);
  }finally{profileLock.unlock();}
 }
 // Reuse the existing heartbeat: process-wide CPU time and PSS, not model attribution.
 static final class ResourceTrend {
  private long previousElapsed=-1,previousCpu=-1,previousPss=-1,previousRam=-1,previousEpoch=-1;
  JSONObject sample(long epoch,long elapsed,long cpu,long pssKiB,long ramMiB)throws JSONException{
   JSONObject out=new JSONObject().put("scope","android_process_interval")
    .put("modelMemoryAttributed",false).put("gpuInferenceMeasured",false)
    .put("energyMeasured",false).put("authorizesExecution",false);
   boolean valid=epoch>=0&&elapsed>=0&&cpu>=0&&pssKiB>0&&ramMiB>=0;
   long duration=elapsed-previousElapsed;
   if(valid&&epoch==previousEpoch&&previousElapsed>=0&&previousCpu>=0
      &&cpu>=previousCpu&&duration>0&&duration<=120000){
    out.put("status","OBSERVED").put("intervalMs",duration)
     .put("cpuTimeDeltaMs",cpu-previousCpu)
     .put("cpuCoreEquivalent",(cpu-previousCpu)/(double)duration)
     .put("processPssDeltaMiB",(pssKiB-previousPss)/1024.0)
     .put("availableRamDeltaMiB",ramMiB-previousRam);
   }else out.put("status","UNAVAILABLE").put("reason","baseline_or_discontinuity");
   previousElapsed=valid?elapsed:-1;previousCpu=valid?cpu:-1;
   previousPss=valid?pssKiB:-1;previousRam=valid?ramMiB:-1;previousEpoch=valid?epoch:-1;
   return out;
  }
 }
 private final ResourceTrend resourceTrend=new ResourceTrend();
 private long lastMissionAttempt=-300000L;
 private long lastMetabolicAttempt=-60000L;
 // Visibility chooses lifecycle, never priority over an actual queued user task.
 static boolean cyclePolicy(boolean visible,boolean resident){return visible||resident;}
 static boolean automaticWorkAllowed(Context c){
  return cyclePolicy(ResidentOverlay.appVisible,ResidentOverlay.requested(c));
 }
 static boolean interactiveWorkPending(){return profileLock.hasQueuedThreads();}
 static boolean requested(Context c){return c.getSharedPreferences("local_supervisor",0).getBoolean("enabled",false);}
 static void setRequested(Context c,boolean enabled){
  synchronized(SESSION_LOCK){
   authorizedInProcess=enabled;if(!enabled)revokeBodega();
   c.getSharedPreferences("local_supervisor",0).edit().putBoolean("enabled",enabled).commit();
  }
 }
 // Called only by the existing foreground supervisor. No chat, documents,
 // model inference, network, or personal data is accessible through this path.
 private JSONObject metabolicTick(){
  JSONObject result;
  try{
   synchronized(com.chaquo.python.Python.class){
    if(!com.chaquo.python.Python.isStarted())com.chaquo.python.Python.start(new com.chaquo.python.android.AndroidPlatform(getApplicationContext()));
   }
   if(!authorizedInProcess||!requested(this)||Thread.currentThread().isInterrupted())
    return new JSONObject().put("status","PAUSED").put("reason","authorization_unavailable");
   String root=new java.io.File(getFilesDir(),"resident-metabolism-v1").getAbsolutePath();
   Object transport=new co.wataboo.triade.standalone.ProviderTransport(getApplicationContext());
   String raw=com.chaquo.python.Python.getInstance().getModule("metabolic_continuity").callAttr("tick_json",root,transport).toString();
   result=new JSONObject(raw);
  }catch(Exception|LinkageError e){
   result=new JSONObject();
   try{result.put("status","BLOCKED").put("reason",e.getClass().getSimpleName());}catch(JSONException ignored){}
  }
  try{result.put("observed_at_ms",System.currentTimeMillis()).put("source","foreground_supervisor").put("scope","observe_only");}catch(JSONException ignored){}
  return result;
 }
 // This bridge is used only inside the existing monitor turn. The fair
 // authenticated profile gate remains the authority, not the Python planner.
 public static final class MaintenanceHost {
  private final Monitor service;
  private final String token;
  private final long epoch;
  private final JSONObject reading;
  MaintenanceHost(Monitor service,String token,long epoch,JSONObject reading){
   this.service=service;this.token=token;this.epoch=epoch;this.reading=reading;
  }
  private long ageMillis(){return SystemClock.elapsedRealtime()-reading.optLong("elapsed",-1);}
  public boolean allowed(){
   long age=ageMillis();
   return instance==service&&running&&authorizedInProcess&&requested(service)&&
    !token.isEmpty()&&token.equals(bodegaToken)&&epoch==sessionEpoch&&
    profileLock.isHeldByCurrentThread()&&!Thread.currentThread().isInterrupted()&&
    reading.optLong("elapsed",-1)>=0&&age>=0&&age<=5000;
  }
  public boolean foregroundPending(){return interactiveWorkPending();}
  public long elapsedMillis(){return SystemClock.elapsedRealtime();}
  // Only publish fixed technical observation formats from sibling staging
  // directories. No arbitrary file operations and no Python callback under lock.
  public boolean publishObservation(String staged,String target)throws java.io.IOException{
   synchronized(SESSION_LOCK){
    if(!allowed()||foregroundPending())return false;
    java.io.File root=new java.io.File(service.getFilesDir(),"resident-metabolism-v1").getCanonicalFile();
    java.io.File src=new java.io.File(staged),dst=new java.io.File(target);
    if(!src.isAbsolute()||!dst.isAbsolute()||!src.equals(src.getCanonicalFile())||
       !dst.equals(dst.getCanonicalFile())||!src.isFile()||dst.exists())return false;
    String prefix=root.getPath()+java.io.File.separator;
    if(!dst.getPath().startsWith(prefix))return false;
    String rel=dst.getPath().substring(prefix.length());
    boolean qualia=rel.matches("qualia-observations/(segments-v2/[0-9]+/)?task-[0-9a-f]{32}[.]sqlite3");
    boolean life=rel.matches("life-observations/(segments-v2/[0-9]+/)?task-[0-9a-f]{32}[.]json");
    boolean worker=rel.matches("worker-observations/segments-v2/[0-9]+/task-[0-9a-f]{32}[.]json");
    boolean runner=rel.matches("runner-observations/segments-v2/[0-9]+/task-[0-9a-f]{32}[.]json");
    boolean formation=CANONICAL_MAINTENANCE_PREVIEW&&(rel.equals("formation-observations/candidate-v1.sqlite3")||rel.equals("formation-bodega/candidate-v1.sqlite3"));
    if(formation&&(src.length()<=0||src.length()>8388608L))return false;
    if(!qualia&&!life&&!worker&&!runner&&!formation)return false;
    java.io.File stage=src.getParentFile();
    if(stage==null||!stage.getName().startsWith("staging-")||
       !dst.getParentFile().equals(stage.getParentFile())||
       !src.getName().equals((qualia||formation)?"observation.sqlite3":"report.json"))return false;
    if(!allowed()||foregroundPending())return false;
    java.nio.file.Files.move(src.toPath(),dst.toPath(),java.nio.file.StandardCopyOption.ATOMIC_MOVE);
    return true;
   }
  }
  // Opt-in F1 host bridge boundary. No resident dispatch currently calls it.
  // The only commit point is the native rename, serialized against revocation.
  public boolean publishWorkerProbeBundle(String staged,String target)throws java.io.IOException{
   return publishMaintenanceBundle(staged,target,"worker-probe-v1/tasks");
  }
  public boolean publishCanonicalMaintenanceBundle(String staged,String target)throws java.io.IOException{
   return publishMaintenanceBundle(staged,target,"resident-metabolism-v1/canonical-maintenance-v1/tasks");
  }
  private boolean publishMaintenanceBundle(String staged,String target,String relative)throws java.io.IOException{
   synchronized(SESSION_LOCK){
    if(!allowed()||foregroundPending())return false;
    java.io.File root=new java.io.File(service.getFilesDir(),relative).getCanonicalFile();
    java.io.File src=new java.io.File(staged),dst=new java.io.File(target);
    if(!src.isAbsolute()||!dst.isAbsolute()||!src.equals(src.getCanonicalFile())||
       !dst.equals(dst.getCanonicalFile())||!root.equals(src.getParentFile())||
       !root.equals(dst.getParentFile())||!src.isDirectory()||dst.exists()||
       !src.getName().matches("[.][0-9a-f]{32}[.]staging")||
       !dst.getName().matches("task-[0-9a-f]{32}([.]attempt-[2-9][0-9]*|[.]attempt-1[0-9]+)?"))return false;
    String[] names={"input.json","execution.json","result.json","evidence.json","resource_usage.json",
     "postconditions.json","rollback.json","stdout.log","stderr.log","manifest.json"};
    java.io.File[] entries=src.listFiles();
    if(entries==null||entries.length!=names.length)return false;
    for(String name:names){
     java.io.File entry=new java.io.File(src,name);
     if(!entry.equals(entry.getCanonicalFile())||!entry.isFile()||entry.length()>1048576)return false;
    }
    if(!allowed()||foregroundPending()||dst.exists())return false;
    java.nio.file.Files.move(src.toPath(),dst.toPath(),java.nio.file.StandardCopyOption.ATOMIC_MOVE);
    return true;
   }
  }
  public String readResources()throws JSONException{
   return new JSONObject(reading.toString()).put("ageMillis",ageMillis()).toString();
  }
 }
 private JSONObject maintenanceMission(JSONObject reading,int cycle,long epoch,String token)throws JSONException{
  if(!tryResidentProfileTurn())
   return new JSONObject().put("status","PAUSED").put("reason","interactive_priority");
  try{
   MaintenanceHost host=new MaintenanceHost(this,token,epoch,reading);
   if(!host.allowed()||host.foregroundPending())
    return new JSONObject().put("status","PAUSED").put("reason","authorization_or_priority");
   String root=new java.io.File(getFilesDir(),"resident-metabolism-v1").getAbsolutePath();
   String raw=com.chaquo.python.Python.getInstance().getModule("pv26_central_maintenance")
    .callAttr("supervisor_step_json",root,cycle,host).toString();
   if(!host.allowed())return new JSONObject().put("status","PAUSED").put("reason","authorization_changed");
   return new JSONObject(raw).put("cycle_id",cycle).put("source","foreground_supervisor").put("observed_at_ms",System.currentTimeMillis());
  }catch(Exception|LinkageError e){
   return new JSONObject().put("status","BLOCKED").put("reason",e.getClass().getSimpleName());
  }finally{profileLock.unlock();}
 }
 private JSONObject freshCanonicalReading()throws JSONException{
   JSONObject reading=new JSONObject().put("elapsed",SystemClock.elapsedRealtime());
   ActivityManager.MemoryInfo memory=new ActivityManager.MemoryInfo();
   getSystemService(ActivityManager.class).getMemoryInfo(memory);
   PowerManager power=getSystemService(PowerManager.class);
   Intent battery=registerReceiver(null,new IntentFilter(Intent.ACTION_BATTERY_CHANGED));
   int level=battery==null?-1:battery.getIntExtra(BatteryManager.EXTRA_LEVEL,-1);
   int scale=battery==null?-1:battery.getIntExtra(BatteryManager.EXTRA_SCALE,-1);
   int plugged=battery==null?-1:battery.getIntExtra(BatteryManager.EXTRA_PLUGGED,-1);
   reading.put("ramMiB",memory.availMem/1048576).put("lowMemory",memory.lowMemory)
    .put("diskGiB",getFilesDir().getUsableSpace()/1073741824.0)
    .put("thermal",Build.VERSION.SDK_INT>=29?power.getCurrentThermalStatus():-1)
    .put("powerSave",power.isPowerSaveMode()).put("cpuCount",Runtime.getRuntime().availableProcessors())
    .put("batteryPercent",level>=0&&scale>0?100.0*level/scale:-1)
    .put("charging",plugged<0?JSONObject.NULL:plugged>0);
   return reading;
 }
 // CI opt-in only. Fresh native samples, same fair profile gate and epoch.
 private JSONObject canonicalMaintenancePreview(int cycle,long epoch,String token)throws JSONException{
  if(!CANONICAL_MAINTENANCE_PREVIEW)
   return new JSONObject().put("status","PAUSED").put("reason","preview_disabled");
  if(!tryResidentProfileTurn())
   return new JSONObject().put("status","PAUSED").put("reason","interactive_priority");
  try{
   JSONObject reading=freshCanonicalReading();
   MaintenanceHost host=new MaintenanceHost(this,token,epoch,reading);
   if(!host.allowed()||host.foregroundPending())
    return new JSONObject().put("status","PAUSED").put("reason","authorization_or_priority");
   String root=new java.io.File(getFilesDir(),"resident-metabolism-v1").getCanonicalPath();
   String raw=com.chaquo.python.Python.getInstance().getModule("canonical_resident_maintenance")
    .callAttr("step_json",root,cycle,host).toString();
   if(!host.allowed()||host.foregroundPending())
    return new JSONObject().put("status","PAUSED").put("reason","authorization_or_priority_changed");
   return new JSONObject(raw).put("cycle_id",cycle).put("source","foreground_supervisor")
    .put("automatic_preview",true).put("observed_at_ms",System.currentTimeMillis());
  }catch(Exception|LinkageError e){
   return new JSONObject().put("status","BLOCKED").put("reason",e.getClass().getSimpleName());
  }finally{profileLock.unlock();}
 }
 // Only fixed observers, freshly sampled under their own native admission.
 private JSONObject observeCanonicalPreview(String module,JSONObject verified,long epoch,String token)throws JSONException{
  boolean formation="canonical_resident_formation".equals(module);
  boolean archive="canonical_formation_bodega".equals(module);
  if(!CANONICAL_MAINTENANCE_PREVIEW||!("resident_qualia".equals(module)||"resident_life".equals(module)||formation||archive))
   return new JSONObject().put("status","PAUSED").put("reason","preview_disabled_or_scope");
  if(!tryResidentProfileTurn())
   return new JSONObject().put("status","PAUSED").put("reason","interactive_priority");
  try{
   JSONObject reading=freshCanonicalReading();
   MaintenanceHost host=new MaintenanceHost(this,token,epoch,reading);
   if(!host.allowed()||host.foregroundPending())
    return new JSONObject().put("status","PAUSED").put("reason","authorization_or_priority");
   String root=new java.io.File(getFilesDir(),"resident-metabolism-v1").getCanonicalPath();
   com.chaquo.python.PyObject observer=com.chaquo.python.Python.getInstance().getModule(module);
   String raw;
   if(archive&&verified==null)raw=observer.callAttr("archive_origin_json",root,host).toString();
   else if(formation||archive)raw=observer.callAttr(formation?"form_json":"archive_json",root,verified.toString(),host).toString();
   else raw=observer.callAttr("process_json",root,verified.toString(),reading.toString(),host).toString();
   if(!host.allowed()||host.foregroundPending())
    return new JSONObject().put("status","PAUSED").put("reason","authorization_or_priority_changed");
   return new JSONObject(raw).put("source","foreground_supervisor").put("automatic_preview",true)
    .put("observed_at_ms",System.currentTimeMillis());
  }catch(Exception|LinkageError e){
   return new JSONObject().put("status","BLOCKED").put("reason",e.getClass().getSimpleName());
  }finally{profileLock.unlock();}
 }
 // Re-acquire fair profile admission per downstream stage; do not carry a lock
 // across independent observations. Publication uses the native session lock
 // and an atomic same-filesystem move; staged computation stays outside it.
 private JSONObject observeVerifiedMission(String module,JSONObject reading,JSONObject verifiedMission,long epoch,String token)throws JSONException{
  if(!tryResidentProfileTurn())
   return new JSONObject().put("status","PAUSED").put("reason","interactive_priority");
  try{
   MaintenanceHost host=new MaintenanceHost(this,token,epoch,reading);
   if(!host.allowed()||host.foregroundPending())
    return new JSONObject().put("status","PAUSED").put("reason","authorization_or_priority");
   String root=new java.io.File(getFilesDir(),"resident-metabolism-v1").getAbsolutePath();
   String raw;
   if("resident_worker".equals(module)||"resident_runner".equals(module)){
    Class<?> scopeClass=Class.forName("co.wataboo.triade.standalone.ResidentModelScope");
    try(AutoCloseable scope=(AutoCloseable)scopeClass.getMethod("open").invoke(null)){
     raw=com.chaquo.python.Python.getInstance().getModule(module).callAttr("process_json",root,verifiedMission.toString(),reading.toString(),host).toString();
     if(((int[])scopeClass.getMethod("snapshot").invoke(null))[1]!=0)
      throw new IllegalStateException("worker loaded model");
    }
   }else raw=com.chaquo.python.Python.getInstance().getModule(module).callAttr("process_json",root,verifiedMission.toString(),reading.toString(),host).toString();
   if(!host.allowed()||host.foregroundPending())
    return new JSONObject().put("status","PAUSED").put("reason","authorization_or_priority_changed");
   return new JSONObject(raw).put("source","foreground_supervisor").put("observed_at_ms",System.currentTimeMillis());
  }catch(Exception|LinkageError e){
   return new JSONObject().put("status","BLOCKED").put("reason",e.getClass().getSimpleName());
  }finally{profileLock.unlock();}
 }
 private static boolean residentWorkerAvailable(){
  try{Class.forName("co.wataboo.triade.standalone.ResidentModelScope",false,Monitor.class.getClassLoader());return true;}
  catch(ClassNotFoundException|LinkageError absent){return false;}
 }
 private JSONObject sharedMetabolism(JSONObject reading,long epoch,String token)throws JSONException{
  JSONObject base=new JSONObject().put("execution_authorized",false).put("remaining_rest_known",false);
  if(!residentWorkerAvailable()||!com.chaquo.python.Python.isStarted())
   return base.put("status","UNAVAILABLE").put("reason","profile_unavailable");
  if(!tryResidentProfileTurn())
   return base.put("status","PAUSED").put("reason","interactive_priority");
  try{
   MaintenanceHost host=new MaintenanceHost(this,token,epoch,reading);
   if(!host.allowed()||host.foregroundPending())
    return base.put("status","PAUSED").put("reason","authority_or_priority");
   String path=new java.io.File(getFilesDir(),"resident-metabolism-v1/runner-rest.json").getAbsolutePath();
   String raw=com.chaquo.python.Python.getInstance().getModule("pv29_metabolic_coordination")
    .callAttr("review_json",path,host.readResources(),host).toString();
   if(!host.allowed()||host.foregroundPending())
    return base.put("status","PAUSED").put("reason","authority_or_priority");
   return new JSONObject(raw).put("observed_at_ms",System.currentTimeMillis());
  }catch(Exception|LinkageError e){
   return base.put("status","BLOCKED").put("reason","review_unavailable");
  }finally{profileLock.unlock();}
 }
 private JSONObject governorDecision(JSONObject reading)throws JSONException{
  try{
   if(!authorizedInProcess||!requested(this)||!com.chaquo.python.Python.isStarted())
    return new JSONObject().put("status","PAUSED").put("reason","authorization_unavailable");
   String result=com.chaquo.python.Python.getInstance().getModule("mobile_governor").callAttr("admission_json",reading.toString()).toString();
   return new JSONObject(result).put("source","android_native_sensors").put("observed_at_ms",System.currentTimeMillis());
  }catch(Exception|LinkageError e){
   return new JSONObject().put("status","BLOCKED").put("reason",e.getClass().getSimpleName());
  }
 }
 static synchronized JSONArray recent(Context c){try{return new JSONArray(c.getSharedPreferences("local_supervisor",0).getString("history","[]"));}catch(Exception e){return new JSONArray();}}
 static synchronized void record(Context c,JSONObject item){try{JSONArray old=recent(c),next=new JSONArray();for(int i=Math.max(0,old.length()-47);i<old.length();i++)next.put(old.getJSONObject(i));next.put(item);c.getSharedPreferences("local_supervisor",0).edit().putString("history",next.toString()).apply();}catch(Exception ignored){}}
 private Notification notification(String detail){
  PendingIntent open=PendingIntent.getActivity(this,2,new Intent(this,MainActivity.class),PendingIntent.FLAG_IMMUTABLE|PendingIntent.FLAG_UPDATE_CURRENT);
  PendingIntent stop=PendingIntent.getService(this,1,new Intent(this,Monitor.class).setAction("STOP"),PendingIntent.FLAG_IMMUTABLE|PendingIntent.FLAG_UPDATE_CURRENT);
  return new Notification.Builder(this,"triade_monitor").setSmallIcon(R.drawable.logo).setContentTitle("Tríade • Supervisor local").setContentText(detail).setOngoing(true).setContentIntent(open).addAction(new Notification.Action.Builder(null,"Detener",stop).build()).build();
 }
 @Override public void onCreate(){
  super.onCreate();
  NotificationManager n=getSystemService(NotificationManager.class);
  n.createNotificationChannel(new NotificationChannel("triade_monitor","Supervisor Tríade",NotificationManager.IMPORTANCE_LOW));
  startForeground(11,notification("Iniciando observación de recursos"));
  synchronized(SESSION_LOCK){running=true;snapshot="{}";}
  overlay=new ResidentOverlay(this);overlay.start();
  rustResident=ResidentRust.create(this);
  executor=Executors.newSingleThreadScheduledExecutor();
  synchronized(SESSION_LOCK){instance=this;}
  heartbeatTask=executor.scheduleWithFixedDelay(()->{try{
   if(!requested(this)){stopSelf();return;}
   if(!automaticWorkAllowed(this))return;
   final long sampleEpoch;
   final String sampleToken;
   synchronized(SESSION_LOCK){sampleEpoch=sessionEpoch;sampleToken=bodegaToken;}
   resetResidentObservationsIfEpochChanged(sampleEpoch);
   long sampleStart=SystemClock.elapsedRealtimeNanos();
   JSONObject j=new JSONObject();
   j.put("timestamp",System.currentTimeMillis()).put("elapsed",SystemClock.elapsedRealtime());
   ActivityManager.MemoryInfo m=new ActivityManager.MemoryInfo();
   getSystemService(ActivityManager.class).getMemoryInfo(m);
   long pssKiB=Debug.getPss(),ramMiB=m.availMem/1048576;
   j.put("ramMiB",ramMiB).put("lowMemory",m.lowMemory).put("processPssMiB",pssKiB/1024.0);
   j.put("resourceTrend",resourceTrend.sample(sampleEpoch,SystemClock.elapsedRealtime(),
    android.os.Process.getElapsedCpuTime(),pssKiB,ramMiB));
   PowerManager p=getSystemService(PowerManager.class);
   j.put("powerSave",p.isPowerSaveMode());int t=Build.VERSION.SDK_INT>=29?p.getCurrentThermalStatus():-1;j.put("thermal",t);
   j.put("admission",m.lowMemory||m.availMem<1536L*1048576||t>=3?"blocked":"resource_limits_ok");
   j.put("scope","resource_heartbeat_only");
   Intent battery=registerReceiver(null,new IntentFilter(Intent.ACTION_BATTERY_CHANGED));
   int level=battery==null?-1:battery.getIntExtra(BatteryManager.EXTRA_LEVEL,-1);
   int scale=battery==null?-1:battery.getIntExtra(BatteryManager.EXTRA_SCALE,-1);
   int plugged=battery==null?-1:battery.getIntExtra(BatteryManager.EXTRA_PLUGGED,-1);
   j.put("batteryPercent",level>=0&&scale>0?100.0*level/scale:-1);
   j.put("charging",plugged<0?JSONObject.NULL:plugged>0);
   j.put("diskGiB",getFilesDir().getUsableSpace()/1073741824.0);
   j.put("cpuCount",Runtime.getRuntime().availableProcessors());
   long sampleFinish=SystemClock.elapsedRealtimeNanos();
   JSONObject restReading=new JSONObject(j.toString()).put("clock","android_elapsed_realtime_nanos").put("scope","android_app_process").put("sampleStartedElapsedNanos",sampleStart).put("sampleFinishedElapsedNanos",sampleFinish);
   j.put("adaptive_rest",adaptiveRest(restReading,sampleEpoch));
   j.put("sharedMetabolism",sharedMetabolism(j,sampleEpoch,sampleToken));
   long elapsed=SystemClock.elapsedRealtime();
   if(!authorizedInProcess){
    metabolic=new JSONObject().put("status","PAUSED").put("reason","session_not_restored");
    governor=new JSONObject().put("status","PAUSED").put("reason","session_not_restored");
    mission=new JSONObject().put("status","PAUSED").put("reason","session_not_restored");
    qualia=new JSONObject().put("status","PAUSED").put("reason","session_not_restored");
    life=new JSONObject().put("status","PAUSED").put("reason","session_not_restored");
   }else if(elapsed-lastMetabolicAttempt>=60000L){
    lastMetabolicAttempt=elapsed;
    metabolic=metabolicTick();
    governor=governorDecision(j);
    if(!"PASS".equals(governor.optString("status"))){
     mission=new JSONObject().put("status","BLOCKED").put("reason","governor:"+governor.optString("reason")).put("observed_at_ms",System.currentTimeMillis());
     qualia=new JSONObject().put("status","BLOCKED").put("reason","governor_denied");
     life=new JSONObject().put("status","BLOCKED").put("reason","governor_denied");
    }else if("PASS".equals(metabolic.optString("status"))&&elapsed-lastMissionAttempt>=300000L){
     mission=maintenanceMission(j,metabolic.getInt("cycle_id"),sampleEpoch,sampleToken);
     if(!"PAUSED".equals(mission.optString("status")))lastMissionAttempt=elapsed;
     if("PASS".equals(mission.optString("status"))&&mission.optBoolean("mission_verified",false)){
      qualia=observeVerifiedMission("resident_qualia",j,mission,sampleEpoch,sampleToken);
      life="PASS".equals(qualia.optString("status"))?observeVerifiedMission("resident_life",j,mission,sampleEpoch,sampleToken):new JSONObject().put("status","BLOCKED").put("reason","qualia_not_verified");
      if(CANONICAL_MAINTENANCE_PREVIEW){
       canonicalPreview=canonicalMaintenancePreview(metabolic.getInt("cycle_id"),sampleEpoch,sampleToken);
       canonicalQualia=new JSONObject().put("status","PAUSED").put("reason","canonical_mission_unverified");
       canonicalLife=new JSONObject().put("status","PAUSED").put("reason","canonical_qualia_unverified");
       canonicalFormation=new JSONObject().put("status","PAUSED").put("reason","canonical_life_unverified");
       canonicalFormationBodega=new JSONObject().put("status","PAUSED").put("reason","canonical_formation_unverified");
       if("PASS".equals(canonicalPreview.optString("status"))&&canonicalPreview.optBoolean("mission_verified")){
        canonicalQualia=observeCanonicalPreview("resident_qualia",canonicalPreview,sampleEpoch,sampleToken);
        if("PASS".equals(canonicalQualia.optString("status")))
         canonicalLife=observeCanonicalPreview("resident_life",canonicalPreview,sampleEpoch,sampleToken);
        if("PASS".equals(canonicalLife.optString("status")))
         canonicalFormation=observeCanonicalPreview("canonical_resident_formation",canonicalPreview,sampleEpoch,sampleToken);
        if("PASS".equals(canonicalFormation.optString("status")))
         canonicalFormationBodega=observeCanonicalPreview("canonical_formation_bodega",canonicalPreview,sampleEpoch,sampleToken);

       }
      }
     }else{
      qualia=new JSONObject().put("status","PAUSED").put("reason","mission_not_verified");
      life=new JSONObject().put("status","PAUSED").put("reason","mission_not_verified");
     }
    }
    // Historical archive recovery follows the 60s metabolic heartbeat, not
    // the 300s mission dispatch cadence. No new mission or lesson is issued.
    if(CANONICAL_MAINTENANCE_PREVIEW&&"PASS".equals(governor.optString("status"))&&
       "PASS".equals(metabolic.optString("status"))){
     JSONObject origin=canonicalFormationBodega.optJSONObject("origin");
     int currentCycle=metabolic.getInt("cycle_id");
     if(!"PASS".equals(canonicalFormationBodega.optString("status"))||
        origin==null||origin.optInt("cycle_id")!=currentCycle){
      java.io.File candidate=new java.io.File(getFilesDir(),"resident-metabolism-v1/formation-observations/candidate-v1.sqlite3");
      if(candidate.isFile())
       canonicalFormationBodega=observeCanonicalPreview("canonical_formation_bodega",null,sampleEpoch,sampleToken)
        .put("recovery_cycle_id",currentCycle);
     }
    }
   }
   if(!requested(this)||!running||Thread.currentThread().isInterrupted())return;
   if(!authorizedInProcess){metabolic=new JSONObject().put("status","PAUSED").put("reason","session_not_restored");governor=new JSONObject().put("status","PAUSED").put("reason","session_not_restored");}
   if(residentWorkerAvailable()&&authorizedInProcess&&!sampleToken.isEmpty()&&"PASS".equals(mission.optString("status"))&&
      "PASS".equals(qualia.optString("status"))&&elapsed-lastWorkerAttempt>=60000L&&
      (!"PASS".equals(workerObservation.optString("status"))||
       !mission.optString("task_id").equals(workerObservation.optString("task_id")))){
    lastWorkerAttempt=elapsed;
    workerObservation=observeVerifiedMission("resident_worker",j,mission,sampleEpoch,sampleToken);
   }
   if(residentWorkerAvailable()&&authorizedInProcess&&!sampleToken.isEmpty()&&
      "PASS".equals(mission.optString("status"))&&"PASS".equals(workerObservation.optString("status"))&&
      mission.optString("task_id").equals(workerObservation.optString("task_id"))&&
      elapsed-lastRunnerAttempt>=60000L&&(!"PASS".equals(runnerObservation.optString("status"))||
      !mission.optString("task_id").equals(runnerObservation.optString("task_id")))){
    lastRunnerAttempt=elapsed;
    runnerObservation=observeVerifiedMission("resident_runner",j,mission,sampleEpoch,sampleToken);
   }
   bodega=bodegaTick(j);
   if(!requested(this)||!running||Thread.currentThread().isInterrupted())return;
   j.put("bodega",authorizedInProcess&&!bodegaToken.isEmpty()?bodega:new JSONObject().put("status","PAUSED").put("reason","session_not_restored"));
   if(authorizedInProcess&&!bodegaToken.isEmpty())
    j.put("bloodEngine",co.wataboo.triade.standalone.BloodEngineObservation.read());
   j.put("modelAcquisition",authorizedInProcess
    ?co.wataboo.triade.standalone.ModelAcquisition.observation()
    :new JSONObject().put("state","unknown").put("reason","session_not_restored")
      .put("authorizesDownload",false).put("authorizesInference",false));
   JSONObject rust=co.wataboo.triade.rustcore.RustObservation.observe(m.availMem/1048576,t,authorizedInProcess&&!bodegaToken.isEmpty());
   String rustToken=bodegaToken;
   rust.put("resident",residentRustStep(rustToken,sampleEpoch));
   if(!authorizedInProcess||rustToken.isEmpty()||!rustToken.equals(bodegaToken))rust.remove("resident");
   if(!running||!requested(this))return;
   j.put("rustCore",rust);
   j.put("metabolic",metabolic);
   j.put("governor",governor);
   j.put("mission",authorizedInProcess?mission:new JSONObject().put("status","PAUSED").put("reason","session_not_restored"));
   boolean canonicalVisible=authorizedInProcess&&!sampleToken.isEmpty()&&CANONICAL_MAINTENANCE_PREVIEW;
   j.put("canonicalMaintenance",canonicalVisible?canonicalPreview:new JSONObject().put("status","PAUSED").put("reason","preview_disabled_or_unauthorized"));
   j.put("canonicalQualia",canonicalVisible?canonicalQualia:new JSONObject().put("status","PAUSED").put("reason","preview_disabled_or_unauthorized"));
   j.put("canonicalLife",canonicalVisible?canonicalLife:new JSONObject().put("status","PAUSED").put("reason","preview_disabled_or_unauthorized"));
   j.put("canonicalFormation",canonicalVisible?canonicalFormation:new JSONObject().put("status","PAUSED").put("reason","preview_disabled_or_unauthorized"));
   j.put("canonicalFormationBodega",canonicalVisible?canonicalFormationBodega:new JSONObject().put("status","PAUSED").put("reason","preview_disabled_or_unauthorized"));
   j.put("qualia",authorizedInProcess?qualia:new JSONObject().put("status","PAUSED").put("reason","session_not_restored"));
   j.put("life",authorizedInProcess?life:new JSONObject().put("status","PAUSED").put("reason","session_not_restored"));
   j.put("workerObservation",authorizedInProcess&&!sampleToken.isEmpty()?workerObservation:new JSONObject().put("status","PAUSED").put("reason","session_not_restored"));
   j.put("runnerObservation",authorizedInProcess&&!sampleToken.isEmpty()?runnerObservation:new JSONObject().put("status","PAUSED").put("reason","session_not_restored"));
   synchronized(SESSION_LOCK){
    if(instance!=this||!running||!requested(this)||sampleEpoch!=sessionEpoch)return;
    j.put("session_epoch",sampleEpoch);
    snapshot=j.toString();
    JSONObject historyItem=new JSONObject(j.toString());historyItem.remove("bodega");record(this,historyItem);
   }
   n.notify(11,notification("RAM libre "+j.optLong("ramMiB")+" MiB · "+(j.optString("admission").equals("blocked")?"Límite preventivo":"Vigilancia activa")));
  }catch(Exception e){android.util.Log.w("TriadeSupervisor","Resource heartbeat failed");}},0,30,TimeUnit.SECONDS);
 }
 @Override public int onStartCommand(Intent intent,int flags,int startId){
  if((intent!=null&&"STOP".equals(intent.getAction()))||!requested(this)){setRequested(this,false);ResidentOverlay.setRequested(this,false);stopSelf();return START_NOT_STICKY;}
  return START_STICKY;
 }
 @Override public void onDestroy(){synchronized(SESSION_LOCK){running=false;authorizedInProcess=false;if(instance==this)instance=null;revokeBodega();}awakeUntil=0;if(overlay!=null)overlay.close();if(heartbeatTask!=null)heartbeatTask.cancel(false);if(executor!=null){executor.execute(()->rustResident.close());executor.shutdown();}stopForeground(STOP_FOREGROUND_REMOVE);super.onDestroy();}
 @Override public IBinder onBind(Intent intent){return null;}
}
