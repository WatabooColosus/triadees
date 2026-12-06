# H13.62 — Baseline reconciliation / release hold

Verified official GitHub prerelease android-native-v129:
- Published artifact: Triade-Android.apk, 890528329 bytes
- Published SHA256: f3f052a12f1f98b0c5aaa67f407110a09a319f90182e5ce8cde215917b45d66d
- Release tag commit: 1835ba4834c30d9c7b56c1a6e3ee15b582495195
- Exact source revision recorded in release notes: 660d6491e7b44a6b3998e2b9ca7107e665e0a37c

The H13.46–61 experimental Light line instead derives from
68fb45f499f88194837bae8fef18583294d235e7. Its 54649854-byte build
(f18588d8f128d6885da59cd399ffec00d34d614d, run 47691558371) is a
compile-only proof of a smaller *older profile*, not a full successor to V129.
The existing emulator upgrade run 47692000611 also uses that older baseline,
so it cannot authorize an upgrade of the published V129.

## Confirmed differences (GitHub contents blob comparison)

V129 has additional files absent in the Light branch:
- android-os-profiles: VerifiedModelStore.java, NomicProbe.java,
  nomic_jni.cpp, semantic_memory.py, test_semantic_memory.py, ci/
- android-os-cognition: metabolic_continuity.py, mobile_governor.py,
  mobile_router.py, resident_life.py, resident_mission.py,
  resident_qualia.py and corresponding probes.

V129 changed the profile bootstrap, local_profiles.py, profile-ui.jsx,
health-policy.mjs, mobile_cycle.py, package_mobile.py, Google-auth bootstrap,
and Monitor.java. Wholesale replacement would risk functional regression.

## Integration requirements

1. This branch starts from the exact published V129 source, not the tag's
   build-only commit and not android-os-convergence.
2. Preserve the existing shared VerifiedModelStore and its models/ paths:
   QWEN qwen.gguf and NOMIC nomic-v2.gguf. Do not introduce a competing
   canonical model store. Port tested resume/HTTPS/resource policy selectively.
3. Preserve resident Bodega indexing, metabolic continuity, governor, mission,
   Qualia and life observation, offline identity and existing UI.
4. Make both assets independently optional only after cache reuse and
   explicit acquisition are supported for both verified models. Missing model
   must fail closed, without resetting or deleting existing data.
5. Re-run actual V129 semantic memory, resident cognition and profile tests;
   verify generated sources and full APK; measure actual size.
6. Test update from the real V129 data schema and package, with signed binary
   provenance and isolated synthetic data. Do not use production signing keys
   in an experimental workflow.
7. No production release, version promotion or automatic GPU activation
   until required evidence is verified.

Status: RELEASE_HOLD. Earlier component evidence remains useful within its
original scope. Physical inference, official signature compatibility and
published V129 upgrade remain unverified.
