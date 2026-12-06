#include "opencl_observation.h"
#include <cmath>
#include <regex>
#include <string>

namespace triade::diagnostic {
static bool identity(std::string_view value) {
    if(value.empty()||value.size()>255||value=="unknown")return false;
    for(unsigned char c:value)if(c<32||c>126)return false;
    return true;
}
OffloadObservation observe_opencl_log(std::string_view log, bool truncated,
    std::string_view expected_device, std::string_view expected_driver) noexcept {
    if(truncated||log.empty()||log.size()>262144||
       !identity(expected_device)||!identity(expected_driver)||
       expected_device.find("Adreno")==std::string_view::npos)return {};
    try{
        const std::regex layers(R"((?:^|[ :])offloaded ([0-9]{1,4})/([0-9]{1,4}) layers to GPU[ \r]*$)");
        const std::regex buffer(R"((?:^|[ :])OpenCL model buffer size[ ]*=[ ]*([0-9]{1,8}(?:\.[0-9]{1,6})?)[ ]*MiB[ \r]*$)");
        const std::string device_line="ggml_opencl: OpenCL device: "+std::string(expected_device);
        const std::string driver_line="ggml_opencl: OpenCL driver: "+std::string(expected_driver);
        OffloadObservation result;
        unsigned device_count=0,driver_count=0,layer_count=0;
        while(!log.empty()){
            auto split=log.find('\n');
            if(split==std::string_view::npos||split>4096)return {};
            auto view=log.substr(0,split);log.remove_prefix(split+1);
            if(!view.empty()&&view.back()=='\r')view.remove_suffix(1);
            std::string line(view);
            std::smatch match;
            if(view.find("default device is not a GPU")!=std::string_view::npos)return {};
            if(view.find("ggml_opencl: OpenCL device:")!=std::string_view::npos){
                if(view!=device_line||++device_count!=1)return {};
            }
            if(view.find("ggml_opencl: OpenCL driver:")!=std::string_view::npos){
                if(view!=driver_line||++driver_count!=1)return {};
            }
            if(view.find("offloaded")!=std::string_view::npos&&view.find("layers to GPU")!=std::string_view::npos){
                if(!std::regex_search(line,match,layers)||++layer_count!=1)return {};
                result.layers=static_cast<uint32_t>(std::stoul(match[1].str()));
                result.total_layers=static_cast<uint32_t>(std::stoul(match[2].str()));
                if(!result.layers||result.layers>12||result.layers>result.total_layers)return {};
            }
            if(view.find("model buffer size")!=std::string_view::npos){
                if(view.find("Vulkan")!=std::string_view::npos||view.find("CUDA")!=std::string_view::npos)return {};
                if(view.find("OpenCL")!=std::string_view::npos){
                    if(result.buffer_bytes||!std::regex_search(line,match,buffer))return {};
                    double mib=std::stod(match[1].str());
                    if(!std::isfinite(mib)||mib<=0||mib>65536)return {};
                    result.buffer_bytes=static_cast<uint64_t>(mib*1048576.0);
                    if(!result.buffer_bytes)return {};
                }
            }
        }
        result.valid=device_count==1&&driver_count==1&&layer_count==1&&result.buffer_bytes>0;
        return result.valid?result:OffloadObservation{};
    }catch(...){return {};}
}
}
