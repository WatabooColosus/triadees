# H6.4.10 — isolated resource watchdog
Agencia Digital Wataboo. Experimental child branch of isolated service 210f729.
Resource policy separates 2048 MiB pre-load and 1024 MiB active floors,
validates timestamp, sample freshness, Android thermal range, battery and
power state, and denies missing/invalid data. During native CPU diagnostics,
a main-loop monitor polls every 1000 ms, independently of the native
worker. On unsafe telemetry it terminates only the diagnostic child;
the kernel owns lease release on death. No success or auto retry on abort.
Absolute watchdog remains armed. Logs are diagnostic, not attestation.
15 host policy checks. Android live monitor integration not yet executed;
build workflow includes the new Java class but remains on the prior
fixture branch until its baseline certification succeeds. No physical
tests, no GPU activation, no changes to V129. Thresholds are provisional
and must be calibrated with actual device memory and energy measurements.
