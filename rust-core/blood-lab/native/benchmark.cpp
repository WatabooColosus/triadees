// One isolated process per run, same prompt, model and decode configuration.
#include <array>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <string>
#include <sys/resource.h>
extern "C" int32_t triade_llama_benchmark_v1(const char*,const char*,const char*,int32_t,uint8_t*,size_t,int32_t*,int32_t) noexcept;
extern "C" int32_t triade_llama_profile_v1(const char*,const char*,const char*,int32_t,uint8_t*,size_t,int32_t*,int32_t,int32_t) noexcept;
int main(int argc,char** argv){
    if(argc!=3&&argc!=4)return 2;
    const std::string test=argc==4?argv[3]:"color";
    const char* system="Answer with one English color word.";
    const char* prompt="What is the color of a clear daytime sky?";
    const char* expected="blue";
    if(test=="arithmetic"){
        system="Answer with only the number.";
        prompt="What is 2 plus 2?";expected="4";
    }else if(test=="classification"){
        system="Answer only A or B.";
        prompt="Which animal is a mammal? A: dog. B: salmon.";expected="a";
    }else if(test=="spanish"){
        system="Responde con una sola palabra en español.";
        prompt="¿Cuál es el contrario de frío?";expected="caliente";
    }else if(test!="color")return 2;
    const std::string mode=argv[2];
    int32_t layers=0,compatibility=0;
    if(mode=="cpu"){}
#ifdef TRIADE_OPENCL_BENCH
    else if(mode=="opencl-safe-12"){layers=12;compatibility=1;}
#else
    else if(mode=="vulkan")layers=-1;
    else if(mode=="safe-all"){layers=-1;compatibility=1;}
    else if(mode=="safe-4"){layers=4;compatibility=1;}
    else if(mode=="safe-12"){layers=12;compatibility=1;}
#endif
    else if(mode=="cpu-no-fa"){compatibility=1;}
    else return 2;
    std::array<uint8_t,65536> out{};
    std::array<int32_t,5> stats{};
    const auto start=std::chrono::steady_clock::now();
    int n=triade_llama_profile_v1(argv[1],system,prompt,16,out.data(),out.size(),stats.data(),layers,compatibility);
    long long ms=std::chrono::duration_cast<std::chrono::milliseconds>(std::chrono::steady_clock::now()-start).count();
    if(n<=0||size_t(n)>out.size()||stats[0]<1||stats[1]<1||stats[1]>16||stats[2]!=2||stats[4]!=1024){
        std::fprintf(stderr,"BENCH_FAILED mode=%s code=%d\n",argv[2],n);return 3;
    }
    // Fixed public benchmark prompt, never user conversation. Hex preserves
    // the actual bytes even on an incorrect response without log injection.
    std::fprintf(stderr,"BENCH_OUTPUT_HEX=");
    for(int j=0;j<n;++j)std::fprintf(stderr,"%02x",unsigned(out[j]));
    std::fprintf(stderr,"\n");
    std::string answer(reinterpret_cast<char*>(out.data()),n);
    for(char& ch:answer)if(ch>='A'&&ch<='Z')ch=char(ch-'A'+'a');
    size_t first=answer.find_first_not_of(" \r\n\t"),last=answer.find_last_not_of(" \r\n\t.");
    const std::string normalized=first!=std::string::npos&&last!=std::string::npos&&last>=first
        ?answer.substr(first,last-first+1):"";
    // Both caliente and cálido are valid Spanish antonyms of frío.
    // Keep a narrow explicit accepted-answer set; no fuzzy matching.
    bool valid=normalized==expected||(test=="spanish"&&normalized=="cálido");
    struct rusage usage{};if(getrusage(RUSAGE_SELF,&usage)!=0)return 4;
    std::printf("BENCH mode=%s valid=%d prompt_tokens=%d generated_tokens=%d elapsed_ms=%lld peak_rss_kib=%ld requested_gpu_layers=%d\n",
        argv[2],valid?1:0,stats[0],stats[1],ms,usage.ru_maxrss,stats[3]);
    return valid?0:5;
}
