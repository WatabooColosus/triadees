package co.wataboo.triade.cognitivelab;

import android.app.Instrumentation;
import android.content.*;
import android.os.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicReference;

/** Actual service admission checks; owner is a synthetic lease-only process. */
public final class OpenClAdmissionInstrumentation extends Instrumentation {
    @Override public void onCreate(Bundle args) { super.onCreate(args); start(); }
    private static void require(boolean valid, String reason) {
        if (!valid) throw new AssertionError(reason);
    }
    private static final class Link implements AutoCloseable {
        final Context context;
        final CountDownLatch connected = new CountDownLatch(1);
        final CountDownLatch died = new CountDownLatch(1);
        final AtomicReference<IBinder> binder = new AtomicReference<>();
        final ServiceConnection connection = new ServiceConnection() {
            public void onServiceConnected(ComponentName n, IBinder b) {
                binder.set(b);
                try { b.linkToDeath(died::countDown, 0); } catch (RemoteException e) { died.countDown(); }
                connected.countDown();
            }
            public void onServiceDisconnected(ComponentName n) { died.countDown(); }
        };
        Link(Context c, Class<?> service) throws Exception {
            context = c;
            require(c.bindService(new Intent(c, service), connection, Context.BIND_AUTO_CREATE), "bind");
            if (!connected.await(10, TimeUnit.SECONDS)) {
                c.unbindService(connection);
                throw new AssertionError("connect timeout");
            }
        }
        Bundle request(int what, int arg, int nonce) throws Exception {
            CountDownLatch ready = new CountDownLatch(1);
            AtomicReference<Bundle> data = new AtomicReference<>();
            Messenger reply = new Messenger(new Handler(Looper.getMainLooper(), msg -> {
                if (msg.sendingUid == android.os.Process.myUid() && msg.what == 2
                    && msg.arg1 == arg && msg.arg2 == nonce) {
                    data.set(msg.getData()); ready.countDown();
                }
                return true;
            }));
            Message request = Message.obtain(null, what, arg, nonce);
            request.replyTo = reply;
            new Messenger(binder.get()).send(request);
            require(ready.await(15, TimeUnit.SECONDS), "receipt timeout");
            require(data.get() != null, "missing receipt");
            return data.get();
        }
        void killOwner() throws Exception {
            Message request = Message.obtain(null, 3);
            request.replyTo = new Messenger(new Handler(Looper.getMainLooper()));
            new Messenger(binder.get()).send(request);
            require(died.await(10, TimeUnit.SECONDS), "owner death not observed");
        }
        public void close() { context.unbindService(connection); }
    }
    private Bundle trial(Context c, Class<?> service, int nonce) throws Exception {
        try (Link link = new Link(c, service)) { return link.request(1, 0, nonce); }
    }
    @Override public void onStart() {
        Bundle report = new Bundle();
        try {
            Context c = getTargetContext();
            require(!new java.io.File(c.getFilesDir(), "qwen.gguf").exists(), "fixture must lack model");
            try (Link owner = new Link(c, LeaseOwnerFixture.class)) {
                Bundle held = owner.request(1, 19, 0);
                require(held.getBoolean("held"), "fixture owner");
                int pid = held.getInt("pid");
                require(pid > 0 && pid != android.os.Process.myPid(), "owner isolated");
                Bundle cpu = trial(c, IsolatedInferenceService.class, 101);
                Bundle gpu = trial(c, IsolatedVulkanService.class, 102);
                Bundle cl = trial(c, IsolatedOpenClService.class, 103);
                require("BUSY".equals(cpu.getString("status")) && "BUSY".equals(gpu.getString("status")) && "BUSY".equals(cl.getString("status")), "all blocked");
                require("cpu".equals(cpu.getString("backend")) && "vulkan-safe-12".equals(gpu.getString("backend")) && "opencl-safe-12".equals(cl.getString("backend")), "backend labels");
                require(cpu.getInt("pid") != pid && gpu.getInt("pid") != pid &&
                    cpu.getInt("pid") != gpu.getInt("pid") && cpu.getInt("pid") > 0 && gpu.getInt("pid") > 0 &&
                    cl.getInt("pid") > 0 && cl.getInt("pid") != pid && cl.getInt("pid") != cpu.getInt("pid") &&
                    cl.getInt("pid") != gpu.getInt("pid"), "distinct processes");
                require(cpu.getInt("monitor_samples") == 0 && gpu.getInt("monitor_samples") == 0 && cl.getInt("monitor_samples") == 0, "no inference on busy");
                owner.killOwner();
            }
            // Wait for kernel release, never delete or force-unlock the file.
            long deadline = SystemClock.elapsedRealtime() + 5000;
            boolean recovered = false;
            while (SystemClock.elapsedRealtime() < deadline) {
                try (InferenceLease lease = InferenceLease.tryAcquire(c.getNoBackupFilesDir())) {
                    if (lease != null && lease.held()) { recovered = true; break; }
                }
                SystemClock.sleep(100);
            }
            require(recovered, "lease recovery");
            Bundle absent = trial(c, IsolatedOpenClService.class, 104);
            require("MODEL_MISSING".equals(absent.getString("status")) && absent.getInt("monitor_samples")==0, "missing model denied");
            require(!absent.getBoolean("physical_attested") && !absent.getBoolean("route_approved"), "no authority");
            report.putString("stream", "\nH7_OPENCL_ADMISSION_PASS cpu_busy=true vulkan_busy=true opencl_busy=true owner_death=true missing_denied=true native_inference=false physical=false production=false\n");
            finish(-1, report);
        } catch (Throwable failure) {
            report.putString("stream", "\nFAIL " + failure + "\n");
            finish(0, report);
        }
    }
}
