package co.wataboo.triade.cognitivelab;

import android.app.Service;
import android.content.Intent;
import android.os.*;
import java.io.File;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicInteger;

/** Test-package-only, one-shot CPU worker. No user input or path from IPC. */
public class IsolatedInferenceService extends Service {
    protected String backendName() { return "cpu"; }
    protected int metricsCount() { return 6; }
    protected byte[] generate(byte[] path, int testCase, long[] metrics) {
        System.loadLibrary("triade_isolated_inference");
        return IsolatedInferenceBridge.runCpuCase(path, testCase, metrics);
    }
    private final Handler main = new Handler(Looper.getMainLooper());
    private final Runnable retire = () -> android.os.Process.killProcess(android.os.Process.myPid());
    private boolean started;
    private boolean monitoring;
    private final MotorTelemetry telemetry=new MotorTelemetry();
    private final AtomicInteger monitorSamples = new AtomicInteger();
    private InferenceResourcePolicy.Decision resourceDecision(boolean active) {
        BloodResources.Sample s = new BloodResources.Sample(this);
        return InferenceResourcePolicy.evaluate(SystemClock.elapsedRealtime(), s.time,
            s.memory, s.thermal, s.battery, s.plugged, s.low, active);
    }
    private boolean safe() {
        return resourceDecision(false) == InferenceResourcePolicy.Decision.ALLOW;
    }
    // Main-loop watchdog is independent of the native generation thread.
    // On a trip, kill this private process; never report completion or
    // release the lease while the native model might still be resident.
    private final Runnable monitor = new Runnable() {
        @Override public void run() {
            if (!monitoring) return;
            try {
                BloodResources.Sample sample=new BloodResources.Sample(IsolatedInferenceService.this);
                InferenceResourcePolicy.Decision decision=InferenceResourcePolicy.evaluate(SystemClock.elapsedRealtime(),sample.time,
                    sample.memory,sample.thermal,sample.battery,sample.plugged,sample.low,true);
                if (decision != InferenceResourcePolicy.Decision.ALLOW) {
                    android.util.Log.w("TriadeH64", "resource_abort=" + decision);
                    retire.run();
                    return;
                }
                MotorTelemetryReader.observe(IsolatedInferenceService.this,telemetry,sample);
            } catch (RuntimeException failure) {
                android.util.Log.w("TriadeH64", "resource_abort=telemetry_failure");
                retire.run();
                return;
            }
            monitorSamples.incrementAndGet();
            main.postDelayed(this, 1000);
        }
    };
    private Bundle runCase(int testCase) throws Exception {
        Bundle result = new Bundle();
        result.putString("status", "BLOCKED");
        try (InferenceLease lease = InferenceLease.tryAcquire(getNoBackupFilesDir())) {
            if (lease == null) { result.putString("status", "BUSY"); return result; }
            File root = getFilesDir().getCanonicalFile();
            File model = new File(root, "qwen.gguf");
            if (!model.equals(model.getCanonicalFile())) {
                result.putString("status", "MODEL_PATH_REJECTED"); return result;
            }
            if (!model.isFile()) {
                result.putString("status", "MODEL_MISSING"); return result;
            }
            if (!safe()) { result.putString("status", "RESOURCE_GATE"); return result; }
            if (!BloodResources.verify(model)) {
                result.putString("status", "MODEL_UNVERIFIED"); return result;
            }
            if (!safe()) { result.putString("status", "RESOURCE_GATE"); return result; }
            CountDownLatch armed = new CountDownLatch(1);
            if (!main.post(() -> {
                monitoring = true;
                monitor.run();
                armed.countDown();
            }) || !armed.await(5, TimeUnit.SECONDS) || monitorSamples.get() < 1) {
                result.putString("status", "MONITOR_UNAVAILABLE"); return result;
            }
            // Recheck pre-load floor after the watchdog has acknowledged.
            if (!safe()) { result.putString("status", "RESOURCE_GATE"); return result; }
            long[] metrics = new long[metricsCount()];
            byte[] output = generate(model.getAbsolutePath().getBytes(StandardCharsets.UTF_8),
                testCase, metrics);
            result.putString("status", output != null && metrics[0] == 0 ? "COMPLETED" : "NATIVE_FAILED");
            result.putLongArray("metrics", metrics);
            if (output != null && output.length <= 256) result.putByteArray("output", output);
            // Native nonresident generation destroys model before returning.
            return result;
        }
    }
    private final Messenger requests = new Messenger(new Handler(Looper.getMainLooper(), msg -> {
        if (msg.sendingUid != android.os.Process.myUid() || msg.what != 1
            || msg.replyTo == null || started) return true;
        int testCase = msg.arg1;
        if (testCase < 0 || testCase > 3 || msg.arg2 <= 0) return true;
        started = true;
        final int nonce = msg.arg2;
        final Messenger reply = msg.replyTo;
        main.postDelayed(retire, 180000);
        new Thread(() -> {
            Bundle result;
            try {
                result = runCase(testCase);
            } catch (Throwable failure) {
                result = new Bundle();
                result.putString("status", "FAILED");
            }
            final Bundle data = result;
            main.post(() -> {
                if(monitoring){
                    try{
                        MotorTelemetryReader.observe(IsolatedInferenceService.this,telemetry,new BloodResources.Sample(IsolatedInferenceService.this));
                        long[] observed=telemetry.summary();
                        if(observed!=null)data.putLongArray("device_telemetry_v1",observed);
                    }catch(RuntimeException ignored){}
                }
                monitoring = false;
                main.removeCallbacks(monitor);
                data.putString("backend", backendName());
                data.putInt("monitor_samples", monitorSamples.get());
                data.putInt("pid", android.os.Process.myPid());
                data.putBoolean("physical_attested", false);
                data.putBoolean("route_approved", false);
                Message response = Message.obtain(null, 2, testCase, nonce);
                response.setData(data);
                try { reply.send(response); } catch (RemoteException ignored) {}
                // Retire after response. Watchdog remains armed until death.
                main.postDelayed(retire, 1000);
            });
        }, "isolated-inference-diagnostic").start();
        return true;
    }));
    @Override public IBinder onBind(Intent intent) { return requests.getBinder(); }
    @Override public void onDestroy() {
        super.onDestroy();
        android.os.Process.killProcess(android.os.Process.myPid());
    }
}
