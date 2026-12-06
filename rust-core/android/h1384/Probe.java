package co.wataboo.triade.h1384;
import android.app.Activity;
import android.app.Instrumentation;
import android.app.ActivityManager;
import android.os.Bundle;
import android.os.SystemClock;
import java.io.File;
import java.nio.charset.StandardCharsets;
public final class Probe extends Instrumentation {
 static {System.loadLibrary("triade_cognitive");}
 private Bundle args;
 @Override public void onCreate(Bundle a){args=a;super.onCreate(a);start();}
 private long[] platformReading(){
  ActivityManager m=getTargetContext().getSystemService(ActivityManager.class);
  if(m==null)return null;
  ActivityManager.MemoryInfo info=new ActivityManager.MemoryInfo();m.getMemoryInfo(info);
  return new long[]{SystemClock.elapsedRealtime(),info.availMem/1024L};
 }
 private native int callNative(byte[] root,int op,boolean authorized,byte[] ref,byte[] input);
 private static byte[] bytes(String s){return s.getBytes(StandardCharsets.UTF_8);}
 private byte[] root;
 private int call(int op,String ref,String input){return callNative(root,op,true,bytes(ref),bytes(input));}
 private static void eq(int actual,int expected){if(actual!=expected)throw new AssertionError("expected="+expected+" actual="+actual);}
 @Override public void onStart(){
  Bundle out=new Bundle();
  try{
   String phase=args.getString("phase");
   File parent=getTargetContext().getNoBackupFilesDir().getCanonicalFile();
   File dir=new File(parent,"h1384-cognitive");
   if(phase.equals("denied")){
    eq(callNative(bytes(dir.getPath()),1,false,bytes(""),bytes("")),-1);
    if(dir.exists())throw new AssertionError("denied write");
   }else{
    if(!dir.isDirectory()&&!dir.mkdir())throw new AssertionError("private directory");
    File canonical=dir.getCanonicalFile();
    if(!canonical.equals(dir)||!canonical.getParentFile().equals(parent))throw new AssertionError("root");
    root=bytes(canonical.getPath());
    switch(phase){
     case "observe":
      eq(call(1,"",""),0);
      eq(call(2,"q1","¿Luna es un tipo de perro?"),10);
      eq(call(2,"q2","¿Luna es un tipo de perro?"),10);
      eq(call(2,"q2","¿Luna es un tipo de perro?"),-3);
      break;
     case "propose":eq(call(3,"",""),0);break;
     case "assess":eq(call(4,"",""),0);break;
     case "retain":
      eq(call(2,"post","¿Luna es una clase de animal?"),11);
      eq(call(5,"",""),20);break;
     case "revoke":eq(call(6,"",""),0);break;
     case "review":
      eq(call(2,"post2","¿Luna es un tipo de animal?"),10);
      eq(call(7,"",""),21);break;
     default:throw new AssertionError("phase");
    }
    if(!new File(dir,"runtime.sqlite3").isFile()||!new File(dir,"ontology.sqlite3").isFile())throw new AssertionError("missing stores");
   }
   out.putString("stream","COGNITIVE_PRIVATE_PASS phase="+phase+" pid="+android.os.Process.myPid()+" production=false\n");finish(Activity.RESULT_OK,out);
  }catch(Throwable e){out.putString("stream","COGNITIVE_PRIVATE_FAIL "+e+"\n");finish(Activity.RESULT_CANCELED,out);}
 }
}
