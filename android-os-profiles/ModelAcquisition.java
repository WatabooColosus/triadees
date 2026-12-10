package co.wataboo.triade.standalone;

import android.app.ActivityManager;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.net.ConnectivityManager;
import android.net.NetworkCapabilities;
import android.os.BatteryManager;
import android.os.Build;
import android.os.PowerManager;
import android.os.SystemClock;
import java.io.IOException;
import java.net.URL;
import javax.net.ssl.HttpsURLConnection;

/** Explicit acquisition only. Existing JNI providers never call this class. */
public final class ModelAcquisition {
 private ModelAcquisition(){}
 private static final java.util.concurrent.atomic.AtomicBoolean ACTIVE=new java.util.concurrent.atomic.AtomicBoolean();
 private static final class Observation {
  final String state,model,reason;final long stamp;
  Observation(String s,String m,String r){state=s;model=m;reason=r;stamp=SystemClock.elapsedRealtime();}
 }
 private static volatile Observation last;
 private static void publish(String state,String id,String reason){last=new Observation(state,id,reason);}
 /** Cached diagnostic only; no file access, sensor query or execution authority. */
 public static org.json.JSONObject observation()throws org.json.JSONException{
  Observation o=last;
  long age=o==null?-1:Math.max(0,SystemClock.elapsedRealtime()-o.stamp);
  return new org.json.JSONObject().put("scope","process_local_last_observation")
   .put("state",o==null?"unknown":o.state).put("model",o==null?"":o.model)
   .put("reason",o==null?"not_observed":o.reason).put("ageMillis",age)
   .put("fresh",age>=0&&age<=5000).put("currentFileVerified",false)
   .put("authorizesDownload",false).put("authorizesInference",false);
 }
 static String canonicalPolicy(Context c)throws IOException{
  long started=SystemClock.elapsedRealtime();
  Reading r=read(c);
  String local=policy(r);
  if(!"allowed".equals(local))return local;
  try{
   if(!com.chaquo.python.Python.isStarted())return "canonical_unavailable";
   org.json.JSONObject j=new org.json.JSONObject().put("ramMiB",r.ram)
    .put("diskGiB",r.disk/1073741824.0).put("thermal",r.thermal)
    .put("batteryPercent",r.battery).put("charging",r.charging)
    .put("cpuCount",Runtime.getRuntime().availableProcessors()).put("lowMemory",r.low)
    .put("powerSave",r.saver).put("networkValidated",r.validated)
    .put("metered",r.metered).put("ageMillis",SystemClock.elapsedRealtime()-started);
   String raw=com.chaquo.python.Python.getInstance().getModule("mobile_governor")
    .callAttr("acquisition_admission_json",j.toString()).toString();
   org.json.JSONObject decision=new org.json.JSONObject(raw);
   if(SystemClock.elapsedRealtime()-started>5000)return "telemetry_unavailable";
   return "explicit_model_acquisition_only".equals(decision.optString("scope"))
    &&Boolean.TRUE.equals(decision.opt("download_allowed"))
    &&Boolean.FALSE.equals(decision.opt("model_generation_allowed"))
    &&Boolean.FALSE.equals(decision.opt("full_worker_loop"))?"allowed":"canonical_denied";
  }catch(Exception|LinkageError e){return "canonical_unavailable";}
 }
 public interface Cancellation { boolean cancelled(); }
 static final class Reading {
  final long age,ram,disk;
  final int thermal,battery;
  final boolean low,charging,saver,validated,metered;
  Reading(long age,long ram,long disk,int thermal,int battery,boolean low,boolean charging,boolean saver,boolean validated,boolean metered){
   this.age=age;this.ram=ram;this.disk=disk;this.thermal=thermal;this.battery=battery;this.low=low;this.charging=charging;this.saver=saver;this.validated=validated;this.metered=metered;
  }
 }
 static String policy(Reading r){
  if(r==null||r.age<0||r.age>5000||r.battery<0||r.battery>100||r.thermal<0||r.thermal>6)return "telemetry_unavailable";
  if(r.low||r.ram<1536)return "memory";
  if(r.disk<2L*1073741824)return "disk";
  if(r.thermal!=0)return "thermal";
  if(r.saver||r.battery<25&&!r.charging)return "energy";
  if(!r.validated||r.metered)return "network";
  return "allowed";
 }
 static Reading read(Context context)throws IOException{
  long start=SystemClock.elapsedRealtime();
  try{
   ActivityManager am=context.getSystemService(ActivityManager.class);
   PowerManager pm=context.getSystemService(PowerManager.class);
   ConnectivityManager cm=context.getSystemService(ConnectivityManager.class);
   Intent b=context.registerReceiver(null,new IntentFilter(Intent.ACTION_BATTERY_CHANGED));
   if(am==null||pm==null||cm==null||b==null)throw new IOException("sensor unavailable");
   ActivityManager.MemoryInfo m=new ActivityManager.MemoryInfo();am.getMemoryInfo(m);
   int level=b.getIntExtra(BatteryManager.EXTRA_LEVEL,-1),scale=b.getIntExtra(BatteryManager.EXTRA_SCALE,-1),plug=b.getIntExtra(BatteryManager.EXTRA_PLUGGED,-1);
   if(plug<0||level<0||scale<=0||level>scale)throw new IOException("battery unavailable");
   NetworkCapabilities caps=cm.getNetworkCapabilities(cm.getActiveNetwork());
   boolean valid=caps!=null&&caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET)&&caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED);
   return new Reading(SystemClock.elapsedRealtime()-start,m.availMem/1048576,context.getFilesDir().getUsableSpace(),Build.VERSION.SDK_INT>=29?pm.getCurrentThermalStatus():-1,100*level/scale,m.lowMemory,plug>0,pm.isPowerSaveMode(),valid,cm.isActiveNetworkMetered());
  }catch(RuntimeException e){throw new IOException("sensor unavailable",e);}
 }
 static String modelUrl(VerifiedModelStore.Model model){
  switch(model){
   case QWEN:return "https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/9217f5db79a29953eb74d5343926648285ec7e67/qwen2.5-0.5b-instruct-q4_k_m.gguf";
   case NOMIC:return "https://huggingface.co/nomic-ai/nomic-embed-text-v2-moe-GGUF/resolve/main/nomic-embed-text-v2-moe.Q4_K_M.gguf";
   default:throw new IllegalArgumentException("model");
  }
 }
 static boolean allowed(URL url){
  if(url==null||!"https".equals(url.getProtocol())||url.getUserInfo()!=null||(url.getPort()!=-1&&url.getPort()!=443))return false;
  String h=url.getHost().toLowerCase(java.util.Locale.ROOT);
  return h.equals("huggingface.co")||h.equals("cdn-lfs.huggingface.co")||h.equals("cdn-lfs.hf.co")||h.equals("cdn-lfs-us-1.hf.co")||h.equals("cdn-lfs-eu-1.hf.co")||h.equals("cas-bridge.xethub.hf.co");
 }
 static VerifiedModelStore.Response open(VerifiedModelStore.Model model,long offset)throws IOException{
  if(offset<0||offset>=model.size)throw new IOException("invalid offset");
  URL url=new URL(modelUrl(model));
  for(int redirects=0;redirects<=5;redirects++){
   if(!allowed(url))throw new IOException("redirect denied");
   HttpsURLConnection c=(HttpsURLConnection)url.openConnection();
   boolean transferred=false;
   try{
    c.setInstanceFollowRedirects(false);c.setConnectTimeout(15000);c.setReadTimeout(10000);c.setUseCaches(false);
    c.setRequestProperty("Accept-Encoding","identity");
    if(offset>0)c.setRequestProperty("Range","bytes="+offset+"-");
    int code=c.getResponseCode();
    if(code==301||code==302||code==303||code==307||code==308){
     String location=c.getHeaderField("Location");
     if(location==null||location.length()>8192||redirects==5)throw new IOException("redirect limit");
     url=new URL(url,location);continue;
    }
    if(code!=200&&code!=206)throw new IOException("http status "+code);
    VerifiedModelStore.Response r=new VerifiedModelStore.Response(code,c.getContentLengthLong(),c.getHeaderField("Content-Range"),c.getHeaderField("Content-Encoding"),c.getInputStream(),c::disconnect);
    transferred=true;return r;
   }finally{if(!transferred)c.disconnect();}
  }
  throw new IOException("redirect limit");
 }
 /** A document URI is granted by the Android system picker; no filesystem bypass. */
 public static String importLocal(Context context,String id,android.net.Uri uri,Cancellation cancel)throws Exception{
  if(uri==null||!"content".equals(uri.getScheme())||cancel==null||cancel.cancelled())throw new IOException("authorization_required");
  VerifiedModelStore.Model model;
  if("qwen".equals(id))model=VerifiedModelStore.Model.QWEN;
  else if("nomic".equals(id))model=VerifiedModelStore.Model.NOMIC;
  else throw new IOException("unknown_model");
  if(!ACTIVE.compareAndSet(false,true))throw new IOException("acquisition_busy");
  try{
   Context c=context.getApplicationContext();
   publish("checking",id,"local_import");
   String result=VerifiedModelStore.importLocal(c.getFilesDir(),model.filename,model.size,model.sha,
    ()->c.getContentResolver().openInputStream(uri),cancel::cancelled);
   publish("stored_verified",id,result);return result;
  }catch(Exception|LinkageError e){publish("interrupted",id,"local_import_failed");throw e;}
  finally{ACTIVE.set(false);}
 }
 public static void certifyLocalImport(Context context)throws Exception{VerifiedModelStore.certifyImport(context);}
 public static String diagnosticReason(){
  Observation o=last;
  if(o==null)return "not_observed";
  switch(o.reason){
   case "memory":case "disk":case "thermal":case "energy":case "network":
   case "canonical_denied":case "canonical_unavailable":case "telemetry_unavailable":
   case "transfer_interrupted":case "acquisition_failed":return o.reason;
   default:return "not_observed";
  }
 }
 /** Caller must supply explicit consent and a session-bound cancellation check. */
 public static String acquire(Context context,String id,boolean consent,Cancellation cancel)throws Exception{
  if(!consent||cancel==null||cancel.cancelled())throw new IOException("authorization required");
  VerifiedModelStore.Model model;
  if("qwen".equals(id))model=VerifiedModelStore.Model.QWEN;
  else if("nomic".equals(id))model=VerifiedModelStore.Model.NOMIC;
  else throw new IOException("unknown model");
  if(!ACTIVE.compareAndSet(false,true))throw new IOException("acquisition_busy");
  try{
  publish("checking",id,"verify_cache");
  Context c=context.getApplicationContext();
  final long[] checked={-1};
  final String[] denied={null};
  VerifiedModelStore.Cancellation gate=()->{
   if(cancel.cancelled()||denied[0]!=null)return true;
   // Cache-only requests need no network or sensor admission.
   if(checked[0]<0)return false;
   long now=SystemClock.elapsedRealtime();
   if(now-checked[0]<1000)return false;
   checked[0]=now;
   try{String decision=canonicalPolicy(c);if(!"allowed".equals(decision))denied[0]=decision;
    else publish("acquiring",id,"resource_admitted");}
   catch(IOException|RuntimeException e){denied[0]="telemetry_unavailable";}
   return denied[0]!=null;
  };
  try{
   String result=VerifiedModelStore.acquireExplicit(c,model,offset->{
    String decision=canonicalPolicy(c);
    if(!"allowed".equals(decision)){denied[0]=decision;throw new IOException("resource gate: "+decision);}
    if(cancel.cancelled())throw new IOException("cancelled");
    checked[0]=SystemClock.elapsedRealtime();
    publish("acquiring",id,"resource_admitted");
    return open(model,offset);
   },gate);
   publish("stored_verified",id,result);return result;
  }catch(IOException e){
   if(denied[0]!=null){publish("deferred",id,denied[0]);throw new IOException("resource gate: "+denied[0],e);}
   publish("interrupted",id,"transfer_interrupted");throw e;
  }
  }catch(Exception|LinkageError e){
   if(last==null||"checking".equals(last.state)||"acquiring".equals(last.state))publish("interrupted",id,"acquisition_failed");
   throw e;
  }finally{ACTIVE.set(false);}
 }
}
