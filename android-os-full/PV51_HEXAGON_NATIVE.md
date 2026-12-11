# PV51.3 — Isolated Hexagon native bridge

Experimental target only; does not modify the production build, manifest, resident cache or JNI API. Reuses the existing C++ inference bridge and fixed four-case correctness benchmark, with explicit HTP0 device selection and CPU comparison. Flash attention disabled for HTP and cpu-no-fa, microbatch 32, context 1024, two CPU threads. OpenCL and Vulkan disabled in this build. Pinned upstream source eb9a01750ceb53e86ed8e4faaff5b85e238062fc; official Snapdragon toolchain tag v0.8, resolved digest recorded by CI.

Physical qualification requires 4 cases x 3 isolated repetitions on CPU and HTP, verified model hash, measured system headroom and process peak RSS, exit status, correct answers and actual offload logs. Cross-compilation is not device evidence. No automatic promotion, no root, no retry of a fatal accelerator, no production release.

After successful build the ARM64 executable and v73 DSP skeleton can be staged in an isolated ADB directory. This tests the actual Tríade bridge rather than llama-bench throughput alone. APK classloader/FastRPC and isolated JNI process remain distinct subsequent gates.
