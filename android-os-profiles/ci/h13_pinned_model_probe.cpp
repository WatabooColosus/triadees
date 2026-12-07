#include "../h13_pinned_model_file.hpp"
#include <cassert>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <iostream>

namespace fs = std::filesystem;

static void put(const std::string& path, const std::string& bytes) {
    const int fd = open(path.c_str(), O_WRONLY | O_CREAT | O_EXCL, 0600);
    assert(fd >= 0);
    assert(write(fd, bytes.data(), bytes.size()) ==
        static_cast<ssize_t>(bytes.size()));
    assert(close(fd) == 0);
}

static std::string get(const std::string& path) {
    std::ifstream in(path);
    assert(in);
    return std::string(std::istreambuf_iterator<char>(in), {});
}

template<class F>
static void denied(F&& call) {
    bool blocked = false;
    try { call(); }
    catch (const std::runtime_error&) { blocked = true; }
    assert(blocked);
}

int main() {
    char root[] = "/tmp/triade-pin-XXXXXX";
    assert(mkdtemp(root));
    const std::string qwen = std::string(root) + "/qwen.gguf";
    const std::string nomic = std::string(root) + "/nomic-v2.gguf";
    const std::string other = std::string(root) + "/replacement";
    put(qwen, "verified-fixture-not-gguf");
    put(nomic, "nomic-fixture");
    {
        TriadePinnedModelFile pinned(qwen);
        denied([&]{ TriadeModelLease contender(nomic); });
        put(other, "replacement-fixture");
        // Non-cooperative rename deliberately ignores the lease.
        assert(rename(other.c_str(), qwen.c_str()) == 0);
        assert(get(qwen) == "replacement-fixture");
        assert(get(pinned.descriptor_path()) == "verified-fixture-not-gguf");
    }
    { TriadePinnedModelFile recovered(nomic); }
    assert(unlink(qwen.c_str()) == 0);
    assert(symlink(nomic.c_str(), qwen.c_str()) == 0);
    denied([&]{ TriadePinnedModelFile alias(qwen); });
    assert(unlink(qwen.c_str()) == 0);
    assert(link(nomic.c_str(), qwen.c_str()) == 0);
    denied([&]{ TriadePinnedModelFile alias(qwen); });
    assert(unlink(qwen.c_str()) == 0);
    put(qwen, "");
    denied([&]{ TriadePinnedModelFile empty(qwen); });
    assert(truncate(qwen.c_str(), 601LL * 1048576) == 0);
    denied([&]{ TriadePinnedModelFile oversized(qwen); });
    assert(unlink(qwen.c_str()) == 0);
    put(qwen, "private");
    assert(chmod(qwen.c_str(), 0644) == 0);
    denied([&]{ TriadePinnedModelFile public_file(qwen); });
    assert(chmod(qwen.c_str(), 0600) == 0);
    { TriadePinnedModelFile recovered(qwen); }
    fs::remove_all(root);
    std::cout << "PINNED_MODEL_HOST_PASS rename_pinned=true busy_denied=true symlink_denied=true hardlink_denied=true empty_denied=true oversized_denied=true public_denied=true recovered=true sha_verified=false real_inference=false\n";
}
