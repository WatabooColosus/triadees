# M09.8D — Device inventory and installation compatibility
Agencia Digital Wataboo. Native Resources page queries Android's actual
SDK, ABI, process-available processors, reported total RAM, private free
storage, declared GLES/Vulkan, overlay and notification grants, secure
device credential, battery optimization exemption, Internet permission
and Android-validated active network. Inventory only while authenticated
Resources visible, refreshed every five seconds. OS settings links do not
grant permissions or override vendor policy. ACCESS_NETWORK_STATE is a
normal permission; cleartext networking explicitly disabled.
Vulkan availability is not a verified GPU backend; CPU path remains
the only implemented Blood inference route in this APK. No NPU claim,
no access to arbitrary files, root, accessibility or other app data.
CI verifies archive contains arm64/x86_64 JNI and no GGUF, reinstalls
the same ephemeral-signed experimental APK with adb install -r, then
checks inventory UI, offline status, model hash and known symbolic query.
This demonstrates same-build reinstall retention only, not cross-version
upgrade, stable signing, or V129 migration. No physical hardware test.
Parent presence PASS; model provisioning/identity/conversation still
pending when this branch created. No production changes.
