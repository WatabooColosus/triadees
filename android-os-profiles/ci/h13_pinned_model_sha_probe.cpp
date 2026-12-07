// Host laboratory: hash the exact descriptor path while its lease remains held.
// OpenSSL is a test dependency only, not an Android runtime dependency.
#include "../h13_pinned_model_file.hpp"
#include <openssl/evp.h>
#include <array>
#include <cassert>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <memory>
#include <sstream>

static std::string digest(const TriadePinnedModelFile& file) {
    std::ifstream in(file.descriptor_path(), std::ios::binary);
    if (!in) throw std::runtime_error("descriptor unavailable");
    std::unique_ptr<EVP_MD_CTX, decltype(&EVP_MD_CTX_free)>
        ctx(EVP_MD_CTX_new(), EVP_MD_CTX_free);
    if (!ctx || EVP_DigestInit_ex(ctx.get(), EVP_sha256(), nullptr) != 1)
        throw std::runtime_error("SHA-256 initialization failed");
    std::array<char, 65536> buffer{};
    while (in.read(buffer.data(), buffer.size()) || in.gcount() > 0) {
        if (EVP_DigestUpdate(ctx.get(), buffer.data(),
            static_cast<std::size_t>(in.gcount())) != 1)
            throw std::runtime_error("SHA-256 update failed");
    }
    if (!in.eof() || in.bad()) throw std::runtime_error("descriptor read failed");
    unsigned char bytes[EVP_MAX_MD_SIZE]{};
    unsigned int length = 0;
    if (EVP_DigestFinal_ex(ctx.get(), bytes, &length) != 1 || length != 32)
        throw std::runtime_error("SHA-256 finalization failed");
    std::ostringstream hex;
    for (unsigned int i = 0; i < length; ++i)
        hex << std::hex << std::setw(2) << std::setfill('0')
            << static_cast<unsigned int>(bytes[i]);
    return hex.str();
}

static void put(const std::string& path, const std::string& data) {
    int fd = open(path.c_str(), O_WRONLY | O_CREAT | O_EXCL, 0600);
    assert(fd >= 0);
    assert(write(fd, data.data(), data.size()) ==
        static_cast<ssize_t>(data.size()));
    assert(close(fd) == 0);
}

static void require_sha(const TriadePinnedModelFile& file,
                        const std::string& expected) {
    if (digest(file) != expected)
        throw std::runtime_error("model SHA-256 mismatch");
}

int main() {
    char root[] = "/tmp/triade-sha-XXXXXX";
    assert(mkdtemp(root));
    const std::string qwen = std::string(root) + "/qwen.gguf";
    const std::string replacement = std::string(root) + "/replacement";
    const std::string expected =
        "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad";
    put(qwen, "abc");
    {
        TriadePinnedModelFile file(qwen);
        require_sha(file, expected);
        put(replacement, "different");
        assert(rename(replacement.c_str(), qwen.c_str()) == 0);
        require_sha(file, expected);
    }
    bool rejected = false;
    try {
        TriadePinnedModelFile file(qwen);
        require_sha(file, expected);
    } catch (const std::runtime_error& e) {
        rejected = std::string(e.what()) == "model SHA-256 mismatch";
    }
    assert(rejected);
    assert(unlink(qwen.c_str()) == 0);
    put(qwen, "abc");
    { TriadePinnedModelFile file(qwen); require_sha(file, expected); }
    std::filesystem::remove_all(root);
    std::cout << "PINNED_SHA_HOST_PASS original_verified=true renamed_descriptor_verified=true replacement_denied=true recovered=true android=false real_inference=false\n";
}
