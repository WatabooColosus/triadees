package co.wataboo.triade;

import android.app.*;
import android.content.*;
import android.os.*;
import java.util.concurrent.*;
import org.json.*;

/** User-authorized foreground resource heartbeat. No model generation or sensor recording. */
public final class Monitor extends Service {
 static volatile boolean running=false;
 static volatile String snapshot="{}";
 static volatile long awakeUntil=0;
 private ScheduledExecutorService executor;
 private ResidentOverlay overlay;
 static boolean requested(Context c){return c.getSharedPreferences("local_supervisor",0).getBoolean("enabled",false);}
 static void setRequested(Context c,boolean enabled){c.getSharedPreferences("local_supervisor",0).edit().putBoolean("enabled",enabled).commit();}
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
  running=true;
  overlay=new ResidentOverlay(this);overlay.start();
  executor=Executors.newSingleThreadScheduledExecutor();
  executor.scheduleWithFixedDelay(()->{try{
   if(!requested(this)){stopSelf();return;}
   JSONObject j=new JSONObject();
   j.put("timestamp",System.currentTimeMillis()).put("elapsed",SystemClock.elapsedRealtime());
   ActivityManager.MemoryInfo m=new ActivityManager.MemoryInfo();
   getSystemService(ActivityManager.class).getMemoryInfo(m);
   j.put("ramMiB",m.availMem/1048576).put("lowMemory",m.lowMemory).put("processPssMiB",Debug.getPss()/1024.0);
   PowerManager p=getSystemService(PowerManager.class);
   j.put("powerSave",p.isPowerSaveMode());int t=Build.VERSION.SDK_INT>=29?p.getCurrentThermalStatus():-1;j.put("thermal",t);
   NativeModelLifecycle.Observation o=NativeModelLifecycle.observe();
   String health=NativeHealth.classify(m.lowMemory,m.availMem/1048576,t,o.phase,o.ageMillis());
   j.put("admission",t<0||m.lowMemory||m.availMem<1536L*1048576||t>=3?"blocked":"resource_limits_ok");
   j.put("nativeHealth",health).put("nativeModelMetabolism",HardwareAudit.nativeModelObservation());
   j.put("scope","resource_heartbeat_only").put("inferenceAuthorized",false);
   snapshot=j.toString();record(this,j);
   n.notify(11,notification("RAM libre "+j.optLong("ramMiB")+" MiB · "+NativeHealth.label(health)));
  }catch(Exception e){android.util.Log.w("TriadeSupervisor","Resource heartbeat failed");}},0,30,TimeUnit.SECONDS);
 }
 @Override public int onStartCommand(Intent intent,int flags,int startId){
  if((intent!=null&&"STOP".equals(intent.getAction()))||!requested(this)){setRequested(this,false);ResidentOverlay.setRequested(this,false);stopSelf();return START_NOT_STICKY;}
  return START_STICKY;
 }
 @Override public void onDestroy(){running=false;awakeUntil=0;if(overlay!=null)overlay.close();if(executor!=null)executor.shutdownNow();stopForeground(STOP_FOREGROUND_REMOVE);super.onDestroy();}
 @Override public IBinder onBind(Intent intent){return null;}
}
