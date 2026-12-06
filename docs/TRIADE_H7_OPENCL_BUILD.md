# H7.2A — OpenCL ARM64 build-only laboratory
Agencia Digital Wataboo. Source base ef290f459caa925f686b5614527f35d858ce7a6c.
OpenCL enabled only on Android explicit standalone builds, exclusive of Vulkan.
Pinned llama.cpp, Khronos headers and ICD loader. ICD loader is used at link time,
not distributed; DT_NEEDED may include a versioned libOpenCL SONAME not available
on the tablet. This is not a runnable Android package or physical test.
Explicit OpenCL safe-12 profile rejects ambiguous/non-Adreno descriptions.
Description does not attest device type or offload. Next phase verifies actual
vendor library visibility, ABI, symbol contract and independent offload receipts.
No vendor binaries, model, JNI, APK, root or new permissions distributed.
CPU and Vulkan production configuration unchanged; no automatic selection.
