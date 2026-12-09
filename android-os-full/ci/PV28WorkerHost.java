package co.wataboo.triade;

import android.content.Context;
import co.wataboo.triade.standalone.ResidentModelScope;
import com.chaquo.python.Python;
import java.nio.file.Files;
import java.io.File;
import org.json.JSONObject;

/** Instrumentation-only worker. A real native reservation, synthetic telemetry. */
public final class PV28WorkerHost {
 private final Thread owner=Thread.currentThread();
 private boolean permit;
 private boolean foreground;
 private int age;
 public boolean allowed(){
  return permit&&Thread.currentThread()==owner&&!owner.isInterrupted()
   &&Monitor.profileLock.isHeldByCurrentThread();
 }
 public boolean foregroundPending(){return foreground||Monitor.profileLock.hasQueuedThreads();}
 public String readResources()throws Exception{
  return new JSONObject().put("ramMiB",4096).put("diskGiB",10).put("thermal",0)
   .put("batteryPercent",80).put("charging",false).put("cpuCount",8)
   .put("lowMemory",false).put("powerSave",false).put("ageMillis",age).toString();
 }
 private JSONObject step(File root,String key)throws Exception{
  if(!Monitor.tryResidentProfileTurn())return new JSONObject().put("status","profile_busy");
  try{
   ResidentModelScope scope;
   try{scope=ResidentModelScope.open();}
   catch(IllegalStateException busy){return new JSONObject().put("status","model_busy");}
   try(ResidentModelScope held=scope){
    JSONObject result=new JSONObject(Python.getInstance().getModule("pv28_worker_device_probe")
     .callAttr("step",root.getPath(),this,key).toString());
    int[] state=ResidentModelScope.snapshot();
    if(state[1]!=0||state[2]!=0||state[3]!=0||result.getInt("model_calls")!=0)
     throw new AssertionError("observation worker loaded model");
    return result;
   }
  }finally{Monitor.profileLock.unlock();}
 }
 private static void status(JSONObject r,String expected)throws Exception{
  if(!expected.equals(r.getString("status")))throw new AssertionError("worker: "+r);
 }
 static void verify(Context context)throws Exception{
  File root=Files.createTempDirectory(context.getCacheDir().toPath(),"pv28-worker-").toFile();
  PV28WorkerHost host=new PV28WorkerHost();
  try{
   status(host.step(root,"pulse-1"),"deferred");
   if(new File(root,"worker.sqlite3").exists())throw new AssertionError("denied worker wrote database");
   host.permit=true;
   try(ResidentModelScope scope=ResidentModelScope.open()){
    status(host.step(root,"pulse-1"),"model_busy");
   }
   Monitor.profileLock.lock();
   try{status(host.step(root,"pulse-1"),"profile_busy");}
   finally{Monitor.profileLock.unlock();}
   host.foreground=true;
   status(host.step(root,"pulse-1"),"deferred");
   host.foreground=false;
   host.age=5001;
   status(host.step(root,"pulse-1"),"deferred");
   host.age=0;
   JSONObject first=host.step(root,"pulse-1");
   status(first,"observed");
   if(first.getInt("cycle")!=1)throw new AssertionError("first pulse");
   JSONObject repeat=host.step(root,"pulse-1");
   status(repeat,"idle");
   if(repeat.getInt("cycle")!=1||!repeat.getString("task_id").equals(first.getString("task_id")))
    throw new AssertionError("duplicate pulse");
   JSONObject next=host.step(root,"pulse-2");
   status(next,"observed");
   if(next.getInt("cycle")!=2)throw new AssertionError("persistent pulse");
   host.permit=false;
   status(host.step(root,"pulse-3"),"deferred");
   if(ResidentModelScope.snapshot()[0]!=0||Monitor.profileLock.isLocked())
    throw new AssertionError("worker reservation leaked");
  }finally{
   File[] children=root.listFiles();
   if(children!=null)for(File child:children)Files.deleteIfExists(child.toPath());
   Files.deleteIfExists(root.toPath());
  }
 }
}
