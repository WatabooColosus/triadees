package co.wataboo.triade;

import android.app.ActivityManager;
import android.content.Context;
import android.net.ConnectivityManager;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.os.BatteryManager;
import android.os.Build;
import android.os.PowerManager;
import android.os.SystemClock;
import java.io.IOException;

/** Public Android sensor snapshot. Unknown measurements never authorize a transfer. */
final class NativeModelResources implements NativeModelLifecycle.Resources {
 private final Context context;
 NativeModelResources(Context context){this.context=context.getApplicationContext();}
 @Override public NativeModelLifecycle.Sample current()throws IOException{
  long started=SystemClock.elapsedRealtime();
  try{
   ActivityManager am=context.getSystemService(ActivityManager.class);
   BatteryManager battery=context.getSystemService(BatteryManager.class);
   PowerManager power=context.getSystemService(PowerManager.class);
   ConnectivityManager connectivity=context.getSystemService(ConnectivityManager.class);
   if(am==null||battery==null||power==null||connectivity==null)throw new IOException("android_service_unavailable");
   ActivityManager.MemoryInfo info=new ActivityManager.MemoryInfo();am.getMemoryInfo(info);
   int pct=battery.getIntProperty(BatteryManager.BATTERY_PROPERTY_CAPACITY);
   int thermal=Build.VERSION.SDK_INT>=29?power.getCurrentThermalStatus():-1;
   Network network=connectivity.getActiveNetwork();
   NetworkCapabilities caps=network==null?null:connectivity.getNetworkCapabilities(network);
   boolean valid=caps!=null&&caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET)&&caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED);
   boolean metered=connectivity.isActiveNetworkMetered();
   long disk=context.getFilesDir().getUsableSpace();
   return new NativeModelLifecycle.Sample(SystemClock.elapsedRealtime()-started,disk,info.availMem/(1024L*1024L),pct,thermal,info.lowMemory,metered,valid);
  }catch(RuntimeException e){throw new IOException("android_telemetry_unavailable",e);}
 }
}
