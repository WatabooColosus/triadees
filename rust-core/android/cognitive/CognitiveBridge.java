package co.wataboo.triade.cognitivelab;

import android.content.Context;
import java.io.File;
import java.io.IOException;
import java.nio.charset.StandardCharsets;

/** Package-private lab transport; no exported service or external path input. */
final class CognitiveBridge {
    static { System.loadLibrary("triade_cognitive"); }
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
    static native int residentControl(int op);
    private static native int bloodNative(byte[] root,byte[] model,byte[] ref,byte[] input,long now,long sampled,long ram,int thermal,int battery,int plugged,boolean low,boolean verified,boolean authorized);
    synchronized int blood(String reference,String input,boolean authorized,boolean forceMissing) throws Exception{
        if(!authorized){residentControl(1);return -1;}
        File model=new File(context.getFilesDir(),"qwen.gguf");
        if(!BloodResources.verify(model)){residentControl(1);return -5;}
        BloodResources.Sample sample=new BloodResources.Sample(context);
        return bloodNative(root,model.getAbsolutePath().getBytes(StandardCharsets.UTF_8),reference.getBytes(StandardCharsets.UTF_8),input.getBytes(StandardCharsets.UTF_8),
            android.os.SystemClock.elapsedRealtime(),sample.time,sample.memory,forceMissing?-1:sample.thermal,sample.battery,sample.plugged,sample.low,true,true);
    }
    private static native int callNative(byte[] root,int op,boolean authorized,byte[] ref,byte[] input);
    synchronized int call(int op,boolean authorized,String reference,String input){
        if(!authorized)return -1;
        if(reference==null||input==null||reference.length()>96||input.length()>2048)return -2;
        return callNative(root,op,true,reference.getBytes(StandardCharsets.UTF_8),input.getBytes(StandardCharsets.UTF_8));
    }
}
