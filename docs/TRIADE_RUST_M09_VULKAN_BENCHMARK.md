# M09.H2B — Vulkan benchmark gate
Separate host-only build option TRIADE_VULKAN_BENCH, default OFF.
Pinned llama.cpp and Qwen SHA; exact same prompt, context, greedy
decoding and CPU threads for CPU and Vulkan. Explicit device list,
no automatic GPU selection. Three fresh processes per route, each
validates color response and measures wall time including model load,
tokens, peak process RSS. Vulkan logs must show nonzero offloaded layers
and nonzero Vulkan model buffer; CPU logs must not show offload.
CI deliberately selects Mesa lavapipe software Vulkan; demonstrates
backend integration only, not speedup, physical Adreno, Android or
energy consumption. No model or GPU setting changed in ordinary APK.
Android cross-build, physical GPU driver verification, measured actual
power/thermal and deployment remain separate. No claim of benchmark
success before CI. 
F2B cumulative Android failure numbers assessment: host passed; exact
cause not yet proven. Added command completion generation and per-catalog
receipt/log, avoiding ambiguous stale UI result and exposing native code.
Rerun cumulative workflow without weakening assertions. V129 untouched.
