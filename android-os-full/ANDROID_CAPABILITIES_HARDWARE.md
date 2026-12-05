# Android capabilities and compute acceptance
Baseline V121; experimental development, not yet released in a successor.
Owner requests a complete catalog of Android integration opportunities, and use of hardware when proven.

## Capability registry
Distinguish hardware advertised by PackageManager, permissions granted by Android,
actual implementation and tested outcomes. Missing implementation must not request
sensitive permission or claim access. User selects individual purposes and can revoke.
- Existing: overlay, foreground service, notifications, installation, battery exemption, local sensors.
- First new integration: Storage Access Framework, explicit selected files/folders,
  persistent URI grants when allowed, import/export audit and revoke, no broad file access by default.
- Next: microphone and camera with explicit capture, foreground indicators, no continuous capture.
- Bluetooth/USB: explicit device selection; location only for an approved feature.
- Notification listener/accessibility: separate review, narrow user-authorized scope,
  no collection of unrelated private data or bypassing OS controls.
- Assistant/launcher: implement Android role eligibility before offering selection.
- HyperOS autostart and power settings: report unverifiable separately; do not infer
  manufacturer-specific configuration from standard Android battery exemption.

## Hardware laboratory
Xiaomi Pad 7: Snapdragon 7+ Gen 3, Adreno GPU and Qualcomm AI Engine advertised.
Current inference: CPU, 2 threads, context 1024, 0 GPU layers.
1. Inspect actual SoC/ABI, Vulkan feature advertised, driver/device enumeration.
2. Build isolated Vulkan backend for arm64 with pinned llama.cpp and shader toolchain.
   Retain CPU fallback, no change to production admission contract before testing.
3. On physical tablet compare same model, prompts, quantization and context:
   CPU 2/4 threads and Vulkan supported offload levels, correctness, prompt evaluation,
   generated tokens/s, total latency, peak PSS, free RAM, thermal, battery.
   Repeat cold and warm trials; no performance claim from emulator.
4. Evaluate OpenCL Adreno and Qualcomm Hexagon/QNN/NPU only after exact device,
   driver, model/operator compatibility and licensing are verified. No promised support.
5. Select safe backend automatically only if repeatable improvements and stability
   outweigh overhead; one resident model at a time. Validate Nomic separately.
6. Publish via same signed in-app channel after regression and physical gates.
