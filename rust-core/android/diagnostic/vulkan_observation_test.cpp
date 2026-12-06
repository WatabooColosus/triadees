#include "vulkan_observation.h"
#include <cassert>
#include <iostream>
using triade::diagnostic::observe_vulkan_log;
int main() {
    const char* good = "load_tensors: offloaded 12/25 layers to GPU\nload_tensors: Vulkan0 model buffer size = 128.25 MiB\n";
    auto result = observe_vulkan_log(good, false);
    assert(result.valid && result.layers == 12 && result.total_layers == 25
        && result.buffer_bytes == 134479872);
    assert(!observe_vulkan_log(good, true).valid);
    assert(!observe_vulkan_log("requested_gpu_layers=12\n", false).valid);
    assert(!observe_vulkan_log("offloaded 12/25 layers to GPU\n", false).valid);
    assert(!observe_vulkan_log("Vulkan0 model buffer size = 4 MiB\n", false).valid);
    assert(!observe_vulkan_log("offloaded 0/25 layers to GPU\nVulkan0 model buffer size = 4 MiB\n", false).valid);
    assert(!observe_vulkan_log("offloaded 26/25 layers to GPU\nVulkan0 model buffer size = 4 MiB\n", false).valid);
    assert(!observe_vulkan_log("offloaded 12/25 layers to GPU\nVulkan0 model buffer size = 0 MiB\n", false).valid);
    assert(!observe_vulkan_log("offloaded 12/25 layers to GPU\nVulkan0 model buffer size = 4 MiB", false).valid);
    assert(!observe_vulkan_log(std::string(good)+"offloaded 0/25 layers to GPU\n", false).valid);
    assert(!observe_vulkan_log(std::string(good)+"Vulkan0 model buffer size = 5 MiB\n", false).valid);
    assert(!observe_vulkan_log(std::string(good)+std::string(4097,'x')+"\n", false).valid);
    std::cout << "H64_VULKAN_OBSERVATION_PASS checks=12 synthetic=true physical=false production=false\n";
}
