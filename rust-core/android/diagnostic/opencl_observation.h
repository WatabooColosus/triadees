#pragma once
#include "vulkan_observation.h"

namespace triade::diagnostic {
// Conservative observation of one isolated safe-12 run. Not attestation.
// Require a separately verified GPU compute receipt and device identity.
OffloadObservation observe_opencl_log(std::string_view log, bool truncated,
    std::string_view expected_device, std::string_view expected_driver) noexcept;
}
