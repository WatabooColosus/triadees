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
 private static final String SHA="b5fb2811647b8ef461519a68a3bf67014a84a66a130c8a2af9413ff9f06d3f22";
 private static final long LIMIT=400L*1048576;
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
 private static void requireResources(Context c){
  ActivityManager manager=c.getSystemService(ActivityManager.class);
  PowerManager p=c.getSystemService(PowerManager.class);
  if(manager==null||p==null)throw new IllegalStateException("Nomic resource telemetry unavailable");
  ActivityManager.MemoryInfo m=new ActivityManager.MemoryInfo();
  manager.getMemoryInfo(m);
  if(m.lowMemory||m.availMem<2048L*1048576||(Build.VERSION.SDK_INT>=29&&p.getCurrentThermalStatus()>=3))
   throw new IllegalStateException("Resource governor blocked Nomic");
 }
 private static File model(Context c)throws Exception{
  // Deny before any hash, asset copy, fsync or replacement.
  requireResources(c);
  return VerifiedModelStore.acquire(c,VerifiedModelStore.Model.NOMIC);
 }
 private static float[] embed(Context c,File model,String text)throws Exception{
  // Recheck after preparation, before entering JNI. This is NOT yet under the kernel lease.
  requireResources(c);
  float[] v=NativeInference.embedNomic(model.getAbsolutePath(),text.getBytes(StandardCharsets.UTF_8));
  if(v==null||v.length!=768)throw new IllegalStateException("Invalid vector dimension");
  double norm=0;for(float x:v){if(!Float.isFinite(x))throw new IllegalStateException("Nonfinite vector");norm+=(double)x*x;}
  if(Math.abs(norm-1)>0.001)throw new IllegalStateException("Invalid normalized vector");
  return v;
 }
 static synchronized JSONObject vector(Context c,String role,String text)throws Exception{
  if(!"document".equals(role)&&!"query".equals(role))throw new IllegalArgumentException("Invalid role");
  if(text==null||text.trim().isEmpty()||text.getBytes(StandardCharsets.UTF_8).length>512)throw new IllegalArgumentException("Invalid text length");
  float[] v=embed(c,model(c),"search_"+role+": "+text);
  JSONArray values=new JSONArray();for(float x:v)values.put((double)x);
  return new JSONObject().put("status","PASS").put("model_sha256",SHA).put("vector",values);
 }
 private static double similarity(float[] a,float[] b){
  double s=0;for(int i=0;i<a.length;i++)s+=(double)a[i]*b[i];return s;
 }
 static synchronized JSONObject run(Context c)throws Exception{
  long started=SystemClock.elapsedRealtime();
  File file=model(c);
  String[] docs={"La batería del dispositivo se descarga al usar la pantalla.","Las plantas necesitan agua y luz solar para crecer.","La guitarra y el piano son instrumentos musicales.","El procesador reduce su frecuencia al alcanzar temperaturas elevadas.","Una copia de seguridad permite restaurar archivos tras una pérdida.","Los datos personales se mantienen en almacenamiento privado de la aplicación.","El modo avión desactiva inicialmente las comunicaciones inalámbricas.","La RAM contiene datos temporales de las aplicaciones en ejecución.","El almacenamiento interno conserva archivos incluso después de apagar el equipo.","Un índice semántico permite localizar textos por significado.","La autenticación comprueba las credenciales antes de permitir acceso.","Vulkan permite ejecutar operaciones gráficas y de cómputo en dispositivos compatibles."};
  String[] queries={"¿Por qué se agota la carga de mi tableta?","¿Qué requieren los vegetales para desarrollarse?","¿Con qué instrumentos puedo interpretar una melodía?","¿Por qué el chip pierde velocidad cuando se calienta?","¿Cómo recupero mis documentos si se borran por accidente?","¿Dónde quedan protegidos mis datos de otras apps?","¿Cómo desconecto las conexiones de radio durante un vuelo?","¿Qué recurso usan los programas abiertos para trabajar temporalmente?","¿Dónde quedan mis documentos al apagar la tableta?","¿Cómo encuentro información aunque utilice otras palabras?","¿Cómo se verifica quién puede entrar a su cuenta?","¿Qué interfaz de bajo nivel sirve para trabajar con el procesador gráfico?","Mi equipo se pone lento por exceso de calor, ¿qué ocurre?","¿Cómo volver a obtener una versión guardada de un archivo perdido?"};
  int[] expected={0,1,2,3,4,5,6,7,8,9,10,11,3,4};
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
   boolean ok=top==expected[i];pass&=ok;
   cases.put(new JSONObject().put("expected",expected[i]).put("actual",top).put("scores",scores)
    .put("elapsed_ms",SystemClock.elapsedRealtime()-start).put("pass",ok));
  }
  return new JSONObject().put("status",pass?"PASS":"BLOCKED")
   .put("scope","Android CPU JNI; synthetic corpus, not production memory")
   .put("model","nomic-embed-text-v2-moe.Q4_K_M").put("model_sha256",SHA).put("dimension",768).put("cpu_threads",2).put("gpu_layers",0)
   .put("elapsed_ms",SystemClock.elapsedRealtime()-started).put("cases",cases);
 }
}
