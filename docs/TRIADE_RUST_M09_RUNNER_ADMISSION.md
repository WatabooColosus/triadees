# M09.7B Runner admission
Isolated run 47572737947 reached Runner after Fresh heartbeat check.
Logcat confirmed /proc/uptime unreadable. Runner cause not yet known:
prior JNI erased errors. Distinguish admission, busy, budget and storage.
Retry only before mutex admission (-7). Retain shell cap 128 MiB;
provisional app process cap 384 MiB with incremental RSS limit 16 MiB,
512 MiB available floor and 2s deadline. No model policy relaxation.
The app cap is a deliberate experimental policy change, not evidence of
actual measured RSS or cause. Separate deliberate missing telemetry
diagnostic from live adaptive planner. No replay after admitted error.
V129 intact. Certification required.
