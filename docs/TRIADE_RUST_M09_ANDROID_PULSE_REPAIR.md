# M09.7B — Android pulse platform adapter repair
Prior cumulative Android runs passed cognitive and Blood phases but failed
service heartbeat startup (state=stopped). Exact underlying syscall failure
not yet confirmed. Rust previously read global /proc/uptime and /proc/meminfo,
which may be restricted inside application sandbox; shell success is not
proof of app access. Introduce scoped per-thread safe observer in life.rs;
JNI C invokes instance Java method synchronously for actual Android
elapsedRealtime and ActivityManager availMem on every relevant read.
Rust preserves actual /proc/<self pid>/stat identity and /proc/self/status
RSS and CPU ticks, writer reservation and durable interruption semantics.
No invented values, no fallback if platform callback fails, no new privileges.
Context pointer valid solely within synchronous JNI call, thread-local reset
on normal return or unwind. Linux/shell legacy proc adapter unchanged.
Clean stop no longer requires memory sample, still verifies process identity.
Existing diagnostic RSS and resource gates not relaxed. Instrumentation and
UI report retained failure reason; CI retains logcat and prior exact markers.
This is a targeted compatibility correction, not confirmed root cause or
PASS until exact Android execution. No production APK, no V129 changes.
