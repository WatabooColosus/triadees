package co.wataboo.triade.cognitivelab;

import android.app.Service;
import android.content.Intent;
import android.os.*;

/** Fixture-only owner: holds the real lease until its process is killed. */
public final class LeaseOwnerFixture extends Service {
    private InferenceLease lease;
    private final Messenger messenger = new Messenger(new Handler(Looper.getMainLooper(), msg -> {
        if (msg.sendingUid != android.os.Process.myUid() || msg.replyTo == null) return true;
        if (msg.what == 3 && lease != null) {
            android.os.Process.killProcess(android.os.Process.myPid());
            return true;
        }
        if (msg.what != 1 || lease != null) return true;
        Bundle data = new Bundle();
        try {
            lease = InferenceLease.tryAcquire(getNoBackupFilesDir());
            data.putBoolean("held", lease != null && lease.held());
        } catch (Exception failure) { data.putBoolean("held", false); }
        data.putInt("pid", android.os.Process.myPid());
        Message reply = Message.obtain(null, 2, msg.arg1, 0);
        reply.setData(data);
        try { msg.replyTo.send(reply); } catch (RemoteException ignored) {}
        // Bounded fixture even if the instrumented client disappears.
        new Handler(Looper.getMainLooper()).postDelayed(
            () -> android.os.Process.killProcess(android.os.Process.myPid()), 60000);
        return true;
    }));
    @Override public IBinder onBind(Intent intent) { return messenger.getBinder(); }
    @Override public void onDestroy() {
        super.onDestroy();
        android.os.Process.killProcess(android.os.Process.myPid());
    }
}
