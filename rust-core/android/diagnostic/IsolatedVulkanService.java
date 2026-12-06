package co.wataboo.triade.cognitivelab;

/** ARM64 fixture only. No dynamic profile choice or CPU fallback. */
public final class IsolatedVulkanService extends IsolatedInferenceService {
    @Override protected String backendName() { return "vulkan-safe-12"; }
    @Override protected int metricsCount() { return 9; }
    @Override protected byte[] generate(byte[] path, int testCase, long[] metrics) {
        System.loadLibrary("triade_isolated_vulkan");
        return IsolatedVulkanBridge.runCase(path, testCase, 12, metrics);
    }
}
