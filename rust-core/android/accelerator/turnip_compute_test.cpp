#include "turnip_compute.h"
#include <cassert>
#include <cstdio>
static PFN_vkVoidFunction VKAPI_CALL missing(VkInstance,const char*){return nullptr;}
int main(){
    uint32_t result=99;int retire=99;
    assert(triade_turnip_compute(nullptr,VK_NULL_HANDLE,&result,&retire)!=0);
    assert(result==0&&retire==0);
    result=99;retire=99;
    assert(triade_turnip_compute(missing,reinterpret_cast<VkInstance>(1),&result,&retire)!=0);
    assert(result==0&&retire==0);
    assert(triade_turnip_compute(missing,reinterpret_cast<VkInstance>(1),nullptr,&retire)!=0);
    std::puts("H7_TURNIP_COMPUTE_NEGATIVE_PASS synthetic=true compute_executed=false");
}
