#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../android-native"
bash ../android-os-sources/convergence-observatory.sh
mkdir -p app/src/main/python/triade/models
cp ../triade/models/{__init__,model_provider}.py app/src/main/python/triade/models/
cp ../android-os-bridge/android_native_provider.py app/src/main/python/triade/models/
cp ../android-os-bridge/provider_probe.py app/src/main/python/
python3 - <<'PY'
from pathlib import Path
def edit(path,pairs):
    p=Path(path); s=p.read_text()
    for a,b in pairs:
        assert s.count(a)==1,(path,a)
        s=s.replace(a,b,1)
    p.write_text(s)
edit("app/src/main/cpp/inference.cpp",[
    ("jbyteArray jprompt,jint max_tokens","jbyteArray jsystem,jbyteArray jprompt,jint max_tokens,jint threads"),
    ("cp.n_threads=2;cp.n_threads_batch=2;", "if(threads<1||threads>4)throw std::runtime_error(\"CPU policy thread limit\");cp.n_threads=threads;cp.n_threads_batch=threads;"),
    ("if(!jpath||!jprompt||!stats","if(!jpath||!jsystem||!jprompt||!stats"),
    ("if(size<1||size>4096)","const auto system_size=env->GetArrayLength(jsystem);\n    if(size<1||system_size<1||size+system_size>4096)"),
    ("    if(env->ExceptionCheck())return nullptr;\n    if(prompt.find", """    if(env->ExceptionCheck())return nullptr;
    std::string system(system_size,'\\0');
    env->GetByteArrayRegion(jsystem,0,system_size,reinterpret_cast<jbyte*>(&system[0]));
    if(env->ExceptionCheck())return nullptr;
    if(system.find('\\0')!=std::string::npos||system.find("<|")!=std::string::npos)throw std::runtime_error("invalid system control characters");
    if(prompt.find"""),
    ('{"system","You are a helpful assistant. Answer in the user\'s language."}','{"system",system.c_str()}')
])
edit("app/src/main/java/co/wataboo/triade/standalone/NativeInference.java",[
    ("generate(String path,byte[] prompt,int tokens,int[] stats)","generate(String path,byte[] system,byte[] prompt,int tokens,int threads,int[] stats)"),
    (" static JSONObject run(Context c,String prompt,int max)throws Exception{", """ static JSONObject run(Context c,String prompt,int max)throws Exception{
  return run(c,"You are a helpful assistant. Answer in the user's language.",prompt,max);
 }
 static synchronized JSONObject run(Context c,String system,String prompt,int max)throws Exception{
  return run(c,system,prompt,max,false);
 }
 static synchronized JSONObject run(Context c,String system,String prompt,int max,boolean adaptive)throws Exception{
  android.app.ActivityManager.MemoryInfo mem=new android.app.ActivityManager.MemoryInfo();
  c.getSystemService(android.app.ActivityManager.class).getMemoryInfo(mem);
  android.os.PowerManager power=c.getSystemService(android.os.PowerManager.class);
  if(mem.lowMemory||mem.availMem<1536L*1048576||(android.os.Build.VERSION.SDK_INT>=29&&power.getCurrentThermalStatus()>=3))throw new IllegalStateException("Resource governor blocked inference");"""),
    ("generate(file.getAbsolutePath(),prompt.getBytes","generate(file.getAbsolutePath(),system.getBytes(StandardCharsets.UTF_8),prompt.getBytes"),
    ("int[] counts=new int[6];long start=", "int threads=adaptive?CpuMetabolism.sample(c):2;\n  int[] counts=new int[6];long start="),
    ("max,counts);","max,threads,counts);"),
    ('.put("cpu_threads",2)','.put("cpu_threads",threads).put("cpu_policy",adaptive?"adaptive_v147":"fixed_2")')
])
edit("app/src/main/java/co/wataboo/triade/standalone/MainActivity.java",[
    ('page.addView(button("Probar modelo local",','page.addView(button("Probar proveedor cognitivo",()->probeProvider()));\n  page.addView(button("Probar modelo local",'),
    (" private void infer(String prompt,int max){",''' private void probeProvider(){
  if(active)return;
  active=true;show("Verificando Python → Java → JNI → modelo local…");
  Context ctx=getApplicationContext();
  worker.execute(()->{String result;try{
   if(!Python.isStarted())Python.start(new AndroidPlatform(ctx));
   String raw=Python.getInstance().getModule("provider_probe").callAttr("probe",new ProviderTransport(ctx)).toString();
   JSONObject out=new JSONObject(raw);
   if(!"PASS".equals(out.optString("status")))throw new IllegalStateException(out.optString("error","Provider blocked"));
   result=out.toString(2);
   android.util.Log.i("TriadeRuntime","NATIVE_PROVIDER_PASS tokens="+out.getInt("generated_tokens")+" calls="+out.getInt("native_calls"));
  }catch(Exception|LinkageError e){result="Proveedor bloqueado: "+e.getClass().getSimpleName()+" "+e.getMessage();android.util.Log.e("TriadeRuntime","Provider bridge failure",e);}
  final String value=result;runOnUiThread(()->{active=false;show(value);});});
 }
 private void infer(String prompt,int max){''')
])
PY
cat > app/src/main/java/co/wataboo/triade/standalone/ProviderTransport.java <<'EOF'
package co.wataboo.triade.standalone;
import android.content.Context;
public final class ProviderTransport {
 private final Context context;
 private int calls=0;
 private final boolean adaptive;
 public ProviderTransport(Context c){this(c,false);}
 public ProviderTransport(Context c,boolean adaptive){context=c.getApplicationContext();this.adaptive=adaptive;}
 public synchronized String generate(String system,String prompt,int max)throws Exception{
  if(system==null||system.trim().isEmpty())throw new IllegalArgumentException("System role required");
  calls++;
  return NativeInference.run(context,system,prompt,max,adaptive).toString();
 }
 public synchronized int getCalls(){return calls;}
}
EOF
cat > app/src/main/java/co/wataboo/triade/standalone/CpuMetabolism.java <<'EOF'
package co.wataboo.triade.standalone;
import android.app.ActivityManager;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.os.BatteryManager;
import android.os.Build;
import android.os.PowerManager;

