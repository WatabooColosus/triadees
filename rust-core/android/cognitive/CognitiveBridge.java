package co.wataboo.triade.cognitivelab;

import android.content.Context;
import java.io.File;
import java.io.IOException;
import java.nio.charset.StandardCharsets;

/** Package-private lab transport; no exported service or external path input. */
final class CognitiveBridge {
    static { System.loadLibrary("triade_cognitive"); }
    private static final ResidentInferenceGate INFERENCE = new ResidentInferenceGate();
    private final byte[] root;
    private final Context context;
    CognitiveBridge(Context context) throws IOException {
        this.context=context;
        File parent=context.getNoBackupFilesDir().getCanonicalFile();
        File dir=new File(parent,"rust-cognitive-v5");
        if(!dir.isDirectory()&&!dir.mkdir())throw new IOException("private root");
        File canonical=dir.getCanonicalFile();
        if(!canonical.getParentFile().equals(parent))throw new IOException("invalid root");
        root=canonical.getPath().getBytes(StandardCharsets.UTF_8);
    }
    private native long pulseNative(byte[] root,int op,long now,long ram,int thermal,int battery,int plugged,boolean low);
    /** Called synchronously by native code, never cached as a fake sample. */
    private long[] platformReading(){
        android.app.ActivityManager manager=context.getSystemService(android.app.ActivityManager.class);
        if(manager==null)return null;
        android.app.ActivityManager.MemoryInfo m=new android.app.ActivityManager.MemoryInfo();
        manager.getMemoryInfo(m);
        return new long[]{android.os.SystemClock.elapsedRealtime(),m.availMem/1024L};
    }
    long pulse(int op){
        try{return pulseWithResources(op);}
        finally{INFERENCE.reconcile(()->residentControlNative(0));}
    }
    private long pulseWithResources(int op){
        if(op!=1)return pulseNative(root,op,0,0,0,0,0,false);
        BloodResources.Sample s=new BloodResources.Sample(context);
        // Reject delayed snapshots rather than relabeling them fresh.
        long now=android.os.SystemClock.elapsedRealtime();
        return pulseNative(root,op,s.time,s.memory,now-s.time>5000?-1:s.thermal,s.battery,s.plugged,s.low);
    }
    /** Maintenance only; do not grant a session or load a model. */
    long motorMaintenance() throws IOException {
        long session=LocalIdentity.session(context);
        if(session==0)return 4;
        try(InferenceLease lease=InferenceLease.tryAcquire(context.getNoBackupFilesDir())){
            if(lease==null||LocalIdentity.session(context)!=session)return 4;
            BloodResources.Sample s=new BloodResources.Sample(context);
            long now=android.os.SystemClock.elapsedRealtime();
            if(now<s.time||now-s.time>5000||LocalIdentity.session(context)!=session)return 4;
            return pulseNative(root,6,s.time,s.memory,s.thermal,s.battery,s.plugged,s.low);
        }
    }
    private static native long[] dashboardNative(byte[] root);
    long[] dashboard(){return dashboardNative(root);}
    private static native int residentControlNative(int op);
    static int residentControl(int op){
        int result=residentControlNative(op);
        INFERENCE.reconcile(()->residentControlNative(0));
        return result;
    }
    private static native int bloodNative(byte[] root,byte[] model,byte[] ref,byte[] input,long now,long sampled,long ram,int thermal,int battery,int plugged,boolean low,boolean verified,boolean authorized);
    synchronized int blood(String reference,String input,boolean authorized,boolean forceMissing) throws Exception{
        boolean ui=reference.startsWith("ui-blood:");
        long session=LocalIdentity.session(context);
        if(!authorized||(ui&&session==0)){residentControl(1);return -1;}
        File model=new File(context.getFilesDir(),"qwen.gguf");
        if(!BloodResources.verify(model)){residentControl(1);return -5;}
        if(ui&&LocalIdentity.session(context)!=session){residentControl(1);return -1;}
        if(!INFERENCE.begin(context.getNoBackupFilesDir()))return 31;
        try{
            if(ui&&LocalIdentity.session(context)!=session){residentControlNative(1);return -1;}
            BloodResources.Sample sample=new BloodResources.Sample(context);
            return bloodNative(root,model.getAbsolutePath().getBytes(StandardCharsets.UTF_8),reference.getBytes(StandardCharsets.UTF_8),input.getBytes(StandardCharsets.UTF_8),
                android.os.SystemClock.elapsedRealtime(),sample.time,sample.memory,forceMissing?-1:sample.thermal,sample.battery,sample.plugged,sample.low,true,true);
        }finally{INFERENCE.end(()->residentControlNative(0));}
    }
    private native int callNative(byte[] root,int op,boolean authorized,byte[] ref,byte[] input);
    synchronized int recordDiagnosticBatch(long session,String reference,String wire){
        if(session==0||LocalIdentity.session(context)!=session)return -1;
        if(reference==null||!reference.startsWith("lab-observation:")||reference.length()>96||wire==null||wire.length()>2048)return -2;
        return callNative(root,25,true,reference.getBytes(StandardCharsets.UTF_8),wire.getBytes(StandardCharsets.UTF_8));
    }
    synchronized int reconcileDiagnosticBatch(long session,String reference,String wire){
        if(session==0||LocalIdentity.session(context)!=session)return -1;
        if(reference==null||!reference.startsWith("lab-observation:")||reference.length()>96||wire==null||wire.length()>2048)return -2;
        return callNative(root,27,true,reference.getBytes(StandardCharsets.UTF_8),wire.getBytes(StandardCharsets.UTF_8));
    }
    synchronized int attachMotorTelemetry(long session,String reference,String payload){
        if(session==0||LocalIdentity.session(context)!=session)return -1;
        if(reference==null||!reference.startsWith("lab-observation:")||reference.length()>96||payload==null||payload.length()>2048)return -2;
        return callNative(root,28,true,reference.getBytes(StandardCharsets.UTF_8),payload.getBytes(StandardCharsets.UTF_8));
    }
    synchronized int diagnosticCount(){
        if(!LocalIdentity.unlocked(context))return -1;
        return callNative(root,26,true,new byte[0],new byte[0]);
    }
    synchronized int call(int op,boolean authorized,String reference,String input){
        if(op==25||op==26||op==27||op==28)return -1;
        if(!authorized)return -1;
        if(reference==null||input==null||reference.length()>96||input.length()>2048)return -2;
        return callNative(root,op,true,reference.getBytes(StandardCharsets.UTF_8),input.getBytes(StandardCharsets.UTF_8));
    }
}
