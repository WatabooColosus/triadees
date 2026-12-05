// Intended only for a future private one-shot diagnostic process.
// This entrypoint is not loaded or exposed by the current application.
#include "isolated_inference_receipt.h"
#include <jni.h>
#include <cstring>
extern "C" int32_t triade_llama_generate_v1(const char*,const char*,const char*,int32_t,
                                             uint8_t*,size_t,int32_t*) noexcept;
extern "C" JNIEXPORT jbyteArray JNICALL
Java_co_wataboo_triade_cognitivelab_IsolatedInferenceBridge_runCpuCase(
    JNIEnv* env,jclass,jbyteArray model,jint test_case,jlongArray metrics) {
    if(!model || !metrics || env->GetArrayLength(metrics)!=6 ||
       test_case<0 || test_case>=4) return nullptr;
    const auto length=env->GetArrayLength(model);
    if(length<1 || length>1023) return nullptr;
    char path[1024]{};
    env->GetByteArrayRegion(model,0,length,reinterpret_cast<jbyte*>(path));
    if(env->ExceptionCheck() || path[0]!='/' || std::memchr(path,0,length)) return nullptr;
    // The future service must authenticate, verify the private model and
    // hold an exclusive resource lease before calling. No arbitrary UI path.
    const auto receipt=triade::diagnostic::run_cpu_case(path,test_case,triade_llama_generate_v1);
    const jlong values[6]={receipt.code,receipt.prompt_tokens,receipt.generated_tokens,
        static_cast<jlong>(receipt.elapsed_ms),static_cast<jlong>(receipt.peak_rss_kib),0};
    env->SetLongArrayRegion(metrics,0,6,values);
    if(env->ExceptionCheck() || receipt.code!=0) return nullptr;
    auto output=env->NewByteArray(receipt.size);
    if(output) env->SetByteArrayRegion(output,0,receipt.size,
        reinterpret_cast<const jbyte*>(receipt.output.data()));
    return env->ExceptionCheck()?nullptr:output;
}
