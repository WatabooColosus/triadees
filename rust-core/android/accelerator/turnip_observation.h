#pragma once
#include <vulkan/vulkan.h>

namespace triade::accelerator {
struct TurnipObservation {
    bool valid=false;
    uint32_t vendor=0, device=0, driver=0, api=0, driver_version=0;
    uint32_t compute_family=0;
    VkPhysicalDevice physical_device=VK_NULL_HANDLE;
};
// Caller supplies its live instance and explicit loader dispatch. Never
// resolves global Vulkan symbols or creates a replacement loader.
TurnipObservation observe_turnip(PFN_vkGetInstanceProcAddr dispatch,
                                 VkInstance instance) noexcept;
}
