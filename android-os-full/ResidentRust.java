package co.wataboo.triade;

import android.app.ActivityManager;
import android.content.*;
import android.os.*;
import java.io.File;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.function.BooleanSupplier;
import org.json.JSONObject;
import org.json.JSONException;

/** Subordinate Rust runtime of the existing Monitor. No service, timer,
 * profile store, model access or learning authorization of its own. */
final class ResidentRust {
 private static final Object LOCK=new Object();
 private static ResidentRust owner;
 private final Context context;
 private byte[] root;
 private long cycle;
 private ResidentRust(Context c){context=c.getApplicationContext();}
 static ResidentRust create(Context c){return new ResidentRust(c);}
 private native long pulseNative(byte[] path,int op,long now,long ram,int thermal,int battery,int plugged,boolean low);
 private static native long[] dashboardNative(byte[] path);
 private static native long[] needsNative(byte[] path,boolean authorized);
 private static native long[] routeNative(byte[] path,byte[] question,boolean authorized);
 long[] preview(String question,BooleanSupplier permit){
  synchronized(LOCK){
   if(owner!=this||root==null||!permit.getAsBoolean()||question==null)return null;
   byte[] input=question.getBytes(StandardCharsets.UTF_8);
   if(input.length==0||input.length>512||question.indexOf(0)>=0)return null;
   try{
    ActivityManager.MemoryInfo m=new ActivityManager.MemoryInfo();
    context.getSystemService(ActivityManager.class).getMemoryInfo(m);
    PowerManager power=context.getSystemService(PowerManager.class);
    int thermal=Build.VERSION.SDK_INT>=29?power.getCurrentThermalStatus():-1;
    if(m.lowMemory||m.availMem<1536L*1048576||thermal<0||thermal>=3||power.isPowerSaveMode()||!permit.getAsBoolean())return null;
    long[] result=routeNative(root,input,true);
    if(!permit.getAsBoolean()||result==null||result.length!=5||result[0]<10||result[0]>15||result[1]<0||result[2]<0||result[2]>2||result[3]!=0||result[4]!=0)return null;
    if((result[0]==11||result[0]==12)!=(result[1]>0))return null;
    if((result[0]==15)!=(result[2]!=0))return null;
    return result;
   }catch(RuntimeException|LinkageError e){return null;}
  }
 }
 private static native int curriculumNative(byte[] path,int id,boolean authorized,long now,long sampled,long ram,int thermal,int battery,int plugged,boolean low);
 int teach(int id,BooleanSupplier permit){
  synchronized(LOCK){
   if(owner!=this||root==null||!permit.getAsBoolean())return -1;
   if(id!=1&&id!=2)return -2;
   try{
    long sampled=SystemClock.elapsedRealtime();
    ActivityManager.MemoryInfo m=new ActivityManager.MemoryInfo();
    context.getSystemService(ActivityManager.class).getMemoryInfo(m);
    PowerManager power=context.getSystemService(PowerManager.class);
    Intent battery=context.registerReceiver(null,new IntentFilter(Intent.ACTION_BATTERY_CHANGED));
    int level=battery==null?-1:battery.getIntExtra(BatteryManager.EXTRA_LEVEL,-1);
    int scale=battery==null?-1:battery.getIntExtra(BatteryManager.EXTRA_SCALE,-1);
    int plug=battery==null?-1:battery.getIntExtra(BatteryManager.EXTRA_PLUGGED,-1);
    int percent=level>=0&&scale>0?(int)(100L*level/scale):-1;
    int thermal=Build.VERSION.SDK_INT>=29?power.getCurrentThermalStatus():-1;
    if(power.isPowerSaveMode()||context.getFilesDir().getUsableSpace()<2L*1073741824||plug<=0)return -5;
    if(!permit.getAsBoolean())return -1;
    return curriculumNative(root,id,true,SystemClock.elapsedRealtime(),sampled,m.availMem/1048576,thermal,percent,1,m.lowMemory);
   }catch(Exception|LinkageError e){return -3;}
  }
 }
 private long[] platformReading(){
  ActivityManager manager=context.getSystemService(ActivityManager.class);
  if(manager==null)return null;
  ActivityManager.MemoryInfo m=new ActivityManager.MemoryInfo();
  manager.getMemoryInfo(m);
  return new long[]{SystemClock.elapsedRealtime(),m.availMem/1024L};
 }
 private void prepare() throws Exception{
  System.loadLibrary("triade_private_ontology");
  File parent=context.getNoBackupFilesDir().getCanonicalFile();
  File dir=new File(parent,"rust-resident-v132");
  if(!dir.isDirectory()&&!dir.mkdir())throw new java.io.IOException("private root");
  if(Files.isSymbolicLink(dir.toPath())||!dir.getCanonicalFile().equals(dir))throw new java.io.IOException("invalid root");
  File[] entries=dir.listFiles();
  if(entries==null)throw new java.io.IOException("root unavailable");
  for(File entry:entries)if(Files.isSymbolicLink(entry.toPath())||!entry.isFile())throw new java.io.IOException("invalid entry");
  root=dir.getAbsolutePath().getBytes(StandardCharsets.UTF_8);
 }
 private long pulse(int op){return pulseNative(root,op,0,0,0,0,0,false);}
 private JSONObject base() throws JSONException{
  return new JSONObject().put("scope","resident_rust_observer_v132")
   .put("scheduler","existing_android_monitor").put("modelCalls",0)
   .put("authorizesLearning",false).put("authorizesMissions",false)
   .put("personalMemoryConnected",false);
 }
 JSONObject step(BooleanSupplier permitted,JSONObject governor) throws JSONException{
  synchronized(LOCK){
   JSONObject out=base();
   if(!permitted.getAsBoolean()||!"PASS".equals(governor.optString("status"))){
    closeLocked();return out.put("status","PAUSED").put("reason","session_or_governor");
   }
   if(owner!=null&&owner!=this)return out.put("status","PAUSED").put("reason","previous_owner_closing");
   try{
    ActivityManager.MemoryInfo m=new ActivityManager.MemoryInfo();
    context.getSystemService(ActivityManager.class).getMemoryInfo(m);
    PowerManager power=context.getSystemService(PowerManager.class);
    Intent b=context.registerReceiver(null,new IntentFilter(Intent.ACTION_BATTERY_CHANGED));
    int level=b==null?-1:b.getIntExtra(BatteryManager.EXTRA_LEVEL,-1);
    int scale=b==null?-1:b.getIntExtra(BatteryManager.EXTRA_SCALE,-1);
    int plug=b==null?-1:b.getIntExtra(BatteryManager.EXTRA_PLUGGED,-1);
    int battery=level>=0&&scale>0?(int)(100L*level/scale):-1;
    int thermal=Build.VERSION.SDK_INT>=29?power.getCurrentThermalStatus():-1;
    long now=SystemClock.elapsedRealtime();
    if(m.lowMemory||m.availMem<1536L*1048576||thermal<0||thermal>=3||
       battery<0||battery>100||plug<0||(battery<25&&plug==0)||power.isPowerSaveMode()||
       context.getFilesDir().getUsableSpace()<2L*1073741824||!permitted.getAsBoolean()){
     closeLocked();return out.put("status","PAUSED").put("reason","fresh_resource_gate");
    }
    if(owner==null){
     prepare();
     if(!permitted.getAsBoolean())return out.put("status","PAUSED").put("reason","authorization_changed");
     long opened=pulse(0);
     if(opened<=0)return out.put("status","BLOCKED").put("reason","native_open:"+opened);
     owner=this;cycle=opened;
    }
    if(!permitted.getAsBoolean()){closeLocked();return out.put("status","PAUSED").put("reason","authorization_changed");}
    // Never claim the existing Python/llama model residency is known.
    long policy=pulseNative(root,1,now,m.availMem/1048576,thermal,battery,plug>0?1:0,m.lowMemory);
    long next=pulse(3), interruptions=pulse(4);
    long[] counts=dashboardNative(root);
    long[] backlog=needsNative(root,permitted.getAsBoolean());
    if(!permitted.getAsBoolean()){closeLocked();return out.put("status","PAUSED").put("reason","authorization_changed");}
    if(policy<0||next<=cycle||interruptions<0||counts==null||counts.length!=18||counts[0]!=1){
     closeLocked();return out.put("status","BLOCKED").put("reason","native_evidence_invalid");
    }
    cycle=next;
    JSONObject needs=new JSONObject().put("status","UNVERIFIED");
    if(backlog!=null&&backlog.length==8){
     String[] names={"research","vocabulary","conflicts","review","budget","staged","pendingAssessment","interrupted"};
     boolean valid=true;
     for(long value:backlog)if(value<0)valid=false;
     if(valid){
      needs.put("status","OBSERVED").put("schema",1).put("authorizesLearning",false);
      for(int i=0;i<names.length;i++)needs.put(names[i],backlog[i]);
     }
    }
    return out.put("formationBacklog",needs).put("status","OBSERVED").put("cycle",cycle).put("interruptions",interruptions)
      .put("policyCode",policy).put("observed_at_ms",System.currentTimeMillis())
      .put("registered",counts[1]).put("activeNeurons",counts[2]).put("experiences",counts[3])
      .put("relations",counts[5]).put("needs",counts[6]).put("proposals",counts[9])
      .put("reviewedLessons",counts[10]).put("requests",counts[16]);
   }catch(Exception|LinkageError e){
    closeLocked();return out.put("status","BLOCKED").put("reason",e.getClass().getSimpleName());
   }
  }
 }
 private void closeLocked(){
  if(owner!=this)return;
  try{if(pulse(2)==0){owner=null;cycle=0;}}
  catch(RuntimeException|LinkageError ignored){/* keep ownership; fail closed */}
 }
 static boolean isOpen(){synchronized(LOCK){return owner!=null;}}
 void close(){synchronized(LOCK){closeLocked();}}
}
