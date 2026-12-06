package co.wataboo.triade.cognitivelab;

import java.io.File;
import java.io.IOException;
import java.util.function.IntSupplier;

/** Holds the cooperative kernel lease across native calls and idle residency.
 * No waiting for native inference on the heartbeat thread. Unknown is busy.
 * Callers must use the same app-private directory in every model process.
 */
final class ResidentInferenceGate {
    private InferenceLease lease;
    private boolean running;

    synchronized boolean begin(File root) throws IOException {
        if (running) return false;
        if (lease == null) lease = InferenceLease.tryAcquire(root);
        if (lease == null || !lease.held()) return false;
        running = true;
        return true;
    }

    synchronized void end(IntSupplier nativeState) {
        if (!running) throw new IllegalStateException("no active inference");
        running = false;
        reconcile(nativeState);
    }

    synchronized void reconcile(IntSupplier nativeState) {
        if (running || lease == null) return;
        // Read state within the same gate, never accept a cached observation.
        // 0 means the native mutex was acquired and no model is resident.
        // Nonzero, exceptions or uncertainty preserve exclusive ownership.
        if (nativeState.getAsInt() != 0) return;
        try {
            lease.close();
            lease = null;
        } catch (IOException failure) {
            // Fail closed. A new load is not permitted after a lock error.
            throw new IllegalStateException("inference lease release failed", failure);
        }
    }
}
