package co.wataboo.triade.rustcore;

/** R1 laboratory bridge; not connected to the production APK. */
public final class NativeCore {
    static {
        System.loadLibrary("triade_native");
    }

    private NativeCore() {}

    public static native int contractVersion();
    public static native int selfTest();
    // 0 allowed, 1 unauthorized, 2 missing, 3 invalid, 4 thermal, 5 memory.
    public static native int evaluateResources(long availableMiB, int thermal, int workload, boolean authorized);

    public static void main(String[] args) {
        if (contractVersion() != 1 || selfTest() != 1) {
            throw new IllegalStateException("Rust JNI contract failed");
        }
        System.out.println("TRIADE_RUST_JNI_PASS");
    }
}
