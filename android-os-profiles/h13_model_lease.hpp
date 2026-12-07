#pragma once
// H13 lab: same flock protocol and inode as the Rust/Python slot.
// The model path comes from the app-private VerifiedModelStore.
#include <fcntl.h>
#include <sys/file.h>
#include <sys/stat.h>
#include <unistd.h>
#include <stdexcept>
#include <string>

class TriadeModelLease final {
    int fd_ = -1;
public:
    explicit TriadeModelLease(const std::string& model) {
        const auto sep = model.find_last_of('/');
        if (sep == std::string::npos || sep == 0)
            throw std::runtime_error("invalid model path");
        const auto name = model.substr(sep + 1);
        if (name != "qwen.gguf" && name != "nomic-v2.gguf")
            throw std::runtime_error("unknown model slot identity");
        const int dir = open(model.substr(0, sep).c_str(),
            O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
        if (dir < 0) throw std::runtime_error("slot directory unavailable");
        struct stat info{};
        if (fstat(dir, &info) != 0 || info.st_uid != getuid() ||
            (info.st_mode & 0077) != 0) {
            close(dir);
            throw std::runtime_error("slot directory not private");
        }
        const int candidate = openat(dir, "native.slot",
            O_RDWR | O_CREAT | O_NOFOLLOW | O_CLOEXEC | O_NONBLOCK, 0600);
        close(dir);
        if (candidate < 0) throw std::runtime_error("slot unavailable");
        if (fstat(candidate, &info) != 0 || !S_ISREG(info.st_mode) ||
            info.st_uid != getuid() || (info.st_mode & 0077) != 0 ||
            info.st_nlink != 1) {
            close(candidate);
            throw std::runtime_error("invalid slot inode");
        }
        if (flock(candidate, LOCK_EX | LOCK_NB) != 0) {
            close(candidate);
            throw std::runtime_error("model slot busy or unavailable");
        }
        fd_ = candidate;
    }
    TriadeModelLease(const TriadeModelLease&) = delete;
    TriadeModelLease& operator=(const TriadeModelLease&) = delete;
    ~TriadeModelLease() { if (fd_ >= 0) close(fd_); }
};
