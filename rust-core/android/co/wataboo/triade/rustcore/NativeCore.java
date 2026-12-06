package co.wataboo.triade.rustcore;

/** R1 laboratory bridge; not connected to the production APK. */
public final class NativeCore {
    static {
        System.loadLibrary("triade_native");
    }

    private NativeCore() {}

    public static native int contractVersion();
    public static native int selfTest();
    // Six fixture checks, mask 63 means all passed; no production claims.
    public static native int ontologyDiagnostic();
    // 0 allowed, 1 unauthorized, 2 missing, 3 invalid, 4 thermal, 5 memory.
    public static native int evaluateResources(long availableMiB, int thermal, int workload, boolean authorized);

    // One-shot diagnostic; does not execute or grant production permission.
    public static native int planBloodDiagnostic(long nowMs, long sampledMs, long availableMiB,
            int thermal, int battery, int plugged, boolean lowMemory, boolean verified, boolean authorized);

    public static void main(String[] args) {
        if (contractVersion() != 1 || selfTest() != 1) {
            throw new IllegalStateException("Rust JNI contract failed");
        }
        if (ontologyDiagnostic() != 63) throw new IllegalStateException("Ontology fixture failed");
        System.out.println("TRIADE_RUST_ONTOLOGY_JNI_6_OF_6_PASS");
        System.out.println("TRIADE_RUST_JNI_PASS");
    }
}
