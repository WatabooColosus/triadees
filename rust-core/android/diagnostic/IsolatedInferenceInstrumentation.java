package co.wataboo.triade.cognitivelab;

import android.app.Instrumentation;
import android.content.*;
import android.os.*;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicReference;

public final class IsolatedInferenceInstrumentation extends Instrumentation {
    private String phase;
    @Override public void onCreate(Bundle args) {
        super.onCreate(args);
        phase = args.getString("phase", "");
        start();
    }
    @Override public void onStart() {
        Bundle report = new Bundle();
        try {
            Context context = getTargetContext();
            Bundle result;
            if ("busy".equals(phase)) {
                try (InferenceLease lock = InferenceLease.tryAcquire(context.getNoBackupFilesDir())) {
                    if (lock == null) throw new AssertionError("parent lease");
                    result = invoke(context);
                }
                require("BUSY".equals(result.getString("status")), "busy gate");
            } else if ("missing".equals(phase)) {
                result = invoke(context);
                require("MODEL_MISSING".equals(result.getString("status")), "missing model");
            } else if ("resource".equals(phase)) {
                result = invoke(context);
                require("RESOURCE_GATE".equals(result.getString("status")), "resource gate " + result.getString("status"));
                require(result.getInt("monitor_samples") == 0, "no native monitor on denied admission");
            } else if ("cpu".equals(phase)) {
                result = invoke(context);
                require("COMPLETED".equals(result.getString("status")), "native result " + result.getString("status"));
                require(result.getInt("monitor_samples") >= 1, "monitor not armed");
                long[] m = result.getLongArray("metrics");
                byte[] out = result.getByteArray("output");
                require(m != null && m.length == 6 && m[0] == 0 && m[5] == 0 && m[4] > 0 && m[3] > 0, "metrics");
                require(out != null && "blue".equals(new String(out, StandardCharsets.UTF_8).trim().toLowerCase(java.util.Locale.ROOT).replaceFirst("\\.$", "")), "semantic color");
            } else throw new AssertionError("unknown phase");
            require(result.getInt("pid") > 0 && result.getInt("pid") != android.os.Process.myPid(), "isolated process");
            require(!result.getBoolean("physical_attested", true) && !result.getBoolean("route_approved", true), "authority");
            android.util.Log.i("TriadeH64Fixture", "phase=" + phase + " monitor_samples=" + result.getInt("monitor_samples"));
            report.putString("stream", "\nH64_ISOLATED_SERVICE_PASS phase=" + phase
                + " separate_process=true physical=false production=false\n");
            finish(-1, report);
        } catch (Throwable failure) {
            report.putString("stream", "\nFAIL " + failure + "\n");
            finish(0, report);
        }
    }
    private static void require(boolean condition, String reason) {
        if (!condition) throw new AssertionError(reason);
    }
    private Bundle invoke(Context context) throws Exception {
        CountDownLatch complete = new CountDownLatch(1);
        AtomicReference<Bundle> data = new AtomicReference<>();
        Messenger receiver = new Messenger(new Handler(Looper.getMainLooper(), msg -> {
            if (msg.sendingUid == android.os.Process.myUid() && msg.what == 2
                && msg.arg1 == 0 && msg.arg2 == 123) {
                data.set(msg.getData()); complete.countDown();
            }
            return true;
        }));
        ServiceConnection connection = new ServiceConnection() {
            public void onServiceConnected(ComponentName name, IBinder binder) {
                try {
                    Message request = Message.obtain(null, 1, 0, 123);
                    request.replyTo = receiver;
                    new Messenger(binder).send(request);
                } catch (RemoteException error) { complete.countDown(); }
            }
            public void onServiceDisconnected(ComponentName name) { complete.countDown(); }
        };
        require(context.bindService(new Intent(context, IsolatedInferenceService.class), connection, Context.BIND_AUTO_CREATE), "bind");
        try {
            require(complete.await(190, TimeUnit.SECONDS), "timeout");
            require(data.get() != null, "no receipt");
            return data.get();
        } finally { context.unbindService(connection); }
    }
}
