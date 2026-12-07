#!/usr/bin/env bash
# Experimental offline inference edition. Never published to the normal update channel.
set -euo pipefail
cd "$(dirname "$0")"
bash bootstrap.sh
PIN=8b8de44c287ae2390adbb7a6d7e251f514602c43
MODEL_SHA=74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db
mkdir -p vendor app/src/main/cpp app/src/main/assets
if [ ! -d vendor/llama.cpp/.git ]; then
  git init -q vendor/llama.cpp
  git -C vendor/llama.cpp remote add origin https://github.com/ggml-org/llama.cpp.git
fi
git -C vendor/llama.cpp fetch --depth=1 origin "$PIN"
git -C vendor/llama.cpp checkout --detach FETCH_HEAD
test "$(git -C vendor/llama.cpp rev-parse HEAD)" = "$PIN"
MODEL=app/src/main/assets/qwen.gguf
case "${TRIADE_MODEL_BUNDLE:-1}" in
 0) rm -f "$MODEL" "$MODEL.part"; echo 'QWEN_BUNDLE: OMITTED';;
 1)
if [ ! -f "$MODEL" ] || ! printf '%s  %s\n' "$MODEL_SHA" "$MODEL" | sha256sum -c -; then
  curl --fail --location --retry 3 --max-time 600 \
    https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/9217f5db79a29953eb74d5343926648285ec7e67/qwen2.5-0.5b-instruct-q4_k_m.gguf \
    -o "$MODEL.part"
  printf '%s  %s\n' "$MODEL_SHA" "$MODEL.part" | sha256sum -c -
  mv "$MODEL.part" "$MODEL"
fi

 ;;
 *) echo 'Invalid TRIADE_MODEL_BUNDLE (expected 0 or 1)' >&2; exit 1;;
esac
cp vendor/llama.cpp/LICENSE app/src/main/assets/LLAMA-LICENSE.txt
curl -fL --retry 3 https://www.apache.org/licenses/LICENSE-2.0.txt -o app/src/main/assets/QWEN-LICENSE.txt
printf '%s\n' "$PIN" > app/src/main/assets/llama-revision.txt
printf '%s  %s\n' "$MODEL_SHA" qwen.gguf > app/src/main/assets/model.sha256
cat > app/src/main/cpp/CMakeLists.txt <<'EOF'
cmake_minimum_required(VERSION 3.22.1)
project(triade_inference LANGUAGES C CXX)
set(CMAKE_POSITION_INDEPENDENT_CODE ON)
set(CMAKE_CXX_STANDARD 17)
# Optimize native inference even in this debuggable laboratory APK.
add_compile_options(-O3)
set(BUILD_SHARED_LIBS OFF CACHE BOOL "" FORCE)
set(LLAMA_BUILD_COMMON OFF CACHE BOOL "" FORCE)
set(LLAMA_BUILD_TESTS OFF CACHE BOOL "" FORCE)
set(LLAMA_BUILD_TOOLS OFF CACHE BOOL "" FORCE)
set(LLAMA_BUILD_EXAMPLES OFF CACHE BOOL "" FORCE)
set(LLAMA_BUILD_SERVER OFF CACHE BOOL "" FORCE)
set(LLAMA_BUILD_APP OFF CACHE BOOL "" FORCE)
set(LLAMA_OPENSSL OFF CACHE BOOL "" FORCE)
set(LLAMA_BUILD_MTMD OFF CACHE BOOL "" FORCE)
set(GGML_NATIVE OFF CACHE BOOL "" FORCE)
set(GGML_OPENMP OFF CACHE BOOL "" FORCE)
set(GGML_LLAMAFILE OFF CACHE BOOL "" FORCE)
set(GGML_CPU_KLEIDIAI OFF CACHE BOOL "" FORCE)
set(GGML_BACKEND_DL OFF CACHE BOOL "" FORCE)
set(GGML_VULKAN OFF CACHE BOOL "" FORCE)
set(GGML_CUDA OFF CACHE BOOL "" FORCE)
add_subdirectory(../../../../vendor/llama.cpp llama-build EXCLUDE_FROM_ALL)
add_library(triade_inference SHARED inference.cpp)
target_link_libraries(triade_inference PRIVATE llama)
EOF
cat > app/src/main/cpp/inference.cpp <<'EOF'
#include <jni.h>
#include "llama.h"
#include <algorithm>
#include <chrono>
#include <memory>
#include <mutex>
#include <stdexcept>
#include <string>
#include <vector>

