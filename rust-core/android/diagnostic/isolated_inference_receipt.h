#pragma once
#include <array>
#include <cstddef>
#include <cstdint>

// Isolated fixed-case diagnostic. Requested acceleration != observed offload.
// No filesystem, model hash verification, permission or scheduler authority.
namespace triade::diagnostic {
using Generate = int32_t (*)(const char*,const char*,const char*,int32_t,
                             uint8_t*,size_t,int32_t*);
struct Receipt {
    int32_t code = -1;
    std::array<uint8_t,256> output{};
    int32_t size = 0;
    int32_t prompt_tokens = 0;
    int32_t generated_tokens = 0;
    uint64_t elapsed_ms = 0;
    uint64_t peak_rss_kib = 0;
};
Receipt run_cpu_case(const char* model, int32_t test_case, Generate generate) noexcept;
}
