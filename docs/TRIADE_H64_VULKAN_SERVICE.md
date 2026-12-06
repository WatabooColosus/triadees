# H6.4.13 — supervised Vulkan ARM64 fixture
Agencia Digital Wataboo. Reuses supervised CPU lifecycle, same code for
private path, model digest, fresh resource gate, worker lease, watchdog,
nonce-correlated reply and process retirement. Vulkan subclass fixed to
safe-12 and actual offload metrics, independent semantic check for four
cases. One trial is NOT a certified batch. Reuses exact certified native
archive from 47586773487, verifies archive SHA and inner checksums.
Separate test APK co.wataboo.triade.h64vulkanfixture, ARM64 only, ephemeral
CI signature, debuggable instrumentation, no permissions or bundled model.
No automatic execution, no stable release. No same-package coordination
with the resident APK: its private lease cannot exclude other applications.
For any future physical test, stop other model workloads first; final
integration must share the same app-private lease in one application.
Actual Android runtime and physical driver not tested by packaging.
No journal import or physical authority. CPU supervised baseline stays
on c21bdb0 pending separate certification; V129 unchanged.
