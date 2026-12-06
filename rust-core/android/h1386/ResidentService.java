package co.wataboo.triade.h1386;
import android.app.*;
import android.content.Intent;
import android.os.*;
public final class ResidentService extends Service {
 static volatile Bridge bridge;
 static volatile long cycles;
 static volatile String state="stopped";
 private HandlerThread thread;private Handler worker;private volatile boolean active;
 @Override public IBinder onBind(Intent i){return null;}
 @Override public void onCreate(){
  super.onCreate();
  NotificationManager nm=getSystemService(NotificationManager.class);
  nm.createNotificationChannel(new NotificationChannel("resident","Tríade laboratory",NotificationManager.IMPORTANCE_LOW));
  startForeground(613,new Notification.Builder(this,"resident").setContentTitle("Tríade experimental").setSmallIcon(android.R.drawable.ic_dialog_info).setOngoing(true).build());
  thread=new HandlerThread("triade-resident");thread.start();worker=new Handler(thread.getLooper());
 }
 @Override public int onStartCommand(Intent i,int flags,int id){
  if(i==null||!"START_LAB".equals(i.getAction())){stopSelf();return START_NOT_STICKY;}
  if(active)return START_NOT_STICKY;
  active=true;state="starting";
  worker.post(()->{
   try{bridge=new Bridge(this);cycles=bridge.pulse(0);if(cycles<=0)throw new IllegalStateException("open "+cycles);state="running";worker.post(tick);}
   catch(Exception e){state="failed:"+e;active=false;stopSelf();}
  });
  return START_NOT_STICKY;
 }
 private final Runnable tick=new Runnable(){public void run(){
  if(!active)return;
  long policy=bridge.pulse(1);
  if(policy<0){state="failed:pulse "+policy;active=false;stopSelf();return;}
  cycles=bridge.pulse(3);if(active)worker.postDelayed(this,2000);
 }};
 @Override public void onDestroy(){
  active=false;worker.removeCallbacks(tick);
  worker.post(()->{try{if(bridge!=null&&"running".equals(state)){long n=bridge.pulse(2);state=n==0?"stopped":"failed:stop "+n;}}finally{bridge=null;thread.quitSafely();}});
  stopForeground(STOP_FOREGROUND_REMOVE);super.onDestroy();
 }
}
