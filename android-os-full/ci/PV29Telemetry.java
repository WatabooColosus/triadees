package co.wataboo.triade;

import android.app.ActivityManager;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.os.BatteryManager;
import android.os.Build;
import android.os.Debug;
import android.os.PowerManager;
import android.os.SystemClock;
import org.json.JSONObject;

/** Instrumentation-only process measurements, never a hardware attribution. */
final class PV29Telemetry {
 private PV29Telemetry(){}
 static JSONObject sample(Context c)throws Exception{
  long start=SystemClock.elapsedRealtime();
  ActivityManager.MemoryInfo mem=new ActivityManager.MemoryInfo();
  c.getSystemService(ActivityManager.class).getMemoryInfo(mem);
  PowerManager power=c.getSystemService(PowerManager.class);
  Intent battery=c.registerReceiver(null,new IntentFilter(Intent.ACTION_BATTERY_CHANGED));
  int level=battery==null?-1:battery.getIntExtra(BatteryManager.EXTRA_LEVEL,-1);
  int scale=battery==null?-1:battery.getIntExtra(BatteryManager.EXTRA_SCALE,-1);
  int temp=battery==null?Integer.MIN_VALUE:battery.getIntExtra(BatteryManager.EXTRA_TEMPERATURE,Integer.MIN_VALUE);
  int thermal=Build.VERSION.SDK_INT>=29?power.getCurrentThermalStatus():-1;
  long pss=Debug.getPss(),end=SystemClock.elapsedRealtime();
  return new JSONObject().put("elapsed_ms",end).put("sample_duration_ms",end-start)
   .put("process_cpu_ms",android.os.Process.getElapsedCpuTime())
   .put("process_pss_kib",pss>0?pss:JSONObject.NULL)
   .put("available_ram_mib",mem.availMem/1048576.0)
   .put("total_ram_mib",mem.totalMem/1048576.0)
   .put("low_memory",mem.lowMemory).put("power_save",power.isPowerSaveMode())
   .put("thermal_status",thermal>=0?thermal:JSONObject.NULL)
   .put("battery_percent",level>=0&&scale>0&&level<=scale?100.0*level/scale:JSONObject.NULL)
   .put("battery_temperature_c",temp!=Integer.MIN_VALUE?temp/10.0:JSONObject.NULL);
 }
 static JSONObject interval(JSONObject a,JSONObject b)throws Exception{
  long wall=b.getLong("elapsed_ms")-a.getLong("elapsed_ms");
  long cpu=b.getLong("process_cpu_ms")-a.getLong("process_cpu_ms");
  if(wall<0||cpu<0)throw new IllegalArgumentException("discontinuous process sample");
  return new JSONObject().put("elapsed_ms",wall).put("process_cpu_delta_ms",cpu)
   .put("cpu_core_equivalent",wall>0?cpu/(double)wall:JSONObject.NULL)
   .put("process_pss_delta_kib",a.isNull("process_pss_kib")||b.isNull("process_pss_kib")
      ?JSONObject.NULL:b.getLong("process_pss_kib")-a.getLong("process_pss_kib"))
   .put("available_ram_delta_mib",b.getDouble("available_ram_mib")-a.getDouble("available_ram_mib"))
   .put("model_memory_attributed",false).put("energy_measured",false);
 }
 static JSONObject report(JSONObject a,JSONObject b,JSONObject result,org.json.JSONArray calls)throws Exception{
  return new JSONObject().put("scope","android_instrumentation_process")
   .put("physical_device_verified",false).put("production",false)
   .put("model_calls",calls).put("before",a).put("after_release",b)
   .put("interval",interval(a,b)).put("runner",result)
   .put("rest_recovery_measured",false).put("gpu_inference_measured",false)
   .put("peak_memory_measured",false);
 }
}
