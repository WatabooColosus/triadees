package co.wataboo.triade.cognitivelab;

import android.os.Build;

/** Private experimental runtime. No CPU fallback, arbitrary path or profile. */
public final class IsolatedOpenClRuntimeService extends IsolatedInferenceService {
    @Override protected String backendName() { return "opencl-safe-12"; }
    @Override protected int metricsCount() { return 9; }
    @Override protected byte[] generate(byte[] path, int testCase, long[] metrics) {
        if (Build.VERSION.SDK_INT < 29 ||
            !OpenClProcessAbi.nativeArm64(System.getProperty("os.arch", ""),
                android.os.Process.is64Bit(), Build.SUPPORTED_ABIS)) {
            metrics[0] = -12;
            return null;
        }
        try {
            System.loadLibrary("triade_isolated_opencl");
        } catch (UnsatisfiedLinkError | SecurityException unavailable) {
            metrics[0] = -11;
            return null;
        }
        return IsolatedOpenClBridge.runCase(path, testCase, 12, metrics);
    }
}
