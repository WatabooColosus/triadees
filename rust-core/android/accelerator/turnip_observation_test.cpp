#include "turnip_observation.h"
#include <cassert>
#include <cstring>
#include <cstdio>
using triade::accelerator::observe_turnip;
namespace {
VkPhysicalDeviceProperties p{};
VkDriverId id=VK_DRIVER_ID_MESA_TURNIP;
uint32_t count=1;
bool missing=false,compute=true,changed=false,invalid_name=false,incomplete=false;
VKAPI_ATTR VkResult VKAPI_CALL enumerate(VkInstance,uint32_t* n,VkPhysicalDevice* out){
    if(!out){*n=count;return VK_SUCCESS;}
    if(incomplete)return VK_INCOMPLETE;
    *n=count;
    if(count==1)*out=reinterpret_cast<VkPhysicalDevice>(2);
    return VK_SUCCESS;
}
VKAPI_ATTR void VKAPI_CALL properties(VkPhysicalDevice,VkPhysicalDeviceProperties* out){*out=p;}
VKAPI_ATTR void VKAPI_CALL properties2(VkPhysicalDevice,VkPhysicalDeviceProperties2* out){
    out->properties=p;
    if(changed)out->properties.deviceID++;
    auto* d=static_cast<VkPhysicalDeviceDriverProperties*>(out->pNext);
    d->driverID=id;
    if(invalid_name)std::memset(d->driverName,'x',sizeof(d->driverName));
    else std::strcpy(d->driverName,"turnip");
    std::strcpy(d->driverInfo,"Mesa test fixture");
}
VKAPI_ATTR void VKAPI_CALL queues(VkPhysicalDevice,uint32_t* n,VkQueueFamilyProperties* out){
    *n=1;
    if(out){out->queueCount=1;out->queueFlags=compute?VK_QUEUE_COMPUTE_BIT:VK_QUEUE_GRAPHICS_BIT;}
}
VKAPI_ATTR PFN_vkVoidFunction VKAPI_CALL dispatch(VkInstance,const char* name){
    if(!std::strcmp(name,"vkEnumeratePhysicalDevices"))return reinterpret_cast<PFN_vkVoidFunction>(enumerate);
    if(!std::strcmp(name,"vkGetPhysicalDeviceProperties"))return reinterpret_cast<PFN_vkVoidFunction>(properties);
    if(!std::strcmp(name,"vkGetPhysicalDeviceProperties2"))return missing?nullptr:reinterpret_cast<PFN_vkVoidFunction>(properties2);
    if(!std::strcmp(name,"vkGetPhysicalDeviceQueueFamilyProperties"))return reinterpret_cast<PFN_vkVoidFunction>(queues);
    return nullptr;
}
}
int main(){
    p.apiVersion=VK_API_VERSION_1_2;p.vendorID=0x5143;p.deviceID=730;p.driverVersion=1;
    p.deviceType=VK_PHYSICAL_DEVICE_TYPE_INTEGRATED_GPU;
    std::strcpy(p.deviceName,"Adreno fixture");
    const auto instance=reinterpret_cast<VkInstance>(1);
    auto check=[&](){return observe_turnip(dispatch,instance).valid;};
    auto good=observe_turnip(dispatch,instance);
    assert(good.valid&&good.driver==18&&good.device==730&&good.compute_family==0);
    id=VK_DRIVER_ID_QUALCOMM_PROPRIETARY;assert(!check());id=VK_DRIVER_ID_MESA_TURNIP;
    id=VK_DRIVER_ID_GOOGLE_SWIFTSHADER;assert(!check());id=VK_DRIVER_ID_MESA_TURNIP;
    p.vendorID=1;assert(!check());p.vendorID=0x5143;
    p.deviceID=0;assert(!check());p.deviceID=730;
    p.deviceType=VK_PHYSICAL_DEVICE_TYPE_CPU;assert(!check());p.deviceType=VK_PHYSICAL_DEVICE_TYPE_INTEGRATED_GPU;
    p.apiVersion=VK_API_VERSION_1_1;assert(!check());p.apiVersion=VK_API_VERSION_1_2;
    count=0;assert(!check());count=2;assert(!check());count=1;
    compute=false;assert(!check());compute=true;
    changed=true;assert(!check());changed=false;
    missing=true;assert(!check());missing=false;
    invalid_name=true;assert(!check());invalid_name=false;
    incomplete=true;assert(!check());incomplete=false;
    assert(!observe_turnip(nullptr,instance).valid);
    assert(!observe_turnip(dispatch,VK_NULL_HANDLE).valid);
    assert(check());
    std::puts("H7_TURNIP_DISPATCH_CONTRACT_PASS synthetic=true physical=false inference=false");
}
