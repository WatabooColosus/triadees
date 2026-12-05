package co.wataboo.triade.rustcore;

/** R1 laboratory bridge; not connected to the production APK. */
public final class NativeCore {
    static {
        System.loadLibrary("triade_native");
    }

    private NativeCore() {}

    public static native int contractVersion();
    public static native int selfTest();

    public static void main(String[] args) {
        if (contractVersion() != 1 || selfTest() != 1) {
            throw new IllegalStateException("Rust JNI contract failed");
        }
        System.out.println("TRIADE_RUST_JNI_PASS");
    }
}
