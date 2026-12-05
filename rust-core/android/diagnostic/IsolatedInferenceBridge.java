package co.wataboo.triade.cognitivelab;

/** Unwired laboratory JNI declaration; no UI, service, or automatic execution. */
final class IsolatedInferenceBridge {
    private IsolatedInferenceBridge() {}
    // metrics: code, prompt tokens, generated tokens, elapsed ms, RSS KiB,
    // observed accelerator offload (always zero for this CPU-only adapter).
    static native byte[] runCpuCase(byte[] verifiedPrivateModel, int testCase, long[] metrics);
}
