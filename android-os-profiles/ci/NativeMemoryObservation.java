package co.wataboo.triade.standalone;

import android.app.ActivityManager;
import android.content.Context;
import android.os.Debug;
import android.os.SystemClock;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.Callable;
import java.util.concurrent.atomic.AtomicBoolean;
import org.json.JSONArray;
import org.json.JSONObject;

/** CI-only observed samples, not a certified working-set bound. */
final class NativeMemoryObservation {
 private static final long INTERVAL_MS=250;
 private static final int LIMIT=2000;
 private NativeMemoryObservation(){}
 private static JSONObject sample(Context context,String phase)throws Exception{
  long start=SystemClock.elapsedRealtimeNanos();
  Debug.MemoryInfo info=new Debug.MemoryInfo();
  Debug.getMemoryInfo(info);
  ActivityManager manager=context.getSystemService(ActivityManager.class);
  if(manager==null)throw new IllegalStateException("Missing memory service");
  ActivityManager.MemoryInfo system=new ActivityManager.MemoryInfo();
  manager.getMemoryInfo(system);
  long end=SystemClock.elapsedRealtimeNanos();
  if(info.getTotalPss()<=0||system.availMem<0||end<start)
   throw new IllegalStateException("Invalid memory observation");
  return new JSONObject().put("phase",phase).put("start_ns",start).put("end_ns",end)
   .put("process_pss_kib",info.getTotalPss()).put("system_available_bytes",system.availMem)
   .put("system_low_memory",system.lowMemory);
 }
 static JSONObject observe(Context context,String model,Callable<String> operation)throws Exception{
  JSONObject before=sample(context,"before");
  List<JSONObject> samples=new ArrayList<>();
  AtomicBoolean stop=new AtomicBoolean(false);
  java.util.concurrent.atomic.AtomicReference<Exception> error=new java.util.concurrent.atomic.AtomicReference<>();
  Thread worker=new Thread(()->{
   try{
    while(!stop.get()){
     if(samples.size()>=LIMIT)throw new IllegalStateException("Memory sample limit");
     samples.add(sample(context,"during"));
     try{Thread.sleep(INTERVAL_MS);}catch(InterruptedException e){if(!stop.get())throw e;}
    }
   }catch(Exception e){error.set(e);}
  },"triade-memory-lab");
  worker.setDaemon(true);
  long start=SystemClock.elapsedRealtimeNanos();
  worker.start();
  String raw;
  try{raw=operation.call();}
  finally{
   stop.set(true);worker.interrupt();worker.join(5000);
   if(worker.isAlive())throw new IllegalStateException("Memory sampler did not stop");
  }
  long end=SystemClock.elapsedRealtimeNanos();
  if(error.get()!=null)throw new IllegalStateException("Memory sampler failed",error.get());
  JSONObject after=sample(context,"after");
  if(samples.isEmpty())throw new IllegalStateException("No in-flight memory samples");
  JSONObject result=new JSONObject(raw);
  if(!"PASS".equals(result.getString("status")))throw new IllegalStateException("Native call failed");
  String expected="qwen".equals(model)?VerifiedModelStore.Model.QWEN.sha:VerifiedModelStore.Model.NOMIC.sha;
  if(!expected.equals(result.getString("model_sha256")))throw new IllegalStateException("Model identity mismatch");
  if("qwen".equals(model)&&result.getInt("generated_tokens")<1)throw new IllegalStateException("No generation");
  if("nomic".equals(model)&&result.getJSONArray("vector").length()!=768)throw new IllegalStateException("No embedding");
  long maximum=Math.max(before.getLong("process_pss_kib"),after.getLong("process_pss_kib"));
  long minimum=Math.min(before.getLong("system_available_bytes"),after.getLong("system_available_bytes"));
  JSONArray observations=new JSONArray().put(before);
  for(JSONObject item:samples){
   maximum=Math.max(maximum,item.getLong("process_pss_kib"));
   minimum=Math.min(minimum,item.getLong("system_available_bytes"));
   observations.put(item);
  }
  observations.put(after);
  return new JSONObject().put("model",model).put("model_sha256",expected)
   .put("scope","android_emulator_cpu").put("physical_device",false)
   .put("working_set_certified",false).put("interval_ms",INTERVAL_MS)
   .put("during_samples",samples.size()).put("call_elapsed_ns",end-start)
   .put("observed_max_process_pss_kib",maximum).put("observed_min_system_available_bytes",minimum)
   .put("observations",observations);
 }
}
