# H14.3a — resident organism foundations

Reuse original LiveHeartbeat and EventDrivenScheduler. The original
heartbeat eagerly imports psutil and samples system memory on pulse.
Defer psutil to the default desktop pulse path, add explicit callback
for available RAM in MiB. Invalid observations (bool, negative,
NaN/inf) reject before any pulse write. Existing SQLite schema, cycle
counter and default desktop behavior preserved. Add these two original
modules to the opt-in H14 cognitive manifest (26 extra files total).

Six regression cases prepared: persistence/reopen, four invalid
samples, actual isolated packaged scheduler executing heartbeat at two
due instants, no early repeated invocation. Test injection uses
synthetic RAM; it does not measure Android hardware. No claim of
continuous background service, device survival or physical RAM.
No additional scheduler, no new background thread.

AutonomousTaskStore depends on Pydantic via EffectReceipt and three
migrations (009/012/013). MetabolicCoordinator imports desktop
configuration and health inspection, runtime services and process locks;
HealthSensors uses Ollama/resource governor/vital-chain services.
These are not portable by merely copying files. Keep worker dispatch,
metabolic admission, supervisor and full Bodega integration pending.
Next verify H14.2/H14.3 package tests before adding dependencies.
No changes to APK/production. H14.1 full suites active at inspection;
prior focused 152 passed/1 failed due to str Path misuse in test, fixed
in parent 0afce015; no certification for corrected parent yet.
