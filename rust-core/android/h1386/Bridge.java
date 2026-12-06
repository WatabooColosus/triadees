package co.wataboo.triade.h1386;
import android.app.ActivityManager;
import android.content.Context;
import android.os.SystemClock;
import java.io.File;
import java.nio.charset.StandardCharsets;
final class Bridge {
 static {System.loadLibrary("triade_cognitive");}
 private final Context context;private final byte[] root;
 Bridge(Context c)throws Exception{
  context=c.getApplicationContext();File parent=context.getNoBackupFilesDir().getCanonicalFile();
  File dir=new File(parent,"h1386-blood");
  if(!dir.isDirectory()&&!dir.mkdir())throw new IllegalStateException("private root");
  if(!dir.getCanonicalFile().equals(dir))throw new IllegalStateException("root");
  root=bytes(dir.getPath());
 }
 private static byte[] bytes(String s){return s.getBytes(StandardCharsets.UTF_8);}
 private long[] platformReading(){
  ActivityManager m=context.getSystemService(ActivityManager.class);if(m==null)return null;
  ActivityManager.MemoryInfo i=new ActivityManager.MemoryInfo();m.getMemoryInfo(i);
  return new long[]{SystemClock.elapsedRealtime(),i.availMem/1024L};
 }

 static native int residentControl(int op);
 private static native int bloodNative(byte[] root,byte[] model,byte[] ref,byte[] input,long now,long sampled,long ram,int thermal,int battery,int plugged,boolean low,boolean verified,boolean authorized);
 synchronized int blood(String ref,String input,boolean authorized,boolean forceMissing)throws Exception{
  if(!authorized)return -1;
  File model=new File(context.getFilesDir(),"qwen.gguf");
  if(!BloodResources.verify(model))return -5;
  BloodResources.Sample sample=new BloodResources.Sample(context);
  return bloodNative(root,bytes(model.getCanonicalPath()),bytes(ref),bytes(input),SystemClock.elapsedRealtime(),sample.time,sample.memory,forceMissing?-1:sample.thermal,sample.battery,sample.plugged,sample.low,true,true);
 }
 private native int callNative(byte[] r,int op,boolean auth,byte[] ref,byte[] in);
 private native long pulseNative(byte[] r,int op,long now,long ram,int thermal,int battery,int plugged,boolean low);
 synchronized int call(int op,boolean auth,String ref,String in){return callNative(root,op,auth,bytes(ref),bytes(in));}
 synchronized long pulse(int op){
  if(op!=1)return pulseNative(root,op,0,0,0,0,0,false);
  BloodResources.Sample s=new BloodResources.Sample(context);
  return pulseNative(root,op,s.time,s.memory,s.thermal,s.battery,s.plugged,s.low);
 }
}
