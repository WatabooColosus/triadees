package co.wataboo.triade.cognitivelab;

import android.app.Instrumentation;
import android.content.*;
import android.os.*;
import java.nio.charset.StandardCharsets;
import java.util.Locale;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicReference;

/** Explicit lab invocation only. One trial is not a certified batch. */
public final class IsolatedVulkanInstrumentation extends Instrumentation {
    private String phase;
    private int testCase;
    @Override public void onCreate(Bundle args) {
        super.onCreate(args);
        phase = args.getString("phase", "");
        testCase = Integer.parseInt(args.getString("case", "0"));
        start();
    }
    private static void require(boolean valid, String reason) {
        if (!valid) throw new AssertionError(reason);
    }
    @Override public void onStart() {
        Bundle report = new Bundle();
        try {
            require(testCase >= 0 && testCase < 4, "case");
            Context context = getTargetContext();
            Bundle result;
            if ("busy".equals(phase)) {
                try (InferenceLease lease = InferenceLease.tryAcquire(context.getNoBackupFilesDir())) {
                    require(lease != null, "parent lease");
                    result = invoke(context);
                }
                require("BUSY".equals(result.getString("status")), "busy gate");
            } else if ("missing".equals(phase)) {
                result = invoke(context);
                require("MODEL_MISSING".equals(result.getString("status")), "missing gate");
            } else if ("vulkan".equals(phase)) {
                result = invoke(context);
                long[] m = result.getLongArray("metrics");
                require("COMPLETED".equals(result.getString("status")), "native status " + result.getString("status"));
                require(result.getInt("monitor_samples") >= 1, "watchdog");
                require(m != null && m.length == 9 && m[0] == 0 &&
                    m[1] >= 1 && m[1] <= 512 && m[2] >= 1 && m[2] <= 16 &&
                    m[3] >= 1 && m[3] <= 180000 && m[4] > 0 &&
                    m[4] <= 65536L * 1024 && m[5] == 12 && m[6] > 0 &&
                    m[6] <= 12 && m[7] >= m[6] && m[8] > 0, "offload metrics");
                byte[] out = result.getByteArray("output");
                require(out != null && out.length > 0 && out.length <= 256, "output");
                String answer = new String(out, StandardCharsets.UTF_8).trim()
                    .toLowerCase(Locale.ROOT).replaceFirst("[. \\r\\n\\t]+$", "");
                String[] expected = {"blue", "4", "a", "caliente"};
                require(expected[testCase].equals(answer) || (testCase == 3 && "cálido".equals(answer)),
                    "incorrect answer");
                report.putString("metrics", java.util.Arrays.toString(m));
                StringBuilder hex = new StringBuilder();
                for (byte b : out) hex.append(String.format(Locale.ROOT, "%02x", b & 255));
                report.putString("output_hex", hex.toString());
            } else throw new AssertionError("unknown phase");
            require("vulkan-safe-12".equals(result.getString("backend")), "backend identity");
            require(result.getInt("pid") > 0 && result.getInt("pid") != android.os.Process.myPid(), "child process");
            require(!result.getBoolean("physical_attested", true) && !result.getBoolean("route_approved", true),
                "no authority");
            report.putString("stream", "\nH64_VULKAN_TRIAL_PASS phase=" + phase + " case=" + testCase
                + " batch_certified=false physical_attested=false production=false\n");
            finish(-1, report);
        } catch (Throwable failure) {
            report.putString("stream", "\nH64_VULKAN_TRIAL_FAILED " + failure + "\n");
            finish(0, report);
        }
    }
    private Bundle invoke(Context context) throws Exception {
        CountDownLatch complete = new CountDownLatch(1);
        AtomicReference<Bundle> data = new AtomicReference<>();
        final int nonce = new java.security.SecureRandom().nextInt(Integer.MAX_VALUE - 1) + 1;
        Messenger receiver = new Messenger(new Handler(Looper.getMainLooper(), msg -> {
            if (msg.sendingUid == android.os.Process.myUid() && msg.what == 2
                && msg.arg1 == testCase && msg.arg2 == nonce) {
                data.set(msg.getData());
                complete.countDown();
            }
            return true;
        }));
        ServiceConnection connection = new ServiceConnection() {
            public void onServiceConnected(ComponentName name, IBinder binder) {
                try {
                    Message request = Message.obtain(null, 1, testCase, nonce);
                    request.replyTo = receiver;
                    new Messenger(binder).send(request);
                } catch (RemoteException error) { complete.countDown(); }
            }
            public void onServiceDisconnected(ComponentName name) { complete.countDown(); }
        };
        require(context.bindService(new Intent(context, IsolatedVulkanService.class), connection,
            Context.BIND_AUTO_CREATE), "bind");
        try {
            require(complete.await(190, TimeUnit.SECONDS), "timeout");
            require(data.get() != null, "no receipt / worker terminated");
            return data.get();
        } finally { context.unbindService(connection); }
    }
}
