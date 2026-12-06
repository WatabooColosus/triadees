#include "vulkan_observation.h"
#include <cmath>
#include <regex>
#include <string>

namespace triade::diagnostic {
OffloadObservation observe_vulkan_log(std::string_view log, bool truncated) noexcept {
    if (truncated || log.empty() || log.size() > 262144) return {};
    try {
        const std::regex layers(R"((?:^|[ :])offloaded ([0-9]{1,4})/([0-9]{1,4}) layers to GPU[ \r]*$)");
        const std::regex buffer(R"((?:^|[ :])Vulkan[0-9]{1,3} model buffer size[ ]*=[ ]*([0-9]{1,8}(?:\.[0-9]{1,6})?)[ ]*MiB[ \r]*$)");
        OffloadObservation result;
        size_t layer_records = 0;
        while (!log.empty()) {
            const auto split = log.find('\n');
            if (split == std::string_view::npos) return {}; // incomplete line
            auto view = log.substr(0, split);
            log.remove_prefix(split + 1);
            if (view.size() > 4096) return {};
            const std::string line(view);
            std::smatch match;
            if (line.find("layers to GPU") != std::string::npos &&
                line.find("offloaded") != std::string::npos) {
                if (!std::regex_search(line, match, layers) || ++layer_records != 1) return {};
                result.layers = static_cast<uint32_t>(std::stoul(match[1].str()));
                result.total_layers = static_cast<uint32_t>(std::stoul(match[2].str()));
                if (!result.layers || result.layers > result.total_layers) return {};
            }
            if (line.find("Vulkan") != std::string::npos &&
                line.find("model buffer size") != std::string::npos) {
                if (!std::regex_search(line, match, buffer) || result.buffer_bytes) return {};
                const double mib = std::stod(match[1].str());
                if (!std::isfinite(mib) || mib <= 0 || mib > 65536) return {};
                result.buffer_bytes = static_cast<uint64_t>(mib * 1048576.0);
                if (!result.buffer_bytes) return {};
            }
        }
        result.valid = layer_records == 1 && result.buffer_bytes > 0;
        return result.valid ? result : OffloadObservation{};
    } catch (...) {
        return {};
    }
}
}
