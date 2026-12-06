# H7.2F — private Android OpenCL runtime fixture
Agencia Digital Wataboo. JNI cross-build 47597343543 PASS; exact
artifact 15965541151 reused. Separate runtime service inherits model
verification, lease, watchdog, telemetry and one-shot private IPC.
Rejects unsupported ABI (-12) or unavailable native library (-11),
no fallback. Existing admission-only service unchanged. CI builds
signed ARM64 fixture with the real two libraries (no vendor loader),
and Java-only x86 negative fixture with externally staged verified
model. Tests monitored denial before JNI, zero output, lease recovery.
ARM64 APK not executed by x86 emulator. No proof of missing vendor
driver, positive inference, real watchdog trip or app-namespace access.
Instrumentation intentionally x86-negative only; not user-facing APK.
No new permissions or production modification. Physical NOT_RUN.
