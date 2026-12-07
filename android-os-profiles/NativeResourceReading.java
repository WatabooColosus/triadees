package co.wataboo.triade.standalone;

import android.app.ActivityManager;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.os.BatteryManager;
import android.os.Build;
import android.os.PowerManager;
import android.os.StatFs;
import android.os.SystemClock;
import java.io.BufferedReader;
import java.io.FileReader;
import org.json.JSONObject;

/** Lab sensor snapshot, not an admission decision. Unknown values stay null. */
final class NativeResourceReading {
 private NativeResourceReading(){}
 private static Object load1min(){
  // Android may deny /proc/loadavg to an unprivileged app. Never invent a value.
  try(BufferedReader reader=new BufferedReader(new FileReader("/proc/loadavg"))){
   String line=reader.readLine();
   if(line==null)return JSONObject.NULL;
   double value=Double.parseDouble(line.trim().split("\\s+")[0]);
   return Double.isFinite(value)&&value>=0?value:JSONObject.NULL;
  }catch(java.io.IOException|RuntimeException unavailable){return JSONObject.NULL;}
 }
 static JSONObject collect(Context c)throws Exception{
  if(c==null)throw new IllegalArgumentException("Context required");
  long start=SystemClock.elapsedRealtimeNanos();
  JSONObject out=new JSONObject();
  out.put("clock","android_elapsed_realtime_nanos");
  out.put("scope","android_app_process");
  for(String key:new String[]{"ramMiB","lowMemory","thermal","powerSave",
       "batteryPercent","charging","diskGiB","cpuCount","load1min"})
   out.put(key,JSONObject.NULL);
  ActivityManager manager=c.getSystemService(ActivityManager.class);
  if(manager!=null){
   ActivityManager.MemoryInfo m=new ActivityManager.MemoryInfo();
   manager.getMemoryInfo(m);
   out.put("ramMiB",m.availMem/1048576.0).put("lowMemory",m.lowMemory);
  }
  PowerManager power=c.getSystemService(PowerManager.class);
  if(power!=null){
   out.put("powerSave",power.isPowerSaveMode());
   if(Build.VERSION.SDK_INT>=29){
    int state=power.getCurrentThermalStatus();
    if(state>=0&&state<=6)out.put("thermal",state);
   }
  }
  Intent battery=c.registerReceiver(null,new IntentFilter(Intent.ACTION_BATTERY_CHANGED));
  if(battery!=null){
   int level=battery.getIntExtra(BatteryManager.EXTRA_LEVEL,-1);
   int scale=battery.getIntExtra(BatteryManager.EXTRA_SCALE,-1);
   int plugged=battery.getIntExtra(BatteryManager.EXTRA_PLUGGED,-1);
   if(scale>0&&level>=0&&level<=scale)out.put("batteryPercent",100.0*level/scale);
   // This field means external power connected, as required by canonical admission.
   if(plugged>=0&&(plugged&~15)==0)out.put("charging",plugged!=0);
  }
  StatFs stat=new StatFs(c.getFilesDir().getAbsolutePath());
  out.put("diskGiB",stat.getAvailableBytes()/1073741824.0);
  out.put("cpuCount",Runtime.getRuntime().availableProcessors());
  out.put("load1min",load1min());
  long end=SystemClock.elapsedRealtimeNanos();
  out.put("sampleStartedElapsedNanos",start);
  out.put("sampleFinishedElapsedNanos",end);
  out.put("collectionDurationNanos",end-start);
  // Do not map Java clock to Python monotonic without a verified same-process bridge.
  out.put("sampleMonotonic",JSONObject.NULL);
  return out;
 }
}
