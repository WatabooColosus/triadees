package co.wataboo.triade.cognitivelab;

/** Unwired standalone Vulkan JNI. Requires a fresh, private model-owning process. */
final class IsolatedVulkanBridge {
    private IsolatedVulkanBridge() {}
    // code, prompt/generated tokens, elapsed ms, RSS KiB, requested layers,
    // observed layers, total layers, observed model buffer bytes.
    static native byte[] runCase(byte[] verifiedPrivateModel, int testCase, int profile, long[] metrics);
}
