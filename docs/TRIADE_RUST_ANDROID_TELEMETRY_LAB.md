# M07.5 — Android application telemetry laboratory

Separate APK package co.wataboo.triade.rustcore. No production app, profiles,
database, permissions, background service, or inference execution changed.
The shell probe cannot prove application visibility. This lab uses Android
ActivityManager.MemoryInfo, PowerManager.getCurrentThermalStatus (API 29+)
and ACTION_BATTERY_CHANGED inside an instrumentation process.

JNI scalar result contract: 0 allowed (policy only), 1 unauthorized, 2 missing,
3 invalid, 4 thermal limit, 5 memory limit. Unknown memory/thermal is -1.
Actual observed telemetry is evaluated with authorization=false. A separate
hypothetical evaluation is diagnostic only. Battery and lowMemory are reported
but do not yet modify the canonical governor. No GPU/NPU acceleration claim.

CI builds both ABIs and executes x86_64 in an Android emulator. ARM64 physical
device and V129 integration remain NOT_RUN. Debug lab signing is ephemeral;
the lab is not a production update. Missing readings remain explicit.
