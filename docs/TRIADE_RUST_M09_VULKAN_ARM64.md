# M09.H2C — Standalone ARM64 Vulkan build
Agencia Digital Wataboo. Dedicated cross-build, not APK or production
Blood replacement. Pinned llama.cpp revision, Android NDK r28c
(28.2.13676358), Android API28, AArch64, static C++ runtime. Host
glslc builds shaders; host SPIR-V/Vulkan headers copied separately;
Android NDK libvulkan is the only Vulkan link target. Host package
versions recorded; not a reproducible dependency lock yet.
CMake option explicit and default OFF. ELF audit requires AArch64,
16 KiB LOAD alignment, Android linker, permitted NEEDED entries,
Vulkan linkage and benchmark symbol. No model packaged. Artifact
includes standalone executable, shared library, checksums, license and
manual runner. CI cross-build does not run the binary or certify GPU.
Physical test requires device consent, adequate resources and separate
manual verification, not automatically started. Runner expects its
directory to be executable, e.g. ADB shell private test directory or
Termux private home; shared storage is often noexec. Exact Qwen SHA
required, no download. No thermal telemetry in standalone runner;
user must supervise. Measure actual GPU type and offload logs before
claiming physical acceleration. No NPU, OpenCL, Turnip, APK integration
or automatic backend selection yet. H2B software benchmark and
cumulative F2B curriculum failure still pending resolution; do not
promote this branch. V129 untouched.

## Incident H2C
Run 47578695989 reached native linking and failed on vkGetPhysicalDeviceFeatures2. Android exports this symbol starting API28, per https://android.googlesource.com/platform/frameworks/native/+/6fe2befa82/vulkan/libvulkan/libvulkan.map.txt . Align target and NDK stub to API28, check symbol before compiling, reject lower API in manual runner. This only changes the standalone benchmark, not the APK minSdk. Physical device Vulkan support still separate. No linker safety checks disabled. Pending certification.
