package co.wataboo.triade.cognitivelab;

import java.io.File;
import java.nio.file.Files;
import java.util.concurrent.atomic.AtomicInteger;

public final class ResidentInferenceGateTest {
    private static void check(boolean value) {
        if (!value) throw new AssertionError("resident ownership invariant");
    }

    public static void main(String[] args) throws Exception {
        File root = Files.createTempDirectory("triade-resident-gate").toFile();
        ResidentInferenceGate gate = new ResidentInferenceGate();
        AtomicInteger state = new AtomicInteger(0);
        try {
            check(gate.begin(root));
            check(!gate.begin(root));
            gate.reconcile(state::get);
            check(InferenceLease.tryAcquire(root) == null);
            state.set(1);
            gate.end(state::get);
            check(InferenceLease.tryAcquire(root) == null);
            check(gate.begin(root));
            state.set(-2);
            gate.end(state::get);
            check(InferenceLease.tryAcquire(root) == null);
            state.set(0);
            gate.reconcile(state::get);
            try (InferenceLease other = InferenceLease.tryAcquire(root)) {
                check(other != null && other.held());
                check(!gate.begin(root));
            }
            check(gate.begin(root));
            gate.end(state::get);
            try (InferenceLease other = InferenceLease.tryAcquire(root)) {
                check(other != null && other.held());
            }
            System.out.println("H64_RESIDENT_GATE_PASS active=true idle=true unknown=true release=true android=false production=false");
        } finally {
            Files.deleteIfExists(new File(root, "inference-resource-v1.lock").toPath());
            Files.deleteIfExists(root.toPath());
        }
    }
}
