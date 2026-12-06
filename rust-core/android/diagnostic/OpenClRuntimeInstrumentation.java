package co.wataboo.triade.cognitivelab;

import android.app.Instrumentation;
import android.content.*;
import android.os.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicReference;

/** Actual service admission checks; owner is a synthetic lease-only process. */
public final class OpenClRuntimeInstrumentation extends Instrumentation {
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
            require(ready.await(185, TimeUnit.SECONDS), "receipt timeout");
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
            String arch=System.getProperty("os.arch","");
            android.util.Log.i("TriadeH7", "fixture process arch="+arch+" supported="+
                java.util.Arrays.toString(android.os.Build.SUPPORTED_ABIS));
            require("x86_64".equals(arch)||"amd64".equals(arch), "negative x86 process only: "+arch);
            require(!OpenClProcessAbi.nativeArm64(arch,android.os.Process.is64Bit(),
                android.os.Build.SUPPORTED_ABIS), "translated ABI must not authorize OpenCL");
            require(BloodResources.verify(new java.io.File(c.getFilesDir(),"qwen.gguf")), "verified staged model");
            Bundle denied = trial(c, IsolatedOpenClRuntimeService.class, 105);
            require("opencl-safe-12".equals(denied.getString("backend")), "backend");
            require(denied.getInt("pid")>0 && denied.getInt("pid")!=android.os.Process.myPid(), "private pid");
            require("NATIVE_FAILED".equals(denied.getString("status")), "must deny ABI, not pre-admission");
            long[] metrics=denied.getLongArray("metrics");
            require(metrics!=null && metrics.length==9 && metrics[0]==-12, "ABI denial");
            require(denied.getByteArray("output")==null && denied.getInt("monitor_samples")>0, "no fake inference");
            require(!denied.getBoolean("physical_attested")&&!denied.getBoolean("route_approved"), "no authority");
            boolean recovered=false;
            long deadline=SystemClock.elapsedRealtime()+5000;
            while(SystemClock.elapsedRealtime()<deadline){
                try(InferenceLease lease=InferenceLease.tryAcquire(c.getNoBackupFilesDir())){
                    if(lease!=null&&lease.held()){recovered=true;break;}
                }
                SystemClock.sleep(100);
            }
            require(recovered,"lease recovered");
            report.putString("stream", "\nH7_OPENCL_RUNTIME_NEGATIVE_PASS abi_denied=true monitored=true lease_recovered=true native_inference=false physical=false production=false\n");
            finish(-1, report);
        } catch (Throwable failure) {
            report.putString("stream", "\nFAIL " + failure + "\n");
            finish(0, report);
        }
    }
}
