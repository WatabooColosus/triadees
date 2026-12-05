# Emulator-inspired GPU compatibility profiles
Agencia Digital Wataboo. Reference PPSSPP shader compilation and
graphics settings, libadrenotools and pinned llama.cpp OpenCL docs:
https://github.com/hrydgard/ppsspp/blob/master/docs/shader-compilation.md
https://www.ppsspp.org/docs/settings/graphics/
https://github.com/bylaws/libadrenotools
https://github.com/ggml-org/llama.cpp/blob/8b8de44c287ae2390adbb7a6d7e251f514602c43/docs/backend/OPENCL.md
Failure H2B: CPU correct; software Vulkan generated 16 tokens incorrectly.
Test controlled profiles: default; Flash Attention disabled; conservative
fusion/cooperative matrix/F16 flags; partial offload 4 and 12 layers.
CPU baseline with and without Flash Attention. Fixed prompt unchanged;
three independent successes per validated profile, real layer and
buffer evidence, raw output bytes and failure retained. No automatic
selection or product changes. Host-only software driver, not physical
Adreno speed or general model correctness. Conservative flags combined
for recovery exploration, not proof of which flag caused failure.
Future physical profile key: device/driver/API, engine commit, model hash,
quantization, context, offload and flags; invalidate on any change.
Next: independent application-local system vs Turnip loader (explicit
user consent, verified compatible driver provenance and license, no
system replacement); shader cache keyed by driver/engine and bounded;
asynchronous warmup only with resource admission; OpenCL Adreno kernels.
Do not install a driver or declare compatibility based on games.
ARM64 API28 build passed independently; runtime optimization pending.
V129 untouched.
