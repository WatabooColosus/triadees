# H7.1 — Multimotor per-workload advice
Agencia Digital Wataboo. Branch from certified b82594fae7129bcbe6aa4c428589812441c317c4.
Physical Xiaomi Pad 7 tests explicitly NOT_RUN (owner confirmed).
Certified APK unchanged, no new permissions or native builds.
Registry advice now requires >=15% median latency improvement on each
of the four cases relative to complete comparable CPU baseline, not
merely global median. Existing freshness, power and memory gates stay.
Synthetic tests: overall fast but case 3 slower -> CPU, exact 15% -> GPU,
14.9% -> CPU. No device attestation or execution change.
H7.2 OpenCL: isolated GGUF inference with pinned llama.cpp revision,
Khronos loader/headers and Android vendor visibility; verify actual
device offload rather than CPU fallback. No assumption of compatibility.
H7.3 Turnip: app-local loader (libadrenotools) and pinned Mesa driver,
verify ABI/provenance/hash, separate process, no system driver replacement.
H7.4 NPU: LiteRT/QNN with separate compatible model format and task
contract; confirm delegate execution and distinguish CPU fallback;
not an interchangeable GGUF backend by assumption.
H7.5 Specialized task evidence and learning handoff, compare quality,
latency, available RAM, thermal and device-wide energy. Keep one model
resident. No promotion without physical evidence. Bodega deferred.
References: https://github.com/ggml-org/llama.cpp/blob/master/docs/backend/OPENCL.md
https://github.com/bylaws/libadrenotools
https://developers.google.com/edge/litert/android/npu/qualcomm
