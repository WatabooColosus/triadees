package co.wataboo.triade.cognitivelab;
import android.app.Activity;
import android.app.Instrumentation;
import android.os.Bundle;
import android.os.Process;

public final class CognitiveInstrumentation extends Instrumentation {
    private String phase;
    @Override public void onCreate(Bundle args){
        super.onCreate(args);phase=args==null?"":args.getString("phase","");start();
    }
    static void eq(int actual,int expected){if(actual!=expected)throw new IllegalStateException("expected="+expected+" actual="+actual);}
    private void await(java.util.function.BooleanSupplier predicate,String label){
        long deadline=android.os.SystemClock.elapsedRealtime()+20000;
        while(!predicate.getAsBoolean()&&android.os.SystemClock.elapsedRealtime()<deadline)android.os.SystemClock.sleep(100);
        if(!predicate.getAsBoolean())throw new IllegalStateException(label+" state="+PhysiologyService.state());
    }
    private void servicePhase(CognitiveBridge b,Bundle result)throws Exception{
        android.content.Intent intent=new android.content.Intent(getTargetContext(),PhysiologyActivity.class)
            .addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK);
        PhysiologyActivity activity=(PhysiologyActivity)startActivitySync(intent);
        long old=b.pulse(3), interrupted=b.pulse(4);
        runOnMainSync(activity::startPulse);
        await(()->PhysiologyService.cycles()>=old+3,"heartbeat");
        if(b.pulse(5)!=3)throw new IllegalStateException("not fresh");
        long live=b.pulse(3);
        eq(b.call(10,true,"",""),0);
        if(phase.equals("service-clean")){
            eq(b.call(9,false,"",""),-1);
            eq(b.call(11,true,"",""),0);
            if(b.call(9,true,"","")<=0)throw new IllegalStateException("runner diagnostic");
            eq(b.call(11,true,"",""),1);
            eq(b.call(10,true,"",""),3);
        }else{eq(b.call(11,true,"",""),1);}
        int before=b.call(10,true,"","");
        eq(b.call(2,true,"service:"+phase,"¿Perro es un tipo de animal?"),11);
        eq(b.call(10,true,"",""),before+1);
        if(phase.equals("service-interrupt")){
            Bundle marker=new Bundle();
            marker.putString("stream","\nSERVICE_INTERRUPTION_ARMED cycle="+live+" pid="+Process.myPid()+"\n");
            sendStatus(1,marker);
            android.os.SystemClock.sleep(500);
            Process.killProcess(Process.myPid());
            throw new IllegalStateException("kill returned");
        }
        if(phase.equals("service-recover")&&b.pulse(4)!=interrupted+1)throw new IllegalStateException("recovery count");
        if(phase.equals("service-clean")&&b.pulse(4)!=interrupted)throw new IllegalStateException("unexpected recovery");
        // Closing the UI does not stop the explicitly activated service.
        runOnMainSync(activity::finish);
        await(()->PhysiologyService.cycles()>live,"pulse without activity");
        getTargetContext().stopService(new android.content.Intent(getTargetContext(),PhysiologyService.class));
        await(()->"stopped".equals(PhysiologyService.state()),"stop");
        eq((int)b.pulse(5),1);
        eq(b.call(10,true,"",""),-1);
        eq(b.call(9,true,"",""),-3);
        eq(b.call(11,true,"",""),1);
        result.putString("central","RESIDENT_CENTRAL_PASS phase="+phase+" runner_verified=1 writer_released=true production=false");
        result.putString("blood","PHYSIOLOGY_SERVICE_PASS phase="+phase+" ticks>=4 clean_stop=true interruptions="+b.pulse(4)+" production=false");
    }
    private void educationPhase(CognitiveBridge b,Bundle result)throws Exception{
        android.content.Intent intent=new android.content.Intent(getTargetContext(),PhysiologyActivity.class)
            .addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK);
        PhysiologyActivity activity=(PhysiologyActivity)startActivitySync(intent);
        long old=b.pulse(3);runOnMainSync(activity::startPulse);
        await(()->PhysiologyService.cycles()>=old+2,"education heartbeat");
        eq(b.call(2,true,"edu:q1","¿Perro es un tipo de mineral?"),10);
        eq(b.call(2,true,"edu:q2","¿Perro es un tipo de mineral?"),10);
        eq(b.call(13,true,"",""),0);
        long before=b.pulse(3);
        await(()->PhysiologyService.cycles()>=before+2,"unarmed ticks");
        eq(b.call(13,true,"",""),0);
        eq(b.call(12,false,"",""),-1);
        eq(b.call(12,true,"",""),0);
        await(()->b.call(13,true,"","")==1,"automatic proposal");
        eq(b.call(2,true,"edu:post","¿Perro es un tipo de mineral?"),10);
        eq(b.call(14,true,"",""),0);
        runOnMainSync(activity::finish);
        getTargetContext().stopService(new android.content.Intent(getTargetContext(),PhysiologyService.class));
        await(()->"stopped".equals(PhysiologyService.state()),"stop education");
        eq(b.call(13,true,"",""),1);
        eq(b.call(12,true,"",""),-3);
        result.putString("central","NEURAL_DISPATCH_PASS unarmed=0 proposed=1 unverified=true retained=true production=false");
    }
    @Override public void onStart(){
        Bundle result=new Bundle();
        try {
            CognitiveBridge b=new CognitiveBridge(getTargetContext());
            eq(b.call(1,false,"",""),-1);
            switch(phase){
                case "education":educationPhase(b,result);break;
                case "service-clean":
                case "service-interrupt":
                case "service-recover":
                    servicePhase(b,result);
                    break;
                case "observe":
                    eq(b.call(1,true,"",""),0);
                    eq(b.call(2,true,"q1","¿Luna es un tipo de perro?"),10);
                    eq(b.call(2,true,"q2","¿Luna es un tipo de perro?"),10);
                    eq(b.call(2,true,"q2","¿Luna es un tipo de perro?"),-3);
                    eq(b.call(2,true,"bad",new String(new char[2049]).replace('\0','x')), -2);
                    break;
                case "teach":
                    eq(b.call(3,true,"",""),0);
                    eq(b.call(4,true,"",""),0);
                    break;
                case "retain":
                    eq(b.call(2,true,"post","¿Luna es una clase de animal?"),11);
                    eq(b.call(5,true,"",""),20);
                    break;
                case "blood-missing":
                    eq(b.blood("missing","¿Perro es un animal?",false,false),-1);
                    eq(b.blood("missing","¿Perro es un animal?",true,false),-5);
                    break;
                case "blood":
                    eq(b.blood("known","¿Perro es un tipo de animal?",true,false),30);
                    eq(b.blood("thermal","¿Perro es un animal?",true,true),31);
                    long start=android.os.SystemClock.elapsedRealtime();
                    int observed=b.blood("ambiguous","¿Perro es un animal?",true,false);
                    if(observed!=40&&observed!=41)throw new IllegalStateException("native generation not validated: "+observed);
                    eq(b.blood("ambiguous","¿Perro es un animal?",true,false),-3);
                    eq(CognitiveBridge.residentControl(0),0);
                    result.putString("blood","BLOOD_COGNITIVE_PASS symbolic_calls=0 blocked_calls=0 native_calls=1 outcome="+observed+" elapsed_ms="+(android.os.SystemClock.elapsedRealtime()-start)+" production=false");
                    break;
                case "resident":
                    eq(CognitiveBridge.residentControl(0),0);
                    eq(CognitiveBridge.residentControl(2),0);
                    eq(CognitiveBridge.residentControl(3),0);
                    try{
                        int first=b.blood("resident1","¿Perro es un animal?",true,false);
                        if(first!=40&&first!=41)throw new IllegalStateException("first="+first);
                        eq(CognitiveBridge.residentControl(0),1);
                        eq(CognitiveBridge.residentControl(2),1);
                        int second=b.blood("resident2","¿Perro es un animal?",true,false);
                        if(second!=40&&second!=41)throw new IllegalStateException("second="+second);
                        eq(CognitiveBridge.residentControl(2),1);
                        eq(CognitiveBridge.residentControl(3),1);
                        eq(b.blood("pressure","¿Perro es un animal?",true,true),31);
                        eq(CognitiveBridge.residentControl(0),0);
                        eq(b.call(8,true,"",""),22);
                        result.putString("blood","BLOOD_RESIDENCY_PASS loads=1 reuses=1 unload_on_missing=true crystal_records=3 production=false");
                    }finally{CognitiveBridge.residentControl(1);}
                    break;
                case "revoke":
                    eq(b.call(6,true,"",""),0);
                    break;
                case "review":
                    eq(b.call(2,true,"post2","¿Luna es un tipo de animal?"),10);
                    eq(b.call(7,true,"",""),21);
                    break;
                default:throw new IllegalArgumentException("phase");
            }
            result.putString("stream","\n"+result.getString("blood","")+"\n"+result.getString("central","")+"\nCOGNITIVE_JNI_PASS phase="+phase+" pid="+Process.myPid()+" private=true production=false\n");
            finish(Activity.RESULT_OK,result);
        }catch(Throwable e){
            result.putString("stream","\nCOGNITIVE_JNI_FAIL "+e.getClass().getSimpleName()+": "+e.getMessage()+"\n");
            finish(Activity.RESULT_CANCELED,result);
        }
    }
}
