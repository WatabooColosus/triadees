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
import android.os.SystemClock;
import java.io.File;
import java.io.FileInputStream;
import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;

public final class BloodInstrumentation extends Instrumentation {
    private boolean allowed;
    private static final String MODEL_SHA = "74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db";
    private static native byte[] generateOnce(String path);
    @Override public void onCreate(Bundle arguments) {
        super.onCreate(arguments);
        allowed = arguments != null && "true".equals(arguments.getString("allowBlood"));
        start();
    }
    private static String hex(byte[] bytes) {
        StringBuilder s = new StringBuilder();
        for (byte b : bytes) s.append(String.format(java.util.Locale.ROOT, "%02x", b & 255));
        return s.toString();
    }
    private static boolean verify(File file) throws Exception {
        if (!file.isFile() || file.length() <= 0 || file.length() > 1024L * 1024 * 1024) return false;
        MessageDigest digest = MessageDigest.getInstance("SHA-256");
        try (FileInputStream input = new FileInputStream(file)) {
            byte[] buffer = new byte[65536];
            int n; long total = 0;
            while ((n = input.read(buffer)) != -1) {
                total += n;
                if (total > 1024L * 1024 * 1024) return false;
                digest.update(buffer, 0, n);
            }
        }
        return MODEL_SHA.equals(hex(digest.digest()));
    }
    private static final class Sample {
        long time, memory = -1;
        int thermal = -1, battery = -1, plugged = -1;
        boolean low = true;
        Sample(Context context) {
            time = SystemClock.elapsedRealtime();
            ActivityManager manager = context.getSystemService(ActivityManager.class);
            if (manager != null) {
                ActivityManager.MemoryInfo m = new ActivityManager.MemoryInfo();
                manager.getMemoryInfo(m);
                memory = m.availMem / 1048576L;
                low = m.lowMemory;
            }
            PowerManager power = context.getSystemService(PowerManager.class);
            if (Build.VERSION.SDK_INT >= 29 && power != null) {
                try { thermal = power.getCurrentThermalStatus(); } catch (RuntimeException ignored) {}
            }
            Intent b = context.registerReceiver(null, new IntentFilter(Intent.ACTION_BATTERY_CHANGED));
            if (b != null) {
                int l = b.getIntExtra(BatteryManager.EXTRA_LEVEL, -1);
                int s = b.getIntExtra(BatteryManager.EXTRA_SCALE, -1);
                if (l >= 0 && s > 0 && l <= s) battery = (int)(100L * l / s);
                int p = b.getIntExtra(BatteryManager.EXTRA_PLUGGED, -1);
                if (p >= 0) plugged = p == 0 ? 0 : 1;
            }
        }
        int gate(boolean verified, boolean authorized) {
            return NativeCore.planBloodDiagnostic(SystemClock.elapsedRealtime(), time, memory,
                    thermal, battery, plugged, low, verified, authorized);
        }
        String describe() { return "ram_mib=" + memory + " thermal=" + thermal + " battery=" + battery
                + " plugged=" + plugged + " low_memory=" + low; }
    }
    @Override public void onStart() {
        Bundle result = new Bundle();
        try {
            Context context = getTargetContext();
            if (!allowed) {
                if (new Sample(context).gate(false, false) == 0) throw new IllegalStateException("unauthorized gate");
                result.putString("stream", "BLOOD_BLOCKED unauthorized=true calls=0 production=false\n");
                finish(Activity.RESULT_OK, result);
                return;
            }
            File file = new File(context.getFilesDir(), "qwen.gguf");
            boolean verified = verify(file);
            if (!verified) {
                if (new Sample(context).gate(false, true) == 0) throw new IllegalStateException("unverified model gate");
                result.putString("stream", "BLOOD_BLOCKED model_unverified=true calls=0 production=false\n");
                finish(Activity.RESULT_OK, result);
                return;
            }
            System.loadLibrary("triade_llama_bridge");
            Sample before = new Sample(context);
            int gate = before.gate(true, true);
            if (gate != 0) {
                result.putString("stream", "BLOOD_BLOCKED gate=" + gate + " " + before.describe() + " calls=0 production=false\n");
                finish(Activity.RESULT_OK, result);
                return;
            }
            long start = SystemClock.elapsedRealtime();
            byte[] output = generateOnce(file.getAbsolutePath());
            long elapsed = SystemClock.elapsedRealtime() - start;
            if (output == null || output.length == 0 || output.length > 65536)
                throw new IllegalStateException("native inference failed");
            String decoded = StandardCharsets.UTF_8.newDecoder().decode(ByteBuffer.wrap(output)).toString();
            if (decoded.trim().isEmpty()) throw new IllegalStateException("empty output");
            String hash = hex(MessageDigest.getInstance("SHA-256").digest(output));
            Sample after = new Sample(context);
            result.putString("stream", "BLOOD_METABOLISM_PASS backend=cpu calls=1 output_bytes=" + output.length
                    + " output_sha256=" + hash + " elapsed_ms=" + elapsed + " before_" + before.describe()
                    + " after_" + after.describe() + " post_gate=" + after.gate(true, true)
                    + " quality=unverified production=false\n");
            finish(Activity.RESULT_OK, result);
        } catch (Throwable e) {
            result.putString("stream", "BLOOD_METABOLISM_FAIL " + e + "\n");
            finish(Activity.RESULT_CANCELED, result);
        }
    }
}
