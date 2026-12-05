#include "isolated_inference_receipt.h"
#include <cassert>
#include <cstring>
#include <iostream>
using namespace triade::diagnostic;
static int calls=0;
static int behavior=0;
static int32_t fake(const char*,const char*,const char* prompt,int32_t cap,
                    uint8_t* out,size_t capacity,int32_t* stats) {
    ++calls;
    assert(cap==16 && capacity==256);
    assert(std::strlen(prompt)>0);
    if(behavior==1)return -5;
    stats[0]=12;stats[1]=1;stats[2]=2;stats[3]=behavior==2?4:0;stats[4]=1024;
    std::memcpy(out,"blue",4);
    return behavior==3?257:4;
}
int main(){
    assert(run_cpu_case("/fixture",4,fake).code==-1 && calls==0);
    for(int c=0;c<4;++c){
        auto r=run_cpu_case("/fixture",c,fake);
        assert(r.code==0 && r.size==4 && r.prompt_tokens==12 && r.peak_rss_kib>0);
    }
    behavior=1;assert(run_cpu_case("/fixture",0,fake).code==-5);
    behavior=2;assert(run_cpu_case("/fixture",0,fake).code==-10);
    behavior=3;assert(run_cpu_case("/fixture",0,fake).code==-10);
    std::cout<<"H64_NATIVE_CPU_TRANSPORT_PASS synthetic=true physical=false production=false\n";
}
