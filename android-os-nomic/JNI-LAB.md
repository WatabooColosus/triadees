# JNI lab

This branch adds an isolated Android debug candidate, with package ID
`co.wataboo.triade.standalone.nomiclab`. It is not a production update.
The button "Probar Nomic local" invokes the pinned GGUF through a float-vector
JNI operation, with mean pooling, normalized 768-dimensional output,
resource checks, CPU only and the existing native mutex shared with Qwen.
The synthetic corpus contains no account or conversation data.

A successful build does not demonstrate successful device inference. Validate
the signed/debug artifact identity, install as a separate lab, execute the
button on Android and record its three ranking results and latency. Do not
enable production recall until both native results and authenticated source
lifecycle controls are validated. Vulkan and NPU are still disabled.
