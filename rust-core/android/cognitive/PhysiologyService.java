package co.wataboo.triade.cognitivelab;
import android.app.*;
import android.content.Intent;
import android.os.*;

public final class PhysiologyService extends Service{
    private static final String CHANNEL="triade-physiology";
    static final String EDUCATE="co.wataboo.triade.cognitivelab.EDUCATE";
    static final String CANCEL_EDUCATION="co.wataboo.triade.cognitivelab.CANCEL_EDUCATION";
    static final String SHOW_PRESENCE="co.wataboo.triade.cognitivelab.SHOW_PRESENCE";
    static final String HIDE_PRESENCE="co.wataboo.triade.cognitivelab.HIDE_PRESENCE";
    private PresenceWindow presence;
    private static volatile boolean presenceVisible;
    static boolean presenceVisible(){return presenceVisible;}
    static void presenceChanged(boolean visible){presenceVisible=visible;}
    static final String WITHDRAW_CURRICULUM="co.wataboo.triade.cognitivelab.WITHDRAW_CURRICULUM";
    static final String HARDWARE_REVIEW="co.wataboo.triade.cognitivelab.HARDWARE_REVIEW";
    private static volatile String hardwareAdvice="Sin revisión solicitada";
    static String hardwareAdvice(){return hardwareAdvice;}
    static final String CURRICULUM="co.wataboo.triade.cognitivelab.CURRICULUM";
    static final String ONBOARD="co.wataboo.triade.cognitivelab.ONBOARD";
    private static volatile boolean onboardingPending;
    private static volatile String onboardingResult="Sin hipótesis enviada";
    static boolean onboardingPending(){return onboardingPending;}
    static String onboardingResult(){return onboardingResult;}
    private static volatile long curriculumCompletion;
    static long curriculumCompletion(){return curriculumCompletion;}
    static final String DIAGNOSTIC="co.wataboo.triade.cognitivelab.DIAGNOSTIC";
    private static volatile boolean diagnosticPending;
    private static volatile String diagnosticResult="Sin diagnóstico solicitado en esta sesión";
    static boolean diagnosticPending(){return diagnosticPending;}
    static String diagnosticResult(){return diagnosticResult;}
    static final String QUERY="co.wataboo.triade.cognitivelab.QUERY";
    private static final String STOP="co.wataboo.triade.cognitivelab.STOP";
    private HandlerThread thread;
    private Handler worker;
    private CognitiveBridge bridge;
    private volatile boolean active;
    private boolean opened;
    private long nextMotorReview;
    private static volatile String motorReview="Sin evaluación en esta sesión";
    static String motorReview(){return motorReview;}
    private static volatile long cycles;
    private static volatile String state="stopped";
    private static volatile String failure="";
    static String failure(){return failure;}
    static final class Snapshot{
        final long at,cycle;final long[] values;final BloodResources.Sample resources;final int blood;
        Snapshot(long cycle,long[] values,BloodResources.Sample resources,int blood){
            this.at=SystemClock.elapsedRealtime();this.cycle=cycle;this.values=values;this.resources=resources;this.blood=blood;
        }
    }
    private static volatile Snapshot snapshot;
    private static volatile String queryResult="Sin consulta";
    private static volatile boolean queryPending;
    private static volatile String queryRoute="Sin ruta";
    static boolean queryPending(){return queryPending;}
    static String queryRoute(){return queryRoute;}
    private static volatile String actionResult="Sin acción";
    static Snapshot snapshot(){return snapshot;}
    static String queryResult(){return queryResult;}
    static String actionResult(){return actionResult;}
    static long cycles(){return cycles;}
    static String state(){return state;}
    @Override public void onCreate(){
        super.onCreate();
        NotificationManager nm=getSystemService(NotificationManager.class);
        nm.createNotificationChannel(new NotificationChannel(CHANNEL,"Pulso de Tríade",NotificationManager.IMPORTANCE_LOW));
        Intent stop=new Intent(this,PhysiologyService.class).setAction(STOP);
        PendingIntent pi=PendingIntent.getService(this,1,stop,PendingIntent.FLAG_UPDATE_CURRENT|PendingIntent.FLAG_IMMUTABLE);
        Intent open=new Intent(this,PhysiologyActivity.class).addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP|Intent.FLAG_ACTIVITY_SINGLE_TOP);
        PendingIntent openUi=PendingIntent.getActivity(this,2,open,PendingIntent.FLAG_UPDATE_CURRENT|PendingIntent.FLAG_IMMUTABLE);
        presence=new PresenceWindow(this);presenceVisible=false;
        Notification notification=new Notification.Builder(this,CHANNEL)
            .setContentIntent(openUi)
            .setSmallIcon(android.R.drawable.ic_menu_info_details).setContentTitle("Tríade · Pulso vital")
            .setContentText("Laboratorio activo · sin inferencia automática")
            .setOngoing(true).addAction(new Notification.Action.Builder(null,"Detener",pi).build()).build();
        startForeground(613,notification);
        nextMotorReview=SystemClock.elapsedRealtime()+60000;motorReview="Sin evaluación en esta sesión";
        state="starting";hardwareAdvice="Sin revisión solicitada";failure="";cycles=0;snapshot=null;queryResult="Sin consulta";queryRoute="Sin ruta";queryPending=false;actionResult="Sin acción";diagnosticPending=false;diagnosticResult="Sin diagnóstico solicitado en esta sesión";onboardingPending=false;onboardingResult="Sin hipótesis enviada";
        thread=new HandlerThread("triade-pulse");thread.start();worker=new Handler(thread.getLooper());
    }
    @Override public int onStartCommand(Intent intent,int flags,int startId){
        if(intent!=null&&STOP.equals(intent.getAction())){stopSelf();return START_NOT_STICKY;}
        if(!LocalIdentity.unlocked(this)){if(!active)stopSelf();return START_NOT_STICKY;}
        if(intent!=null&&(SHOW_PRESENCE.equals(intent.getAction())||HIDE_PRESENCE.equals(intent.getAction()))){
            if(!active){stopSelf();return START_NOT_STICKY;}
            if(SHOW_PRESENCE.equals(intent.getAction()))presence.show();else presence.hide();
            return START_NOT_STICKY;
        }
        // Compute probe does not stop the supervisor; competing heavy effects
        // are denied while its private process is bound.
        if((GpuProbeClient.busy()||DiagnosticReceiptClient.busy())&&intent!=null&&(QUERY.equals(intent.getAction())||DIAGNOSTIC.equals(intent.getAction())||EDUCATE.equals(intent.getAction())||CURRICULUM.equals(intent.getAction())||ONBOARD.equals(intent.getAction())||WITHDRAW_CURRICULUM.equals(intent.getAction())))return START_NOT_STICKY;
        if(intent!=null&&HARDWARE_REVIEW.equals(intent.getAction())){
            final long session=LocalIdentity.session(this);
            if(!active||session==0)return START_NOT_STICKY;
            if(queryPending||diagnosticPending||onboardingPending)return START_NOT_STICKY;
            onboardingPending=true;hardwareAdvice="Revisando capacidades";
            worker.post(()->{
                try{
                    if(!active||!opened||LocalIdentity.session(this)!=session){hardwareAdvice="No autorizado";return;}
                    DeviceCapabilities cap=new DeviceCapabilities(this);
                    int bits=bridge.call(21,true,"",Integer.toString(cap.observationFlags()));
                    if(bits<0||bits>63){hardwareAdvice="Revisión no verificada";return;}
                    StringBuilder result=new StringBuilder("Qualia · recomendaciones observadas");
                    if((bits&1)!=0)result.append("\nVulkan declarado: certificar cómputo e inferencia antes de usarlo.");
                    if((bits&2)!=0)result.append("\nSuperposición opcional: solicitar solo para presencia.");
                    if((bits&4)!=0)result.append("\nRevisar notificaciones del Supervisor.");
                    if((bits&8)!=0)result.append("\nRevisar política de batería; no garantiza continuidad.");
                    if((bits&16)!=0)result.append("\nPriorizar funcionamiento local sin red.");
                    if((bits&32)!=0)result.append("\nConfigurar credencial segura.");
                    if(bits==0)result.append("\nSin necesidades en estas seis observaciones.");
                    hardwareAdvice=result.toString();
                }catch(RuntimeException error){hardwareAdvice="Revisión no verificada";}
                finally{onboardingPending=false;}
            });
            return START_NOT_STICKY;
        }
        if(intent!=null&&(CURRICULUM.equals(intent.getAction())||WITHDRAW_CURRICULUM.equals(intent.getAction()))){
            if(!active){stopSelf();return START_NOT_STICKY;}
            if(onboardingPending||diagnosticPending||queryPending)return START_NOT_STICKY;
            final long session=LocalIdentity.session(this);
            if(session==0)return START_NOT_STICKY;
            final boolean withdraw=WITHDRAW_CURRICULUM.equals(intent.getAction());
            final String catalogId=intent.getStringExtra("catalog");
            final String id=catalogId==null?"geometry-v1":catalogId;
            if(!id.equals("geometry-v1")&&!id.equals("numbers-v1"))return START_NOT_STICKY;
            onboardingPending=true;onboardingResult=withdraw?"Retirando evidencia":"Formativa · evaluando currículo";
            worker.post(()->{
                try{
                    if(!active||!opened||LocalIdentity.session(this)!=session){onboardingResult="No autorizado";return;}
                    int code=bridge.call(withdraw?20:19,true,"",id);
                    if(withdraw){onboardingResult=(code==0?"Primera relación retirada · las deducciones se recalculan":"Retirada no confirmada · código "+code)+" · "+id;return;}
                    onboardingResult=(code==1?"Currículo evaluado · 1/4 → 4/4 · transferencia 1 · 2 relaciones revisadas":"Sin mejora nueva verificada · código "+code)+" · "+id;
                    android.util.Log.i("TriadeCurriculum","id="+id+" code="+code+" result="+onboardingResult);
                }finally{onboardingPending=false;curriculumCompletion++;}
            });
            return START_NOT_STICKY;
        }
        if(intent!=null&&ONBOARD.equals(intent.getAction())){
            if(!active){stopSelf();return START_NOT_STICKY;}
            if(onboardingPending||diagnosticPending||queryPending)return START_NOT_STICKY;
            final String raw=intent.getStringExtra("proposal");
            final long session=LocalIdentity.session(this);
            if(raw==null||raw.length()>256||session==0)return START_NOT_STICKY;
            onboardingPending=true;onboardingResult="Creadora está registrando la hipótesis";
            worker.post(()->{
                try{
                    if(!active||!opened||LocalIdentity.session(this)!=session){onboardingResult="No autorizado";return;}
                    int code=bridge.call(18,true,"user:"+java.util.UUID.randomUUID(),raw);
                    onboardingResult=code==0?"Hipótesis registrada · pendiente de revisión independiente":"No confirmada · código "+code;
                }finally{onboardingPending=false;}
            });
            return START_NOT_STICKY;
        }
        if(intent!=null&&DIAGNOSTIC.equals(intent.getAction())){
            if(!active){stopSelf();return START_NOT_STICKY;}
            if(diagnosticPending||queryPending||onboardingPending)return START_NOT_STICKY;
            diagnosticPending=true;diagnosticResult="Diagnóstico solicitado";
            worker.post(()->{
                try{
                    if(!active||!opened||!LocalIdentity.unlocked(this)){diagnosticResult="Central no disponible";return;}
                    int code=bridge.call(9,true,"","");
                    diagnosticResult=code>0?"Diagnóstico verificado · misión "+code:"No verificado · código "+code;
                }catch(RuntimeException error){diagnosticResult="Diagnóstico no verificado";}
                finally{diagnosticPending=false;}
            });
            return START_NOT_STICKY;
        }
        if(intent!=null&&QUERY.equals(intent.getAction())){
            if(!active){stopSelf();return START_NOT_STICKY;}
            final String input=intent.getStringExtra("input");
            if(input==null||input.trim().isEmpty()||input.length()>2048){queryResult="Entrada inválida";return START_NOT_STICKY;}
            if(queryPending||diagnosticPending||onboardingPending)return START_NOT_STICKY;
            final boolean useBlood=intent.getBooleanExtra("allowBlood",false);
            final long session=LocalIdentity.session(this);
            queryPending=true;queryResult="Consultando Central";queryRoute="Ontología";
            worker.post(()->{
                boolean handedOff=false;
                try{
                    if(!active||!opened||session==0||LocalIdentity.session(this)!=session){queryResult="Central no disponible";return;}
                    String ref="ui:"+java.util.UUID.randomUUID();
                    int code=bridge.call(2,true,ref,input);
                    switch(code){
                        case 10:queryResult="Desconocido";break;
                        case 11:queryResult="Sustentado en la ontología";break;
                        case 12:queryResult="Refutado en la ontología";break;
                        case 13:queryResult="Conflicto";break;
                        case 14:queryResult="Presupuesto agotado";break;
                        case 15:
                            int eligible=bridge.call(17,true,"",input);
                            if(eligible!=1){queryRoute="Sin interpretación compatible";queryResult="No puedo interpretar esta consulta con el motor actual.";break;}
                            if(!useBlood){queryRoute="Ambigüedad";queryResult="Aclara si preguntas por un tipo o una instancia, o autoriza Blood.";break;}
                            queryRoute="Blood · interpretación";queryResult="Interpretando; todavía no es una respuesta";
                            // Independent bounded worker: the heartbeat thread remains free.
                            // The Rust UI route requires the existing resident Central.
                            new Thread(()->{
                                try{
                                    if(!active||LocalIdentity.session(this)!=session)return;
                                    int answer=bridge.blood("ui-blood:"+ref,input,true,false);
                                    if(!active||LocalIdentity.session(this)!=session){CognitiveBridge.residentControl(1);return;}
                                    switch(answer){
                                        case 43:queryResult="Blood sugiere una relación de tipo. Reformula: ¿... es un tipo de ...?";break;
                                        case 44:queryResult="Blood sugiere una instancia. Reformula: ¿... es una instancia de ...?";break;
                                        case 41:queryResult="Blood no pudo interpretar con certeza. Aclara la relación.";break;
                                        case 31:queryResult="Blood bloqueado por el metabolismo.";break;
                                        case -5:queryResult="Modelo no disponible o sin verificar. Revisa Recursos.";break;
                                        case 42:queryResult="Salida neuronal rechazada.";break;
                                        default:queryResult="Interpretación no verificada ("+answer+")";
                                    }
                                }catch(Exception error){if(active&&LocalIdentity.session(this)==session)queryResult="Interpretación no verificada";}
                                finally{queryPending=false;}
                            },"triade-interpretation").start();
                            handedOff=true;break;
                        default:queryResult="No ejecutado ("+code+")";
                    }
                }finally{if(!handedOff)queryPending=false;}
            });
            return START_NOT_STICKY;
        }
        if(intent!=null&&(EDUCATE.equals(intent.getAction())||CANCEL_EDUCATION.equals(intent.getAction()))){
            if(!active){stopSelf();return START_NOT_STICKY;}
            if(queryPending)return START_NOT_STICKY;
            final int op=EDUCATE.equals(intent.getAction())?12:14;
            worker.post(()->{if(active&&opened&&LocalIdentity.unlocked(this)){int code=bridge.call(op,true,"","");actionResult=code==0?(op==12?"Autorización: 2 pasos":"Autorización cancelada"):"Acción no ejecutada ("+code+")";}});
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
            }catch(Throwable error){fail(error);}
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
                long[] data=bridge.dashboard();
                snapshot=data!=null&&data.length==18&&data[0]==1?
                    new Snapshot(cycle,data,new BloodResources.Sample(getApplicationContext()),CognitiveBridge.residentControl(0)):null;
                long now=SystemClock.elapsedRealtime();
                if(now>=nextMotorReview){
                    nextMotorReview=now+60000;
                    if(policy==0&&!queryPending&&!diagnosticPending&&!onboardingPending
                        &&!GpuProbeClient.busy()&&!DiagnosticReceiptClient.busy()&&LocalIdentity.unlocked(PhysiologyService.this)){
                        try{
                            long result=bridge.motorMaintenance();
                            motorReview=result==0?"Sin hipótesis pendientes":result==1?"Esperando evidencia":
                                result==2?"Evidencia incompleta":result==3?"Evaluación experimental registrada":
                                result==4?"Revisión diferida":"Revisión no confirmada";
                            android.util.Log.i("TriadeMotorLearning","maintenance="+result);
                        }catch(Exception error){motorReview="Revisión no confirmada";}
                    }
                }
                if(active)worker.postDelayed(this,2000);
            }catch(Throwable e){fail(e);}
        }
    };
    private void fail(Throwable error){
        failure=error.getClass().getSimpleName()+": "+error.getMessage();
        android.util.Log.e("TriadePhysiology","service failure",error);
        state="failed";snapshot=null;active=false;
        try{CognitiveBridge.residentControl(1);}catch(Throwable ignored){}
        stopSelf();
    }
    @Override public void onDestroy(){
        active=false;snapshot=null;state="stopping";
        ModelProvisioner.cancel();
        if(presence!=null)presence.hide();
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
                state=status==0&&failure.isEmpty()?"stopped":"failed";
                thread.quitSafely();
            });
        }
        stopForeground(STOP_FOREGROUND_REMOVE);
        super.onDestroy();
    }
    @Override public IBinder onBind(Intent intent){return null;}
}
