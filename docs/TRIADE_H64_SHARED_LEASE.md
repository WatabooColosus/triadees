# H6.4.18 — shared lease contention
Agencia Digital Wataboo. Separate branch so ARM64 build is not interrupted.
Java-only Android fixture with actual CPU and Vulkan service admission
code and a synthetic lease-owner process. No model or native libraries.
Prove both services return BUSY before any model load, each in a distinct
process, while the owner holds the common private lock. Explicitly kill
only the fixture owner, observe Binder death, reacquire kernel lock.
No lock deletion, timeout-based release or retry of inference.
This tests actual Android IPC and admission, not competing native
inference, ARM64 execution, physical acceleration or performance.
Fixture-only owner is never registered in production or unified ARM64 APK.
V129 unchanged. Next gate: native run on ARM64 and resident Central
coordination with credential and explicit consent.
