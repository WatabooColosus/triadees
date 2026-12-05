# H2D.2 — Android OpenCL isolated diagnostic
Agencia Digital Wataboo. H2D.1 standalone host CPU and ARM64 cross-build
PASS 47580980599. Reuse public loader and 64-vector arithmetic; add JNI
in existing private :gpu_probe process. Same explicit local session,
Central admission, fresh resource sample, 12s watchdog and no model
residency as Vulkan. UI separate button; no simultaneous diagnostics.
Optional uses-native-library libOpenCL.so, no vendor path bypass and no
mandatory dependency. Same native lib on both ABIs, no OpenCL link-time
dependency. Missing library/platform/GPU is a valid negative observation,
not GPU PASS. Test requires an actual separate-process receipt, pulse
continues, no model. Timeout/crash/incorrect computation fail the gate.
No personal data or driver download. No physical acceleration or model
inference claim. Vulkan and OpenCL share the process but each invocation
is one-shot; request generation prevents delayed previous receipts.
CI pending. Prior cumulative candidate remains reference; temporary
signing means subsequent candidate may require separate install after
exporting any experimental data. V129 untouched.
