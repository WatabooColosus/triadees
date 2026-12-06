package co.wataboo.triade.cognitivelab;

import android.app.Service;
import android.content.Intent;
import android.os.*;
import java.io.File;
import java.nio.charset.StandardCharsets;

/** Test-package-only, one-shot CPU worker. No user input or path from IPC. */
public final class IsolatedInferenceService extends Service {
    private final Handler main = new Handler(Looper.getMainLooper());
    private final Runnable retire = () -> android.os.Process.killProcess(android.os.Process.myPid());
    private boolean started;
    private boolean safe() {
        BloodResources.Sample s = new BloodResources.Sample(this);
        long age = SystemClock.elapsedRealtime() - s.time;
        return age >= 0 && age <= 5000 && !s.low && s.memory >= 2048
            && s.thermal >= 0 && s.thermal <= 1 && s.battery >= 0 && s.battery <= 100
            && (s.plugged == 1 || (s.plugged == 0 && s.battery >= 30));
    }
    private Bundle runCase(int testCase) throws Exception {
        Bundle result = new Bundle();
        result.putString("status", "BLOCKED");
        try (InferenceLease lease = InferenceLease.tryAcquire(getNoBackupFilesDir())) {
            if (lease == null) { result.putString("status", "BUSY"); return result; }
            // Android may expose the same private data directory through
            // /data/data and /data/user/0. Normalize the parent first.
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
            System.loadLibrary("triade_isolated_inference");
            long[] metrics = new long[6];
            byte[] output = IsolatedInferenceBridge.runCpuCase(
                model.getAbsolutePath().getBytes(StandardCharsets.UTF_8), testCase, metrics);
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
                data.putInt("pid", android.os.Process.myPid());
                data.putBoolean("physical_attested", false);
                data.putBoolean("route_approved", false);
                Message response = Message.obtain(null, 2, testCase, nonce);
                response.setData(data);
                try { reply.send(response); } catch (RemoteException ignored) {}
                // Retire after response. Watchdog remains armed until death.
                main.postDelayed(retire, 1000);
            });
        }, "isolated-cpu-diagnostic").start();
        return true;
    }));
    @Override public IBinder onBind(Intent intent) { return requests.getBinder(); }
    @Override public void onDestroy() {
        super.onDestroy();
        android.os.Process.killProcess(android.os.Process.myPid());
    }
}
