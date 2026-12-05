#include "isolated_inference_receipt.h"
#include <chrono>
#include <sys/resource.h>

namespace triade::diagnostic {
Receipt run_cpu_case(const char* model, int32_t test_case, Generate generate) noexcept {
    Receipt receipt;
    if (!model || !*model || !generate || test_case < 0 || test_case >= 4) return receipt;
    const char* systems[] = {
        "Answer with one English color word.", "Answer with only the number.",
        "Answer only A or B.", "Responde con una sola palabra en español."
    };
    const char* prompts[] = {
        "What is the color of a clear daytime sky?", "What is 2 plus 2?",
        "Which animal is a mammal? A: dog. B: salmon.", "¿Cuál es el contrario de frío?"
    };
    try {
        std::array<int32_t,5> stats{};
        const auto start=std::chrono::steady_clock::now();
        const auto n=generate(model,systems[test_case],prompts[test_case],16,
                              receipt.output.data(),receipt.output.size(),stats.data());
        const auto elapsed=std::chrono::duration_cast<std::chrono::milliseconds>(
            std::chrono::steady_clock::now()-start).count();
        receipt.elapsed_ms=elapsed>0?static_cast<uint64_t>(elapsed):1;
        struct rusage usage{};
        if(getrusage(RUSAGE_SELF,&usage)==0 && usage.ru_maxrss>0)
            receipt.peak_rss_kib=static_cast<uint64_t>(usage.ru_maxrss);
        if(n<=0) {receipt.code=n;return receipt;}
        if(static_cast<size_t>(n)>receipt.output.size() || stats[0]<1 || stats[0]>512 ||
           stats[1]<1 || stats[1]>16 || stats[2]!=2 || stats[3]!=0 || stats[4]!=1024 ||
           receipt.elapsed_ms>180000 || receipt.peak_rss_kib==0 ||
           receipt.peak_rss_kib>65536ULL*1024) {
            receipt.code=-10;return receipt;
        }
        receipt.code=0;
        receipt.size=n;
        receipt.prompt_tokens=stats[0];
        receipt.generated_tokens=stats[1];
        return receipt;
    } catch (...) {
        receipt.code=-11;
        return receipt;
    }
}
}
