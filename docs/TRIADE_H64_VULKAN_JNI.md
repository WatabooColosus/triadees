# H6.4.11 — standalone Vulkan JNI transport
Agencia Digital Wataboo. Dedicated ARM64 experimental link; do not include
this Vulkan version of libtriade_llama_bridge.so in the resident CPU APK.
A fresh private process must own the resource lease, verified fixed model,
consent and watchdog before invoking the one-shot JNI method.
Profiles safe-all and safe-12 only, conservative flags before backend init.
Pinned llama.cpp logger captures bounded engine logs; parser requires one
positive offload count and positive Vulkan model buffer, denies malformed,
duplicate or truncated records. Requested layers alone never establish
offload. Actual GPU kernel execution, driver provenance and physical
attestation are not proven by these logs; semantic output is independently
checked by Rust and the physical benchmark protocol.
12 synthetic parser checks plus ARM64 NDK link and JNI symbol audit.
No Android invocation, manifest registration, model download, UI, automatic
selection, or journal ingestion in this commit. V129 unchanged.
