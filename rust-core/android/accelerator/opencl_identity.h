#pragma once
#include <string>

namespace triade::diagnostic {
struct OpenClIdentity {
    std::string device;
    std::string driver;
};
// In-process GPU compute and exact identity; no physical attestation.
bool preflight_opencl(OpenClIdentity& result) noexcept;
}
