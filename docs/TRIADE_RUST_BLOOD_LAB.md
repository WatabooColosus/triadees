# M04 Blood — direct Rust to llama.cpp laboratory

Uses the same pinned llama.cpp revision and Qwen 0.5B GGUF hash as the
certified Python/Java Android provider. A new C ABI extracts the previously
tested C++ inference algorithm, with a checked synchronous Rust FFI boundary.
The lab tests invalid requests and missing model, then performs real generation
with two CPU threads, context 1024, no GPU and up to 16 output tokens.
CI verifies SHA-256 before host and Android use, cross-builds both Android
ABIs and disables emulator network before executing the Rust binary.

The Rust executable does not independently verify the model hash, authenticate
a user, download models, select models by role, enforce real telemetry, or
integrate with the durable queue. Admission uses synthetic readings. The
C++ mutex is per process only. No persistent resident model, embedding,
GPU/NPU, JNI APK integration or physical ARM64 performance is claimed.
This is the next M04 gate, not a production release. The existing model store
and MultiRouter remain migration references.