/** Conservative per-call policy. Existing admission, leases and rest remain mandatory. */
public final class CpuMetabolism {
 private CpuMetabolism(){}
 public static int select(int cores,long ram,int thermal,int battery,boolean charging,boolean saver,boolean low){
  int cap=Math.max(1,Math.min(4,cores));
  int count=2;
  if(low||ram<1536||thermal<0||thermal>=2||saver||battery<0||(!charging&&battery<30))count=1;
  else if(thermal==0&&ram>=2560&&charging&&battery>=50)count=4;
  else if(thermal==0&&ram>=2048&&(charging||battery>=50))count=3;
  return Math.min(cap,count);
 }
 static int sample(Context c){
  try{
   ActivityManager.MemoryInfo m=new ActivityManager.MemoryInfo();
   c.getSystemService(ActivityManager.class).getMemoryInfo(m);
   PowerManager p=c.getSystemService(PowerManager.class);
   Intent b=c.registerReceiver(null,new IntentFilter(Intent.ACTION_BATTERY_CHANGED));
   int level=b==null?-1:b.getIntExtra(BatteryManager.EXTRA_LEVEL,-1);
   int scale=b==null?-1:b.getIntExtra(BatteryManager.EXTRA_SCALE,-1);
   int plugged=b==null?-1:b.getIntExtra(BatteryManager.EXTRA_PLUGGED,-1);
   int battery=level>=0&&scale>0&&level<=scale?(int)(100L*level/scale):-1;
   return select(Runtime.getRuntime().availableProcessors(),m.availMem/1048576L,
    Build.VERSION.SDK_INT>=29?p.getCurrentThermalStatus():-1,battery,plugged>0,p.isPowerSaveMode(),m.lowMemory);
  }catch(RuntimeException e){return 1;}
 }
}
EOF
echo "NATIVE_PROVIDER_BRIDGE_GENERATED"
