package co.wataboo.triade.rustcore;

import android.app.Activity;
import android.app.ActivityManager;
import android.app.Instrumentation;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.os.BatteryManager;
import android.os.Build;
import android.os.Bundle;
import android.os.PowerManager;

/** Separate laboratory APK. Read-only measurement, no workload execution. */
public final class HardwareInstrumentation extends Instrumentation {
    private boolean computeEnabled;
    @Override public void onCreate(Bundle arguments) {
        super.onCreate(arguments);
        computeEnabled = arguments != null && "true".equals(arguments.getString("allowCompute"));
        start();
    }

    private static void require(boolean condition, String reason) {
        if (!condition) throw new IllegalStateException(reason);
    }

    @Override public void onStart() {
        Bundle result = new Bundle();
        try {
            Context context = getTargetContext();
            long memoryMiB = -1;
            boolean lowMemory = false;
            ActivityManager manager = context.getSystemService(ActivityManager.class);
            if (manager != null) {
                ActivityManager.MemoryInfo info = new ActivityManager.MemoryInfo();
                manager.getMemoryInfo(info);
                if (info.availMem >= 0) memoryMiB = info.availMem / 1048576L;
                lowMemory = info.lowMemory;
            }

            int thermal = -1;
            PowerManager power = context.getSystemService(PowerManager.class);
            if (Build.VERSION.SDK_INT >= 29 && power != null) {
                try {
                    int observed = power.getCurrentThermalStatus();
                    if (observed >= 0 && observed <= 6) thermal = observed;
                } catch (RuntimeException ignored) { /* unavailable */ }
            }

            Intent battery = context.registerReceiver(null, new IntentFilter(Intent.ACTION_BATTERY_CHANGED));
            int percent = -1, status = -1;
            if (battery != null) {
                int level = battery.getIntExtra(BatteryManager.EXTRA_LEVEL, -1);
                int scale = battery.getIntExtra(BatteryManager.EXTRA_SCALE, -1);
                if (level >= 0 && scale > 0 && level <= scale) percent = (int)(100L * level / scale);
                status = battery.getIntExtra(BatteryManager.EXTRA_STATUS, -1);
            }

            require(NativeCore.contractVersion() == 1 && NativeCore.selfTest() == 1, "JNI self-test");
            require(NativeCore.evaluateResources(4096, -1, 1, true) == 2, "unknown thermal");
            require(NativeCore.evaluateResources(-1, 0, 1, true) == 2, "unknown RAM");
            require(NativeCore.evaluateResources(4096, 7, 1, true) == 3, "invalid thermal");
            require(NativeCore.evaluateResources(4096, 0, 1, false) == 1, "authorization");
            require(NativeCore.evaluateResources(4096, 3, 1, true) == 4, "thermal limit");
            require(NativeCore.evaluateResources(1024, 0, 1, true) == 5, "memory limit");
            require(NativeCore.evaluateResources(4096, 0, 1, true) == 0, "policy boundary");

            // Real observations are evaluated, but no authorization is granted.
            int actual = NativeCore.evaluateResources(memoryMiB, thermal, 1, false);
            require(actual == 1, "actual workload must remain unauthorized");
            int hypothetical = NativeCore.evaluateResources(memoryMiB, thermal, 1, true);
            // Bounded diagnostic only; low-memory indication independently denies it.
            int computeGate = NativeCore.evaluateResources(memoryMiB, thermal, 0, computeEnabled && !lowMemory);
            String accelerator = AcceleratorProbe.observe(context, computeEnabled, computeGate);
            require(!accelerator.startsWith("VULKAN_COMPUTE_NOT_VERIFIED stage=wrong_result"), "incorrect compute output");
            require(!accelerator.startsWith("VULKAN_COMPUTE_NOT_VERIFIED stage=wait"), "GPU wait failed");
            result.putString("stream", accelerator + "\nANDROID_TELEMETRY_JNI_PASS memory_mib=" + memoryMiB
                    + " low_memory=" + lowMemory + " thermal=" + thermal + " battery_percent=" + percent
                    + " battery_status=" + status + " policy_diagnostic=" + hypothetical
                    + " actual_authorization=denied production=false\n");
            finish(Activity.RESULT_OK, result);
        } catch (Throwable error) {
            result.putString("stream", "ANDROID_TELEMETRY_JNI_FAIL " + error + "\n");
            finish(Activity.RESULT_CANCELED, result);
        }
    }
}
