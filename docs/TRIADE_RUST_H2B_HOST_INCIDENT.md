# H2B host Vulkan incident — 2026-12-05
Run 47578476681: engine and benchmark compiled successfully.
First CPU sample: valid=1, 30 prompt tokens, 1 generated token,
592 ms wall time, 642960 KiB peak RSS. Not a complete benchmark.
Artifact 15956778525: vulkan-1.log contains exactly:
ggml_vulkan: No devices found.
BENCH_FAILED mode=vulkan code=-9
vulkaninfo reported Mesa llvmpipe. Pinned ggml-vulkan.cpp defaults
to supported integrated/discrete GPUs; software driver enumeration
is a different path. Its GGML_VK_VISIBLE_DEVICES override selects
device indices explicitly. Set index 0 only in the controlled host
job with isolated lavapipe ICD, leaving native library and physical
Android selection unchanged. This is a supported diagnostic override,
not bypass of hardware compatibility checks for production.
Keep all six runs, response validity, nonzero offload and Vulkan
buffer gates. Failed child logs now printed before exiting.
No assertion weakened; fix not yet certified.
Other incidents: F2B and system-tools cumulative jobs failed at
numbers assessment; new per-catalog completion receipt run
47578476690 is still pending. ARM64 cross-build 47578695989 is
independent and pending. No new motor added, no production change.
