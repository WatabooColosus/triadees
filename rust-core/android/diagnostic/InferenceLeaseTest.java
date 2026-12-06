package co.wataboo.triade.cognitivelab;

import java.io.BufferedReader;
import java.io.File;
import java.io.InputStreamReader;
import java.nio.file.Files;
import java.util.concurrent.TimeUnit;

public final class InferenceLeaseTest {
    private static void require(boolean condition, String reason) {
        if (!condition) throw new AssertionError(reason);
    }

    private static Process child(File root, String mode) throws Exception {
        return new ProcessBuilder(
            new File(System.getProperty("java.home"), "bin/java").getPath(),
            "-cp", System.getProperty("java.class.path"),
            InferenceLeaseTest.class.getName(), mode, root.getPath()
        ).redirectErrorStream(true).start();
    }

    private static String line(Process process) throws Exception {
        return new BufferedReader(new InputStreamReader(process.getInputStream(), "UTF-8")).readLine();
    }

    public static void main(String[] args) throws Exception {
        if (args.length == 2) {
            try (InferenceLease lock = InferenceLease.tryAcquire(new File(args[1]))) {
                if (lock == null) { System.out.println("BUSY"); return; }
                System.out.println("HELD");
                System.out.flush();
                if (args[0].equals("hold")) Thread.sleep(60000);
            }
            return;
        }
        File root = Files.createTempDirectory("triade-lease-fixture").toFile();
        Process contender = null;
        Process owner = null;
        try {
            // A separate process must be denied while the parent owns the lease.
            try (InferenceLease lock = InferenceLease.tryAcquire(root)) {
                require(lock != null && lock.held(), "parent acquisition");
                require(InferenceLease.tryAcquire(root) == null, "same-process exclusion");
                contender = child(root, "probe");
                require("BUSY".equals(line(contender)), "cross-process exclusion");
                require(contender.waitFor(5, TimeUnit.SECONDS), "probe exit");
            }
            owner = child(root, "hold");
            require("HELD".equals(line(owner)), "child acquisition");
            require(InferenceLease.tryAcquire(root) == null, "parent denied while child lives");
            require(owner.isAlive(), "timeout must not release live owner");
            owner.destroyForcibly();
            require(owner.waitFor(5, TimeUnit.SECONDS), "confirmed child death");
            try (InferenceLease recovered = InferenceLease.tryAcquire(root)) {
                require(recovered != null && recovered.held(), "kernel release on death");
                recovered.close();
                require(!recovered.held(), "closed lease cannot claim ownership");
            }
            require(new File(root, "inference-resource-v1.lock").isFile(), "stable lock file");
            System.out.println("H64_CROSS_PROCESS_LEASE_PASS exclusion=true death_recovery=true synthetic=true android=false production=false");
        } finally {
            if (contender != null && contender.isAlive()) contender.destroyForcibly();
            if (owner != null && owner.isAlive()) owner.destroyForcibly();
            // Fixture cleanup after all owners have terminated.
            if (contender != null) contender.waitFor(5, TimeUnit.SECONDS);
            if (owner != null) owner.waitFor(5, TimeUnit.SECONDS);
            Files.deleteIfExists(new File(root, "inference-resource-v1.lock").toPath());
            Files.deleteIfExists(root.toPath());
        }
    }
}
