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
    @Override public void onStart(){
        Bundle result=new Bundle();
        try {
            CognitiveBridge b=new CognitiveBridge(getTargetContext());
            eq(b.call(1,false,"",""),-1);
            switch(phase){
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
                case "revoke":
                    eq(b.call(6,true,"",""),0);
                    break;
                case "review":
                    eq(b.call(2,true,"post2","¿Luna es un tipo de animal?"),10);
                    eq(b.call(7,true,"",""),21);
                    break;
                default:throw new IllegalArgumentException("phase");
            }
            result.putString("stream","\nCOGNITIVE_JNI_PASS phase="+phase+" pid="+Process.myPid()+" private=true production=false\n");
            finish(Activity.RESULT_OK,result);
        }catch(Throwable e){
            result.putString("stream","\nCOGNITIVE_JNI_FAIL "+e.getClass().getSimpleName()+": "+e.getMessage()+"\n");
            finish(Activity.RESULT_CANCELED,result);
        }
    }
}
