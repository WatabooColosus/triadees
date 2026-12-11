# PV51 — Heterogeneous admission (experimental)

## Operator-reported physical evidence, 2026-12-10 Colombia

Device: Xiaomi Pad 7, SM7675, Android 16, Adreno 732 OpenCL 3.0 driver 0762.36.1, HTP v73. SELinux enforcing. Installed APK versionCode 147; manifest audit reported zero uses-native-library elements. These results are ADB shell laboratory observations, not APK attestation.

Engine artifact: ggml-org/llama.cpp Actions run 47613401933, source eb9a01750ceb53e86ed8e4faaff5b85e238062fc, ZIP SHA256 5397ad94af301852c84e66078a7771cbb817cae56b9158da0817e8e661d6b1de. Binary reports commit unknown; association comes from workflow metadata, not embedded provenance.
Model SHA256 74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db. Qwen2 630.17M Q4_K, benchmark 462.96 MiB.

| Route | pp tokens/s | tg tokens/s | repetitions | result |
| --- | --- | --- | --- | --- |
| CPU 32/16 | 71.49 ± 1.01 | 53.86 ± 20.32 | 2 | completed |
| HTP0 32/16 | 845.29 ± 3.01 | 55.39 ± 0.07 | 2 | completed |
| HTP0 128/32 | 524.73 ± 230.09 | 36.06 ± 11.51 | 3 | exit 0 |
| OpenCL 25/25 layers | — | — | 1 debug | exit 137 |
| OpenCL 4/25 layers | — | — | 1 | exit 137 |

OpenCL vector probe: 64/64 correct, GPU type. OpenCL inference failures coincide with Adreno-GSL os_exit in cl_a7p_cmdbuf_mgr_submit_ibs; KGSL suspend timeout -110 seen in partial test. Root cause not established. NNAPI exposed only reference CPU. HTP domain enumeration fallback 0x6c nonfatal in benchmark. HTP per-operation profiling, semantic correctness, PSS, energy and APK access not established.

## Policy increment

Fatal physical accelerator inference receipts (crash/timeout) quarantine the matching engine/device/driver/revision across workloads and profiles. A partial receipt or success under another profile cannot lift quarantine. A newer complete correct inference batch for each failing key is required. Journal replay reconstructs the in-memory marker; no schema migration. This is an advisory gate, not a runtime scheduler or permission grant. No operator benchmark is imported as a complete correctness batch.

## Release gates

- Preserve CPU baseline, single model lease and existing resource floors.
- HTP candidate only: confirm native service in real APK, actual offload, four correctness cases x three repetitions, peak memory and comparable CPU baseline. Test restart, process death, CPU fallback and thermal guard. No production activation on benchmark throughput alone.
- OpenCL inference disabled by default pending driver isolation and physical correctness. Basic compute is not an inference grant.
- APK package, signer continuity, version and in-app update channel require separate evidence. V148 not certified by this change.
