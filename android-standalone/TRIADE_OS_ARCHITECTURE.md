# Tríade OS — architecture and acceptance charter (2026-12-04)

Owner: Agencia Digital Wataboo. Principle: Toda alma cuenta.
Status: architecture target; not a claim of implemented features.

## Product identity
One signed Android application, usable offline after model installation. An autonomous
cognitive workspace on Android, not an Android replacement ROM and not a root daemon.
Keep the existing certified installation and its data until migration and rollback pass.

## Android-first platform
- Kotlin, Jetpack Compose, Material 3 Adaptive and window size classes. Navigation rail
  and two/three-pane layouts on tablets; bottom navigation on compact screens.
- Android 16/API 36 device baseline; evaluate Android 17/API 37 and current stable
  toolchain in CI before raising targets. No untested major dependency upgrade in stable.
- NDK, JNI, ABI arm64-v8a; x86_64 for CI; test 16 KiB ELF and APK alignment.
- Android lifecycle, StateFlow, coroutines, foreground services only for eligible work,
  WorkManager for deferrable jobs, explicit user-visible cancellation.
- Android Keystore for identity; SQLite/FTS5 with versioned migrations. Do not substitute
  a new database for the existing cognitive memory without a verified migration.
- Android thermal and performance hint APIs, resource governor, workload adaptation.
  No bypass of Android permission or background execution policies.

## Interface: Observatory, not a generic chat
Graphite/navy surfaces, cyan for active connections, violet for Crystal, restrained
animation only for observed events; amber indicates a real limitation. Accessible
contrast, scalable text, keyboard/stylus support, reduced-motion option.
- Home: actual system status, task queue, recent outcomes and modules.
- Central: conversation, plans, artifacts, task lifecycle and evidence.
- Hypothalamus: tone, context, declared preferences and signal evidence; no claim of feelings.
- Bodega: conversations, verified sources, FTS search, pending/quarantined evidence,
  export/import with preview and integrity checks.
- Neuron laboratory: real registry, creator/former, graph, versions, test and approval states.
- Crystal/Safety: decisions, reasons, human approvals, resource and capability scope.
- Resources: RAM, storage, battery, thermal state, model timings and backend in use.
- Models: provenance, licenses, hashes, GGUF and optional LiteRT-LM model packs.
- Terminal: documented allowlisted tools; no arbitrary execution of model output.
- Updates: signed stable/experimental channels, monotonic version codes, verification,
  backup/restore and user-approved installation. Separate immutable code and data.

## Inference and cognition
Baseline: pinned llama.cpp CPU + verified Qwen GGUF. Measure load, first token,
decode throughput, peak memory and thermal behavior separately. Compare repeated cold
and warm runs with fixed prompts, thread counts and model versions. Only one model
resident initially; release under memory pressure. Test Vulkan GPU in separate candidate.
Evaluate Google AI Edge LiteRT-LM Kotlin CPU/GPU/NPU with compatible model artifacts;
hardware availability is a runtime capability, not a marketing claim. AICore/ML Kit
optional only on supported devices; never required for offline independence.
No synthetic inference in live certification. No external model service fallback.
Original ModelProvider, Central, Hypothalamus, Bodega, Crystal and Safety contracts
remain authoritative. Preserve literal-fidelity and quarantine invariants; the
Termux laboratory changes are not presumed present in this Git branch.

## Release gates
1. Build, static checks, signature and model hash.
2. Offline Android emulator with no Termux; restart persistence.
3. Physical ARM64: cold/warm latency, 20 repeated turns, memory and thermal measurements.
4. Original cognitive runner, real model events, approved outputs and no false persistence.
5. Quarantine and multi-owner isolation; no unauthorized writes or promotions.
6. Full UI accessibility, landscape/portrait, resize and process recreation.
7. Signed upgrade from actual installed version, backup/restore and history retention.
8. Only after all relevant gates: one consolidated APK, optional model packs managed
   internally, no Termux dependency. Unattended installation is not assumed on Android.

## Reference documentation
- https://developer.android.com/develop/adaptive-apps/guides/get-started-with-adaptive-apps
- https://developer.android.com/guide/practices/page-sizes
- https://developer.android.com/games/optimize/adpf
- https://developer.android.com/develop/background-work/background-tasks
- https://developers.google.com/edge/litert-lm/android
- https://developer.android.com/ai/gemini-nano
- https://developer.android.com/blog/posts/android-17-qpr-2-is-live-in-aosp
