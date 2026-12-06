package co.wataboo.triade.cognitivelab;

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

final class BloodResources {
    private static final String MODEL_SHA = "74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db";
    private static String hex(byte[] bytes) {
        StringBuilder s = new StringBuilder();
        for (byte b : bytes) s.append(String.format(java.util.Locale.ROOT, "%02x", b & 255));
        return s.toString();
    }
    static boolean verify(File file) throws Exception {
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
    static final class Sample {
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
        String describe() { return "ram_mib=" + memory + " thermal=" + thermal + " battery=" + battery
                + " plugged=" + plugged + " low_memory=" + low; }
    }
}
