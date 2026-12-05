package co.wataboo.triade.cognitivelab;
import android.app.*;
import android.content.Intent;
import android.os.*;

public final class PhysiologyService extends Service{
    private static final String CHANNEL="triade-physiology";
    static final String EDUCATE="co.wataboo.triade.cognitivelab.EDUCATE";
    static final String CANCEL_EDUCATION="co.wataboo.triade.cognitivelab.CANCEL_EDUCATION";
    private static final String STOP="co.wataboo.triade.cognitivelab.STOP";
    private HandlerThread thread;
    private Handler worker;
    private CognitiveBridge bridge;
    private volatile boolean active;
    private boolean opened;
    private static volatile long cycles;
    private static volatile String state="stopped";
    static long cycles(){return cycles;}
    static String state(){return state;}
    @Override public void onCreate(){
        super.onCreate();
        NotificationManager nm=getSystemService(NotificationManager.class);
        nm.createNotificationChannel(new NotificationChannel(CHANNEL,"Pulso de Tríade",NotificationManager.IMPORTANCE_LOW));
        Intent stop=new Intent(this,PhysiologyService.class).setAction(STOP);
        PendingIntent pi=PendingIntent.getService(this,1,stop,PendingIntent.FLAG_UPDATE_CURRENT|PendingIntent.FLAG_IMMUTABLE);
        Notification notification=new Notification.Builder(this,CHANNEL)
            .setSmallIcon(android.R.drawable.ic_menu_info_details).setContentTitle("Tríade · Pulso vital")
            .setContentText("Laboratorio activo · sin inferencia automática")
            .setOngoing(true).addAction(new Notification.Action.Builder(null,"Detener",pi).build()).build();
        startForeground(613,notification);
        state="starting";cycles=0;
        thread=new HandlerThread("triade-pulse");thread.start();worker=new Handler(thread.getLooper());
    }
    @Override public int onStartCommand(Intent intent,int flags,int startId){
        if(intent!=null&&STOP.equals(intent.getAction())){stopSelf();return START_NOT_STICKY;}
        if(intent!=null&&(EDUCATE.equals(intent.getAction())||CANCEL_EDUCATION.equals(intent.getAction()))){
            if(!active){stopSelf();return START_NOT_STICKY;}
            final int op=EDUCATE.equals(intent.getAction())?12:14;
            worker.post(()->{if(active&&opened)bridge.call(op,true,"","");});
            return START_NOT_STICKY;
        }
        if(active)return START_NOT_STICKY;
        active=true;
        worker.post(()->{
            try{
                bridge=new CognitiveBridge(getApplicationContext());
                long cycle=bridge.pulse(0);
                if(cycle<=0)throw new IllegalStateException("pulse open "+cycle);
                opened=true;cycles=cycle;state="running";worker.post(tick);
            }catch(Throwable failure){fail();}
        });
        return START_NOT_STICKY;
    }
    private final Runnable tick=new Runnable(){
        @Override public void run(){
            if(!active)return;
            try{
                long policy=bridge.pulse(1);
                long cycle=bridge.pulse(3);
                if(policy<0||cycle<=cycles)throw new IllegalStateException("pulse");
                cycles=cycle;state=policy==0?"running":policy==2?"central_busy":policy==3?"education_blocked":"resource_limited";
                if(active)worker.postDelayed(this,2000);
            }catch(Throwable e){fail();}
        }
    };
    private void fail(){state="failed";active=false;CognitiveBridge.residentControl(1);stopSelf();}
    @Override public void onDestroy(){
        active=false;
        if(worker!=null){
            worker.removeCallbacks(tick);
            worker.post(()->{
                long status=opened?bridge.pulse(2):0;
                // A synchronous call may still own Central. Never mark
                // stopped until the native writer is actually released.
                long deadline=SystemClock.elapsedRealtime()+125000;
                while(status==-3&&SystemClock.elapsedRealtime()<deadline){
                    SystemClock.sleep(200);status=bridge.pulse(2);
                }
                CognitiveBridge.residentControl(1);
                state=status==0?"stopped":"failed";
                thread.quitSafely();
            });
        }
        stopForeground(STOP_FOREGROUND_REMOVE);
        super.onDestroy();
    }
    @Override public IBinder onBind(Intent intent){return null;}
}
