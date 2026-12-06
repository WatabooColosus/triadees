#include "turnip_compute.h"
#include "turnip_observation.h"
extern "C" int triade_turnip_identity(PFN_vkGetInstanceProcAddr dispatch,
    VkInstance instance,VkPhysicalDevice* device,uint32_t* family) {
    if(!device||!family)return 0;
    *device=VK_NULL_HANDLE;*family=0;
    auto info=triade::accelerator::observe_turnip(dispatch,instance);
    if(!info.valid)return 0;
    *device=info.physical_device;
    *family=info.compute_family;
    return 1;
}
