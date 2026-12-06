package co.wataboo.triade.cognitivelab;

/** Native cross-build contract. Not wired into the admission-only service yet. */
final class IsolatedOpenClBridge {
    private IsolatedOpenClBridge() {}
    // Fixed profile 12; same nine metrics as Vulkan, with elapsed including
    // preflight compute. Never treat native success as semantic certification.
    static native byte[] runCase(byte[] verifiedPrivateModel, int testCase, int profile, long[] metrics);
}
