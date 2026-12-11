// Diagnostic only. A PASS proves one explicitly selected NNAPI operation,
// not Qwen/Nomic compatibility or physical Hexagon silicon attestation.
#include <android/NeuralNetworks.h>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <memory>

static bool probe(ANeuralNetworksDevice* device) {
    ANeuralNetworksModel* m = nullptr;
    if (ANeuralNetworksModel_create(&m) != ANEURALNETWORKS_NO_ERROR) return false;
    std::unique_ptr<ANeuralNetworksModel, decltype(&ANeuralNetworksModel_free)> model(m, ANeuralNetworksModel_free);
    const uint32_t dims[] = {4};
    const ANeuralNetworksOperandType tensor = {ANEURALNETWORKS_TENSOR_FLOAT32, 1, dims, 0, 0};
    const ANeuralNetworksOperandType scalar = {ANEURALNETWORKS_INT32, 0, nullptr, 0, 0};
    const int32_t activation = ANEURALNETWORKS_FUSED_NONE;
    const uint32_t in[] = {0, 1, 2}, input[] = {0, 1}, output[] = {3};
    if (ANeuralNetworksModel_addOperand(m, &tensor) ||
        ANeuralNetworksModel_addOperand(m, &tensor) ||
        ANeuralNetworksModel_addOperand(m, &scalar) ||
        ANeuralNetworksModel_addOperand(m, &tensor) ||
        ANeuralNetworksModel_setOperandValue(m, 2, &activation, sizeof(activation)) ||
        ANeuralNetworksModel_addOperation(m, ANEURALNETWORKS_ADD, 3, in, 1, output) ||
        ANeuralNetworksModel_identifyInputsAndOutputs(m, 2, input, 1, output) ||
        ANeuralNetworksModel_finish(m)) return false;
    const ANeuralNetworksDevice* devices[] = {device};
    bool supported[1] = {false};
    if (ANeuralNetworksModel_getSupportedOperationsForDevices(m, devices, 1, supported) ||
        !supported[0]) return false;
    ANeuralNetworksCompilation* cp = nullptr;
    if (ANeuralNetworksCompilation_createForDevices(m, devices, 1, &cp)) return false;
    std::unique_ptr<ANeuralNetworksCompilation, decltype(&ANeuralNetworksCompilation_free)> compilation(cp, ANeuralNetworksCompilation_free);
    if (ANeuralNetworksCompilation_finish(cp)) return false;
    ANeuralNetworksExecution* e = nullptr;
    if (ANeuralNetworksExecution_create(cp, &e)) return false;
    std::unique_ptr<ANeuralNetworksExecution, decltype(&ANeuralNetworksExecution_free)> execution(e, ANeuralNetworksExecution_free);
    const float a[] = {1, 2, -3, 4}, b[] = {5, -2, 7, 0.5f}, expected[] = {6, 0, 4, 4.5f};
    float result[4] = {0, 0, 0, 0};
    if (ANeuralNetworksExecution_setInput(e, 0, nullptr, a, sizeof(a)) ||
        ANeuralNetworksExecution_setInput(e, 1, nullptr, b, sizeof(b)) ||
        ANeuralNetworksExecution_setOutput(e, 0, nullptr, result, sizeof(result)) ||
        ANeuralNetworksExecution_compute(e)) return false;
    for (int i = 0; i < 4; ++i)
        if (!std::isfinite(result[i]) || std::fabs(result[i] - expected[i]) > 0.001f) return false;
    return true;
}

int main() {
    uint32_t count = 0;
    if (ANeuralNetworks_getDeviceCount(&count)) {
        std::puts("NNAPI_NOT_VERIFIED reason=enumeration_failed");
        return 2;
    }
    bool verified = false;
    for (uint32_t i = 0; i < count && i < 32; ++i) {
        ANeuralNetworksDevice* device = nullptr;
        const char* name = nullptr;
        int32_t type = -1;
        if (ANeuralNetworks_getDevice(i, &device) ||
            ANeuralNetworksDevice_getName(device, &name) ||
            ANeuralNetworksDevice_getType(device, &type)) continue;
        std::printf("device=%s type=%d\n", name ? name : "unknown", type);
        if (type != ANEURALNETWORKS_DEVICE_ACCELERATOR) continue;
        const bool ok = probe(device);
        std::printf("NNAPI_ACCELERATOR_%s device=%s operation=ADD model_inference=unverified\n",
                    ok ? "PASS" : "NOT_VERIFIED", name ? name : "unknown");
        verified |= ok;
    }
    if (!verified) std::puts("NNAPI_NOT_VERIFIED reason=no_verified_accelerator");
    return verified ? 0 : 3;
}
