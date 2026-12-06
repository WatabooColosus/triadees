# H6.4.7 — cooperative inference ownership
Agencia Digital Wataboo. Java FileChannel exclusive lease on a stable private
file, with process-local guard against overlapping descriptors. No file
deletion in normal use, no timeout-based unlocking, no stale PID ownership.
Host JVM tests cover same-process denial, second OS process denial, child
ownership, forced child death and reacquisition. Not Android attestation.
Integration contract: the actual native model-owning process must retain
the lease from before model load until successful unload, including idle
resident cache; diagnostics must acquire it before any load, and hold it
until all native state is destroyed or the process is confirmed dead.
Do not hold this lock in a parent on behalf of a child. Do not bypass it
in JNI or instrumentation. Existing CognitiveBridge and GpuProbeClient
are not wired in this commit; no service registration, no permission or
production changes. Next: Android instrumentation and one-shot CPU service
with shared resident lifetime gate, then Vulkan build and physical tests.
Consolidated SHA a6efb8bd all four workflows PASS. ARM64 bundle run
47585155301 PASS cross-build only; native transport run 47585343848 PASS
host fixtures only. V129 unchanged.
