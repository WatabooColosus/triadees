package co.wataboo.triade.rustcore;

import android.content.Context;
import android.content.pm.PackageManager;
import android.os.Build;
import java.util.Arrays;

/** Diagnostic only; an emulated compute backend is not a physical GPU proof. */
public final class AcceleratorProbe {
    private AcceleratorProbe() {}
    private static native String vulkanCompute();
    public static String observe(Context context, boolean explicitlyEnabled, int gate) {
        PackageManager pm = context.getPackageManager();
        String capabilities = " abis=" + Arrays.toString(Build.SUPPORTED_ABIS)
                + " logical_cpu=" + Runtime.getRuntime().availableProcessors()
                + " vulkan_feature=" + pm.hasSystemFeature("android.hardware.vulkan.version")
                + " inference=unverified npu=unverified";
        if (!explicitlyEnabled || gate != 0) {
            return "VULKAN_COMPUTE_NOT_RUN gate=" + gate + capabilities;
        }
        try {
            System.loadLibrary("triade_accelerator");
        } catch (UnsatisfiedLinkError error) {
            return "VULKAN_COMPUTE_NOT_RUN reason=loader_unavailable" + capabilities;
        }
        long start = System.nanoTime();
        String result = vulkanCompute();
        long elapsed = (System.nanoTime() - start) / 1000000L;
        return (result.startsWith("stage=verified ") ? "VULKAN_COMPUTE_PASS " : "VULKAN_COMPUTE_NOT_VERIFIED ")
                + result + " elapsed_ms=" + elapsed + capabilities;
    }
}
