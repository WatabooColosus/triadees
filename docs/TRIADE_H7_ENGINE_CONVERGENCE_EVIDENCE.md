# H7.3K — Engine convergence evidence ledger
Agencia Digital Wataboo — 2026-12-06.

## Observed, not inferred
| Engine / component | Exact revision | Evidence | Admission |
|---|---|---|---|
| Native Vulkan fixture | 768c955c1819e01d90b72aab4a6e73619d2f93b6 | [ARM64 fixture CI](https://github.com/WatabooColosus/triadees/actions/runs/47588070210), [artifact 15961163283](https://github.com/WatabooColosus/triadees/actions/runs/47588070210/artifacts/15961163283) | Build PASS; physical NOT_RUN |
| Distinct CPU/Vulkan identity | same revision | [SONAME gate](https://github.com/WatabooColosus/triadees/actions/runs/47588070391), [artifact 15961776718](https://github.com/WatabooColosus/triadees/actions/runs/47588070391/artifacts/15961776718) | Build PASS; unified APK NOT_RUN |
| Turnip KGSL NDK experiment | e1e65c012cd7c778e78b40670d5143e0628fd1c6 | [run 11](https://github.com/WatabooColosus/triadees/actions/runs/47614078716) | Build pending at observation; load DENIED |
| Static ELF precheck | 84ca1b4c5529346cfa9750d85a853a0dc2f93979 | [parser/host rejection CI](https://github.com/WatabooColosus/triadees/actions/runs/47614052621) | Self-test PASS only; real driver NOT_RUN |

The artifacts were listed through GitHub, not downloaded or installed. No
claim of GPU offload, performance, runtime compatibility or production
readiness follows from these build results. V129 remains unchanged.

## Convergence gates
1. Keep the native Vulkan engine and Turnip candidate distinct by exact
   engine identity, library hash, ABI, driver identity and model hash.
   Do not reuse a native Vulkan receipt to admit Turnip.
2. Obtain an actual same-package CPU/Vulkan diagnostic APK with private
   processes and a shared app-private lease. The existing manifest alone
   is not evidence of a packaged or runnable unified APK.
3. On an authorized physical Xiaomi Pad 7, observe the real device and
   backend, model load, dispatch, completion, memory, thermal, power and
   fallback. No fake receipt or host result may count as device evidence.
4. Compare identical pinned model, inputs, output-quality contract and
   sampling parameters across engines. Preserve four comparable cases,
   a complete admitted CPU baseline, and H7.1's >=15% per-case median
   latency gain criterion. Missing or contradictory evidence denies
   accelerator advice. No new thresholds are introduced here.
5. Verify cancellation, process death, lease recovery and resource
   governor decisions, including no simultaneous model residency.
6. Wire the existing recommend_admitted method into a reviewed
   experimental caller before any claim of enforcement. Qualia receives
   only capability evidence, not unverified claims.
7. Turnip must independently finish ELF audit, app-local loader review,
   and physical execution before it can compete with native Vulkan.
   No replacement of the Android system driver or privilege escalation.

## Explicit limits
This ledger is a documentation handoff, not a code integration or release.
OpenCL and NPU retain separate evidence contracts. No automatic activation,
production merge, new permission or physical certification is authorized.
