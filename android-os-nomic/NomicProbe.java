package co.wataboo.triade.standalone;

import android.app.ActivityManager;
import android.content.Context;
import android.os.Build;
import android.os.PowerManager;
import android.os.SystemClock;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.security.MessageDigest;
import java.util.Locale;
import org.json.*;

/** Synthetic Spanish documents only; no production user data. */
final class NomicProbe {
 private static final String SHA="3e24342164b3d94991ba9692fdc0dd08e3fd7362e0aacc396a9a5c54a544c3b7";
 private static final long LIMIT=200L*1048576;
 private static String hex(byte[] data){
  StringBuilder out=new StringBuilder();
  for(byte b:data)out.append(String.format(Locale.ROOT,"%02x",b&255));
  return out.toString();
 }
 private static String digest(File file)throws Exception{
  MessageDigest d=MessageDigest.getInstance("SHA-256");
  try(InputStream in=new FileInputStream(file)){
   byte[] buf=new byte[131072];int n;
   while((n=in.read(buf))!=-1)d.update(buf,0,n);
  }
  return hex(d.digest());
 }
 private static File model(Context c)throws Exception{
  File folder=new File(c.getFilesDir(),"models");
  if(!folder.isDirectory()&&!folder.mkdirs())throw new IOException("model directory");
  File target=new File(folder,"nomic.gguf");
  if(target.isFile()&&target.length()<=LIMIT&&SHA.equals(digest(target)))return target;
  if(folder.getUsableSpace()<LIMIT+64L*1048576)throw new IOException("Insufficient storage");
  File temp=new File(folder,"nomic.part");
  try{
   MessageDigest d=MessageDigest.getInstance("SHA-256");
   try(InputStream in=c.getAssets().open("nomic.gguf");FileOutputStream out=new FileOutputStream(temp)){
    byte[] buf=new byte[131072];long total=0;int n;
    while((n=in.read(buf))!=-1){
     total+=n;if(total>LIMIT)throw new IOException("embedding model size limit");
     out.write(buf,0,n);d.update(buf,0,n);
    }
    out.getFD().sync();
   }
   if(!SHA.equals(hex(d.digest())))throw new SecurityException("Nomic SHA-256 mismatch");
   Files.move(temp.toPath(),target.toPath(),StandardCopyOption.REPLACE_EXISTING,StandardCopyOption.ATOMIC_MOVE);
   return target;
  }finally{temp.delete();}
 }
 private static float[] embed(Context c,File model,String text)throws Exception{
  ActivityManager.MemoryInfo m=new ActivityManager.MemoryInfo();
  c.getSystemService(ActivityManager.class).getMemoryInfo(m);
  PowerManager p=c.getSystemService(PowerManager.class);
  if(m.lowMemory||m.availMem<1536L*1048576||(Build.VERSION.SDK_INT>=29&&p.getCurrentThermalStatus()>=3))
   throw new IllegalStateException("Resource governor blocked Nomic");
  float[] v=NativeInference.embedNomic(model.getAbsolutePath(),text.getBytes(StandardCharsets.UTF_8));
  if(v==null||v.length!=768)throw new IllegalStateException("Invalid vector dimension");
  double norm=0;for(float x:v){if(!Float.isFinite(x))throw new IllegalStateException("Nonfinite vector");norm+=(double)x*x;}
  if(Math.abs(norm-1)>0.001)throw new IllegalStateException("Invalid normalized vector");
  return v;
 }
 private static double similarity(float[] a,float[] b){
  double s=0;for(int i=0;i<a.length;i++)s+=(double)a[i]*b[i];return s;
 }
 static synchronized JSONObject run(Context c)throws Exception{
  long started=SystemClock.elapsedRealtime();
  File file=model(c);
  String[] docs={"La batería del dispositivo se descarga al usar la pantalla.","Las plantas necesitan agua y luz solar para crecer.","La guitarra y el piano son instrumentos musicales."};
  String[] queries={"¿Por qué se agota la carga de mi tableta?","¿Qué requieren los vegetales para desarrollarse?","¿Con qué instrumentos puedo interpretar una melodía?"};
  float[][] vectors=new float[docs.length][];
  for(int i=0;i<docs.length;i++)vectors[i]=embed(c,file,"search_document: "+docs[i]);
  JSONArray cases=new JSONArray();boolean pass=true;
  for(int i=0;i<queries.length;i++){
   long start=SystemClock.elapsedRealtime();
   float[] q=embed(c,file,"search_query: "+queries[i]);
   JSONArray scores=new JSONArray();int top=-1;double best=-2;
   for(int j=0;j<vectors.length;j++){
    double score=similarity(q,vectors[j]);scores.put(score);
    if(score>best){best=score;top=j;}
   }
   boolean ok=top==i;pass&=ok;
   cases.put(new JSONObject().put("expected",i).put("actual",top).put("scores",scores)
    .put("elapsed_ms",SystemClock.elapsedRealtime()-start).put("pass",ok));
  }
  return new JSONObject().put("status",pass?"PASS":"BLOCKED")
   .put("scope","Android CPU JNI; synthetic corpus, not production memory")
   .put("model_sha256",SHA).put("dimension",768).put("cpu_threads",2).put("gpu_layers",0)
   .put("elapsed_ms",SystemClock.elapsedRealtime()-started).put("cases",cases);
 }
}
