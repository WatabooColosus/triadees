#pragma once
#include <cstdint>
#include <string_view>

namespace triade::diagnostic {
struct OffloadObservation {
    bool valid = false;
    uint32_t layers = 0;
    uint32_t total_layers = 0;
    uint64_t buffer_bytes = 0;
};
// Engine-generated log only. Not a hardware attestation or inference verdict.
OffloadObservation observe_vulkan_log(std::string_view log, bool truncated) noexcept;
}
