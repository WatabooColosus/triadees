#include "turnip_observation.h"
#include <array>
#include <cstddef>

namespace triade::accelerator {
template<size_t N> static bool bounded_name(const char (&s)[N]) noexcept {
    for(size_t i=0;i<N;++i){
        if(s[i]==0)return i>0;
        auto c=static_cast<unsigned char>(s[i]);
        if(c<32||c>126)return false;
    }
    return false;
}
TurnipObservation observe_turnip(PFN_vkGetInstanceProcAddr dispatch,
                                 VkInstance instance) noexcept {
    if(!dispatch||instance==VK_NULL_HANDLE)return {};
    const auto enumerate=reinterpret_cast<PFN_vkEnumeratePhysicalDevices>(
        dispatch(instance,"vkEnumeratePhysicalDevices"));
    const auto properties=reinterpret_cast<PFN_vkGetPhysicalDeviceProperties>(
        dispatch(instance,"vkGetPhysicalDeviceProperties"));
    const auto properties2=reinterpret_cast<PFN_vkGetPhysicalDeviceProperties2>(
        dispatch(instance,"vkGetPhysicalDeviceProperties2"));
    const auto queues=reinterpret_cast<PFN_vkGetPhysicalDeviceQueueFamilyProperties>(
        dispatch(instance,"vkGetPhysicalDeviceQueueFamilyProperties"));
    if(!enumerate||!properties||!properties2||!queues)return {};
    uint32_t n=0;
    if(enumerate(instance,&n,nullptr)!=VK_SUCCESS||n!=1)return {};
    VkPhysicalDevice device=VK_NULL_HANDLE;
    if(enumerate(instance,&n,&device)!=VK_SUCCESS||n!=1||device==VK_NULL_HANDLE)return {};
    VkPhysicalDeviceProperties initial{};
    properties(device,&initial);
    // Core driver properties are required in this conservative profile.
    if(VK_API_VERSION_VARIANT(initial.apiVersion)!=0||
       initial.apiVersion<VK_API_VERSION_1_2)return {};
    VkPhysicalDeviceDriverProperties driver{};
    driver.sType=VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_DRIVER_PROPERTIES;
    VkPhysicalDeviceProperties2 info{};
    info.sType=VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_PROPERTIES_2;
    info.pNext=&driver;
    properties2(device,&info);
    const auto& p=info.properties;
    if(p.apiVersion!=initial.apiVersion||p.vendorID!=initial.vendorID||
       p.deviceID!=initial.deviceID||p.driverVersion!=initial.driverVersion||
       p.deviceType!=initial.deviceType)return {};
    if(p.vendorID!=0x5143||p.deviceID==0||
       p.deviceType!=VK_PHYSICAL_DEVICE_TYPE_INTEGRATED_GPU||
       driver.driverID!=VK_DRIVER_ID_MESA_TURNIP||
       !bounded_name(p.deviceName)||!bounded_name(driver.driverName)||
       !bounded_name(driver.driverInfo))return {};
    n=0;
    queues(device,&n,nullptr);
    if(n==0||n>64)return {};
    std::array<VkQueueFamilyProperties,64> families{};
    const uint32_t capacity=n;
    queues(device,&n,families.data());
    if(n==0||n>capacity)return {};
    for(uint32_t j=0;j<n;++j){
        if(families[j].queueCount&&(families[j].queueFlags&VK_QUEUE_COMPUTE_BIT))
            return {true,p.vendorID,p.deviceID,static_cast<uint32_t>(driver.driverID),
                p.apiVersion,p.driverVersion,j,device};
    }
    return {};
}
}