static std::mutex gate;
static std::once_flag backend;
using Clock=std::chrono::steady_clock;
static jint ms(Clock::time_point start) {return static_cast<jint>(std::chrono::duration_cast<std::chrono::milliseconds>(Clock::now()-start).count());}
static bool expired(void * data) {return Clock::now() > *static_cast<Clock::time_point*>(data);}
static void fill(llama_batch_ext * b,const llama_token * tokens,int count,llama_pos offset) {
    llama_batch_ext_clear(b);
    for(int i=0;i<count;i++){
        int idx=llama_batch_ext_add_token(b,0,tokens[i]);
        llama_pos pos=offset+i;
        llama_batch_ext_set_pos(b,idx,&pos);
    }
    llama_batch_ext_set_output_logits(b,count-1,true);
}
// Each call creates its own context, sampler and batch. No conversation
// state is carried across queries even when weights are reused.
static std::string decode_with_model(llama_model* model,const std::string& system,const std::string& prompt,int max_tokens,jint load_ms,jint* values){
    auto setup_start=Clock::now();
    auto vocab=llama_model_get_vocab(model);
    const char * tmpl=llama_model_chat_template(model,nullptr);
    if(!tmpl)throw std::runtime_error("chat template unavailable");
    const llama_chat_message messages[]={{"system","You are a helpful assistant. Answer in the user's language."},{"user",prompt.c_str()}};
    int n=llama_chat_apply_template(tmpl,messages,2,true,nullptr,0);
    if(n<=0||n>16384)throw std::runtime_error("template error");
    std::vector<char> formatted(n+1);
    int written=llama_chat_apply_template(tmpl,messages,2,true,formatted.data(),formatted.size());
    if(written<=0||written>n)throw std::runtime_error("template overflow");
    n=-llama_tokenize(vocab,formatted.data(),written,nullptr,0,false,true);
    if(n<1||n>512)throw std::runtime_error("prompt token limit");
    std::vector<llama_token> tokens(n);
    if(llama_tokenize(vocab,formatted.data(),written,tokens.data(),n,false,true)!=n)throw std::runtime_error("tokenization failed");
    auto cp=llama_context_default_params();
    cp.n_ctx=1024;cp.n_batch=512;cp.n_ubatch=128;cp.n_threads=2;cp.n_threads_batch=2;
    auto deadline=Clock::now()+std::chrono::seconds(120);
    cp.abort_callback=expired;cp.abort_callback_data=&deadline;
    std::unique_ptr<llama_context,decltype(&llama_free)> ctx(llama_init_from_model(model,cp),llama_free);
    if(!ctx)throw std::runtime_error("context creation failed");
    std::unique_ptr<llama_sampler,decltype(&llama_sampler_free)> sampler(llama_sampler_chain_init(llama_sampler_chain_default_params()),llama_sampler_free);
    if(!sampler)throw std::runtime_error("sampler creation failed");
    llama_sampler_chain_add(sampler.get(),llama_sampler_init_greedy());
    std::unique_ptr<llama_batch_ext,decltype(&llama_batch_ext_free)> batch(llama_batch_ext_init(ctx.get()),llama_batch_ext_free);
    if(!batch)throw std::runtime_error("batch creation failed");
    fill(batch.get(),tokens.data(),n,0);
    const jint setup_ms=ms(setup_start);
    auto generation_start=Clock::now();
    jint first_token_ms=-1;
    std::string answer;
    int generated=0,pos=n;
    for(int i=0;i<max_tokens;i++){
        if(expired(&deadline)||llama_process(ctx.get(),LLAMA_PROCESS_TYPE_DECODE,batch.get())!=0)
            throw std::runtime_error("inference interrupted or decode failed");
        auto token=llama_sampler_sample(sampler.get(),ctx.get(),-1);
        if(llama_vocab_is_eog(vocab,token))break;
        char piece[4096];int len=llama_token_to_piece(vocab,token,piece,sizeof(piece),0,false);
        if(len<0||len>static_cast<int>(sizeof(piece)))throw std::runtime_error("token conversion failed");
        answer.append(piece,len);generated++;
        if(generated==1)first_token_ms=ms(generation_start);
        fill(batch.get(),&token,1,pos++);
    }
    if(generated<1||answer.empty())throw std::runtime_error("no output tokens");
    const jint measured[]={n,generated,load_ms,setup_ms,first_token_ms,ms(generation_start)};
    std::copy(measured,measured+6,values);
    return answer;
}
extern "C" JNIEXPORT jbyteArray JNICALL
Java_co_wataboo_triade_standalone_NativeInference_generate(
 JNIEnv * env,jclass,jstring jpath,jbyteArray jprompt,jint max_tokens,jintArray stats) {
 try {
    std::lock_guard<std::mutex> lock(gate);
    if(!jpath||!jprompt||!stats||env->GetArrayLength(stats)<6||max_tokens<1||max_tokens>96)
        throw std::runtime_error("invalid inference arguments");
    const auto size=env->GetArrayLength(jprompt);
    if(size<1||size>4096)throw std::runtime_error("prompt length limit");
    const char * raw=env->GetStringUTFChars(jpath,nullptr);
    if(!raw)return nullptr;
    std::string path(raw);env->ReleaseStringUTFChars(jpath,raw);
    std::string prompt(size,'\0');
    env->GetByteArrayRegion(jprompt,0,size,reinterpret_cast<jbyte*>(&prompt[0]));
    if(env->ExceptionCheck())return nullptr;
    if(prompt.find('\0')!=std::string::npos||prompt.find("<|")!=std::string::npos)throw std::runtime_error("invalid prompt control characters");
    std::call_once(backend,[]{llama_backend_init();});
    auto load_start=Clock::now();
    auto mp=llama_model_default_params();mp.n_gpu_layers=0;
    std::unique_ptr<llama_model,decltype(&llama_model_free)> model(llama_model_load_from_file(path.c_str(),mp),llama_model_free);
    if(!model||llama_model_has_encoder(model.get()))throw std::runtime_error("model load failed");
    const jint load_ms=ms(load_start);
    jint values[6]={};
    std::string answer=decode_with_model(model.get(),"You are a helpful assistant. Answer in the user's language.",prompt,max_tokens,load_ms,values);
    env->SetIntArrayRegion(stats,0,6,values);
    jbyteArray out=env->NewByteArray(answer.size());
    if(out)env->SetByteArrayRegion(out,0,answer.size(),reinterpret_cast<const jbyte*>(answer.data()));
    return out;
 }catch(const std::exception & e){
    jclass cls=env->FindClass("java/lang/IllegalStateException");
    if(cls)env->ThrowNew(cls,e.what());
    return nullptr;
 }catch(...){
    jclass cls=env->FindClass("java/lang/IllegalStateException");
    if(cls)env->ThrowNew(cls,"native inference failure");
    return nullptr;
 }
}

 // Experimental, fixed two-query diagnostic. One lease of the existing
 // shared gate. No model survives the call, including error paths.
