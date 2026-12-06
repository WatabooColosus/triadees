#pragma once
#include <vulkan/vulkan.h>
#ifdef __cplusplus
extern "C" {
#endif
// Caller-owned live Vulkan 1.2 instance, verified driver and explicit
// dispatch. Does not load a driver. On timeout caller must retire process.
// Return 0 only when actual compute output is correct; no attestation.
int triade_turnip_compute(PFN_vkGetInstanceProcAddr dispatch, VkInstance instance,
                         uint32_t* observed, int* retire_process);
int triade_turnip_identity(PFN_vkGetInstanceProcAddr dispatch, VkInstance instance,
                          VkPhysicalDevice* device, uint32_t* family);
#ifdef __cplusplus
}
#endif
