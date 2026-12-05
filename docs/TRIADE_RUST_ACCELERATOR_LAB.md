# M07.6 Vulkan accelerator lab

Read-only capability discovery and explicitly enabled one-shot Vulkan compute
diagnostic, gated by existing Rust maintenance admission and Android lowMemory.
The shader reads two integers (20 and 22), writes their sum, and host readback
must equal 42. Initial result is an invalid sentinel. A fence and shader-write
to host-read memory barrier enforce completion. Device type, vendor, device ID,
API and elapsed wall time are reported, not inferred from a device name.

The native C adapter is isolated from the Rust core and built with Android NDK.
No model inference, GPU backend integration, NPU use, driver modification,
root, permissions or production V129 update. Emulator results never certify
a physical Adreno GPU. Unsupported loaders, queues and memory remain explicit
NOT_RUN/NOT_VERIFIED. Wrong results and failed fence waits fail instrumentation.
On a failed wait, do not destroy in-flight resources; process teardown is
required. CI imposes a time limit. CPU ABI and logical CPU availability are
observed; no ISA extension or benchmark performance claims.
