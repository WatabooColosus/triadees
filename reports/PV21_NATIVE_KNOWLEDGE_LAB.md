# PV21.3 — real native inference CI experiment

Derived from R2 eaa40025e5ec7a74e02863b668231d407d6ab567. Separate branch, never a release.
Build the Light debug package without bundled GGUF. Only in the isolated emulator,
download the pinned V135 Qwen GGUF, check exact length and SHA-256, copy into the
private debug model directory, and execute the existing JNI provider's resource
checks. Nine fixed text cases, sequential rules-only mobile cognitive slices.
The model is not given the answer keys. Measure actual outputs; low accuracy is a
result, not a CI failure. No live user database, no worker, no production promotion,
no claim of physical-device certification or general factual verification.
The test-only Python files are copied by this CI workflow, not by production packaging.
Full authenticated conversational path, model Hypothalamus, and held-out general
science benchmarks remain separate pending work.
