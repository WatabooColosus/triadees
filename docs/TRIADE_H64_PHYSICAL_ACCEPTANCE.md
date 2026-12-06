# H6.4.30 — Physical acceptance and verified rollback point

Agency: Agencia Digital Wataboo. PREPARED / physical NOT_RUN.

Reference source: fcbc73511e9e4a04dc64839df29229fc3558cafa; Android 47590125112, Tests
47590125150 and Runtime Truth 47590125121 all success.
Artifact 15962054907, ZIP 68629478 bytes, SHA-256
936c1d8f2a4db8adc20c5f19f85d11b78832486f9d0e10e8767aeb3f00528fa1.
Download only verified candidate artifact, not the instrumented APK.
Latest stabilization 9d07561843db21794feb807811b7a1a0d71b3736
is NOT the certified baseline; do not confuse them.

Before installing, run package-verifier with Android build-tools on
trusted host, verify ZIP, embedded APK hash and actual certificate,
package name, declared permissions, native libraries and no instrumentation.
The temporary signing key is not production release identity.
Never replace V129 or uninstall a previous experiment to force an upgrade.
Signature mismatch stops installation; preserve prior experimental data.

## Physical gates
1. Identity: verify package co.wataboo.triade.multimotor.experimental,
   launch locked, authorize OS credential, observe actual heartbeat.
2. Presence: explicit overlay consent, minimize/return/stop; no new permissions.
3. Model: fixed catalog Qwen GGUF SHA256 verification, no model in APK.
4. Hardware: resource inventory, Vulkan compute probe; OpenCL unavailable
   is a valid negative observation. Do not label compute as inference.
5. CPU baseline: full inference requires later interactive APK or existing
   standalone Termux protocol. This baseline does not expose trial buttons.
6. On latest candidate only after cumulative PASS: CPU then Vulkan safe-12,
   4 tasks x 3 repetitions; stop on wrong output, overheating, low RAM,
   process loss. Record reported offload; no auto rerun.
7. Compare identical model, context, workload, same power mode, battery
   temperature, background load and display configuration. Counter deltas
   are whole-device, not motor energy. Missing data unknown.
8. Stability: 15 min then 60 min; log intervals and interruptions.
   No 24h trial until short gates pass with explicit owner consent.

Each result: PASS / FAIL / BLOCKED / NOT_RUN, time, actual evidence and
package hash. No secrets or serial numbers. Never claim hardware success
from emulator or compilation. V130 production gate CLOSED.

Verifier unit tests use synthetic ZIP and mocked SDK command outputs;
they do not verify the actual downloaded artifact. Actual package check
must use the Android SDK tools against the pinned archive.
