# H2E.1 — App-local Adreno loader cross-build
Agencia Digital Wataboo. PPSSPP uses custom Vulkan drivers on compatible
Android devices: https://www.ppsspp.org/docs/reference/custom-drivers/
Upstream https://github.com/bylaws/libadrenotools explicitly documents
ARM64, Android 9+, nativeLibraryDir, legacy extraction, app-private
driver storage and possible silent fallback to the system driver.
Pinned libadrenotools 8fae8ce254dfc1344527e05301e43f37dea2df80,
linkernsbypass aa3975893d83ef1bc84c321ec60c65fbf1287887, NDK r28c.
Dedicated build of loader and upstream hooks, no dependency added to
production or cognitive APK. Artifact audit requires ARM64, 16KiB alignment,
dependency closure, exported API, notices and SHA256.
No executable driver downloaded or loaded. No custom driver ZIP import,
system modification, root, file redirection, GPU memory import, forced
clock/turbo or permission elevation. Unused upstream hook libraries are
build evidence only, not deployment approval.
Future gate: verified per-device driver provenance and explicit consent;
app-private one-shot process with actual driverID/name/version and
pipeline UUID; reject silent fallback; compare fixed shader and model
quality using that exact loader dispatch table. libadrenotools handle
alone does not redirect llama.cpp's linked Vulkan entrypoints.
Require explicit Vulkan dispatch integration before claiming Turnip
inference, separate cache keyed to device and driver UUID, bounded
storage and no automatic activation. Prefer system Vulkan and CPU
fallback until physical evidence. OpenCL is independent.
H2E.1 build only, pending CI. H2C ARM64 already passed, profile matrix
and cumulative optimization pending. V129 unchanged.
