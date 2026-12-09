# PV29.1 — Physical-device calibration protocol

Scope: non-production Android instrumentation, isolated synthetic prompt, no personal memory. The APK built by CI does not contain model weights. Do not install a debug APK over the signed public app or uninstall the public app to perform this measurement.

## Measurement contract

- Capture process PSS (KiB), available and total system RAM (MiB), process CPU time, elapsed monotonic time, Android thermal status and battery temperature when available.
- Sample before the native scope and after verified release. For each actual transport call, record samples around generation and native token counts, load, context setup, first token, decoding and model preparation timings.
- CPU core equivalent is process CPU delta divided by elapsed wall time, not GPU use or instantaneous CPU percentage. PSS snapshots do not establish peak usage or model-specific attribution. Battery temperature is not CPU temperature or energy.
- An absent model yields zero inference calls, not a zero-time successful inference. The emulator validates telemetry schema and missing-model refusal only.
- The positive instrumentation route requires the pinned Qwen 2.5 0.5B GGUF already installed through an authorized verified-model path. Do not supply another GGUF or bypass integrity checks. Preserve the model-free public updater.
- The 3072 MiB free-RAM floor and 15-second provisional rest interval remain unchanged; admission denial is a valid outcome, not permission to lower the floor without evidence.

## Physical validation gates

1. Use an isolated compatible experimental build and verify device identity, Android version, build SHA, signed package identity and installed model digest. Retain the original app and data.
2. Capture baseline with the tablet idle and no concurrent model activity.
3. Execute one explicit instrumentation turn with `-e pv28 1 -e pv28Authority 1 -e pv28Native 1` through an authorized ADB session, after the verified model is present. Collect the PV29_CALIBRATION JSON and native measurement result. The instrumentation runner is co.wataboo.triade.test/co.wataboo.triade.PV22ExactRouteInstrumentation.
4. Require two valid transport calls, one weight load, one reuse and no retained native scope after release. If the turn is blocked, record the reason and do not report success.
5. Repeat only after resource recovery and explicit authorization; compare charging, unplugged and foreground contention conditions. A durable rest policy and a repeated-measurement protocol remain future gates.
6. Report missing metrics as unavailable. Actual peak memory, battery energy, GPU throughput and long-duration stability are separate experiments.

The instrumentation artifacts are not a public release. Current CI uses synthetic/empty-model conditions; no physical device or real-weight benchmark has been performed by this change.