extern "C" JNIEXPORT jlongArray JNICALL
Java_co_wataboo_triade_standalone_NativeInference_pairProbeNative(JNIEnv* env,jclass,jstring jpath){
 try{
    std::unique_lock<std::mutex> lock(gate,std::try_to_lock);
    if(!lock.owns_lock()||!jpath)throw std::runtime_error("engine busy or path missing");
    const char* raw=env->GetStringUTFChars(jpath,nullptr);
    if(!raw)return nullptr;
    std::string path(raw);env->ReleaseStringUTFChars(jpath,raw);
    std::call_once(backend,[]{llama_backend_init();});
    auto start=Clock::now();
    auto mp=llama_model_default_params();mp.n_gpu_layers=0;
    std::unique_ptr<llama_model,decltype(&llama_model_free)> model(llama_model_load_from_file(path.c_str(),mp),llama_model_free);
    if(!model||llama_model_has_encoder(model.get()))throw std::runtime_error("model load failed");
    jint load=ms(start),a[6]={},b[6]={};
    auto first=decode_with_model(model.get(),"Answer in Spanish. Return only the number.","Responde solo con el numero: 7 + 5",8,load,a);
    auto second=decode_with_model(model.get(),"Answer in Spanish. Return only the number.","Responde solo con el numero: 8 + 6",8,0,b);
    if(first.empty()||second.empty()||a[1]<1||b[1]<1)throw std::runtime_error("missing pair output");
    // Destruction precedes publication, while gate is still owned.
    model.reset();
    jlong values[]={1,1,a[1],b[1],load,a[5],b[5]};
    jlongArray out=env->NewLongArray(7);
    if(out)env->SetLongArrayRegion(out,0,7,values);
    return out;
 }catch(const std::exception& e){
    jclass cls=env->FindClass("java/lang/IllegalStateException");if(cls)env->ThrowNew(cls,e.what());return nullptr;
 }catch(...){
    jclass cls=env->FindClass("java/lang/IllegalStateException");if(cls)env->ThrowNew(cls,"pair probe failure");return nullptr;
 }
}

