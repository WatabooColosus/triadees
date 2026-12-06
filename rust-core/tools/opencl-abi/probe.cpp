// Compile-only laboratory tool. Resolve the actual engine's imported OpenCL
// symbols from the public Android loader. Never load an arbitrary path.
#include <cstdio>
#include <cstring>
#include <dlfcn.h>
#include "required_cl_symbols.h"
int main(){
    void* lib=dlopen("libOpenCL.so",RTLD_NOW|RTLD_LOCAL);
    if(!lib){std::puts("OPENCL_ABI_UNAVAILABLE loader");return 2;}
    unsigned missing=0;
    for(const char* name:required_cl_symbols){
        dlerror();
        void* symbol=dlsym(lib,name);
        if(!symbol||dlerror()){std::printf("OPENCL_ABI_MISSING %s\n",name);++missing;}
    }
    dlclose(lib);
    if(missing){std::printf("OPENCL_ABI_INCOMPATIBLE missing=%u\n",missing);return 3;}
    std::printf("OPENCL_ABI_SYMBOLS_PRESENT count=%zu inference=false physical_attested=false\n",
        sizeof(required_cl_symbols)/sizeof(required_cl_symbols[0]));
    return 0;
}
