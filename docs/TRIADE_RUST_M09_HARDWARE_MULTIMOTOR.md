# M09.H — Hardware/software multimotor convergence
Agencia Digital Wataboo. Hardware strategy supersedes CPU-only as final
target; CPU remains verified baseline and fallback. Central owns execution
and permissions; Hypothalamus/Qualia interprets measurements and advises.
M09.H1 implemented: Android feature inventory (camera, microphone, BLE,
USB, NFC, GPS, accelerometer, gyro, low-latency audio), explicit hardware
review through resident Central and Rust Qualia; six live observations,
advisory only, not persisted as truth. No extra dangerous permissions.
M09.H2: reuse isolated Vulkan probe; physical GPU compute then identical
Qwen model inference CPU vs Vulkan/OpenCL, compare output validity,
tokens/s, peak RAM, latency, thermal/battery and fallback. Separate
process for potentially hung native driver; software emulator not proof.
M09.H3: optional QNN/LiteRT NPU, verified model format and vendor driver;
ONNX for specialized models. NNAPI legacy only. Do not equate declared
features with execution. One resident generation model initially.
M09.H4: optional wgpu/Godot/Unity only for actual simulation/visual tasks;
no bundled engine merely to access GPU. Mesa Turnip/libadrenotools only
app-local driver experiment, signed/pinned provenance, no system driver
replacement. Avoid unsigned downloaded native libraries.
M09.H5: software capability catalog, explicit intents, SAF and scoped
connectors. Camera, microphone, Bluetooth, location, sensors, USB,
screen capture, accessibility, notification access, usage access and
file access require individual capability-specific implementation,
revocable grants, user-visible purpose and minimum necessary data.
No background surveillance, credential access, global permission grant,
root, signature permissions, or interception of other apps. Android
sandbox and foreground restrictions apply. No app content read by H1.
M09.H6: benchmarks on physical tablet, CPU fallback, failure quarantine,
per-backend model hash/driver/device/ABI proof, resource admission and
stable signing. Preserve education work and defer Bodega redesign.
References:
https://github.com/ggml-org/llama.cpp/blob/master/docs/build.md
https://developer.android.com/ndk/guides/neuralnetworks/migration-guide
https://developers.google.com/edge/litert/android/npu/qualcomm
https://developer.android.com/develop/background-work/services/fgs/service-types
Status H1 committed, CI pending; H2-H6 planned, not installed.
