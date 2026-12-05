# H6.4.6 — isolated inference native transport
Agencia Digital Wataboo. New diagnostic-only C++ receipt transport and JNI
declaration, not wired to Android manifests or existing application.
Uses fixed four-case prompts, bounded output and CPU generation C ABI;
checks native stats and captures elapsed time and process peak RSS.
No semantic correctness claim at this layer: the Rust collector performs
independent assessment. No acceleration from requested layers. Host
fixtures use a fake generation function, not a model. JNI object and Java
declaration are compiled on host; Android build/run not yet certified.
Next: app-private service, credential/consent in owner process, exclusive
lease shared with resident generation, verified model path/hash,
fresh resource monitoring, one-shot timeout and process death handling,
actual Android NDK linkage and instrumentation. Vulkan is a distinct
experimental build with provenance and offload evidence; never link it
as replacement for CPU resident library without explicit validation.
No changes to V129, no release, no extra permissions.