EOF
cat > app/src/main/java/co/wataboo/triade/standalone/NativeInference.java <<'EOF'
package co.wataboo.triade.standalone;
import android.content.Context;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.Locale;
import java.nio.file.*;
import org.json.JSONObject;

final class NativeInference {
 private static final String SHA="74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db";
 static {System.loadLibrary("triade_inference");}
 private static native byte[] generate(String path,byte[] prompt,int tokens,int[] stats);
 private static native long[] pairProbeNative(String path);
 private static String hex(byte[] bytes){StringBuilder b=new StringBuilder();for(byte v:bytes)b.append(String.format(Locale.ROOT,"%02x",v&255));return b.toString();}
 private static String digest(File f)throws Exception{
  MessageDigest d=MessageDigest.getInstance("SHA-256");try(InputStream in=new FileInputStream(f)){byte[] b=new byte[131072];int n;while((n=in.read(b))!=-1)d.update(b,0,n);}return hex(d.digest());
 }
 private static File model(Context c)throws Exception{
  File folder=new File(c.getFilesDir(),"models");if(!folder.isDirectory()&&!folder.mkdirs())throw new IOException("model directory");
  File target=new File(folder,"qwen.gguf");if(target.isFile()&&SHA.equals(digest(target)))return target;
  if(folder.getUsableSpace()<700L*1024*1024)throw new IOException("Insufficient free storage for model");
  File tmp=new File(folder,"qwen.part");
  try{
   MessageDigest d=MessageDigest.getInstance("SHA-256");
   try(InputStream in=c.getAssets().open("qwen.gguf");FileOutputStream out=new FileOutputStream(tmp)){
    byte[] buf=new byte[131072];long total=0;int n;
    while((n=in.read(buf))!=-1){total+=n;if(total>600L*1024*1024)throw new IOException("model size limit");out.write(buf,0,n);d.update(buf,0,n);}out.getFD().sync();
   }
   if(!SHA.equals(hex(d.digest())))throw new SecurityException("Model SHA-256 mismatch");
   Files.move(tmp.toPath(),target.toPath(),StandardCopyOption.REPLACE_EXISTING,StandardCopyOption.ATOMIC_MOVE);
   return target;
  }finally{tmp.delete();}
 }
 static long[] pairProbe(Context c)throws Exception{
  // This method has no bridge action or production caller. A separate
  // instrumentation APK supplies a verified, app-private fixture.
  if((c.getApplicationInfo().flags&android.content.pm.ApplicationInfo.FLAG_DEBUGGABLE)==0)
   throw new SecurityException("CI diagnostic only");
  File f=model(c);
  android.app.ActivityManager.MemoryInfo m=new android.app.ActivityManager.MemoryInfo();
  c.getSystemService(android.app.ActivityManager.class).getMemoryInfo(m);
  android.os.PowerManager p=c.getSystemService(android.os.PowerManager.class);
  if(m.lowMemory||m.availMem<2560L*1048576||android.os.Build.VERSION.SDK_INT<29||
     p.getCurrentThermalStatus()>1||p.isPowerSaveMode())
   throw new IllegalStateException("pair resource limit");
  long[] result=pairProbeNative(f.getAbsolutePath());
  if(result==null||result.length!=7||result[0]!=1||result[1]!=1||result[2]<1||result[3]<1)
   throw new IOException("pair evidence invalid");
  return result;
 }
 static JSONObject run(Context c,String prompt,int max)throws Exception{
  long preparationStart=android.os.SystemClock.elapsedRealtime();
  File file=model(c);
  long preparationMs=android.os.SystemClock.elapsedRealtime()-preparationStart;
  int[] counts=new int[6];long start=android.os.SystemClock.elapsedRealtime();
  byte[] result=generate(file.getAbsolutePath(),prompt.getBytes(StandardCharsets.UTF_8),max,counts);
  if(result==null||counts[1]<1)throw new IOException("No native output");
  String answer=new String(result,StandardCharsets.UTF_8);
  if(answer.trim().isEmpty())throw new IOException("Empty native output");
  return new JSONObject().put("status","PASS").put("model","Qwen2.5-0.5B-Instruct Q4_K_M").put("response",answer).put("generated_tokens",counts[1]).put("prompt_tokens",counts[0]).put("elapsed_ms",android.os.SystemClock.elapsedRealtime()-start).put("asset_prepare_ms",preparationMs).put("model_load_ms",counts[2]).put("context_setup_ms",counts[3]).put("first_token_ms",counts[4]).put("generation_ms",counts[5]).put("decode_tokens_per_second",counts[1]>1&&counts[5]>counts[4]?(counts[1]-1)*1000.0/(counts[5]-counts[4]):JSONObject.NULL).put("native_optimization","O3_candidate").put("model_sha256",SHA).put("cpu_threads",2).put("gpu_layers",0).put("context",1024).put("cognitive_runner_connected",false);
 }
}
EOF
python3 - <<'PY'
from pathlib import Path
p=Path("app/build.gradle")
s=p.read_text()
def once(a,b):
 global s
 assert s.count(a)==1,a
 s=s.replace(a,b,1)
