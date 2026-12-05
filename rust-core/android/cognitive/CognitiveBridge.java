package co.wataboo.triade.cognitivelab;

import android.content.Context;
import java.io.File;
import java.io.IOException;
import java.nio.charset.StandardCharsets;

/** Package-private lab transport; no exported service or external path input. */
final class CognitiveBridge {
    static { System.loadLibrary("triade_cognitive"); }
    private final byte[] root;
    CognitiveBridge(Context context) throws IOException {
        File parent=context.getNoBackupFilesDir().getCanonicalFile();
        File dir=new File(parent,"rust-cognitive-v5");
        if(!dir.isDirectory()&&!dir.mkdir())throw new IOException("private root");
        File canonical=dir.getCanonicalFile();
        if(!canonical.getParentFile().equals(parent))throw new IOException("invalid root");
        root=canonical.getPath().getBytes(StandardCharsets.UTF_8);
    }
    private static native int callNative(byte[] root,int op,boolean authorized,byte[] ref,byte[] input);
    synchronized int call(int op,boolean authorized,String reference,String input){
        if(!authorized)return -1;
        if(reference==null||input==null||reference.length()>96||input.length()>2048)return -2;
        return callNative(root,op,true,reference.getBytes(StandardCharsets.UTF_8),input.getBytes(StandardCharsets.UTF_8));
    }
}
