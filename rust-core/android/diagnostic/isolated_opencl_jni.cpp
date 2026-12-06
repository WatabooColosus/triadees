// One-shot JNI for a SEPARATE OpenCL diagnostic build. Never load into
// the resident CPU process or reuse the process for another profile.
#include "opencl_observation.h"
#include "../accelerator/opencl_identity.h"
#include "llama.h"
#include <jni.h>
#include <array>
#include <atomic>
#include <chrono>
#include <cstdlib>
#include <cstring>
#include <mutex>
#include <string_view>
#include <sys/resource.h>
extern "C" int32_t triade_llama_profile_v1(const char*,const char*,const char*,int32_t,
    uint8_t*,size_t,int32_t*,int32_t,int32_t) noexcept;
namespace {
std::atomic<bool> started{false};
std::mutex log_mutex;
std::array<char,262144> engine_log{};
size_t used=0;
bool truncated=false;
void capture(ggml_log_level, const char* text, void*) noexcept {
    if (!text) return;
    try {
        std::lock_guard<std::mutex> lock(log_mutex);
        const auto size=std::strlen(text);
        if (size>engine_log.size()-used) { truncated=true;return; }
        std::memcpy(engine_log.data()+used,text,size);
        used+=size;
    } catch (...) {
        // A mutex failure cannot be safely reconciled. Terminate disposable worker.
        std::abort();
    }
}
}
extern "C" JNIEXPORT jbyteArray JNICALL
Java_co_wataboo_triade_cognitivelab_IsolatedOpenClBridge_runCase(
    JNIEnv* env,jclass,jbyteArray model,jint test_case,jint profile,jlongArray metrics) {
    if (!model || !metrics || env->GetArrayLength(metrics)!=9 || test_case<0 ||
        test_case>3 || profile!=12) return nullptr;
    const auto len=env->GetArrayLength(model);
    if (len<1 || len>1023) return nullptr;
    char path[1024]{};
    env->GetByteArrayRegion(model,0,len,reinterpret_cast<jbyte*>(path));
    if (env->ExceptionCheck() || path[0]!='/' || std::memchr(path,0,len)) return nullptr;
    if (started.exchange(true)) return nullptr;
    // Disallow inherited platform/device overrides. Disable persistent
    // compiled kernel cache for comparable isolated cold measurements.
    const char* flags[]={"GGML_OPENCL_PLATFORM","GGML_OPENCL_DEVICE","GGML_OPENCL_OPFILTER",
        "GGML_OPENCL_DISABLE_FUSION","GGML_OPENCL_KERNEL_CACHE_DIR"};
    for(auto flag:flags)if(std::getenv(flag))return nullptr;
    if(setenv("GGML_OPENCL_DISABLE_FUSION","1",0)!=0||
       setenv("GGML_OPENCL_KERNEL_CACHE_DIR","0",0)!=0)return nullptr;
    const auto begin=std::chrono::steady_clock::now();
    triade::diagnostic::OpenClIdentity identity;
    if(!triade::diagnostic::preflight_opencl(identity)){
        const jlong failure[9]={-11,0,0,0,0,12,0,0,0};
        env->SetLongArrayRegion(metrics,0,9,failure);
        return nullptr;
    }
    const char* systems[]={"Answer with one English color word.","Answer with only the number.",
        "Answer only A or B.","Responde con una sola palabra en español."};
    const char* prompts[]={"What is the color of a clear daytime sky?","What is 2 plus 2?",
        "Which animal is a mammal? A: dog. B: salmon.","¿Cuál es el contrario de frío?"};
    // Static callback storage lives until the child process dies.
    // No raw logs leave this process; only bounded derived metrics.
    llama_log_set(capture,nullptr);
    std::array<uint8_t,256> output{};
    std::array<int32_t,5> stats{};
    const auto size=triade_llama_profile_v1(path,systems[test_case],prompts[test_case],16,
        output.data(),output.size(),stats.data(),profile,1);
    const auto ms=std::chrono::duration_cast<std::chrono::milliseconds>(
        std::chrono::steady_clock::now()-begin).count();
    struct rusage usage{};
    const bool rss=getrusage(RUSAGE_SELF,&usage)==0 && usage.ru_maxrss>0
        && usage.ru_maxrss<=65536L*1024;
    triade::diagnostic::OffloadObservation observed;
    {
        std::lock_guard<std::mutex> lock(log_mutex);
        observed=triade::diagnostic::observe_opencl_log(
            std::string_view(engine_log.data(),used),truncated,identity.device,identity.driver);
    }
    const bool valid=size>0 && size<=static_cast<int32_t>(output.size()) &&
        stats[0]>0 && stats[0]<=512 && stats[1]>0 && stats[1]<=16 &&
        stats[2]==2 && stats[3]==profile && stats[4]==1024 && rss && ms>=0 &&
        ms<=180000 && observed.valid && observed.layers<=12;
    const jlong values[9]={valid?0:-10,stats[0],stats[1],ms>0?ms:1,
        rss?usage.ru_maxrss:0,profile,observed.layers,observed.total_layers,
        static_cast<jlong>(observed.buffer_bytes)};
    env->SetLongArrayRegion(metrics,0,9,values);
    if (env->ExceptionCheck() || !valid) return nullptr;
    auto result=env->NewByteArray(size);
    if (result) env->SetByteArrayRegion(result,0,size,reinterpret_cast<const jbyte*>(output.data()));
    return env->ExceptionCheck()?nullptr:result;
}