once("applicationId 'co.wataboo.triade.standalone'","applicationId 'co.wataboo.triade.standalone.inference'")
once("versionName '0.1-runtime-lab'","versionName '0.3-performance-lab'")
once(" compileSdk 35"," compileSdk 35\n ndkVersion '28.2.13676358'\n androidResources { noCompress += ['gguf'] }\n externalNativeBuild { cmake { path 'src/main/cpp/CMakeLists.txt'; version '3.22.1' } }")
p.write_text(s)
p=Path("app/src/main/AndroidManifest.xml")
s=p.read_text().replace("Tríade Runtime Lab","Tríade Inference Lab")
p.write_text(s)
p=Path("app/src/main/java/co/wataboo/triade/standalone/MainActivity.java")
s=p.read_text()
once("Sin Termux, sin servidor HTTP, sin permisos de red. No incluye todavía un LLM.","Sin Termux, sin servidor HTTP ni permiso de red. Modelo local incluido. Inferencia directa experimental, todavía no conectada al Runner.")
once('addTile(row2,"Modelos\\nPendiente de inferencia",()->show("No hay modelo ni motor de inferencia instalado."));','addTile(row2,"Modelos\\nQwen 0.5B",()->show("Qwen 2.5 0.5B Q4_K_M incluido. Pulsa Probar modelo o escribe una pregunta. No se guarda en Bodega."));')
once('page.addView(button("Ejecutar",()->{','page.addView(button("Probar modelo local",()->infer("Responde en español: ¿cuánto es 7 más 5?",48)));\n  page.addView(button("Preguntar al modelo local",()->infer(command.getText().toString(),64)));\n  page.addView(button("Ejecutar",()->{')
once('  run("doctor");\n }','  if(getIntent().getBooleanExtra("lab_inference_smoke",false))infer("Complete this sentence: The sky is",16);else run("doctor");\n }')
once(' private void run(String cmd){',''' private void infer(String prompt,int max){
  if(active){return;}
  if(prompt.trim().isEmpty()||prompt.length()>2048){show("Escribe una pregunta de hasta 2048 caracteres.");return;}
  ActivityManager.MemoryInfo m=new ActivityManager.MemoryInfo();getSystemService(ActivityManager.class).getMemoryInfo(m);
  PowerManager power=getSystemService(PowerManager.class);
  if(m.lowMemory||m.availMem<1536L*1048576||(Build.VERSION.SDK_INT>=29&&power.getCurrentThermalStatus()>=3)){show("Inferencia bloqueada por RAM o estado térmico.");return;}
  active=true;show("Preparando modelo local. La primera ejecución extrae y verifica los pesos.");
  Context ctx=getApplicationContext();
  worker.execute(()->{String result;try{
   JSONObject out=NativeInference.run(ctx,prompt,max);
   result=out.getString("response")+"\\n\\n— Telemetría de inferencia local —\\n"+out.toString(2);
   android.util.Log.i("TriadeRuntime","NATIVE_INFERENCE_PASS tokens="+out.getInt("generated_tokens")+" elapsed_ms="+out.getLong("elapsed_ms")+" load_ms="+out.getInt("model_load_ms")+" setup_ms="+out.getInt("context_setup_ms")+" first_token_ms="+out.getInt("first_token_ms")+" generation_ms="+out.getInt("generation_ms"));
  }catch(Exception|LinkageError e){result="Inferencia bloqueada: "+e.getClass().getSimpleName()+" "+e.getMessage();android.util.Log.e("TriadeRuntime","Native inference failure",e);}
  final String value=result;runOnUiThread(()->{active=false;show(value);});});
 }
 private void run(String cmd){''')
p.write_text(s)
PY
echo "Native inference candidate generated; runtime validation required."
