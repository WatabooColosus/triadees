// One isolated process per run, same prompt, model and decode configuration.
#include <array>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <string>
#include <sys/resource.h>
extern "C" int32_t triade_llama_benchmark_v1(const char*,const char*,const char*,int32_t,uint8_t*,size_t,int32_t*,int32_t) noexcept;
int main(int argc,char** argv){
    if(argc!=3||(std::strcmp(argv[2],"cpu")&&std::strcmp(argv[2],"vulkan")))return 2;
    const bool gpu=std::strcmp(argv[2],"vulkan")==0;
    std::array<uint8_t,65536> out{};
    std::array<int32_t,5> stats{};
    const auto start=std::chrono::steady_clock::now();
    int n=triade_llama_benchmark_v1(argv[1],"Answer with one English color word.",
        "What is the color of a clear daytime sky?",16,out.data(),out.size(),stats.data(),gpu?1:0);
    long long ms=std::chrono::duration_cast<std::chrono::milliseconds>(std::chrono::steady_clock::now()-start).count();
    if(n<=0||size_t(n)>out.size()||stats[0]<1||stats[1]<1||stats[1]>16||stats[2]!=2||stats[4]!=1024){
        std::fprintf(stderr,"BENCH_FAILED mode=%s code=%d\n",argv[2],n);return 3;
    }
    std::string answer(reinterpret_cast<char*>(out.data()),n);
    for(char& ch:answer)if(ch>='A'&&ch<='Z')ch=char(ch-'A'+'a');
    size_t first=answer.find_first_not_of(" \r\n\t"),last=answer.find_last_not_of(" \r\n\t.");
    bool valid=first!=std::string::npos&&last!=std::string::npos&&last>=first&&answer.substr(first,last-first+1)=="blue";
    struct rusage usage{};if(getrusage(RUSAGE_SELF,&usage)!=0)return 4;
    std::printf("BENCH mode=%s valid=%d prompt_tokens=%d generated_tokens=%d elapsed_ms=%lld peak_rss_kib=%ld requested_gpu_layers=%d\n",
        argv[2],valid?1:0,stats[0],stats[1],ms,usage.ru_maxrss,stats[3]);
    return valid?0:5;
}
