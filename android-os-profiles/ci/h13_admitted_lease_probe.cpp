#include "../h13_admitted_model_lease.hpp"
#include <cassert>
#include <cstdlib>
#include <filesystem>
#include <iostream>
#include <sys/stat.h>

namespace fs = std::filesystem;

template<class F>
static void denied(F&& call) {
    bool blocked = false;
    try { call(); }
    catch (const std::runtime_error&) { blocked = true; }
    assert(blocked);
}

int main() {
    char root[] = "/tmp/triade-admission-XXXXXX";
    assert(mkdtemp(root) != nullptr);
    const std::string qwen = std::string(root) + "/qwen.gguf";
    const std::string nomic = std::string(root) + "/nomic-v2.gguf";
    const std::string slot = std::string(root) + "/native.slot";
    int reads = 0, calls = 0;
    auto work = [&]{ ++calls; };
    denied([&]{ with_admitted_model_lease(qwen, [&]{ ++reads; return false; }, work); });
    assert(reads == 1 && calls == 0 && !fs::exists(slot));

    reads = 0;
    denied([&]{ with_admitted_model_lease(qwen, [&]{
        if (++reads == 1) return true;
        denied([&]{ TriadeModelLease contender(nomic); });
        return false;
    }, work); });
    assert(reads == 2 && calls == 0);
    struct stat before{}, after{};
    assert(stat(slot.c_str(), &before) == 0);
    { TriadeModelLease recovered(nomic); }

    reads = 0;
    {
        TriadeModelLease holder(nomic);
        denied([&]{ with_admitted_model_lease(qwen, [&]{ ++reads; return true; }, work); });
    }
    assert(reads == 1 && calls == 0);

    reads = 0;
    denied([&]{ with_admitted_model_lease(qwen, [&]{ ++reads; return true; }, [&]{
        ++calls;
        denied([&]{ TriadeModelLease contender(nomic); });
        throw std::runtime_error("simulated model load failure");
    }); });
    assert(reads == 2 && calls == 1);
    { TriadeModelLease recovered(nomic); }

    reads = 0;
    with_admitted_model_lease(nomic, [&]{ ++reads; return true; }, [&]{
        ++calls;
        denied([&]{ TriadeModelLease contender(qwen); });
    });
    assert(reads == 2 && calls == 2);
    { TriadeModelLease recovered(qwen); }
    assert(stat(slot.c_str(), &after) == 0);
    assert(before.st_dev == after.st_dev && before.st_ino == after.st_ino);
    fs::remove_all(root);
    std::cout << "ADMITTED_LEASE_HOST_PASS preflight_denied=1 under_lease_denied=1 busy_denied=1 failure_recovered=1 healthy=1 same_inode=true real_sensors=false real_inference=false\n";
}
