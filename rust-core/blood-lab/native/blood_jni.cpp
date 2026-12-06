// Android-only JNI adapter for the existing bounded Blood C ABI.
#include <jni.h>
#include <cstdint>
#include <cstddef>
#include <array>
extern "C" int32_t triade_llama_generate_v1(const char*, const char*, const char*, int32_t,
                                             uint8_t*, size_t, int32_t*) noexcept;
extern "C" JNIEXPORT jbyteArray JNICALL
Java_co_wataboo_triade_rustcore_BloodInstrumentation_generateOnce(JNIEnv* env, jclass, jstring path) {
    if (!path) return nullptr;
    const char* p = env->GetStringUTFChars(path, nullptr);
    if (!p) return nullptr;
    std::array<uint8_t, 65536> out{};
    std::array<int32_t, 5> stats{};
    int32_t size = triade_llama_generate_v1(p, "Answer briefly and accurately.",
        "What is the color of the sky on a clear day?", 16, out.data(), out.size(), stats.data());
    env->ReleaseStringUTFChars(path, p);
    if (size <= 0 || static_cast<size_t>(size) > out.size() ||
        stats[0] < 1 || stats[0] > 512 || stats[1] < 1 || stats[1] > 16 ||
        stats[2] != 2 || stats[3] != 0 || stats[4] != 1024) return nullptr;
    jbyteArray result = env->NewByteArray(size);
    if (result) env->SetByteArrayRegion(result, 0, size, reinterpret_cast<const jbyte*>(out.data()));
    return result;
}
