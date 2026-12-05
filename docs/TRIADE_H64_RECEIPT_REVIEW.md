# H6.4 raw physical evidence review
Agencia Digital Wataboo. Isolated experimental branch. Collector fixture gate 47584312810 PASS.
Review uses the same four cases and three repetitions as the Rust evidence policy.
It rejects duplicate/reordered slots, misleading completion, wrong semantic outputs,
model identity mismatch, missing Vulkan offload logs, unsafe file types and oversized logs.
Preserves exit status and source digests. Results are untrusted raw receipts:
no device attestation, no trusted adapter, no journal import, no Central authority.
The review cannot verify energy, actual device identity or binary provenance from self-reported logs.
Next: bind reviewed receipts to a trusted app-local adapter and separately measure
thermal/energy/shared memory; test CPU baseline and GPU on actual tablet.
No stable APK or V129 changes.
