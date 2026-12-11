# PV52 — physical correctness incident and release boundary

Operator-reported Xiaomi Pad 7 / SM7675, Android 16. Model SHA256 74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db. Upstream source associated with artifact: eb9a01750ceb53e86ed8e4faaff5b85e238062fc.

## Observations (ADB shell lab, not app certification)

- PV51 bridge CPU: 12/12 fixed-answer tests passed, four cases x three repetitions.
- HTP0 bridge: first color test failed (exit 5), output `idity.ys.ys.ys.ys.ys.ys.ys.`, 25/25 layers, 379.55 MiB HTP model buffer, 5879 ms, 290032 KiB peak RSS. Session and per-operation profiling observed, including MUL_MAT, ROPE, SOFT_MAX and SWIGLU. Eleven HTP trials not run.
- R1 (OPLOWER=0, OPFUSION=0): exit 5, 4268 ms, 290368 KiB RSS, output `yx, 1999, 1999, 1`.
- R2 (R1 plus RT_REPACK=0): exit 5, 5802 ms, 537560 KiB RSS, 0.27 MiB HTP model buffer, output `Exact. . . . . . . . . . . . . . .`.
- PV52 stock llama-completion, same model, context 1024, batch/ubatch 32, 2 threads, flash attention off, greedy sampling, 16 generated-token limit, explicit Qwen prompt: CPU exit 0, output Chinese word 蔚蓝 (azure; not requested English). HTP0 exit 0, identical malformed output to default bridge. The raw prompt/CLI formatting is not identical to the bridge; CPU semantic control is not a strict English-answer pass.

## Interpretation and gates

Physical NPU execution is observed, not semantic correctness. Reproducing the same bad output in upstream completion strongly implicates the common backend/configuration/model combination; exact root cause remains unproven. No claim that all Hexagon models or quantizations fail. RSS excludes some accelerator allocations; timing includes loading and logging and is not a controlled speed comparison.

CPU is the only candidate with the complete physical fixed-answer suite. Keep existing CPU production path; its installed APK and release gates remain separate. HTP stays experimental and not eligible for production; OpenCL remains blocked for inference after fatal driver exits. No runtime evidence receipt fabricated from this report. Next independent accelerator study: operator parity against CPU with upstream tests (bounded cases), or Q4_0 same-base model with new hash and full baseline, before another end-to-end qualification. No change to production manifest, signer, APK, or update channel in this commit.

Regression: incorrect output despite offload must invalidate eligibility for that exact key, and a later incomplete receipt must not restore it. Only full comparable evidence can restore recommendation; Central authorization and governor remain required.
