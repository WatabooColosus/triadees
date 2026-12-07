#pragma once
// Linux lab only: pin a model inode while holding the shared model lease.
// Does not authenticate bytes, prevent non-cooperative in-place writes,
// or establish that Android/llama.cpp accepts /proc/self/fd paths.
#include "h13_model_lease.hpp"
#include <cstdint>

class TriadePinnedModelFile final {
    TriadeModelLease lease_;
    int fd_ = -1;
public:
    explicit TriadePinnedModelFile(const std::string& model)
        : lease_(model) {
        const auto sep = model.find_last_of('/');
        const auto name = model.substr(sep + 1);
        const std::uint64_t limit =
            (name == "qwen.gguf" ? 600ULL : 400ULL) * 1048576ULL;
        const int dir = open(model.substr(0, sep).c_str(),
            O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
        if (dir < 0) throw std::runtime_error("model directory unavailable");
        struct stat info{};
        if (fstat(dir, &info) != 0 || info.st_uid != getuid() ||
            (info.st_mode & 0077) != 0) {
            close(dir);
            throw std::runtime_error("model directory not private");
        }
        const int file = openat(dir, name.c_str(),
            O_RDONLY | O_NOFOLLOW | O_CLOEXEC | O_NONBLOCK);
        close(dir);
        if (file < 0) throw std::runtime_error("model file unavailable");
        if (fstat(file, &info) != 0 || !S_ISREG(info.st_mode) ||
            info.st_uid != getuid() || (info.st_mode & 0077) != 0 ||
            info.st_nlink != 1 || info.st_size <= 0 ||
            static_cast<std::uint64_t>(info.st_size) > limit) {
            close(file);
            throw std::runtime_error("invalid model inode");
        }
        fd_ = file;
    }
    TriadePinnedModelFile(const TriadePinnedModelFile&) = delete;
    TriadePinnedModelFile& operator=(const TriadePinnedModelFile&) = delete;
    ~TriadePinnedModelFile() { if (fd_ >= 0) close(fd_); }
    std::string descriptor_path() const {
        return "/proc/self/fd/" + std::to_string(fd_);
    }
};
