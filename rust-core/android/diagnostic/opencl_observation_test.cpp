#include "opencl_observation.h"
#include <cassert>
#include <cstdio>
#include <string>
using triade::diagnostic::observe_opencl_log;
int main(){
    const std::string d="QUALCOMM Adreno fixture",v="driver fixture";
    const std::string id="ggml_opencl: OpenCL device: "+d+"\nggml_opencl: OpenCL driver: "+v+"\n";
    const std::string layers="load_tensors: offloaded 12/25 layers to GPU\n";
    const std::string buffer="load_tensors:       OpenCL model buffer size =    42.25 MiB\n";
    auto good=id+layers+buffer;
    auto r=observe_opencl_log(good,false,d,v);
    assert(r.valid&&r.layers==12&&r.total_layers==25&&r.buffer_bytes==44302336);
    auto deny=[&](const std::string& s){assert(!observe_opencl_log(s,false,d,v).valid);};
    deny(id+layers);
    deny(id+buffer);
    deny(layers+buffer);
    deny(good+layers);
    deny(good+buffer);
    deny(good+id);
    deny(id+"load_tensors: offloaded 0/25 layers to GPU\n"+buffer);
    deny(id+"load_tensors: offloaded 13/25 layers to GPU\n"+buffer);
    deny(id+"load_tensors: offloaded 12/10 layers to GPU\n"+buffer);
    deny(id+layers+"load_tensors: OpenCL model buffer size = 0.00 MiB\n");
    deny(good+"ggml_opencl: warning, the default device is not a GPU: 'CPU'.\n");
    deny(good+"load_tensors: Vulkan0 model buffer size = 10.00 MiB\n");
    deny(good.substr(0,good.size()-1));
    deny(good+std::string(4097,'x')+"\n");
    assert(!observe_opencl_log(good,true,d,v).valid);
    assert(!observe_opencl_log(good,false,d,"other driver").valid);
    assert(!observe_opencl_log(good,false,"unknown",v).valid);
    std::puts("H7_OPENCL_OFFLOAD_LOG_PASS synthetic=true physical=false inference=false");
}
